"""
Export commit-level metadata (author vs. committer) from a cloned repository.

Why this exists: the cr_rep_pack pipeline is built entirely on `git blame`, which only
records the *author* of each surviving line. In a mailing-list workflow like Git's, the
person who applies a patch is recorded as the *committer* — a dimension the Pony Factor
is structurally unable to see. This script exports both fields so that concentration of
integration can be measured alongside concentration of authorship.

Both timestamps are exported as well (%aI / %cI, strict ISO 8601). The author date is
when the patch was written; the committer date is when it was applied. Their difference
is the only handle this data gives on the integration pipeline.

The output lands in the analysis container's data directory, since the container does
not have the cloned repository mounted.

Usage:
    python export_commits.py <repo_path> [output_csv]

Default output: ../data/_raw/git_commits.csv
"""
import csv
import os
import subprocess
import sys

FIELD_SEP = "\x01"  # unlikely to appear in author names or emails


def export(repo_path, output_path):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # %H sha | %ad year | %aN <%aE> author | %cN <%cE> committer | %P parents
    # | %aI author date | %cI committer date  (both ISO 8601, independent of --date)
    fmt = FIELD_SEP.join(["%H", "%ad", "%aN <%aE>", "%cN <%cE>", "%P", "%aI", "%cI"])
    result = subprocess.run(
        ["git", "-C", repo_path, "log", "--format=" + fmt, "--date=format:%Y"],
        capture_output=True, text=True, errors="replace", check=True,
    )

    written = 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sha", "year", "author", "committer", "is_merge",
                         "author_date", "commit_date"])
        for line in result.stdout.split("\n"):
            if not line:
                continue
            parts = line.split(FIELD_SEP)
            if len(parts) != 7:
                continue
            sha, year, author, committer, parents, author_date, commit_date = parts
            # a commit with more than one parent is a merge; Junio signs ~20k of these
            # as author, which badly inflates his authorship share if left unflagged
            writer.writerow([sha[:12], year, author.lower(), committer.lower(),
                             len(parents.split()) > 1, author_date, commit_date])
            written += 1

    return written


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"usage: python {sys.argv[0]} <repo_path> [output_csv]", file=sys.stderr)
        sys.exit(1)

    repo = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "../data/_raw/git_commits.csv"

    count = export(repo, out)
    print(f"{out}: {count:,} commits")
