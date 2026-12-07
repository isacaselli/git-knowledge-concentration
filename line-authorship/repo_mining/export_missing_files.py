"""
Blame the files the mining pipeline silently drops, so their impact can be measured.

`path_to_blame.sh:12` runs `wc -l $line`, whose output ("N path") is parsed in
`parse_repo_data.py:36` with `split(' ')`. Any tracked file whose path contains a space
breaks that parsing and is dropped without warning.

This script blames those files directly and exports the per-author line counts, so the
notebook can quantify what the omission costs without needing the clone.

Usage:
    python export_missing_files.py <repo_path> [output_csv]
"""
import csv
import os
import subprocess
import sys
from collections import Counter


def blame_authors(repo_path, file_path):
    """Per-author line counts for one file, mirroring path_to_blame.sh:15-19."""
    out = subprocess.run(
        ["git", "-C", repo_path, "blame", "--line-porcelain", file_path],
        capture_output=True, text=True, errors="replace",
    ).stdout

    counts, name = Counter(), None
    for line in out.split("\n"):
        if line.startswith("author "):
            name = line[len("author "):].strip().lower()
        elif line.startswith("author-mail ") and name is not None:
            counts[f"{name} {line[len('author-mail '):].strip().lower()}"] += 1
            name = None
    return counts


def export(repo_path, output_path):
    tracked = subprocess.run(["git", "-C", repo_path, "ls-files"],
                             capture_output=True, text=True).stdout.split("\n")
    dropped = [f for f in tracked if " " in f]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    rows = 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["path", "author", "lines"])
        for path in dropped:
            for author, n in blame_authors(repo_path, path).items():
                writer.writerow([path, author, n])
                rows += 1
    return len(dropped), rows


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"usage: python {sys.argv[0]} <repo_path> [output_csv]", file=sys.stderr)
        sys.exit(1)

    repo = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "../data/_raw/dropped_files_blame.csv"
    n_files, n_rows = export(repo, out)
    print(f"{out}: {n_files} dropped files, {n_rows} author entries")
