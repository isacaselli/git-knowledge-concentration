#!/bin/bash
#
# Mining wrapper for a single project that keeps the clone.
#
# Differences from do_it_all.sh:
#   - does not delete the cloned repository at the end (export_commits.py,
#     export_missing_files.py and the integration and trailer analyses read it)
#   - reuses an existing clone instead of cloning again
#   - actually cleans /tmp/contribs_results/<proj> before running
#     (do_it_all.sh:19 uses $project_name, a variable that does not exist in
#     that scope, so the cleanup never happened)
#   - records the commit hash and the count of dropped files, which feed the
#     commit_hash and bot_ridden_files columns of data/project_data.csv
#
# The collection and parsing scripts (get_blame_info.sh, path_to_blame.sh,
# parse_repo_data.py, prepare_tf_viz.py) are used without any modification.
#
# Usage: ./run_single.sh <proj_name> [repo_url]

set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <proj_name> [repo_url]" >&2
    exit 1
fi

proj_name=$1
repo_url=${2:-}
run_dir="./run_info/$proj_name"

source .venv/bin/activate
mkdir -p "$run_dir" parsed_results pf_results

# ---------- clone ----------
if [ -d "$proj_name/.git" ]; then
    echo "==> Reusing existing clone in $proj_name/"
elif [ -n "$repo_url" ]; then
    echo "==> Cloning $repo_url into $proj_name/"
    git clone "$repo_url" "$proj_name"
else
    echo "Error: $proj_name/ does not exist and no URL was given." >&2
    exit 1
fi

commit_hash=$(git -C "$proj_name" rev-parse HEAD)
echo "$commit_hash" > "$run_dir/commit_hash"
echo "==> HEAD: $commit_hash"

# ---------- preliminary checks ----------
# path_to_blame.sh:12 runs `wc -l $line`, whose output ("N path") is read in
# parse_repo_data.py:36 with split(' '). Paths with a space break that
# parsing and the file is silently dropped.
git -C "$proj_name" ls-files | grep " " > "$run_dir/paths_with_spaces.txt" || true
n_spaces=$(wc -l < "$run_dir/paths_with_spaces.txt")
echo "==> Tracked files with a space in the name: $n_spaces"

git -C "$proj_name" ls-files | wc -l > "$run_dir/tracked_files_count"
echo "==> Tracked files in total: $(cat "$run_dir/tracked_files_count")"

# ---------- collection ----------
rm -rf "/tmp/contribs_results/$proj_name"

echo "==> Collecting git blame"
/usr/bin/time -f "blame: %E elapsed, %P cpu" \
    ./get_blame_info.sh "$proj_name" 2> "$run_dir/blame_time.log" || true
tail -1 "$run_dir/blame_time.log"

n_blame_files=$(find "/tmp/contribs_results/$proj_name" -type f | wc -l)
echo "==> Files with blame collected: $n_blame_files"

# ---------- parsing ----------
echo "==> Parsing (author dealiasing)"
python parse_repo_data.py "$proj_name" > "$run_dir/parse.log" 2>&1

n_bot=$(grep -c "Identified bot contribution" "$run_dir/parse.log" || true)
n_dropped=$(grep -c "Incomplete file info for" "$run_dir/parse.log" || true)
echo "$n_dropped" > "$run_dir/dropped_files_count"
echo "==> Bot contributions detected: $n_bot"
echo "==> Dropped files (bot_ridden_files column): $n_dropped"

# ---------- Pony Factor computation ----------
echo "==> Computing the Pony Factor"
python prepare_tf_viz.py "$proj_name"

rm -rf "/tmp/contribs_results/$proj_name"

# ---------- summary ----------
out="pf_results/$proj_name.csv"
echo
echo "==> Done: $out ($(( $(wc -l < "$out") - 1 )) nodes)"
echo "==> Line for data/project_data.csv:"
echo "    $proj_name,${repo_url:-<url>},$commit_hash,<main_lang>,$n_dropped"
echo "==> Clone kept in: $proj_name/"
