"""
TCC — In-depth analysis of Git | Block 2
How Git compares with the other 80 FLOSS projects.

Tools and why:
  - Empirical percentile: where Git falls in the distribution of the 81 projects.
  - Cliff's delta + Mann-Whitney: the same pair used in RQs.ipynb, to stay
    methodologically consistent with the study being replicated.
  - Spearman: rank correlation, robust to skew and outliers.

Runs in the cr_rep_pack container: docker exec poc-server-1 python /src/analysis/tcc_git_02_comparison.py
"""
import numpy as np
import pandas as pd
from scipy import stats

df = pd.read_csv("/data/_all_projects.csv", low_memory=False)
df["pf_bin"] = df["pf_bin"].astype(str)

# Same filters as RQs.ipynb cell 5, for comparability
df = df[(df.node_len_lines > 0) & (df.no_contributors > 0)]
files = df[df.is_file == True]
files = files[files.no_commits > 1]
dirs = df[df.is_file == False]

git_f = files[files.project == "git"]
oth_f = files[files.project != "git"]

print("=" * 74)
print("1. SHARE OF FILES WITH PF=1")
print("=" * 74)

obs = (git_f.pf_bin == "1").mean()
print(f"\nGit: {obs:.1%}  (n={len(git_f):,} files)")

ratio = files.groupby("project").apply(
    lambda g: (g.pf_bin == "1").mean(), include_groups=False).sort_values()
print(f"sample: median {ratio.median():.1%} | mean {ratio.mean():.1%} | "
      f"IQR [{ratio.quantile(.25):.1%}, {ratio.quantile(.75):.1%}]")
pct = 100 * (ratio < ratio["git"]).sum() / len(ratio)
print(f"\nGit is at percentile {pct:.1f} of the sample "
      f"(lower = less concentrated)")

print("\n" + "=" * 74)
print("2. DOES GIT'S PF DISTRIBUTION DIFFER FROM THE OTHER 80? (effect size)")
print("=" * 74)
print("""Mann-Whitney U tests whether one group tends to have larger values than the other,
without assuming normality. But with millions of observations the p-value is always ~0
and says nothing. What matters is Cliff's delta: the probability that a file drawn
from Git has a larger PF than one drawn from the others, minus the probability of the
opposite. It ranges from -1 to +1; 0 = overlapping distributions.""")

a = git_f.pony_factor.values
b = oth_f.pony_factor.values
u = stats.mannwhitneyu(a, b, alternative="two-sided")
delta = 2 * u.statistic / (len(a) * len(b)) - 1
print(f"\nn_git={len(a):,}  n_others={len(b):,}")
print(f"Cliff's delta = {delta:+.4f}   (Mann-Whitney p = {u.pvalue:.3g})")
print(f"median PF: Git={np.median(a):.0f} | others={np.median(b):.0f}")
print(f"mean   PF: Git={a.mean():.2f} | others={b.mean():.2f}")

print("\n" + "=" * 74)
print("3. FRACTION OF THE COMMUNITY NEEDED TO COVER 50% OF THE CODE")
print("=" * 74)
print("""The absolute PF favours large projects: 23 people in a project of 2,000
contributors is very different from 23 in one of 30. Normalizing by the number of
contributors makes the projects comparable.""")

root = df[df.identifier == "/"].set_index("project")
print(f"\nAggregate (root) PF: Git={int(root.loc['git', 'pony_factor'])} | "
      f"sample median {root.pony_factor.median():.0f} | "
      f"projects with a smaller root PF: {(root.pony_factor < root.loc['git', 'pony_factor']).sum()} "
      f"of {len(root)}")
root["pf_norm"] = root.pony_factor / root.no_contributors
r = root["pf_norm"].sort_values()
print(f"\nGit: PF={int(root.loc['git','pony_factor'])} of "
      f"{int(root.loc['git','no_contributors']):,} contributors = "
      f"{root.loc['git','pf_norm']:.3%}")
print(f"sample: median {r.median():.3%} | Git's position: "
      f"{list(r.index).index('git')+1} of {len(r)} (1 = most concentrated)")
print("\n5 most concentrated (smallest fraction covers 50%):")
for p, v in r.head(5).items():
    print(f"  {v:7.3%}  {p}")
print("5 least concentrated:")
for p, v in r.tail(5).items():
    print(f"  {v:7.3%}  {p}")

print("\n" + "=" * 74)
print("4. CORRELATIONS WITHIN GIT vs. THE SAMPLE'S PATTERN")
print("=" * 74)
print("""Spearman turns values into ranks and measures monotonic association: immune to
outliers and does not require linearity. We run the same variables as RQs.ipynb, but
restricted to Git, and compare with the result over the other 80 projects. If the
sign or the magnitude diverge, Git behaves atypically.""")

print(f"\n{'variable':22s} {'rho(Git)':>10s} {'rho(others)':>12s}  {'n_git':>7s}")
print("-" * 56)
for v in ["node_len_lines", "no_commits", "no_contributors",
          "first_commit_ms", "last_commit_ms", "depth"]:
    rg = stats.spearmanr(git_f[v], git_f.pony_factor).statistic
    ro = stats.spearmanr(oth_f[v], oth_f.pony_factor).statistic
    print(f"{v:22s} {rg:+10.3f} {ro:+12.3f}  {len(git_f):>7,}")

print("\nSame correlations for Git's DIRECTORIES:")
git_d = dirs[dirs.project == "git"]
oth_d = dirs[dirs.project != "git"]
print(f"\n{'variable':22s} {'rho(Git)':>10s} {'rho(others)':>12s}  {'n_git':>7s}")
print("-" * 56)
for v in ["node_len_lines", "no_contributors", "depth",
          "content_depth", "immediate_children"]:
    rg = stats.spearmanr(git_d[v], git_d.pony_factor).statistic
    ro = stats.spearmanr(oth_d[v], oth_d.pony_factor).statistic
    print(f"{v:22s} {rg:+10.3f} {ro:+12.3f}  {len(git_d):>7,}")
