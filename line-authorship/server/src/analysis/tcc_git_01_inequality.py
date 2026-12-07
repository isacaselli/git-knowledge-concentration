"""
TCC — In-depth analysis of Git | Block 1
Authorship inequality and sensitivity of the Pony Factor to the repository's composition.

Motivation:
The Pony Factor is a single cut point on the concentration curve (how many authors
are needed to cover 50% of the lines). It does not tell apart a project where 23
authors hold ~2% each from one where 1 author holds 40% and 22 others hold 0.5%.
Both give PF=23. This block describes the whole curve.

Runs in the cr_rep_pack container: docker exec poc-server-1 python /src/analysis/tcc_git_01_inequality.py
"""
import ast
import numpy as np
import pandas as pd

RAW = "/data/_raw/contributors_git.csv"
COLS = ["path", "size", "contribs", "created_at", "last_commit", "no_commits", "is_file"]


def load_raw():
    rows = []
    with open(RAW, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("·")
            if len(p) != 7:
                continue
            rows.append({
                "path": p[0],
                "size": int(p[1]),
                "contribs": ast.literal_eval(p[2]),
                "no_commits": int(p[5]),
                "is_file": p[6] == "True",
            })
    return rows


def gini(x):
    """
    Gini coefficient.

    Measures inequality in a distribution. 0 = perfect equality (every author wrote
    the same number of lines); 1 = total concentration (one author wrote everything).

    Definition used: half the relative mean difference over all pairs.
    Equivalent to twice the area between the Lorenz curve and the equality diagonal.
    Computed by sorting, O(n log n), instead of the O(n²) sum over pairs.
    """
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    if n == 0 or x.sum() == 0:
        return np.nan
    idx = np.arange(1, n + 1)
    return (2 * np.sum(idx * x)) / (n * np.sum(x)) - (n + 1) / n


def hhi(x):
    """Herfindahl-Hirschman Index: sum of squared shares (Costa et al., VEM 2026, eq. 1)."""
    x = np.asarray(x, dtype=float)
    return float(((x / x.sum()) ** 2).sum())


def lorenz_points(x, tops=(0.01, 0.05, 0.10, 0.20, 0.50)):
    """
    Points of the Lorenz curve read from the top: what fraction of the LINES belongs
    to the most productive fraction of the AUTHORS. Complements the Gini, which sums
    the curve up in a single number, by showing where exactly the mass sits.
    """
    x = np.sort(np.asarray(x, dtype=float))[::-1]
    cum = np.cumsum(x) / x.sum()
    out = {}
    for t in tops:
        k = max(1, int(round(t * len(x))))
        out[f"top {t:.0%} of authors ({k} people)"] = cum[k - 1]
    return out


def pony_factor(contribs, threshold=0.5):
    """Reimplementation of prepare_tf_viz.py:43-49, to recompute it on subsets."""
    total = sum(contribs.values())
    if total == 0:
        return 0
    acc, pf = 0, 0
    for v in sorted(contribs.values(), reverse=True):
        acc += v
        pf += 1
        if acc / total > threshold:
            break
    return pf


rows = load_raw()
root = [r for r in rows if r["path"] == ""][0]
contribs_root = root["contribs"]
vals = np.array(list(contribs_root.values()), dtype=float)

print("=" * 72)
print("1. AUTHORSHIP INEQUALITY IN GIT (whole repository)")
print("=" * 72)
print(f"contributors: {len(vals):,}   attributed lines: {int(vals.sum()):,}")
print(f"\nGini = {gini(vals):.4f}")
print("  0 = everyone wrote the same | 1 = one author wrote everything")
print(f"HHI = {hhi(vals):.4f}   N_eff = 1/HHI = {1 / hhi(vals):.2f}")

print("\nLorenz curve (share of the lines held by the most productive authors):")
for k, v in lorenz_points(vals).items():
    print(f"  {k:28s}: {v:6.1%}")

print(f"\nPony Factor (root)          : {pony_factor(contribs_root)}")
print(f"PF / number of contributors : {pony_factor(contribs_root)/len(vals):.4%}")
print("  (fraction of the community needed to cover 50% of the code)")

# ---------------------------------------------------------------- sensitivity
print("\n" + "=" * 72)
print("2. SENSITIVITY ANALYSIS: does the PF depend on what counts as 'code'?")
print("=" * 72)
print("Recomputes the aggregate PF on subsets of the repository. Tests whether the")
print("conclusion holds under the decision to include translations, tests and docs.\n")

files = [r for r in rows if r["is_file"]]


def agg(pred, label):
    sel = [r for r in files if pred(r["path"])]
    tot = {}
    for r in sel:
        for a, n in r["contribs"].items():
            tot[a] = tot.get(a, 0) + n
    if not tot:
        return
    v = np.array(list(tot.values()), dtype=float)
    print(f"{label:38s} PF={pony_factor(tot):3d}  authors={len(tot):5d}  "
          f"lines={int(v.sum()):9,}  Gini={gini(v):.3f}")


agg(lambda p: True, "whole repository")
agg(lambda p: not p.startswith("/po/"), "without po/ (translations)")
agg(lambda p: not p.startswith("/t/"), "without t/ (tests)")
agg(lambda p: not p.startswith(("/po/", "/t/")), "without po/ and t/")
agg(lambda p: not p.startswith(("/po/", "/t/", "/Documentation/")),
    "without po/, t/, Documentation/")
agg(lambda p: not p.startswith(("/po/", "/t/", "/Documentation/", "/contrib/",
                                "/git-gui/", "/gitk-git/", "/sha1dc/", "/compat/regex/")),
    "Git's own source code only")

# --------------------------------------------------- who leads each subset
print("\n" + "=" * 72)
print("3. TOP 10 CONTRIBUTORS — whole repository vs. source code only")
print("=" * 72)


def top10(pred, label):
    sel = [r for r in files if pred(r["path"])]
    tot = {}
    for r in sel:
        for a, n in r["contribs"].items():
            tot[a] = tot.get(a, 0) + n
    s = sum(tot.values())
    print(f"\n--- {label} ---")
    for i, (a, n) in enumerate(sorted(tot.items(), key=lambda kv: -kv[1])[:10], 1):
        print(f"  {i:2d}. {100*n/s:5.2f}%  {a[:58]}")


top10(lambda p: True, "whole repository")
top10(lambda p: not p.startswith(("/po/", "/t/", "/Documentation/", "/contrib/",
                                  "/git-gui/", "/gitk-git/", "/sha1dc/", "/compat/regex/")),
      "Git's own source code only")

# ------------------------------------------- inside the high-PF directories
print("\n" + "=" * 72)
print("4. PF CLASSES OF THE FILES INSIDE EACH TOP-LEVEL DIRECTORY")
print("=" * 72)
print("""All mined files, without the one-commit filter, as in the package treemap
(server/src/repository_data.py). A directory can have a high PF while most of its
files have PF 1.""")
nodes = pd.read_csv("/data/git.csv", sep="·", engine="python")
files = nodes[nodes.is_file == True]


def pf_class(v):
    return "1" if v <= 1 else "2" if v == 2 else "3-5" if v <= 5 else "6+"


print(f"\n{'directory':16s} {'dir PF':>6s} {'files':>6s} {'PF 1':>7s} {'PF 2':>7s} "
      f"{'PF 3-5':>7s} {'PF 6+':>7s}")
for d in ["/t", "/builtin", "/contrib", "/po", "/Documentation", "/gitweb", "/reftable"]:
    sub = files[files.identifier.str.startswith(d + "/")]
    share = sub.pony_factor.map(pf_class).value_counts(normalize=True).mul(100)
    print(f"{d:16s} {int(nodes[nodes.identifier == d].pony_factor.iloc[0]):>6d} {len(sub):>6,} "
          + " ".join(f"{share.get(k, 0):>6.1f}%" for k in ["1", "2", "3-5", "6+"]))
