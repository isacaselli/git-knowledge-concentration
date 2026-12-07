"""
TCC — In-depth analysis of Git | Block 4
The third population: who reviews, acks, helps and mentors (commit trailers).

Methodological motivation:
Block 3 separates who writes (author) from who applies (committer). Neither field
records who reviewed or mentored a patch. Git's workflow records that in trailer lines
at the end of the commit message ("Reviewed-by: Name <email>"). This block measures that
population with the same tools used for the other two axes.

Identities: trailer values are passed through the repository's .mailmap
(`git check-mailmap`), the same normalization that %aN applies to authors and
committers. Even after it, the same person appears with several addresses (447
reviewed/acked/helped/mentored contacts include 4 for Taylor Blau, 2 for Jeff King),
so a person here is the mailmapped NAME, lowercased, for trailers, authors and
committers alike, the same rule as tcc_git_03_integration.py. Values without an e-mail
address are counted apart.

Trailers are parsed by git itself (%(trailers:only,unfold)), over non-merge commits.

Dates: trailers and mentoring describe the written patch, so they use the author date,
in UTC, as tcc_git_03_integration.py does for authorship.

This is NOT part of cr_rep_pack; it is an extension.

Runs locally against a clone of git/git at 18e66859:
GIT_REPO=<path to the clone> python3 tcc_git_04_trailers.py
"""
import os
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

REPO = os.environ.get("GIT_REPO", "/repo")
ROLES = ["reviewed-by", "acked-by", "helped-by", "mentored-by",
         "reported-by", "suggested-by", "tested-by"]
CONTACT = re.compile(r"^(.*?)\s*<([^<>]+)>")


def git(*args, stdin=None):
    return subprocess.run(["git", "-C", REPO, *args], input=stdin,
                          capture_output=True, text=True, errors="replace").stdout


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


# --- read the history -------------------------------------------------------
fmt = "%H%x1f%aN%x1f%cN%x1f%at%x1f%(trailers:only,unfold)"
raw = git("log", "--no-merges", "-z", f"--format={fmt}")
commits = []
for rec in raw.split("\0"):
    if not rec.strip():
        continue
    sha, author, committer, ts, trailers = rec.strip("\n").split("\x1f")
    year = datetime.fromtimestamp(int(ts), timezone.utc).year
    pairs = []
    for line in trailers.split("\n"):
        if ":" in line:
            key, value = line.split(":", 1)
            pairs.append((key.strip().lower(), value.strip()))
    commits.append({"author": author.lower(), "committer": committer.lower(),
                    "ts": int(ts), "year": year, "trailers": pairs})

# normalize every trailer contact through .mailmap, in one call
contacts = sorted({f"{m.group(1)} <{m.group(2)}>"
                   for c in commits for k, v in c["trailers"] if k in ROLES
                   for m in [CONTACT.match(v)] if m})
mapped = git("check-mailmap", "--stdin", stdin="\n".join(contacts) + "\n").split("\n")
mailmap = dict(zip(contacts, (m.lower().split(" <")[0] for m in mapped)))


def person(value):
    m = CONTACT.match(value)
    return mailmap[f"{m.group(1)} <{m.group(2)}>"] if m else None


# --- 1. counts ----------------------------------------------------------------
print("=" * 74)
print("1. TRAILERS IN NON-MERGE COMMITS")
print("=" * 74)
n = len(commits)
print(f"non-merge commits: {n:,}\n")
print(f"{'trailer':16s} {'occurrences':>12s} {'commits':>9s} {'% commits':>10s} "
      f"{'no e-mail':>10s}")
by_role = {}
for role in ["signed-off-by"] + ROLES:
    occ = sum(1 for c in commits for k, _ in c["trailers"] if k == role)
    with_role = sum(1 for c in commits if any(k == role for k, _ in c["trailers"]))
    no_mail = sum(1 for c in commits for k, v in c["trailers"]
                  if k == role and not CONTACT.match(v))
    print(f"{role:16s} {occ:>12,} {with_role:>9,} {100 * with_role / n:>9.2f}% "
          f"{no_mail:>10,}")
    if role in ROLES:
        by_role[role] = Counter(person(v) for c in commits for k, v in c["trailers"]
                                if k == role and person(v))

# --- 2. concentration per role ---------------------------------------------------
print("\n" + "=" * 74)
print("2. CONCENTRATION OF EACH POPULATION (one count per trailer occurrence)")
print("=" * 74)
print(f"\n{'trailer':16s} {'people':>7s} {'PF':>4s} {'HHI':>8s} {'N_eff':>7s}  top 3")
for role, cnt in by_role.items():
    tot = sum(cnt.values())
    top = ", ".join(f"{p} {100 * v / tot:.1f}%"
                    for p, v in cnt.most_common(3))
    print(f"{role:16s} {len(cnt):>7,} {pony(cnt):>4} {hhi(cnt):8.4f} "
          f"{1 / hhi(cnt):7.2f}  {top}")

# --- 3. overlap with authors and committers ------------------------------------------
print("\n" + "=" * 74)
print("3. OVERLAP WITH THE AUTHOR AND COMMITTER POPULATIONS")
print("=" * 74)
print("Authors and committers over all commits, with merges, identified by name.\n")
authors = set(l for l in git("log", "--format=%aN").lower().split("\n") if l)
committers = set(l for l in git("log", "--format=%cN").lower().split("\n") if l)
print(f"authors: {len(authors):,} names | committers: {len(committers):,} names\n")
print(f"{'trailer':16s} {'people':>7s} {'also author':>12s} {'never author':>13s} "
      f"{'also committer':>15s}")
for role, cnt in by_role.items():
    p = set(cnt)
    print(f"{role:16s} {len(p):>7,} {len(p & authors):>12,} {len(p - authors):>13,} "
          f"{len(p & committers):>15,}")
self_rev = sum(1 for c in commits for k, v in c["trailers"]
               if k == "reviewed-by" and person(v) == c["author"])
print(f"\nreviewed-by naming the commit's own author: {self_rev:,}")

# --- 4. evolution over time --------------------------------------------------------
print("\n" + "=" * 74)
print("4. SHARE OF NON-MERGE COMMITS WITH EACH TRAILER, PER YEAR (author date, UTC)")
print("=" * 74)
print(f"\n{'year':>6} {'commits':>8} {'reviewed':>9} {'acked':>7} {'rev|ack':>8} "
      f"{'helped':>7} {'mentored':>9} {'reviewers':>10}")
years = defaultdict(list)
for c in commits:
    years[c["year"]].append(c)
for y in sorted(years):
    cs = years[y]

    def share(*roles):
        return 100 * sum(1 for c in cs if any(k in roles for k, _ in c["trailers"])) / len(cs)

    revs = {person(v) for c in cs for k, v in c["trailers"]
            if k == "reviewed-by" and person(v)}
    print(f"{y:>6} {len(cs):>8,} {share('reviewed-by'):>8.1f}% {share('acked-by'):>6.1f}% "
          f"{share('reviewed-by', 'acked-by'):>7.1f}% {share('helped-by'):>6.1f}% "
          f"{share('mentored-by'):>8.1f}% {len(revs):>10,}")

# --- 5. mentoring -----------------------------------------------------------------
print("\n" + "=" * 74)
print("5. MENTORED-BY: WHO IS MENTORED AND DO THEY STAY?")
print("=" * 74)
mentored = [c for c in commits if any(k == "mentored-by" for k, _ in c["trailers"])]
mentees = defaultdict(list)
for c in mentored:
    mentees[c["author"]].append(c["ts"])
own = defaultdict(list)
for c in commits:
    own[c["author"]].append(c["ts"])
total = [len(own[m]) for m in mentees]
after = [sum(1 for t in own[m] if t > max(ts)) for m, ts in mentees.items()]
print(f"\nmentored commits: {len(mentored):,}")
print(f"mentees (distinct authors of mentored commits): {len(mentees):,}")
print(f"mentors (distinct people in Mentored-by): {len(by_role['mentored-by']):,}")
print(f"non-merge commits per mentee: median {median(total):.0f}, "
      f"max {max(total):,}")
print(f"mentees with at least one commit after their last mentored commit: "
      f"{sum(1 for a in after if a > 0):,} of {len(mentees):,}")
print(f"mentees with 10+ commits after their last mentored commit: "
      f"{sum(1 for a in after if a >= 10):,} of {len(mentees):,}")
# Mentees mentored recently have had little time to commit again before the pinned
# commit (2026-08-15), so continuation is also measured only for those whose last
# mentored commit is before 2025-01-01 UTC.
old = [a for (m, ts), a in zip(mentees.items(), after)
       if max(ts) < 1735689600]
print(f"same, only mentees whose last mentored commit is before 2025: "
      f"{sum(1 for a in old if a > 0):,} and {sum(1 for a in old if a >= 10):,} "
      f"of {len(old):,}")
print(f"mentored commits per year: "
      + ", ".join(f"{y} {v}" for y, v in sorted(Counter(c['year'] for c in mentored).items())))
