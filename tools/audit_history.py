"""Inspect all objects reachable from outgoing commits. Print only IDs and categories."""
import re
import subprocess
import sys
import time

PRIVATE = re.compile(rb"(?i)(?:^|/)(?:\.env(?:\..*)?|\.aws|\.ssh|\.ollama|\.codex|secrets?(\..*)?|"
                     rb"credentials?(\..*)?|captures|runs|menu_hints|page_hints|category_hints|snapshots|recordings|screenshots|rollback|weights|models|"
                     rb".+\.(?:pdf|mp4|xlsx|pem|key|pfx|p12|gguf|safetensors|vhdx|jsonl|log|sqlite3?|exe|dll|zip|whl|pyc))$")
CREDENTIAL = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
                        rb"\b(?:gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{50,}|"
                        rb"sk-(?:proj-)?[A-Za-z0-9_-]{32,}|AKIA[A-Z0-9]{16})\b|"
                        rb"https?://[^\s/:@]+:[^\s/@]+@|(?i:[A-Z]:\\Users\\[^\\\s]+\\)")
LIMIT = 8 * 1024 * 1024


def issues(kind, data):
    if kind == b"tree":
        offset = 0
        while offset < len(data):
            entry = data.index(b"\0", offset)
            mode, name = data[offset:entry].split(b" ", 1)
            if PRIVATE.search(name) or mode in (b"120000", b"160000"):
                yield "sensitive path or link"
            offset = entry + 21  # SHA-1 object ID after the NUL
    elif CREDENTIAL.search(data):
        yield "possible credential or local path"


def audit(commits):
    if not commits or any(not re.fullmatch("[0-9a-f]{40}", c) for c in commits):
        raise SystemExit("Expected full SHA-1 commit IDs")
    start = time.perf_counter()
    objects = subprocess.check_output(["git", "--no-replace-objects", "rev-list", "--objects",
                                       "--no-object-names", *commits]).splitlines()
    failed = False
    with subprocess.Popen(["git", "--no-replace-objects", "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        try:
            for oid in objects:
                git.stdin.write(oid+b"\n")
                git.stdin.flush()
                key, kind, length = git.stdout.readline().split()
                size = int(length)
                if key != oid or size > LIMIT:
                    raise SystemExit(f"Unexpected or oversized object {oid[:12].decode()}")
                data = git.stdout.read(size)
                if len(data) != size or git.stdout.read(1) != b"\n":
                    raise SystemExit("Incomplete object")
                for reason in issues(kind, data):
                    print(oid[:12].decode(), reason)
                    failed = True
        finally:
            git.stdin.close()
        if git.wait():
            raise SystemExit("Could not inspect history")
    print(f"Inspected {len(objects)} Git objects in {time.perf_counter()-start:.2f}s")
    if failed:
        raise SystemExit("Review flagged objects before pushing.")


if __name__ == "__main__":
    audit(sys.argv[1:] or [subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()])
