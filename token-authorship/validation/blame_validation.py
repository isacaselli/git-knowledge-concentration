#!/usr/bin/env python3
"""Check the commit the shell dataset attributes to each token against git blame.

Scope: the shell files of the analysis, t/*.sh plus the .sh files at the repository root.

1. Line agreement: `git blame` is run on every file at the pinned commit. A line agrees
   when the commit blame gives to the whole line is the commit of at least one of its
   code tokens. Lines without code tokens are skipped. Each disagreement is classified:
   - whitespace-only change: the last change to the line only touched whitespace;
   - content already in the previous version: the line is new, but its text (whitespace
     removed) already existed in the previous version of the file;
   - no previous version: the line comes from the commit that created the file;
   - other: none of the above.
2. Automated check on 1,000 tokens: the commit a token is attributed to must add, in that
   file, a line containing the token text. A token over several lines (a string or a
   heredoc body) passes when the commit adds a line containing the part of the token on
   one of its lines. The path of the file at that commit comes from `git log --follow`.

Results go to stdout and to blame_validation.json next to this script; the sampled tokens
and the outcome of each check go to auto_check_1000.csv, the input of failure_check.py.
"""
import json
import random
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
RUN = WORKSPACE / "cregit-files-git-sh"
PARQUET = RUN / "git-dataset.parquet"
SOURCE = RUN / "git-original"  # the pipeline's non-bare clone, checked out at the pin
PIN = "18e66859d87fb4b76599f73460b54f0848c76b16"
RESULTS = HERE / "blame_validation.json"
AUTO_CHECK = HERE / "auto_check_1000.csv"
SEED = 20261001
SAMPLE = 1000
IN_SCOPE = "(file_path LIKE 't/%' OR file_path NOT LIKE '%/%')"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(SOURCE), *args], capture_output=True,
                          check=True).stdout.decode("utf-8", errors="replace")


def blame(path: str) -> list[dict]:
    lines, current = [], {}
    for raw in git("blame", "--line-porcelain", PIN, "--", path).split("\n"):
        if re.match(r"^[0-9a-f]{40} \d+ \d+", raw):
            current = {"sha": raw[:40]}
        elif raw.startswith("filename "):
            current["filename"] = raw[len("filename "):]
        elif raw.startswith("previous "):
            sha, _, previous_path = raw[len("previous "):].partition(" ")
            current["previous"] = (sha, previous_path)
        elif raw.startswith("\t"):
            current["text"] = raw[1:]
            lines.append(current)
    return lines


def diff_added(diff: str) -> list[str]:
    """Lines a one-file diff adds. The header is skipped by position, not by its `+++`
    prefix, which an added line starting with `++` also has."""
    lines = diff.split("\n")
    first_hunk = next((i for i, line in enumerate(lines) if line.startswith("@@")), len(lines))
    return [line[1:] for line in lines[first_hunk:] if line.startswith("+")]


def squeezed(text: str) -> str:
    return re.sub(r"\s", "", text)


def line_agreement(tokens, files: list[str]) -> dict:
    with ThreadPoolExecutor(max_workers=12) as pool:
        blames = dict(zip(files, pool.map(blame, files)))
    agree, disagreements = 0, []
    for (path, line_no), commits in tokens.groupby(["file_path", "source_line"])["original_commit_sha"].agg(set).items():
        line = blames[path][line_no - 1]
        if line["sha"] in commits:
            agree += 1
        else:
            disagreements.append(line)

    added_cache, previous_cache, reasons = {}, {}, Counter()
    for line in disagreements:
        if "previous" not in line:
            reasons["no previous version"] += 1
            continue
        previous_sha, previous_path = line["previous"]
        old, new = f"{previous_sha}:{previous_path}", f"{line['sha']}:{line['filename']}"
        if (old, new) not in added_cache:
            added_cache[(old, new)] = {text.strip() for text in diff_added(git("diff", "-w", "-U0", "--no-color", old, new))}
        if old not in previous_cache:
            previous_cache[old] = squeezed(git("show", old))
        if line["text"].strip() not in added_cache[(old, new)]:
            reasons["whitespace-only change"] += 1
        elif squeezed(line["text"]) in previous_cache[old]:
            reasons["content already in the previous version"] += 1
        else:
            reasons["other"] += 1
    return {"lines_compared": agree + len(disagreements), "lines_agreeing": agree,
            "disagreement_reasons": dict(reasons)}


paths_at_commit: dict[str, dict] = {}


def path_at(path: str, commit: str) -> str | None:
    if path not in paths_at_commit:
        mapping = {}
        for block in git("log", "--follow", "--format=%x00%H", "--name-only", PIN, "--", path).split("\x00")[1:]:
            lines = [line for line in block.split("\n") if line]
            if len(lines) >= 2:
                mapping[lines[0]] = lines[-1]
        paths_at_commit[path] = mapping
    return paths_at_commit[path].get(commit)


def check_token(row) -> tuple[str, str]:
    commit_path = path_at(row.file_path, row.original_commit_sha)
    if commit_path is None:
        return "path not found", ""
    added = diff_added(git("show", "--format=", "-U0", "--no-color", row.original_commit_sha, "--", commit_path))
    hits = [line for line in added if row.token_value in line]
    pieces = [piece.strip() for piece in (row.source_text or "").rstrip().split("\n")]
    if not hits and len(pieces) > 1:
        hits = [line for line in added if any(piece and piece in line for piece in pieces)]
    return ("pass" if hits else "fail"), (hits[0][:200] if hits else "")


def main() -> int:
    assert git("rev-parse", "HEAD").strip() == PIN
    con = duckdb.connect()
    con.execute(f"CREATE VIEW d AS SELECT * FROM read_parquet('{PARQUET}')")
    files = [row[0] for row in con.execute(
        f"SELECT DISTINCT file_path FROM d WHERE {IN_SCOPE} ORDER BY 1").fetchall()]
    tokens = con.execute(f"""
        SELECT file_path, token_index, source_line, token_value, source_text, original_commit_sha
        FROM d WHERE is_structural = 0 AND {IN_SCOPE}
        ORDER BY file_path, token_index
    """).df()
    summary = {"files": len(files), "code_tokens": len(tokens), **line_agreement(tokens, files)}

    # The table is ordered by file and token index, so the seed always draws the same tokens.
    rng = random.Random(SEED)
    sample = tokens.iloc[sorted(rng.sample(range(len(tokens)), SAMPLE))].reset_index(drop=True)
    sample["check"], sample["evidence"] = zip(*(check_token(row) for row in sample.itertuples()))
    sample.to_csv(AUTO_CHECK, index=False)
    summary["auto_check"] = dict(Counter(sample["check"]))

    RESULTS.write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
