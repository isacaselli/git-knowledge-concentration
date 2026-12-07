# git-knowledge-concentration

Scripts, data and results of an undergraduate thesis (MAC0499, IME-USP) on knowledge
concentration in the Git project: authorship by line and by token, corporate affiliation,
integration and review credits, and a contribution sent to Git as participant observation.
Every analysis uses `git/git` at commit `18e66859d87fb4b76599f73460b54f0848c76b16`.

## Contents

| path | holds |
|---|---|
| `line-authorship/` | authorship by line: files added to the replication package of Pilone et al. (2026) to mine `git/git` and compare it with the 80 projects of that study, plus integration and trailers |
| `token-authorship/` | authorship by token with cregit, the shell tokenizer and the corporate affiliation by e-mail domain |
| `git-contribution/` | versions 1 and 2 of the `includeIf "hostname:"` patch series sent to the Git mailing list |
| `poster/` | the poster (LaTeX source and PDF in A0) |

Data with names and e-mail addresses of contributors is not included. The steps below
regenerate it from the public history of `git/git`.

## Authorship by line (`line-authorship/`)

The replication package is not included. Get it from doi:10.6084/m9.figshare.31549921.v1
and copy the contents of `line-authorship/` over it, keeping the paths. Prerequisites: GNU
parallel, Python 3 and Docker.

| path | holds |
|---|---|
| `repo_mining/run_single.sh` | runs the package's pipeline on one repository |
| `repo_mining/compare_jetuml.py` | validates the package against its published JetUML result |
| `repo_mining/export_commits.py` | exports author, committer, merge flag and dates of every commit to `data/_raw/git_commits.csv` |
| `repo_mining/export_missing_files.py` | blames the files the pipeline drops, to `data/_raw/dropped_files_blame.csv` |
| `data/git.csv` | the package's output for `git/git`: Pony Factor per file and directory |
| `server/src/analysis/git_data_exploration.ipynb` | the analysis notebook |
| `server/src/analysis/tcc_git_01_inequality.py` to `tcc_git_04_trailers.py` | inequality, comparison with the sample, integration and trailers |
| `server/src/analysis/export_figures.py` | writes `figures/` from the notebook |

Mining, from the package's `repo_mining/`:

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    git clone https://github.com/git/git.git git
    git -C git checkout 18e66859d87fb4b76599f73460b54f0848c76b16
    ./run_single.sh git
    cp pf_results/git.csv ../data/git.csv
    mkdir -p ../data/_raw
    cp parsed_results/contributors_git.csv ../data/_raw/contributors_git.csv
    .venv/bin/python export_commits.py git
    .venv/bin/python export_missing_files.py git

Adding `git/git` to the sample, from the package root, with its container running
(`cd server && docker compose up -d`):

    echo 'git,https://github.com/git/git.git,18e66859d87fb4b76599f73460b54f0848c76b16,C,0' >> data/project_data.csv
    docker exec poc-server-1 jupyter nbconvert --to notebook --execute \
        --output /tmp/out.ipynb --ExecutePreprocessor.timeout=-1 \
        /src/analysis/data_post_processing.ipynb

Every CSV in `data/` is read as a project, so do not leave backup copies there.

Analysis, from the package root:

    docker exec poc-server-1 jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=-1 /src/analysis/git_data_exploration.ipynb
    docker exec poc-server-1 python /src/analysis/tcc_git_01_inequality.py
    docker exec poc-server-1 python /src/analysis/tcc_git_02_comparison.py
    (cd server/src/analysis && GIT_REPO=../../../repo_mining/git python3 tcc_git_03_integration.py)
    (cd server/src/analysis && GIT_REPO=../../../repo_mining/git python3 tcc_git_04_trailers.py)
    (cd server/src/analysis && python3 export_figures.py)

## Authorship by token (`token-authorship/`)

| path | holds |
|---|---|
| `cregit-fixes.diff` | three fixes to cregit, used for the C dataset |
| `cregit-shell-tokenizer.diff` | the fixes plus the shell tokenizer, used for the shell dataset |
| `shell_tokenizer/patches/` | the generic shell tokenizer proposed upstream to cregit |
| `git_pinned_refs.txt` | the refs of the input repository |
| `shell_tokenizer/union/union_datasets.py` | joins the C and shell datasets into `cregit-files-git-c-sh/git-dataset.parquet` |
| `shell_tokenizer/union/pony_factor.py` | Pony Factor by token and by line on the same files, Gini, HHI and N_eff |
| `analysis/corporate_affiliation.py` | the affiliation notebook (jupytext source of the `.ipynb`) |
| `analysis/affiliation_buckets.py` | maps the `kind` of a domain to its category |
| `analysis/data/affiliation.csv` | the gitdm-derived domain map of Costa et al. (2026) |
| `analysis/data/affiliation_git_additions.csv` | the `git/git` domains classified in this work |
| `analysis/data/affiliation_git_additions_evidence.csv` | the source for each added domain that is not an individual's own domain |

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

3. The shell dataset (about 30 minutes):

       git clone https://github.com/ccsl-codev/cregit.git cregit
       git -C cregit checkout 72f26d00c9711e6620516ddb83415951635be34f
       git -C cregit apply "$PWD/cregit-shell-tokenizer.diff"
       WORK="$PWD/cregit-files-git-sh"; mkdir -p "$WORK"
       git clone --bare -- "$PWD/git-pinned.git" "$WORK/git-original.git"
       (cd cregit && devenv shell -- ./run_pipeline_process.sh \
         --repo-url "$PWD/../git-pinned.git" --repo-name git \
         --commit-url https://github.com/git/git/commit/ \
         --mask '\.sh$' --jobs 12 --work "$WORK" --sh-strings single 2)

4. The union and the Pony Factor. `pony_factor.py` also compares with the line blame, so
   first copy `data/git.csv` and `data/_raw/contributors_git.csv` from the package mined in
   the previous section to `../line-authorship/data/` (same paths):

       python3 -m venv analysis/.venv
       analysis/.venv/bin/pip install -r analysis/requirements.txt
       analysis/.venv/bin/python shell_tokenizer/union/union_datasets.py
       analysis/.venv/bin/python shell_tokenizer/union/pony_factor.py

5. The corporate affiliation:

       cd analysis
       .venv/bin/jupytext --to notebook corporate_affiliation.py
       .venv/bin/jupyter nbconvert --to notebook --execute --inplace \
           --ExecutePreprocessor.timeout=-1 corporate_affiliation.ipynb

## Poster

    cd poster && latexmk -pdf poster.tex

The source is set in A1; `poster-A0.pdf` is the same page scaled to A0.

## References

- Pilone, A., Raglianti, M., Lanza, M., Kon, F. and Meirelles, P. Revisiting Code Authorship
  in Large FLOSS Projects. ICSME 2026, pp. 1172-1183. doi:10.1109/ICSME67971.2026.00140.
- Costa, E. C., Lagrotaria, G. B., Kojo, R. H. H., Pilone, A. and Meirelles, P. Corporate
  Truck Factor: Firm-Level Knowledge Concentration in Linux Kernel Subsystems. VEM 2026,
  pp. 204-208. doi:10.5753/vem.2026.33016.
