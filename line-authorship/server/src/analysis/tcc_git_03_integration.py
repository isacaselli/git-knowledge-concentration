"""
TCC — In-depth analysis of Git | Block 3
Concentration of AUTHORSHIP vs. concentration of INTEGRATION.

Methodological motivation:
The Pony Factor is computed over `git blame`, which attributes each surviving line to
whoever wrote it (the *author*). That metric is blind to the gatekeeper role. In Git's
governance model — patches sent by e-mail and applied by a maintainer — whoever applies
the patch is recorded as *committer*, not as *author*.

In other words: all the previous analysis measures one axis of concentration (who
writes) and is structurally unable to measure the other (who decides what gets in).
This block measures the second axis, using none of the blame data — it goes straight
to the commit history.

Identities: a person is the mailmapped NAME (%aN / %cN), lowercased, the same rule as
tcc_git_04_trailers.py. Even after .mailmap, some people commit with several addresses
(Junio C Hamano and Jiang Xin with 2 committer addresses, Daniel Santos with 3), so the
name+address pair would split one person in two.

Dates, all in UTC: what describes writing (authorship) uses the author date; what
describes applying (integration) uses the committer date. "Wrote before applying"
compares the author dates of a person's own commits with the committer date of the
first commit that person applied.

This is NOT part of cr_rep_pack; it is an extension.

Runs locally against a clone of git/git at 18e66859:
GIT_REPO=<path to the clone> python3 tcc_git_03_integration.py
"""
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

REPO = os.environ.get("GIT_REPO", "/repo")


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args],
                          capture_output=True, text=True, errors="replace").stdout


def share(counter, total, n=10):
    acc = 0
    for i, (k, v) in enumerate(counter.most_common(n), 1):
        acc += v
        print(f"  {i:2d}. {100*v/total:6.2f}%  (cum {100*acc/total:6.2f}%)  {k[:56]}")


def pony(counter):
    """Same rule as prepare_tf_viz.py: smallest number of people for >50%."""
    tot = sum(counter.values())
    acc = pf = 0
    for _, v in counter.most_common():
        acc += v
        pf += 1
        if acc / tot > 0.5:
            return pf
    return pf


def hhi(counter):
    """Herfindahl-Hirschman Index: sum of squared shares (Costa et al., VEM 2026, eq. 1)."""
    tot = sum(counter.values())
    return sum((v / tot) ** 2 for v in counter.values())


def utc(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc)


# one record per commit: author, committer, author time, committer time, is merge
commits = []
for line in git("log", "--format=%aN%x1f%cN%x1f%at%x1f%ct%x1f%P").split("\n"):
    if not line:
        continue
    a, c, at, ct, parents = line.split("\x1f")
    commits.append((a.lower(), c.lower(), utc(at), utc(ct), len(parents.split()) > 1))

authors = Counter(a for a, _, _, _, _ in commits)
committers = Counter(c for _, c, _, _, _ in commits)
ta, tc = sum(authors.values()), sum(committers.values())

print("=" * 74)
print("1. WHO WRITES vs. WHO INTEGRATES (all commits in the history)")
print("=" * 74)
print(f"commits: {ta:,}")
print(f"distinct authors:     {len(authors):,}")
print(f"distinct committers:  {len(committers):,}")

addresses = defaultdict(set)
for line in git("log", "--format=%aN%x1f%aE%x1f%cN%x1f%cE").split("\n"):
    if line:
        an, ae, cn, ce = line.lower().split("\x1f")
        addresses[an].add(ae)
        addresses[cn].add(ce)
multi = sorted((len(v), k) for k, v in addresses.items() if len(v) > 1)
print(f"names (authors or committers) with more than one address after .mailmap: "
      f"{len(multi)} of {len(addresses):,} (most: {multi[-1][1]}, {multi[-1][0]})")

print(f"\n--- TOP 10 AUTHORS (who wrote the patch) ---")
share(authors, ta)
print(f"\nAuthorship Pony Factor (by commits): {pony(authors)}")

print(f"\n--- TOP 10 COMMITTERS (who applied the patch) ---")
share(committers, tc)
print(f"\nIntegration Pony Factor: {pony(committers)}")

print("\n" + "=" * 74)
print("2. EVOLUTION OF INTEGRATION CONCENTRATION OVER TIME")
print("=" * 74)
print("Integration columns by committer date, authorship columns by author date (UTC).\n")
print(f"{'year':>6} {'applied':>9} {'committers':>11} {'top committer':>14} "
      f"{'integr. PF':>11} {'written':>9} {'authors':>8} {'author. PF':>11}")
print("-" * 86)

applied_in, written_in = defaultdict(Counter), defaultdict(Counter)
for a, c, at, ct, _ in commits:
    applied_in[ct.year][c] += 1
    written_in[at.year][a] += 1

for y in sorted(set(applied_in) | set(written_in)):
    cc, ac = applied_in[y], written_in[y]
    top_c = cc.most_common(1)[0][1] if cc else 0
    print(f"{y:>6} {sum(cc.values()):>9,} {len(cc):>11,} "
          f"{100*top_c/max(sum(cc.values()), 1):>13.1f}% {pony(cc) if cc else 0:>11} "
          f"{sum(ac.values()):>9,} {len(ac):>8,} {pony(ac) if ac else 0:>11}")

print("\n" + "=" * 74)
print("3. HOW MANY COMMITS DID THE MAIN MAINTAINER WRITE vs. APPLY?")
print("=" * 74)
top_committer = committers.most_common(1)[0][0]
n_auth = authors.get(top_committer, 0)
n_comm = committers[top_committer]
print(f"\n{top_committer}")
print(f"  as AUTHOR:     {n_auth:>7,} commits ({100*n_auth/ta:5.2f}% of the total)")
print(f"  as COMMITTER:  {n_comm:>7,} commits ({100*n_comm/tc:5.2f}% of the total)")
print(f"  integration/authorship ratio: {n_comm/max(n_auth,1):.1f}x")

print("\n" + "=" * 74)
print("4. HHI AND EFFECTIVE NUMBER OF HOLDERS (N_eff = 1/HHI) PER AXIS")
print("=" * 74)
authors_no_merges = Counter(a for a, _, _, _, merge in commits if not merge)
print(f"\n{'axis':36s} {'HHI':>8s} {'N_eff':>8s}")
for label, counter in [("authorship, commits with merges", authors),
                       ("authorship, commits without merges", authors_no_merges),
                       ("integration, committers", committers)]:
    h = hhi(counter)
    print(f"{label:36s} {h:8.4f} {1 / h:8.2f}")
print("(authorship by blame lines: tcc_git_01_inequality.py)")

print("\n" + "=" * 74)
print("5. TWO SEPARATE ROLES: WRITTEN BY ONE PERSON, APPLIED BY ANOTHER")
print("=" * 74)
cross = sum(1 for a, c, _, _, _ in commits if a != c)
print(f"\nwritten by one person, applied by another: {cross:,} of {ta:,} ({100*cross/ta:.1f}%)")
print(f"committers who applied >= 100 commits: {sum(1 for v in committers.values() if v >= 100)}")
print(f"committers who applied exactly 1:      {sum(1 for v in committers.values() if v == 1)}")

print("\n" + "=" * 74)
print("6. DID COMMITTERS WRITE COMMITS BEFORE APPLYING THE FIRST ONE?")
print("=" * 74)
first_applied = {}
for _, c, _, ct, _ in commits:
    if c not in first_applied or ct < first_applied[c]:
        first_applied[c] = ct
prior = Counter(a for a, _, at, _, _ in commits if a in first_applied and at < first_applied[a])
n_prior = [prior.get(c, 0) for c in first_applied]
wrote = [n for n in n_prior if n > 0]
print(f"\ncommitters who wrote at least one commit before applying the first: "
      f"{len(wrote)} of {len(first_applied)}")
print(f"median commits written before, among them: {median(wrote):g}")

print("\n" + "=" * 74)
print("7. DOMINANT COMMITTER PER MONTH (committer date, UTC)")
print("=" * 74)
by_month = defaultdict(Counter)
for _, c, _, ct, _ in commits:
    by_month[(ct.year, ct.month)][c] += 1
dominant = {m: cnt.most_common(1)[0] for m, cnt in by_month.items()}
top_months = sum(1 for m, (who, _) in dominant.items() if who == top_committer)
print(f"\nmonths in the history: {len(by_month)}")
print(f"months with {top_committer} as dominant committer: {top_months}")
print("other months:")
for (y, m), (who, n) in sorted(dominant.items()):
    if who != top_committer:
        print(f"  {y}-{m:02d}  {who:24s} {100*n/sum(by_month[(y, m)].values()):5.1f}%")
