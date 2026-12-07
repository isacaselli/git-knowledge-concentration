"""
Compare a fresh mining of JetUML with the replication package's data/JetUML.csv.

Used to check, before mining git/git, that the pipeline reproduces the published data
in this environment: every node (file or directory) must have the same Pony Factor,
number of contributors and number of lines.

The published data matches JetUML at commit 94c18bb62887e6434a96a675b91443321b2eae76
(2025-08-28; run_info/JetUML/commit_hash): every file of data/JetUML.csv has, at that
commit, the line count the CSV records. To repeat the check (from repo_mining/):
    git clone https://github.com/prmr/JetUML.git JetUML
    git -C JetUML checkout 94c18bb62887e6434a96a675b91443321b2eae76
    ./run_single.sh JetUML
    python3 compare_jetuml.py > run_info/JetUML/compare_jetuml.txt

Usage:
    python3 compare_jetuml.py [fresh_csv] [published_csv]

Defaults: pf_results/JetUML.csv and ../data/JetUML.csv
"""
import sys

COLUMNS = ["pony_factor", "no_contributors", "node_len_lines"]


def read(path):
    with open(path, encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("·") for line in f]
    header = rows[0]
    return {r[0]: dict(zip(header, r)) for r in rows[1:]}


fresh_path = sys.argv[1] if len(sys.argv) > 1 else "pf_results/JetUML.csv"
published_path = sys.argv[2] if len(sys.argv) > 2 else "../data/JetUML.csv"
fresh, published = read(fresh_path), read(published_path)

common = fresh.keys() & published.keys()
print(f"nodes: fresh {len(fresh)}, published {len(published)}")
print(f"only in fresh: {len(fresh.keys() - published.keys())}, "
      f"only in published: {len(published.keys() - fresh.keys())}")
equal = [n for n in common if all(fresh[n][c] == published[n][c] for c in COLUMNS)]
print(f"identical in {', '.join(COLUMNS)}: {len(equal)} of {len(common)}")
print(f"latest last_commit in fresh: {max(r['last_commit'] for r in fresh.values())}")
