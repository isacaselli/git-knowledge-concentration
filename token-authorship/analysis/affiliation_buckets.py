"""Domain -> affiliation bucket, used by the notebook.

The map is the union of two files with the same columns (domain, company, kind, source):
  data/affiliation.csv                  gitdm-derived map used in Costa et al. (VEM 2026)
  data/affiliation_git_additions.csv    domains verified for git/git
A domain absent from both is 'unknown'.
"""
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
AFFIL_CSV = DATA_DIR / "affiliation.csv"
ADDITIONS_CSV = DATA_DIR / "affiliation_git_additions.csv"

BUCKET_BY_KIND = {
    "company": "corporate",
    "consultancy": "corporate",
    "academic": "corporate",
    "free_provider": "provider",
    "independent": "independent",
}
BUCKETS = ["corporate", "provider", "independent", "unknown"]

COLOR = {
    "corporate": "#2a78d6",    # blue
    "provider": "#eb6834",     # orange
    "independent": "#1baf7a",  # aqua
    "unknown": "#4a3aa7",      # violet
}
LABEL_EN = {
    "corporate": "Corporate (company, consultancy, academic)",
    "provider": "Free mail provider / ISP",
    "independent": "Independent (personal or project domain)",
    "unknown": "Unknown (not in the map)",
}
LABEL_PT = {
    "corporate": "Corporativo (empresa, consultoria, academia)",
    "provider": "Provedor de e-mail / ISP",
    "independent": "Independente (domínio pessoal ou de projeto)",
    "unknown": "Desconhecido (fora do mapa)",
}


def _read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["domain"] = df["domain"].str.strip().str.lower()
    return df.dropna(subset=["domain"]).drop_duplicates(subset=["domain"], keep="first")


def load_affiliation_map() -> pd.DataFrame:
    """Return the combined map with an 'origin' column (gitdm or git_review)."""
    base = _read(AFFIL_CSV).assign(origin="gitdm")
    additions = _read(ADDITIONS_CSV).assign(origin="git_review")
    overlap = set(base["domain"]) & set(additions["domain"])
    assert not overlap, f"domains in both maps: {sorted(overlap)}"
    combined = pd.concat([base, additions], ignore_index=True)
    unknown_kinds = set(combined["kind"]) - set(BUCKET_BY_KIND)
    assert not unknown_kinds, f"unexpected kind values: {unknown_kinds}"
    return combined


def classify(domain: str, amap: dict) -> str:
    """amap: domain -> kind."""
    kind = amap.get(domain)
    return BUCKET_BY_KIND[kind] if kind else "unknown"
