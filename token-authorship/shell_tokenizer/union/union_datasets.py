#!/usr/bin/env python3
"""Join the C dataset and the shell dataset of git/git into one Parquet file.

The two pipeline runs tokenized disjoint files (.c/.h and .sh) of the same repository at
the same pin, so the union is a concatenation. A `language` column (C or Sh) tells the
rows apart: the token_type values differ (srcML names in C, the kinds of the sh tokenizer
in shell). cregit_commit_sha belongs to the tokenized repository of each run, so it only
makes sense within one language.

Before writing, the script checks that the two datasets can be joined:
- the same columns, in the same order and with the same types;
- no file in both;
- the same persons database, so personid means the same person in both (the dateadded
  column of the emails table aside);
- every commit in both has the same author, committer, person and trailer columns.
After writing, it checks that the rows of each language in the union are exactly the rows
of its input.

Needs duckdb (the environment of ../../analysis). Results go to stdout and to union.json
next to this script; the exit status is 1 when a check fails.
"""
import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
RUNS = {"C": WORKSPACE / "cregit-files-git", "Sh": WORKSPACE / "cregit-files-git-sh"}
DATASET = "git-dataset.parquet"
PERSONS = "git-persons.db"
OUTPUT = WORKSPACE / "cregit-files-git-c-sh" / DATASET
RESULTS = HERE / "union.json"
MEMORY_LIMIT = "3GB"
THREADS = 4
COMMIT_COLUMNS = [
    "original_commit_sha", "author_name", "author_email", "author_date", "committer_name",
    "committer_email", "committer_date", "commit_summary", "personid", "person_name",
    "person_email", "person_domain", "footer_signed_off_by", "footer_co_authored_by",
    "footer_co_developed_by", "footer_reviewed_by", "footer_acked_by", "footer_tested_by",
    "footer_reported_by", "footer_suggested_by", "footer_based_on_patch_by", "footer_helped_by",
    "footer_mentored_by", "footer_assisted_by", "footer_thanks_to", "footer_personids",
    "footer_person_names",
]
EMAIL_COLUMNS = ("recordid, personid, fullemail, emailaddr, emailname, lcemail, userid, domain, "
                 "autcount, comcount, checked, notes")


def sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def persons(path: Path) -> tuple[list, list]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    emails = con.execute(f"SELECT {EMAIL_COLUMNS} FROM emails ORDER BY recordid").fetchall()
    people = con.execute("SELECT personid, personname FROM persons ORDER BY personid").fetchall()
    return emails, people


def counts(con, table: str) -> dict:
    rows, code, files, people, commits = con.execute(f"""
        SELECT count(*), count(*) FILTER (WHERE is_structural = 0), count(DISTINCT file_path),
               count(DISTINCT personid) FILTER (WHERE is_structural = 0),
               count(DISTINCT original_commit_sha) FILTER (WHERE is_structural = 0)
        FROM {table}""").fetchone()
    return {"rows": rows, "code_tokens": code, "files": files, "people": people, "commits": commits}


def main() -> int:
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as spill:
        return join(spill)


def join(spill: str) -> int:
    con = duckdb.connect(config={"memory_limit": MEMORY_LIMIT, "threads": THREADS,
                                 "temp_directory": spill})
    for language, run in RUNS.items():
        con.execute(f"CREATE VIEW {language} AS SELECT * FROM read_parquet('{run / DATASET}')")
    commit_columns = ", ".join(COMMIT_COLUMNS)

    checks = {}
    schemas = [con.execute(f"DESCRIBE {language}").fetchall() for language in RUNS]
    checks["same columns and types"] = schemas[0] == schemas[1]
    checks["files in both"] = con.execute(
        "SELECT count(*) FROM (SELECT DISTINCT file_path FROM C INTERSECT SELECT DISTINCT file_path FROM Sh)"
    ).fetchone()[0]
    checks["same persons database"] = persons(RUNS["C"] / PERSONS) == persons(RUNS["Sh"] / PERSONS)
    shared, differing = con.execute(f"""
        WITH c_commits AS (SELECT DISTINCT {commit_columns} FROM C WHERE original_commit_sha IS NOT NULL),
             sh_commits AS (SELECT DISTINCT {commit_columns} FROM Sh WHERE original_commit_sha IS NOT NULL),
             both_shas AS (SELECT original_commit_sha FROM c_commits
                           INTERSECT SELECT original_commit_sha FROM sh_commits)
        SELECT (SELECT count(*) FROM both_shas),
               (SELECT count(*) FROM (
                   (SELECT * FROM c_commits SEMI JOIN both_shas USING (original_commit_sha)
                    EXCEPT SELECT * FROM sh_commits)
                   UNION ALL
                   (SELECT * FROM sh_commits SEMI JOIN both_shas USING (original_commit_sha)
                    EXCEPT SELECT * FROM c_commits)))""").fetchone()
    checks["commits in both"] = shared
    checks["commits in both with different metadata"] = differing
    joinable = (checks["same columns and types"] and checks["same persons database"]
                and checks["files in both"] == 0 and differing == 0)

    if joinable:
        partial = OUTPUT.with_suffix(".parquet.partial")
        con.execute(f"""
            COPY (SELECT *, 'C' AS language FROM C
                  UNION ALL
                  SELECT *, 'Sh' AS language FROM Sh
                  ORDER BY language, file_path, token_index)
            TO '{partial}' (FORMAT parquet, COMPRESSION zstd)""")
        partial.replace(OUTPUT)
        con.execute(f"CREATE VIEW u AS SELECT * FROM read_parquet('{OUTPUT}')")
        for language in RUNS:
            checks[f"{language} rows missing or extra in the union"] = con.execute(f"""
                SELECT count(*) FROM (
                    (SELECT * EXCLUDE (language) FROM u WHERE language = '{language}' EXCEPT ALL SELECT * FROM {language})
                    UNION ALL
                    (SELECT * FROM {language} EXCEPT ALL SELECT * EXCLUDE (language) FROM u WHERE language = '{language}'))
            """).fetchone()[0]

    summary = {
        "inputs": {language: {"dataset": str((run / DATASET).relative_to(WORKSPACE)),
                              "sha1": sha1(run / DATASET), **counts(con, language)}
                   for language, run in RUNS.items()},
        "checks": checks,
    }
    if joinable:
        summary["union"] = {"dataset": str(OUTPUT.relative_to(WORKSPACE)), "sha1": sha1(OUTPUT),
                            **counts(con, "u")}
    print(json.dumps(summary, indent=1))
    RESULTS.write_text(json.dumps(summary, indent=1) + "\n")
    failed = not joinable or any(value for key, value in checks.items() if key.endswith("in the union"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
