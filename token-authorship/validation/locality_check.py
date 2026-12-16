#!/usr/bin/env python3
"""Check whether a source edit changes only the tokens of the edited lines.

For the most recent versions of a sample of test scripts, both versions of each edit are
tokenized with --strings=single and diffed the way blame diffs them (git diff, Myers). A
token that the tokenized diff reports as added, although none of its source lines changed
in the source diff, would be attributed by blame to a commit that did not touch it; it is
counted as misattributed.

Results go to stdout and to locality_check.json next to this script.
"""
import bisect
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
BARE = WORKSPACE / "git-pinned.git"
TOKENIZER_DIR = WORKSPACE / "cregit" / "tokenize" / "shTokenizer"
PIN = "18e66859d87fb4b76599f73460b54f0848c76b16"
RESULTS = HERE / "locality_check.json"
SEED = 20260929
FILES = 120          # test scripts sampled at the pin
PAIRS_PER_FILE = 3   # most recent version pairs per script

sys.path.insert(0, str(TOKENIZER_DIR))
import sh_tokenizer  # noqa: E402

HUNK = re.compile(rb"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.M)


def git(*args: str) -> bytes:
    return subprocess.run(["git", f"--git-dir={BARE}", *args], capture_output=True, check=True).stdout


def added_lines(old: bytes, new: bytes, tmp: Path) -> set[int]:
    """1-based line numbers of `new` that `git diff` reports as added."""
    (tmp / "old").write_bytes(old)
    (tmp / "new").write_bytes(new)
    diff = subprocess.run(["git", "diff", "--no-index", "--no-color", "-U0", "old", "new"],
                          cwd=tmp, capture_output=True).stdout
    lines = set()
    for match in HUNK.finditer(diff):
        start, count = int(match.group(1)), int(match.group(2) if match.group(2) is not None else 1)
        lines.update(range(start, start + count))
    return lines


def tokenized(src: bytes) -> tuple[bytes, list[range | None]]:
    """The tokenized file as blame sees it, and the source lines of each of its lines."""
    records = sh_tokenizer.tokenize(src, True)
    line_starts = [0] + [match.end() for match in re.finditer(rb"\n", src)]
    body = sh_tokenizer.render(src, records, False)
    source_lines: list[range | None] = [None]  # begin_unit
    for record in records:
        if isinstance(record, sh_tokenizer.Token):
            source_lines.append(range(bisect.bisect_right(line_starts, record.offset),
                                      bisect.bisect_right(line_starts, record.end - 1) + 1))
        else:
            source_lines.append(None)
    source_lines += [None, None]  # end_unit and its blank line
    return body, source_lines


def version_pairs(path: str) -> list[tuple[str, str, str]]:
    """(commit, old blob, new blob) for the most recent edits of path."""
    pairs = []
    for commit in git("log", "--format=%H", "--no-merges", "-n", str(PAIRS_PER_FILE), PIN, "--", path).decode().split():
        try:
            new = git("rev-parse", f"{commit}:{path}").strip().decode()
            old = git("rev-parse", f"{commit}^:{path}").strip().decode()
        except subprocess.CalledProcessError:
            continue  # file added or renamed in this commit
        pairs.append((commit, old, new))
    return pairs


def main() -> int:
    paths = sorted(path for path in git("ls-tree", "-r", "--name-only", PIN, "t/").decode().split("\n")
                   if path.endswith(".sh"))
    sample = random.Random(SEED).sample(paths, FILES)
    totals = {"pairs": 0, "added_tokens": 0, "misattributed": 0}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for path in sample:
            for _, old_blob, new_blob in version_pairs(path):
                old_src, new_src = git("cat-file", "blob", old_blob), git("cat-file", "blob", new_blob)
                changed_source = added_lines(old_src, new_src, tmp)
                old_tokens, _ = tokenized(old_src)
                new_tokens, new_map = tokenized(new_src)
                added = [n for n in added_lines(old_tokens, new_tokens, tmp)
                         if n - 1 < len(new_map) and new_map[n - 1] is not None]
                totals["pairs"] += 1
                totals["added_tokens"] += len(added)
                totals["misattributed"] += sum(changed_source.isdisjoint(new_map[n - 1]) for n in added)
    results = {"pin": PIN, "strings": "single", "seed": SEED, "files": FILES,
               "pairs_per_file": PAIRS_PER_FILE, **totals}
    RESULTS.write_text(json.dumps(results, indent=1) + "\n")
    print(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
