#!/usr/bin/env python3
"""Check that the shell tokenizer rebuilds every .sh file of git/git at the pinned commit.

Every .sh file is tokenized with --strings=single, the mode of the shell dataset, and
sh_tokenizer.check verifies the token stream: the token values, whitespace aside, are the
source text, and the begin/end markers are balanced.

Results go to stdout and to corpus_check.json next to this script; the exit status is 1
when a file fails.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
BARE = WORKSPACE / "git-pinned.git"
TOKENIZER_DIR = WORKSPACE / "cregit" / "tokenize" / "shTokenizer"
PIN = "18e66859d87fb4b76599f73460b54f0848c76b16"
RESULTS = HERE / "corpus_check.json"

sys.path.insert(0, str(TOKENIZER_DIR))
import sh_tokenizer  # noqa: E402


def git(*args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(["git", f"--git-dir={BARE}", *args], input=stdin,
                          capture_output=True, check=True).stdout


def sh_files() -> dict[str, bytes]:
    entries = []
    for record in git("ls-tree", "-r", "-z", PIN).split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        mode, _, sha = meta.decode().split()
        if mode in ("100644", "100755") and path.endswith(b".sh"):
            entries.append((sha, path.decode("utf-8", errors="surrogateescape")))
    out = git("cat-file", "--batch", stdin="".join(sha + "\n" for sha, _ in entries).encode())
    content, pos = {}, 0
    for _, path in entries:
        header_end = out.index(b"\n", pos)
        size = int(out[pos:header_end].split()[2])
        content[path] = out[header_end + 1:header_end + 1 + size]
        pos = header_end + 1 + size + 1
    return dict(sorted(content.items()))


def failure(src: bytes) -> str | None:
    try:
        records = list(sh_tokenizer.Tokenizer(src, True).run().sorted_records())
    except Exception as exc:  # noqa: BLE001
        return f"internal error: {type(exc).__name__}: {exc}"
    return sh_tokenizer.check(src, records)


def main() -> int:
    files = sh_files()
    failures = [{"path": path, "reason": reason}
                for path, src in files.items() if (reason := failure(src)) is not None]
    results = {"pin": PIN, "strings": "single", "files": len(files), "failures": failures}
    RESULTS.write_text(json.dumps(results, indent=1) + "\n")
    print(json.dumps(results, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
