#!/usr/bin/env python3
"""Simple helper to stage files, commit with message, and push to current branch.

Usage:
    python3 scripts/git_commit_push.py "commit message" [files...]
If no files provided, stages all tracked changes (".").
"""
import os
import subprocess
import sys


def run(cmd: list[str]):
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    if len(sys.argv) < 2:
        print("Usage: git_commit_push.py 'commit message' [files...]")
        sys.exit(1)

    message = sys.argv[1]
    files = sys.argv[2:] or ["."]

    run(["git", "add", *files])
    run(["git", "status"])
    run(["git", "commit", "-m", message])
    run(["git", "push"])


if __name__ == "__main__":
    main()
