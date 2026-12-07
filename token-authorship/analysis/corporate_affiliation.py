# %% [markdown]
# # Corporate affiliation in git/git — Lorenz curves and domain ranking
#
# This notebook answers Arthur's question: are the tokens whose e-mail domain
# is not mapped to a company scattered across *personal* e-mail providers, or
# concentrated in a *few unmapped companies*?
#
# Data: `cregit-files-git-c-sh/git-dataset.parquet`, the cregit token dataset
# of git/git at the pinned commit `18e66859`, covering the C files (`.c`/`.h`) and the shell files (`.sh`; union built by `shell_tokenizer/union/`),
# joined against an affiliation map made of two files with the same columns:
#
# - `data/affiliation.csv` — the gitdm-derived map used in Costa et al.
#   (VEM 2026), from EllianCarlos/cbsoft-vem2026-corporate-truck-factor;
# - `data/affiliation_git_additions.csv` — domains of git/git contributors
#   verified one by one with a cited source (link per domain in
#   `data/affiliation_git_additions_evidence.csv`). Domains without a conclusive source were left
#   out and stay `unknown`.
#
# Two axes are compared throughout: **by person** and **by email domain**;
# the corporate tokens are also grouped **by firm**, as in Costa et al.
# The central finding: concentration in git/git is by *person*, not by *firm*
# — the opposite of what Costa et al. find in `amdgpu`.

# %%
%matplotlib inline
import duckdb
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import sys
from pathlib import Path

WORKSPACE = Path.cwd().resolve().parent  # the notebook runs from analysis/
PARQUET = WORKSPACE / "cregit-files-git-c-sh" / "git-dataset.parquet"
sys.path.insert(0, str(WORKSPACE / "analysis"))
from affiliation_buckets import (  # noqa: E402
    BUCKETS, COLOR, LABEL_EN, LABEL_PT, classify, load_affiliation_map,
)

assert PARQUET.exists(), f"missing {PARQUET}"

con = duckdb.connect()
con.execute("SET memory_limit = '3GB'")

# %% [markdown]
# ## Palette
#
# Bucket colors come from `affiliation_buckets.py` (blue / orange / aqua /
# violet, checked for color-vision-deficiency separation when first chosen).

# %%
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e5e4df"

plt.rcParams.update({
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_PRIMARY,
    "text.color": TEXT_PRIMARY,
    "xtick.color": TEXT_SECONDARY,
    "ytick.color": TEXT_SECONDARY,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "font.size": 11,
})

# %% [markdown]
# ## Load: tokens per (person, domain)
#
# `is_structural = 0` keeps only content tokens (excludes structural markers
# like `begin_function`) —. `language` is `C` or `Sh`.

# %%
df = con.execute(f"""
    SELECT personid, person_name, lower(person_domain) AS domain, language, count(*) AS tokens
    FROM read_parquet('{PARQUET}')
    WHERE is_structural = 0
    GROUP BY 1, 2, 3, 4
""").df()

total_tokens = df["tokens"].sum()
print(f"total content tokens: {total_tokens:,}")
print(df.groupby("language")["tokens"].sum().to_string())
print(f"distinct (person, domain) pairs: {len(df[['personid', 'domain']].drop_duplicates()):,}")
print(f"distinct persons: {df['personid'].nunique():,}")
print(f"distinct domains: {df['domain'].nunique():,}")

# %% [markdown]
# ## Load the affiliation map (gitdm + verified git/git additions)

# %%
affil = load_affiliation_map()
amap_kind = dict(zip(affil["domain"], affil["kind"]))
amap_company = dict(zip(affil["domain"], affil["company"]))
amap_origin = dict(zip(affil["domain"], affil["origin"]))
print(f"affiliation map: {len(affil):,} domains")
print(pd.crosstab(affil["kind"], affil["origin"], margins=True))

# %% [markdown]
# ## Classify each domain
#
# Each domain gets the bucket of its `kind` in the combined map:
#
# 1. **corporate** — `company`, `consultancy` or `academic`
# 2. **provider** — `free_provider` (free mail, ISP, forwarding, alumni address)
# 3. **independent** — `independent`: a personal or family domain, or the
#    domain of a free-software project (gitdm's own convention, e.g.
#    `archlinux.org`)
# 4. **unknown** — absent from both files
#
# An earlier version of this notebook also used a hard-coded list of
# "known non-company" domains and guessed "personal" for any unmapped domain
# used by a single person. Both were removed: the list had no source and
# misclassified `github.com` (a company domain) as a provider, and the
# single-person rule was never verified. Every domain is now classified from
# a file with a source, or left `unknown`.

# %%
df["bucket"] = df["domain"].map(lambda d: classify(d, amap_kind))
df["origin"] = df["domain"].map(amap_origin).fillna("none")

summary = df.groupby("bucket")["tokens"].sum().sort_values(ascending=False)
summary_pct = (100 * summary / total_tokens).round(2)
print(pd.DataFrame({"tokens": summary, "pct": summary_pct}))

# %% [markdown]
# Same breakdown, formatted as in the PDF report sent to Arthur (Portuguese
# labels, pt-BR number formatting) — kept here so this table isn't only in
# the PDF.

# %%
summary_table = pd.DataFrame({
    "Categoria": [LABEL_PT[b] for b in summary.index],
    "Tokens": [f"{int(v):,}".replace(",", ".") for v in summary],
    "% do total": [f"{v:.1f}%".replace(".", ",") for v in summary_pct],
})
summary_table = pd.concat([summary_table, pd.DataFrame([{
    "Categoria": "Total",
    "Tokens": f"{total_tokens:,}".replace(",", "."),
    "% do total": "100,0%",
}])], ignore_index=True)
summary_table.style.hide(axis="index").set_table_styles([
    {"selector": "th", "props": [("text-align", "left"), ("background", "#0b0b0b"),
                                  ("color", "white"), ("padding", "6px 10px")]},
    {"selector": "td", "props": [("padding", "6px 10px")]},
    {"selector": "td:nth-child(2), td:nth-child(3)", "props": [("text-align", "right")]},
]).set_properties(**{"border": "1px solid #e5e4df"})

# %% [markdown]
# ## By language
#
# Same breakdown for the C files (`.c`/`.h`) and the shell files (`.sh`,
# almost all of them tests under `t/`).

# %%
by_language = (
    df.pivot_table(index="bucket", columns="language", values="tokens", aggfunc="sum", fill_value=0)
    .reindex(BUCKETS).fillna(0)
)
print("% of the language's tokens:")
print((100 * by_language / by_language.sum()).round(2).to_string())
print()
print(by_language.sum().rename("tokens").to_string())

# unknown tokens in shell files, split by whether the domain also has tokens in C files
domain_languages = df.groupby("domain")["language"].agg(lambda s: ",".join(sorted(set(s))))
unknown_sh = df[(df["bucket"] == "unknown") & (df["language"] == "Sh")]
print()
print("unknown tokens in shell files, by the languages of their domain:")
print(unknown_sh.groupby(unknown_sh["domain"].map(domain_languages))["tokens"].sum().to_string())

# %% [markdown]
# **Reading:** the split is close in both languages (corporate 22.1% in C,
# 19.9% in shell). The unknown share is higher in shell files (3.3% against
# 0.5%): 12,015 of those tokens come from domains found only in shell files,
# and the rest from domains that also have C tokens (the largest is
# `padd.com`, see the unknown audit below).

# %% [markdown]
# ## By year the surviving tokens were written
#
# Each token carries the author date of the commit that last wrote it
# (`author_date`). Grouping by its year shows how the buckets vary across the
# history. This is the year of the code that survives at the pinned commit,
# not the activity of each year: code that was later rewritten counts in the
# year of the rewrite.

# %%
by_year = con.execute(f"""
    SELECT substr(author_date, 1, 4)::INT AS year, lower(person_domain) AS domain, count(*) AS tokens
    FROM read_parquet('{PARQUET}')
    WHERE is_structural = 0
    GROUP BY 1, 2
""").df()
by_year["bucket"] = by_year["domain"].map(lambda d: classify(d, amap_kind))
year_table = (
    by_year.pivot_table(index="year", columns="bucket", values="tokens", aggfunc="sum", fill_value=0)
    .reindex(columns=BUCKETS, fill_value=0)
)
year_pct = (100 * year_table.div(year_table.sum(axis=1), axis=0)).round(1)
year_pct["tokens"] = year_table.sum(axis=1)
print("% of the year's tokens:")
print(year_pct.to_string())

# largest domains of two periods: 2017-2022 (corporate share of 30% or more
# every year) and 2023-2026 (after it)
for first, last in [(2017, 2022), (2023, 2026)]:
    period = by_year[by_year["year"].between(first, last)]
    top = period.groupby(["domain", "bucket"])["tokens"].sum().sort_values(ascending=False).head(5)
    print(f"\n{first}-{last}: largest domains (% of the period's tokens)")
    print((100 * top / period["tokens"].sum()).round(1).to_string())

# %% [markdown]
# **Reading:** the corporate share is 6–20% from 2007 to 2016, 30–46% from
# 2017 to 2022 (when `google.com` and `microsoft.com` together hold 28.3% of
# the code written in the period) and 4–11% from 2024 to 2026. The recent
# drop comes from one personal domain: `pks.im` holds 31.0% of the code
# written in 2023–2026 and is `independent` in the map (evidence in
# `data/affiliation_git_additions_evidence.csv`). The corporate share depends
# on the period and on the address each author chose to commit with.

# %% [markdown]
# ## What the verified additions contribute
#
# Token mass per bucket split by where the domain's label comes from: the
# original gitdm map, or the git/git review (`affiliation_git_additions.csv`).

# %%
origin_table = (
    df.pivot_table(index="bucket", columns="origin", values="tokens", aggfunc="sum", fill_value=0)
    .reindex(BUCKETS).fillna(0)
)
origin_pct = (100 * origin_table / total_tokens).round(2)
print("tokens:")
print(origin_table.astype(int).to_string())
print()
print("% of all tokens:")
print(origin_pct.to_string())

# %% [markdown]
# ## Audit: the `unknown` bucket in full
#
# Every domain that is in neither file. These are the only places a hidden
# company could still be. The table lists each one with the number of people
# who use it in this dataset; it is also exported to
# `unknown_domains_for_review.csv`.

# %%
unknown = (
    df[df["bucket"] == "unknown"]
    .groupby("domain")
    .agg(tokens=("tokens", "sum"), people=("personid", "nunique"),
         persons=("person_name", lambda s: "; ".join(sorted(set(s)))))
    .sort_values("tokens", ascending=False)
    .reset_index()
)
unknown["pct_of_total"] = (100 * unknown["tokens"] / total_tokens).round(4)
unknown.to_csv(WORKSPACE / "analysis" / "unknown_domains_for_review.csv", index=False)

print(f"unknown: {len(unknown)} domains, "
      f"{100 * unknown['tokens'].sum() / total_tokens:.2f}% of all tokens")
print(f"  used by 1 person:   {(unknown['people'] == 1).sum()} domains, "
      f"{100 * unknown.loc[unknown['people'] == 1, 'tokens'].sum() / total_tokens:.2f}% of all tokens")
print(f"  used by 2+ people:  {(unknown['people'] >= 2).sum()} domains, "
      f"{100 * unknown.loc[unknown['people'] >= 2, 'tokens'].sum() / total_tokens:.2f}% of all tokens")
print()
print(unknown.head(40).to_string(index=False))

# %% [markdown]
# **Reading:** only 1.43% of all tokens (141 domains) are left `unknown`,
# and every one of them is used by a single person; all domains shared by two
# or more people now have a sourced label. Even if every unknown domain were a
# company, corporate coverage would rise from 21.4% to at most 22.8% (summary
# at the end); there is no meaningful hidden-company mass.

# %% [markdown]
# ## Lorenz curves: person vs. domain
#
# The Lorenz curve plots the cumulative share of tokens (y) held by the
# cumulative share of holders (x), sorted from the smallest holder to the
# largest. The further the curve sags below the diagonal (perfect equality),
# the more concentrated the distribution. Gini is twice the area between the
# curve and the diagonal.

# %%
def lorenz_curve(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (x, y) points of the Lorenz curve, holders sorted ascending."""
    v = np.sort(values)
    cum = np.concatenate([[0], np.cumsum(v)])
    x = np.arange(len(cum)) / (len(cum) - 1)
    y = cum / cum[-1]
    return x, y

def gini(values: np.ndarray) -> float:
    v = np.sort(values)
    n = len(v)
    s = v.sum()
    return (2 * np.sum((np.arange(1, n + 1)) * v) / (n * s)) - (n + 1) / n

by_person = df.groupby("personid")["tokens"].sum().values
by_domain = df.groupby("domain")["tokens"].sum().values

x_p, y_p = lorenz_curve(by_person)
x_d, y_d = lorenz_curve(by_domain)
g_p, g_d = gini(by_person), gini(by_domain)

hhi_p = ((by_person / by_person.sum()) ** 2).sum()
hhi_d = ((by_domain / by_domain.sum()) ** 2).sum()

print(f"By PERSON: {len(by_person):,} holders  Gini={g_p:.3f}  HHI={hhi_p:.4f}  N_eff={1/hhi_p:.1f}")
print(f"By DOMAIN: {len(by_domain):,} holders  Gini={g_d:.3f}  HHI={hhi_d:.4f}  N_eff={1/hhi_d:.1f}")

# %%
fig, ax = plt.subplots(figsize=(7.5, 7.5))

ax.plot([0, 1], [0, 1], color=GRID, linewidth=1.5, linestyle="--", zorder=1,
        label="Perfect equality")
ax.plot(x_p, y_p, color=COLOR["corporate"], linewidth=2.5, zorder=3,
        label=f"By person (n={len(by_person):,}, Gini={g_p:.3f})")
ax.plot(x_d, y_d, color=COLOR["provider"], linewidth=2.5, zorder=2,
        label=f"By e-mail domain (n={len(by_domain):,}, Gini={g_d:.3f})")

ax.fill_between(x_p, x_p, y_p, color=COLOR["corporate"], alpha=0.08, zorder=1)

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_xlabel("Cumulative share of holders (smallest → largest)")
ax.set_ylabel("Cumulative share of tokens")
ax.set_title("Lorenz curves — git/git token authorship\nby person vs. by e-mail domain",
             fontsize=13, pad=14)
ax.legend(loc="upper left", frameon=False, fontsize=10)
ax.set_aspect("equal")

for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)

plt.tight_layout()
plt.savefig(WORKSPACE / "analysis" / "lorenz_person_vs_domain.png", dpi=150,
            facecolor=SURFACE)
plt.show()

# %% [markdown]
# **Reading — verified against the data, not assumed:** the by-domain curve
# is actually *more* concentrated (higher Gini, lower N_eff) than by-person.
# That is a measurement artifact, not a finding about organizations:
# `gmail.com` alone holds 30.3% of all tokens because **522 distinct,
# unrelated people** happen to use the same free provider — it is shared
# infrastructure, not a shared identity or a firm. `google.com` (a real
# corporate domain) separately holds 6.5% across 38 people (both from the
# top-domains table below).
#
# This is why the by-domain Gini here is **not comparable** to the paper's
# firm-level Gini (0.77–0.97 for amdgpu/net/iio): in the kernel, a corporate
# email domain approximates an organizational boundary. In git/git, the
# largest "domain" by far is a free-mail provider with no organizational
# meaning at all. Domain-level concentration in this dataset measures
# provider market share, not authorship concentration by entity — the
# person-level curve is the one that speaks to authorship concentration.

# %% [markdown]
# ## How concentrated, concretely: top-N and bottom-N tables
#
# The Lorenz curve and the Gini coefficient summarize concentration as a
# single number and a shape. This table makes it concrete: how much code do
# the N most productive people account for, and how little do the N least
# productive people account for.

# %%
by_person_series = df.groupby("personid")["tokens"].sum().sort_values(ascending=False)
n_people = len(by_person_series)

top_n_rows = []
for k in [1, 5, 10, 25, 50, 100]:
    share = 100 * by_person_series.head(k).sum() / total_tokens
    top_n_rows.append({"Top N people (most productive)": k,
                        "Cumulative % of code tokens": round(share, 1)})
top_n_table = pd.DataFrame(top_n_rows)
print(top_n_table.to_string(index=False))

# Pony Factor: the smallest number of people holding more than half of the
# tokens (same rule as shell_tokenizer/union/pony_factor.py)
pony_factor = int((by_person_series.cumsum() <= total_tokens / 2).sum()) + 1
print(f"\nPony Factor: {pony_factor}")

# %% [markdown]
# Same population, viewed from the bottom: how much code the least productive
# X% of people account for, together.

# %%
by_person_asc = by_person_series.sort_values()
bottom_n_rows = []
for frac in [0.5, 0.8, 0.9, 0.95, 0.99]:
    k = int(n_people * frac)
    share_bottom = 100 * by_person_asc.head(k).sum() / total_tokens
    bottom_n_rows.append({
        "Bottom fraction of people (least productive)": f"{frac*100:.0f}%",
        "People": k,
        "Their share of code tokens": round(share_bottom, 1),
    })
bottom_n_table = pd.DataFrame(bottom_n_rows)
print(bottom_n_table.to_string(index=False))

# %% [markdown]
# ## Affiliation of the Pony Factor people
#
# The bucket of a token follows the e-mail domain of its commit, so one person
# can have tokens in several buckets. How the tokens of the Pony Factor people
# (the smallest group holding more than half of the code) split across the
# buckets, per person and against everyone else.

# %%
pf_people = by_person_series.head(pony_factor).index
in_pf = df["personid"].isin(pf_people)

pf_table = (
    df[in_pf].pivot_table(index="personid", columns="bucket", values="tokens", aggfunc="sum", fill_value=0)
    .reindex(index=pf_people, columns=BUCKETS, fill_value=0)
)
pf_pct = (100 * pf_table.div(pf_table.sum(axis=1), axis=0)).round(1)
pf_pct.insert(0, "tokens", pf_table.sum(axis=1))
pf_pct["domains"] = df[in_pf].groupby("personid")["domain"].agg(lambda s: ", ".join(sorted(set(s))))
print("% of each person's tokens:")
print(pf_pct.to_string())

group_split = pd.DataFrame({
    "Pony Factor people": df[in_pf].groupby("bucket")["tokens"].sum(),
    "everyone else": df[~in_pf].groupby("bucket")["tokens"].sum(),
}).reindex(BUCKETS).fillna(0)
print()
print("% of the group's tokens:")
print((100 * group_split / group_split.sum()).round(1).to_string())
print(f"\nPony Factor people hold {100 * df.loc[in_pf, 'tokens'].sum() / total_tokens:.1f}% of all tokens")

# %% [markdown]
# **Reading:** the 12 people who hold 50.3% of the code wrote 10.2% of their
# tokens under corporate domains, against 32.7% for everyone else. Only two of
# them wrote most of their tokens under corporate domains (Derrick Stolee and
# Jeff Hostetler, with `microsoft.com` and `github.com`); the other ten
# committed almost only from free mail providers or independent domains. The
# group that concentrates the code is the least corporate part of the
# community.

# %% [markdown]
# ## Lorenz curve, split by bucket
#
# The same by-person curve, but restricted to tokens attributable to each
# bucket — shows where the inequality actually lives.

# %%
fig, ax = plt.subplots(figsize=(7.5, 7.5))
ax.plot([0, 1], [0, 1], color=GRID, linewidth=1.5, linestyle="--", zorder=1)

bucket_colors = COLOR
bucket_labels = LABEL_EN

for bucket in BUCKETS:
    sub = df[df["bucket"] == bucket].groupby("personid")["tokens"].sum().values
    if len(sub) < 2:
        continue
    x, y = lorenz_curve(sub)
    g = gini(sub)
    pct = 100 * sub.sum() / total_tokens
    ax.plot(x, y, color=bucket_colors[bucket], linewidth=2.2,
            label=f"{bucket_labels[bucket]} ({pct:.1f}% of tokens, Gini={g:.3f})")

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_xlabel("Cumulative share of people within the bucket")
ax.set_ylabel("Cumulative share of tokens within the bucket")
ax.set_title("Lorenz curves by affiliation bucket (by person)", fontsize=13, pad=14)
ax.legend(loc="upper left", frameon=False, fontsize=9)
ax.set_aspect("equal")
for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)

plt.tight_layout()
plt.savefig(WORKSPACE / "analysis" / "lorenz_by_bucket.png", dpi=150, facecolor=SURFACE)
plt.show()

# %% [markdown]
# Same breakdown as a table: how many people are in each bucket, what share
# of all tokens the bucket holds, its internal Gini, and how much the single
# largest and top-5 people within that bucket account for (of the bucket's
# own tokens, not of the whole dataset).

# %%
bucket_rows = []
for bucket in BUCKETS:
    sub = df[df["bucket"] == bucket].groupby("personid")["tokens"].sum().sort_values(ascending=False)
    if len(sub) < 2:
        continue
    g = gini(sub.values)
    pct_total = 100 * sub.sum() / total_tokens
    top1 = 100 * sub.iloc[0] / sub.sum()
    top5 = 100 * sub.head(5).sum() / sub.sum()
    bucket_rows.append({
        "Bucket": bucket_labels[bucket],
        "People": len(sub),
        "% of all tokens": round(pct_total, 1),
        "Gini (within bucket)": round(g, 3),
        "Top 1 person (% of bucket)": round(top1, 1),
        "Top 5 people (% of bucket)": round(top5, 1),
    })
bucket_table = pd.DataFrame(bucket_rows)
print(bucket_table.to_string(index=False))

# %% [markdown]
# ## Ranking por domínio e por organização
#
# Percentuais por domínio usam todos os tokens de código. Percentuais por
# organização usam apenas os tokens classificados como corporativos.

# %%
domains = (df.groupby(["domain", "bucket"], as_index=False)
           .agg(tokens=("tokens", "sum"), pessoas=("personid", "nunique"))
           .sort_values(["tokens", "domain"], ascending=[False, True]).head(10))
domains = domains.iloc[::-1]
figure_colors = {"corporate": "#4c72b0", "provider": "#dd8452", "independent": "#55a868"}
fig, ax = plt.subplots(figsize=(8, 4.8), layout="constrained", facecolor="white")
ax.set_facecolor("white")
bars = ax.barh(domains["domain"], 100 * domains["tokens"] / total_tokens,
               color=[figure_colors[bucket] for bucket in domains["bucket"]])
for bar, people in zip(bars, domains["pessoas"]):
    label = "pessoa" if people == 1 else "pessoas"
    ax.annotate(f"{bar.get_width():.2f}%  ({people} {label})".replace(".", ","),
                (bar.get_width(), bar.get_y() + bar.get_height() / 2),
                xytext=(5, 0), textcoords="offset points", va="center", fontsize=9)
ax.set_xlim(0, max(bar.get_width() for bar in bars) * 1.42)
ax.set_xlabel("Participação no total de tokens de código (%)")
labels = {"corporate": "Corporativo", "provider": "Provedor", "independent": "Independente"}
ax.legend(handles=[Patch(color=figure_colors[key], label=label) for key, label in labels.items()],
          loc="lower right", frameon=False)
for spine in ax.spines.values():
    spine.set_visible(True)
    spine.set_color("#cccccc")
ax.grid(True, color="#cccccc", linewidth=0.8, alpha=1)
ax.set_axisbelow(True)
fig.savefig(WORKSPACE / "analysis" / "top_domains_ranking.png", dpi=200, bbox_inches="tight", facecolor="white")
plt.close(fig)

corporate = df[df["bucket"] == "corporate"].assign(
    company=lambda rows: rows["domain"].map(amap_company))
assert corporate["company"].notna().all(), "Domínio corporativo sem organização"
firms = (corporate.groupby("company", as_index=False)
         .agg(tokens=("tokens", "sum"), pessoas=("personid", "nunique"))
         .sort_values(["tokens", "company"], ascending=[False, True]).head(10))
corporate_total = corporate["tokens"].sum()
firms = firms.iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 4.8), layout="constrained", facecolor="white")
ax.set_facecolor("white")
bars = ax.barh(firms["company"], 100 * firms["tokens"] / corporate_total,
               color="#55a868")
for bar, people in zip(bars, firms["pessoas"]):
    label = "pessoa" if people == 1 else "pessoas"
    ax.annotate(f"{bar.get_width():.1f}%  ({people} {label})".replace(".", ","),
                (bar.get_width(), bar.get_y() + bar.get_height() / 2),
                xytext=(5, 0), textcoords="offset points", va="center", fontsize=9)
ax.set_xlim(0, max(bar.get_width() for bar in bars) * 1.42)
ax.set_xlabel("Participação nos tokens atribuídos a domínios corporativos (%)")
for spine in ax.spines.values():
    spine.set_visible(True)
    spine.set_color("#cccccc")
ax.grid(True, color="#cccccc", linewidth=0.8, alpha=1)
ax.set_axisbelow(True)
fig.savefig(WORKSPACE / "analysis" / "top_corporate_domains.png", dpi=200, bbox_inches="tight", facecolor="white")
plt.close(fig)


# %% [markdown]
# ## Concentration among firms (corporate tokens only)
#
# Costa et al. (VEM 2026, §2) measure concentration at the firm grain on the
# known-affiliation mass only: tokens of non-organizational domains are left
# out of the firm shares, and the corporate coverage is reported alongside.
# The same is done here: the corporate domains are grouped by the `company`
# column of the map (e.g. `google.com` and `chromium.org` are both Google),
# and HHI, N_eff and Gini are computed over firms with the functions above.

# %%
corp = df[df["bucket"] == "corporate"].assign(company=lambda x: x["domain"].map(amap_company))
by_firm = (
    corp.groupby("company")
    .agg(tokens=("tokens", "sum"), people=("personid", "nunique"),
         domains=("domain", lambda s: ", ".join(sorted(set(s)))))
    .sort_values("tokens", ascending=False)
)
firm_share = by_firm["tokens"] / by_firm["tokens"].sum()
hhi_f = (firm_share ** 2).sum()
g_f = gini(by_firm["tokens"].values)
firms_for_half = int((by_firm["tokens"].cumsum() <= by_firm["tokens"].sum() / 2).sum()) + 1

print(f"firms: {len(by_firm)}  corporate people: {corp['personid'].nunique()}  "
      f"corporate coverage: {summary_pct['corporate']:.1f}% of all tokens")
print(f"HHI={hhi_f:.3f}  N_eff={1/hhi_f:.1f}  Gini={g_f:.3f}  "
      f"top 1={100 * firm_share.iloc[0]:.1f}%  top 3={100 * firm_share.head(3).sum():.1f}%")
print(f"smallest number of firms holding more than half of the corporate tokens: {firms_for_half}")
print(f"people per firm: median {by_firm['people'].median():.0f}, mean {by_firm['people'].mean():.1f}; "
      f"single-person firms: {(by_firm['people'] == 1).sum()} "
      f"({100 * (by_firm['people'] == 1).mean():.0f}%)")
print()
top_firms = by_firm.head(10).assign(
    pct_of_corporate=(100 * firm_share.head(10)).round(1),
    pct_of_all=(100 * by_firm["tokens"].head(10) / total_tokens).round(2),
)
print(top_firms.to_string())

# %% [markdown]
# ## Comparison with the Linux kernel
#
# **Not computed from this dataset.** The three kernel rows below are cited
# from Costa et al. (VEM 2026) — the paper this affiliation map and method
# come from: corporate coverage from Figure 1; number of firms, effective
# number of firms ("about 13 firms for net, 8 for iio, and 1 for amdgpu") and
# top firm share from the text of §3, which does not give the top firm share
# for amdgpu. Only the git/git row is measured here; it is placed alongside the
# paper's own numbers, from the same method and the same affiliation map, for
# direct comparison.

# %%
comparison_table = pd.DataFrame([
    {"Subsystem": "git/git (this analysis)", "Corporate coverage (%)": round(summary_pct["corporate"], 1),
     "Firms": len(by_firm), "N_eff (firms)": round(1 / hhi_f, 1),
     "Top firm (% of corporate)": round(100 * firm_share.iloc[0], 1), "Source": "this notebook"},
    {"Subsystem": "net",    "Corporate coverage (%)": 59.3, "Firms": 185, "N_eff (firms)": 13,
     "Top firm (% of corporate)": 17.7, "Source": "Costa et al., VEM 2026, Fig. 1 and §3"},
    {"Subsystem": "iio",    "Corporate coverage (%)": 61.8, "Firms": 85, "N_eff (firms)": 8,
     "Top firm (% of corporate)": 30.0, "Source": "Costa et al., VEM 2026, Fig. 1 and §3"},
    {"Subsystem": "amdgpu", "Corporate coverage (%)": 97.9, "Firms": 37, "N_eff (firms)": 1,
     "Top firm (% of corporate)": None, "Source": "Costa et al., VEM 2026, Fig. 1 and §3"},
])
print(comparison_table.to_string(index=False))

# %% [markdown]
# **Reading:** git/git has more firms than any of the three subsystems (236)
# but far fewer people per firm: 81% of its firms have a single author, while
# in the kernel "the median firm contributes only 2 to 3 authors, and roughly
# a third contribute just one" (§3). Its effective number of firms (5.4) lies
# between amdgpu and iio because two firms, Google and Microsoft (which
# includes `github.com`), hold 59.6% of the corporate tokens; the firm-level
# Gini (0.921) is inside the 0.77–0.97 range the paper reports. These
# firm-level numbers describe only the corporate slice: Google and Microsoft
# together hold 12.7% of all the code, and the corporate coverage is 21.4%
# against 59–98% in the kernel.

# %% [markdown]
# ## Summary table

# %%
print("=" * 70)
print("SUMMARY — corporate affiliation coverage, git/git (C and shell files, cregit tokens)")
print("=" * 70)
print(f"\nTotal content tokens: {total_tokens:,}\n")
print(pd.DataFrame({"tokens": summary, "pct_of_total": summary_pct}))
print(f"\nBy-person concentration:  Gini={g_p:.3f}  N_eff={1/hhi_p:.1f}  "
      f"Pony Factor={pony_factor}  ({len(by_person):,} people)")
print(f"By-domain concentration:  Gini={g_d:.3f}  N_eff={1/hhi_d:.1f}  ({len(by_domain):,} domains)")
print(f"By-firm concentration (corporate tokens only):  Gini={g_f:.3f}  N_eff={1/hhi_f:.1f}  "
      f"top firm={100 * firm_share.iloc[0]:.1f}%  ({len(by_firm):,} firms)")
print(f"Pony Factor people: {100 * group_split.loc['corporate', 'Pony Factor people'] / group_split['Pony Factor people'].sum():.1f}% "
      f"of their tokens corporate (everyone else: "
      f"{100 * group_split.loc['corporate', 'everyone else'] / group_split['everyone else'].sum():.1f}%)")
print(f"\nHidden-company upper bound: corporate could rise from "
      f"{summary_pct['corporate']:.1f}% to "
      f"{summary_pct['corporate'] + summary_pct.get('unknown', 0):.1f}% "
      f"even if EVERY unknown domain were a company.")
