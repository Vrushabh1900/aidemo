"""Command line interface for hooks and README generation."""

import argparse
from pathlib import Path
import sys

from . import PREFIXES
from .commits import commit_msg, pre_commit, prepare_commit_msg
from .readme import update


def main() -> int:
    parser = argparse.ArgumentParser(prog="whacktool")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("pre-commit")
    prepare = sub.add_parser("prepare-commit-msg")
    prepare.add_argument("message_file")
    prepare.add_argument("source", nargs="?", default="")
    commit = sub.add_parser("commit-msg")
    commit.add_argument("message_file")
    readme = sub.add_parser("readme")
    readme.add_argument("--root", type=Path, default=Path("."))
    readme.add_argument("--gemini", action="store_true", help="Use GEMINI_API_KEY to generate the README section")
    sub.add_parser("install-hooks")
    args = parser.parse_args()
    if args.command == "pre-commit":
        return pre_commit()
    if args.command == "prepare-commit-msg":
        return prepare_commit_msg(args.message_file, args.source)
    if args.command == "commit-msg":
        return commit_msg(args.message_file)
    if args.command == "readme":
        root = args.root.resolve()
        if args.gemini:
            from .gemini import generate
            content = generate(root)
        else:
            content = None
        print("README updated" if update(root, content) else "README unchanged")
        return 0
    if args.command == "install-hooks":
        from .install import install
        install()
        print("Installed Git hooks. Prefixes: " + ", ".join(PREFIXES))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
