#!/usr/bin/env python3
"""Classify the tokens that fail the automated check of blame_validation.py.

A token fails when the commit it is attributed to adds no line containing the token text
in that file. For each failing token:

1. the blame of the pipeline is repeated on the tokenized repository, which gives the line
   of the token in the tokenized file of the attributed commit;
2. the source file of that commit and of its parent are tokenized with --position, which
   gives the source line and column of the token in the commit and, through the source
   diff, the same position in the parent;
3. the token at that position in the parent is compared with the token:
   - same token: type and value are equal, so the tokenized line did not change and the
     diff of the tokenized file deleted it and inserted it again;
   - type change: same value, other type;
   - token boundaries changed: the token at that position in the parent has another
     value (the text was part of a larger token, or was split differently).

Before that comparison, a token can also end as: token not found at the blamed position,
no previous version, or line added by the commit.

Results go to stdout and to failure_check.json next to this script.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
RUN = WORKSPACE / "cregit-files-git-sh"
TOKENIZED = RUN / "git-cregit"  # the pipeline's non-bare clone of the tokenized repository
SOURCE = WORKSPACE / "git-pinned.git"
PARQUET = RUN / "git-dataset.parquet"
AUTO_CHECK = HERE / "auto_check_1000.csv"
TOKENIZER = WORKSPACE / "cregit" / "tokenize" / "shTokenizer" / "sh_tokenizer.py"
RESULTS = HERE / "failure_check.json"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def blame_line(path: str, line: int) -> dict:
    out = git(TOKENIZED, "blame", "--line-porcelain", "-L", f"{line},{line}", "HEAD", "--", path).decode()
    head = out.split("\n")[0].split()
    info = {"sha": head[0], "orig_line": int(head[1])}
    for raw in out.split("\n"):
        if raw.startswith("previous "):
            info["previous_path"] = raw[len("previous "):].partition(" ")[2]
        elif raw.startswith("filename "):
            info["filename"] = raw[len("filename "):]
    return info


@lru_cache(maxsize=None)
def tokenize_with_position(commit: str, path: str) -> list[tuple[int, int, str]]:
    """(line, column, 'type|value') per output line; markers get line 0."""
    source = git(SOURCE, "show", f"{commit}:{path}")
    out = subprocess.run([sys.executable, str(TOKENIZER), "--position", "--strings=single", "/dev/stdin"],
                         input=source, capture_output=True, check=True).stdout
    lines = []
    for raw in out.decode("utf-8", errors="replace").split("\n"):
        position, _, token = raw.partition("|")
        line, _, column = position.partition(":")
        lines.append((int(line), int(column), token) if line.isdigit() else (0, 0, token))
    return lines


def parent_line(commit: str, old_path: str, new_path: str, line: int) -> int | None:
    """Line of the parent that `line` of the commit comes from; None if the commit added it."""
    diff = git(SOURCE, "diff", "-U0", "--no-color", f"{commit}^:{old_path}", f"{commit}:{new_path}").decode(
        "utf-8", errors="replace")
    offset = 0
    for raw in diff.split("\n"):
        hunk = HUNK.match(raw)
        if not hunk:
            continue
        old_count = int(hunk.group(2)) if hunk.group(2) is not None else 1
        new_start = int(hunk.group(3))
        new_count = int(hunk.group(4)) if hunk.group(4) is not None else 1
        if new_count and new_start <= line < new_start + new_count:
            return None
        if (new_start + new_count if new_count else new_start + 1) <= line:
            offset += old_count - new_count
    return line + offset


def classify(row) -> dict:
    token_line = f"{row.token_type}|{row.token_value}"
    blamed = blame_line(row.file_path, row.token_index + 1)  # token_index is 0-based
    result = {"file_path": row.file_path, "source_line_at_pin": int(row.source_line),
              "token": token_line, "original_commit_sha": row.original_commit_sha}
    commit = row.original_commit_sha
    line, column, at_commit = tokenize_with_position(commit, blamed["filename"])[blamed["orig_line"] - 1]
    if at_commit != token_line:
        return {**result, "class": "token not found at the blamed position"}
    if "previous_path" not in blamed:
        return {**result, "class": "no previous version"}
    old_line = parent_line(commit, blamed["previous_path"], blamed["filename"], line)
    if old_line is None:
        return {**result, "class": "line added by the commit"}
    covering = [token for ln, col, token in tokenize_with_position(f"{commit}^", blamed["previous_path"])
                if ln == old_line and col <= column]
    at_parent = covering[-1] if covering else None
    result["token_in_parent"] = at_parent
    if at_parent == token_line:
        kind = "same token"
    elif at_parent is not None and at_parent.partition("|")[2] == row.token_value:
        kind = "type change"
    else:
        kind = "token boundaries changed"
    return {**result, "class": kind}


def main() -> int:
    dataset = duckdb.sql(f"""
        SELECT file_path, token_index, source_line, token_type, token_value, original_commit_sha
        FROM read_parquet('{PARQUET}') WHERE is_structural = 0
    """).df()
    failures = pd.read_csv(AUTO_CHECK)
    failures = failures[failures["check"] == "fail"]
    tokens = failures[["file_path", "token_index"]].merge(dataset, on=["file_path", "token_index"])
    cases = [classify(row) for row in tokens.itertuples()]
    results = {"failures": len(cases), "by_class": dict(Counter(case["class"] for case in cases)), "cases": cases}
    RESULTS.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(results, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
