"""Install repository-local Git hooks using the active Python interpreter."""

from pathlib import Path
import shlex
import subprocess
import sys


def install() -> None:
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()).resolve()
    hook_dir = Path(subprocess.check_output(["git", "rev-parse", "--git-path", "hooks"], text=True).strip()).resolve()
    hook_dir.mkdir(parents=True, exist_ok=True)
    existing = [hook_dir / name for name in ("pre-commit", "prepare-commit-msg", "commit-msg") if (hook_dir / name).exists()]
    if existing:
        raise RuntimeError("Existing hooks found; integrate whacktool manually to avoid overwriting: " + ", ".join(map(str, existing)))
    for name in ("pre-commit", "prepare-commit-msg", "commit-msg"):
        path = hook_dir / name
        script = f'''#!/bin/sh
cd {shlex.quote(str(root))} || exit 1
{shlex.quote(sys.executable)} -m whacktool {name} "$@"
'''
        path.write_text(script, encoding="utf-8", newline="\n")
        path.chmod(path.stat().st_mode | 0o111)
