# git-knowledge-concentration

Scripts, data and results of an undergraduate thesis (MAC0499, IME-USP) on knowledge
concentration in the Git project: authorship by line and by token, corporate affiliation,
integration and review, and a contribution sent to Git. Every analysis uses `git/git` at
commit `18e66859d87fb4b76599f73460b54f0848c76b16`.

| path | holds |
|---|---|
| `line-authorship/` | authorship by line, integration and trailers, on top of the replication package of Pilone et al. (2026) |
| `token-authorship/` | authorship by token with cregit and the corporate affiliation by e-mail domain |
| `git-contribution/` | versions 1 and 2 of the `includeIf "hostname:"` patch series sent to the Git mailing list |
| `poster/` | the poster |

The per-line and per-token datasets, which carry the names and e-mail addresses of the
contributors, are not included: the steps below regenerate them from the public history of
`git/git`. The committed notebooks, JSON files and figures are the outputs of those steps.

## Where the results come from

Chapter 3 comes from `line-authorship/server/src/analysis/`: the notebook
`git_data_exploration.ipynb` and the scripts `inequality.py`, `comparison.py`,
`integration.py` and `trailers.py`. Its figures are in `figures/`, named after the monograph;
Figure 3.2 is the treemap of the replication package.

Chapter 4 comes from `token-authorship/`: the validation of the shell tokenizer from
`validation/`, Table 4.1 from `union/pony_factor.py`, and the corporate affiliation (Tables
4.2 and 4.3, Figures 4.1 and 4.2) from `analysis/corporate_affiliation.ipynb`. Figure 1.1 and
Table 1.1 come from `analysis/dir_c_excerpt.py`.

## Authorship by line (`line-authorship/`)

These files are added to the replication package of Pilone et al. (2026), which is not in
this repository: get it from doi:10.6084/m9.figshare.31549921.v1 and copy the contents of
`line-authorship/` over it, keeping the paths. Prerequisites: GNU parallel, Python 3 and
Docker.

| path | holds |
|---|---|
| `repo_mining/run_single.sh` | runs the package's pipeline on one repository and keeps the clone |
| `repo_mining/compare_jetuml.py` | checks the package against its published JetUML result |
| `repo_mining/export_commits.py` | exports author, committer, merge flag and dates of every commit |
| `repo_mining/export_missing_files.py` | blames the files the pipeline drops |
| `data/git.csv` | the package's output for `git/git`: Pony Factor per file and directory |
| `server/src/analysis/` | the notebook, the scripts and `export_figures.py`, which writes `figures/` |

1. Check the pipeline against JetUML, from the package's `repo_mining/`:

       python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
       git clone https://github.com/prmr/JetUML.git JetUML
       git -C JetUML checkout 94c18bb62887e6434a96a675b91443321b2eae76
       ./run_single.sh JetUML
       python3 compare_jetuml.py

2. Mine `git/git`, from the package's `repo_mining/`:

       git clone https://github.com/git/git.git git
       git -C git checkout 18e66859d87fb4b76599f73460b54f0848c76b16
       ./run_single.sh git
       cp pf_results/git.csv ../data/git.csv
       mkdir -p ../data/_raw
       cp parsed_results/contributors_git.csv ../data/_raw/contributors_git.csv
       .venv/bin/python export_commits.py git
       .venv/bin/python export_missing_files.py git

3. Add `git/git` to the sample, from the package root. Every CSV in `data/` is read as a
   project, so do not leave backup copies there.

       (cd server && docker compose up -d)
       echo 'git,https://github.com/git/git.git,18e66859d87fb4b76599f73460b54f0848c76b16,C,0' >> data/project_data.csv
       docker exec poc-server-1 jupyter nbconvert --to notebook --execute \
           --output /tmp/out.ipynb --ExecutePreprocessor.timeout=-1 \
           /src/analysis/data_post_processing.ipynb

4. Run the analysis, from the package root:

       docker exec poc-server-1 jupyter nbconvert --to notebook --execute --inplace \
           --ExecutePreprocessor.timeout=-1 /src/analysis/git_data_exploration.ipynb
       docker exec poc-server-1 python /src/analysis/inequality.py
       docker exec poc-server-1 python /src/analysis/comparison.py
       (cd server/src/analysis && GIT_REPO=../../../repo_mining/git python3 integration.py)
       (cd server/src/analysis && GIT_REPO=../../../repo_mining/git python3 trailers.py)
       (cd server/src/analysis && python3 export_figures.py)

   The treemap of Figure 3.2 is at `http://localhost:5005/any/git` while the container runs.

## Authorship by token (`token-authorship/`)

| path | holds |
|---|---|
| `cregit-fixes.diff` | three fixes to cregit, used for the C dataset |
| `cregit-shell-tokenizer.diff` | the fixes plus the shell tokenizer, used for the shell dataset |
| `git_pinned_refs.txt` | the refs of the input repository |
| `validation/` | the checks of the shell tokenizer and of the shell dataset |
| `union/` | the union of the C and shell datasets and its Pony Factor by token and by line |
| `analysis/` | the corporate affiliation notebook, the domain map and the script of Figure 1.1 |

The domain map joins `analysis/data/affiliation.csv`, the gitdm-derived map of Costa et al.
(2026), and `analysis/data/affiliation_git_additions.csv`, the `git/git` domains classified in
this work, with a source for each one in `affiliation_git_additions_evidence.csv` when it is
not an individual's own domain.

Prerequisites: `git`, Nix and devenv (the cregit environment), Python 3.12 and about 3 GB of
memory for DuckDB. Run the steps below from `token-authorship/`.

1. The input repository, with `master` at the pin and the refs of `git_pinned_refs.txt`:

       git clone --bare https://github.com/git/git.git git-pinned.git
       git --git-dir=git-pinned.git for-each-ref --format='delete %(refname)' \
         | git --git-dir=git-pinned.git update-ref --stdin
       sed 's/^\([0-9a-f]*\) \(.*\)$/create \2 \1/' git_pinned_refs.txt \
         | git --git-dir=git-pinned.git update-ref --stdin
       git --git-dir=git-pinned.git symbolic-ref HEAD refs/heads/master

2. The C dataset (the tokenization takes about 2 hours):

       git clone https://github.com/ccsl-codev/cregit.git cregit-c
       git -C cregit-c checkout 72f26d00c9711e6620516ddb83415951635be34f
       git -C cregit-c apply "$PWD/cregit-fixes.diff"
       WORK="$PWD/cregit-files-git"; mkdir -p "$WORK"
       git clone --bare -- "$PWD/git-pinned.git" "$WORK/git-original.git"
       (cd cregit-c && devenv shell -- ./run_pipeline_process.sh \
         --repo-url "$PWD/../git-pinned.git" --repo-name git \
         --commit-url https://github.com/git/git/commit/ \
         --mask '\.[ch]$' --jobs 12 --work "$WORK" 2)

3. The shell dataset (about 30 minutes). The scripts of `validation/` use this `cregit/`
   clone and the working clones the pipeline leaves in `cregit-files-git-sh/`.

       git clone https://github.com/ccsl-codev/cregit.git cregit
       git -C cregit checkout 72f26d00c9711e6620516ddb83415951635be34f
       git -C cregit apply "$PWD/cregit-shell-tokenizer.diff"
       WORK="$PWD/cregit-files-git-sh"; mkdir -p "$WORK"
       git clone --bare -- "$PWD/git-pinned.git" "$WORK/git-original.git"
       (cd cregit && devenv shell -- ./run_pipeline_process.sh \
         --repo-url "$PWD/../git-pinned.git" --repo-name git \
         --commit-url https://github.com/git/git/commit/ \
         --mask '\.sh$' --jobs 12 --work "$WORK" --sh-strings single 2)

4. The Python environment:

       python3 -m venv .venv
       .venv/bin/pip install -r requirements.txt

5. The validation of the shell tokenizer. `blame_validation.py` takes about 40 minutes and
   writes `validation/auto_check_1000.csv`, which `failure_check.py` reads.

       .venv/bin/python validation/corpus_check.py
       .venv/bin/python validation/blame_validation.py
       .venv/bin/python validation/failure_check.py
       .venv/bin/python validation/locality_check.py

6. The union and the Pony Factor. `pony_factor.py` also compares with the line blame, so
   first copy `data/_raw/contributors_git.csv` from the package mined in the previous
   section to `../line-authorship/data/_raw/` of this repository.

       .venv/bin/python union/union_datasets.py
       .venv/bin/python union/pony_factor.py

7. The corporate affiliation and Figure 1.1:

       cd analysis
       ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace \
           --ExecutePreprocessor.timeout=-1 corporate_affiliation.ipynb
       ../.venv/bin/python dir_c_excerpt.py

## Contribution to Git (`git-contribution/`)

The patches as sent with `git send-email`. The threads, with the replies, are in the
mailing list archive:

- v1: https://lore.kernel.org/git/20261012015846.2649843-1-bellacaselli20@gmail.com/
- v2: https://lore.kernel.org/git/20261015105859.3184108-1-bellacaselli20@gmail.com/

## References

- Pilone, A., Raglianti, M., Lanza, M., Kon, F. and Meirelles, P. Revisiting Code Authorship
  in Large FLOSS Projects. ICSME 2026, pp. 1172-1183. doi:10.1109/ICSME67971.2026.00140.
- Costa, E. C., Lagrotaria, G. B., Kojo, R. H. H., Pilone, A. and Meirelles, P. Corporate
  Truck Factor: Firm-Level Knowledge Concentration in Linux Kernel Subsystems. VEM 2026,
  pp. 204-208. doi:10.5753/vem.2026.33016.
