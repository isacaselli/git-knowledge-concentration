#!/usr/bin/env python3
"""Pony Factor of git/git from the union of the C and shell datasets.

The Pony Factor is the smallest number of people holding more than half of the code. It
is counted per personid over the code tokens (is_structural = 0) of the union, of each
language, and of the union without the external libraries kept in the repository
(compat/regex/ and sha1dc/): the blame gives their code to whoever imported it.

For comparison, the same is counted by line from the line blame of ../../line-authorship,
on the same files. Its authors are mapped to personid by email, then by exact name, then
by name without accents; authors matched neither way keep their own identity.

For the union, it also compares the whole distribution by token and by line (Gini, HHI,
N_eff = 1/HHI, share of the ten largest holders), the files with Pony Factor 1 among those
with more than one commit (the filter of Pilone et al.), and counts the commits of the
history that still have code tokens in the union.

Results go to stdout and to pony_factor.json next to this script.
"""
import ast
import json
import re
import sqlite3
import subprocess
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
UNION = WORKSPACE / "cregit-files-git-c-sh" / "git-dataset.parquet"
PERSONS = WORKSPACE / "cregit-files-git-sh" / "git-persons.db"  # the same in both runs
LINE_BLAME = WORKSPACE.parent / "line-authorship" / "data" / "_raw" / "contributors_git.csv"
LINE_NODES = WORKSPACE.parent / "line-authorship" / "data" / "git.csv"
PINNED = WORKSPACE / "git-pinned.git"
PIN = "18e66859d87fb4b76599f73460b54f0848c76b16"
RESULTS = HERE / "pony_factor.json"
TOP = 10
MEMORY_LIMIT = "3GB"
EXTERNAL = ("compat/regex/", "sha1dc/")
SUBSETS = {
    "C and Sh": lambda path, language: True,
    "C": lambda path, language: language == "C",
    "Sh": lambda path, language: language == "Sh",
    "C and Sh without external libraries": lambda path, language: not path.startswith(EXTERNAL),
}


def pony_factor(counts: Counter) -> int:
    """Smallest number of people holding more than half of the total."""
    total, running = sum(counts.values()), 0
    for n, (_, value) in enumerate(counts.most_common(), start=1):
        running += value
        if running > total / 2:
            return n
    return len(counts)


def gini(counts: Counter) -> float:
    """Gini coefficient of the holdings: 0 when everyone holds the same, 1 when one holds all."""
    values = sorted(counts.values())
    n, total = len(values), sum(values)
    weighted = sum(rank * value for rank, value in enumerate(values, start=1))
    return 2 * weighted / (n * total) - (n + 1) / n


def ranked(counts: Counter) -> list:
    """Holders from the largest to the smallest; ties in alphabetical order."""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def concentration(counts: Counter) -> dict:
    total = sum(counts.values())
    hhi = sum((value / total) ** 2 for value in counts.values())
    order = ranked(counts)
    return {"gini": round(gini(counts), 4), "hhi": round(hhi, 4), "n_eff": round(1 / hhi, 2),
            f"top_{TOP}_share": round(100 * sum(value for _, value in order[:TOP]) / total, 2),
            f"top_{TOP}": [person for person, _ in order[:TOP]],
            "top_3_shares": [[person, round(100 * value / total, 2)] for person, value in order[:3]]}


def line_commits() -> dict:
    """Commits of each file in the line results, for the filter of files with more than one."""
    rows = LINE_NODES.read_text(encoding="utf-8").splitlines()
    header = rows[0].split("·")
    commits = {}
    for row in rows[1:]:
        node = dict(zip(header, row.split("·")))
        if node["is_file"] == "True":
            commits[node["identifier"].lstrip("/")] = int(node["no_commits"])
    return commits


def per_file(tokens: dict, lines: dict) -> dict:
    """Files with Pony Factor 1 in each unit, among those with more than one commit."""
    commits = line_commits()
    several = [path for path in tokens if path in lines and commits.get(path, 0) > 1]
    return {
        "files_with_more_than_one_commit": len(several),
        "pf1_by_token": sum(pony_factor(tokens[path]) == 1 for path in several),
        "pf1_by_line": sum(pony_factor(lines[path]) == 1 for path in several),
    }


def normalize(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().strip()


def line_blame(paths: set) -> dict:
    """Lines per person of each file, from the line blame."""
    email_to_person, persons = {}, set()
    with sqlite3.connect(PERSONS) as db:
        for email, person in db.execute("SELECT lcemail, personid FROM emails ORDER BY autcount DESC"):
            email_to_person.setdefault(email, person)  # the most used mapping wins
            persons.add(person)
    normalized_person = {}
    for person in sorted(persons):
        normalized_person.setdefault(normalize(person), person)

    lines = defaultdict(Counter)
    for row in LINE_BLAME.read_text(encoding="utf-8").splitlines():
        parts = row.split("·")
        if len(parts) < 7 or parts[-1] != "True":
            continue
        path = parts[0].lstrip("/")
        if path not in paths:
            continue
        for author, count in ast.literal_eval("·".join(parts[2:-4])).items():
            match = re.search(r"^(.*?)\s*<([^>]*)>\s*$", author)
            name, email = (match.group(1), match.group(2).strip().lower()) if match else (author, author)
            if email in email_to_person:
                person = email_to_person[email]
            elif name in persons:
                person = name
            elif normalize(name) in normalized_person:
                person = normalized_person[normalize(name)]
            else:
                person = "unmatched:" + author
            lines[path][person] += count
    return lines


def main() -> int:
    con = duckdb.connect(config={"memory_limit": MEMORY_LIMIT})
    con.execute(f"CREATE VIEW u AS SELECT * FROM read_parquet('{UNION}') WHERE is_structural = 0")
    tokens, language = defaultdict(Counter), {}
    for path, lang, person, count in con.execute(
            "SELECT file_path, language, personid, count(*) FROM u GROUP BY ALL").fetchall():
        tokens[path][person] += count
        language[path] = lang
    lines = line_blame(set(language))

    summary = {"subsets": {}}
    for name, keep in SUBSETS.items():
        paths = [path for path in tokens if keep(path, language[path])]
        by_token, by_line = Counter(), Counter()
        for path in paths:
            by_token.update(tokens[path])
            by_line.update(lines.get(path, {}))
        summary["subsets"][name] = {
            "files": len(paths), "files_with_line_blame": sum(path in lines for path in paths),
            "by_token": {"pony_factor": pony_factor(by_token), "people": len(by_token),
                         "tokens": sum(by_token.values())},
            "by_line": {"pony_factor": pony_factor(by_line), "people": len(by_line),
                        "lines": sum(by_line.values())},
        }
        if name == "C and Sh":
            token_view, line_view = concentration(by_token), concentration(by_line)
            summary["C and Sh concentration"] = {
                "by_token": token_view, "by_line": line_view,
                f"same_top_{TOP}_people": set(token_view[f"top_{TOP}"]) == set(line_view[f"top_{TOP}"]),
                "per_file": per_file(tokens, lines),
            }
    summary["external_libraries"] = {}
    for prefix in EXTERNAL:
        holders = con.execute(f"""
            SELECT person_name, count(*) FROM u WHERE starts_with(file_path, '{prefix}')
            GROUP BY 1 ORDER BY 2 DESC, 1""").fetchall()
        summary["external_libraries"][prefix] = {
            "tokens": sum(count for _, count in holders),
            "top_person": holders[0][0], "top_person_tokens": holders[0][1]}
    with_tokens = con.execute("SELECT count(DISTINCT original_commit_sha) FROM u").fetchone()[0]
    in_history = int(subprocess.run(["git", f"--git-dir={PINNED}", "rev-list", "--count", PIN],
                                    capture_output=True, text=True, check=True).stdout)
    summary["commits"] = {"with_code_tokens": with_tokens, "in_history": in_history,
                          "share": round(100 * with_tokens / in_history, 1)}
    print(json.dumps(summary, indent=1))
    RESULTS.write_text(json.dumps(summary, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
