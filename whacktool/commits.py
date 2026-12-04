"""Inspect the Git index and suggest a commit message without external services."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import PREFIXES


def git(*args: str, binary: bool = False) -> str | bytes:
    result = subprocess.run(
        ["git", *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return result.stdout if binary else result.stdout.decode("utf-8", "replace")


def staged_changes() -> tuple[list[str], str, str]:
    names = git("diff", "--cached", "--name-only", "-z", binary=True)
    paths = [os.fsdecode(part) for part in names.split(b"\0") if part]
    raw_diff = git("diff", "--cached", "--no-ext-diff", "--binary", binary=True)
    digest = hashlib.sha256(raw_diff).hexdigest()
    # The limit keeps large staged binaries from overwhelming classification.
    diff = raw_diff[:200_000].decode("utf-8", "replace")
    return paths, diff, digest


def classify(paths: list[str], diff: str) -> tuple[str, list[str]]:
    scores = {name: 0 for name in PREFIXES}
    for path in paths:
        p = path.lower().replace("\\", "/")
        suffix = Path(p).suffix
        if suffix in {".md", ".rst", ".adoc"} or p.startswith("docs/"):
            scores["scribble"] += 6
        if re.search(r"(^|/)(test[s]?|spec[s]?|__tests__)(/|$)", p) or re.search(r"test_|_test\.|\.spec\.", p):
            scores["checkpoint"] += 7
        if suffix in {".css", ".scss", ".sass", ".less"} or p.startswith(("ui/", "styles/")):
            scores["polish"] += 6
        if any(token in p for token in ("model", "dataset", "training", "inference", "embedding", "prompt")):
            scores["brainwave"] += 5
        if any(token in p for token in ("bench", "perf", "cache", "optim")):
            scores["tune"] += 5
        if any(token in p for token in ("prototype", "experiment", "spike", "notebook")) or suffix == ".ipynb":
            scores["experiment"] += 5
        if any(token in p for token in ("architecture", "migration", "schema")):
            scores["blueprint"] += 4
        if suffix in {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java"}:
            scores["newworld"] += 2

    added = "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
    removed = "\n".join(line[1:] for line in diff.splitlines() if line.startswith("-") and not line.startswith("---"))
    haystack = (added + "\n" + removed).lower()
    patterns = {
        "unbreak": r"\b(fix(?:ed|es)?|bug|regression|exception|error handling|timeout)\b",
        "polish": r"\b(layout|color|spacing|responsive|accessibility|style)\b",
        "brainwave": r"\b(model|train(?:ing)?|predict(?:ion)?|inference|llm|embedding|neural)\b",
        "experiment": r"\b(experiment|prototype|proof.of.concept|hypothesis)\b",
        "blueprint": r"\b(refactor|architecture|extract|restructure|migration)\b",
        "tune": r"\b(performance|latency|throughput|cache|optimi[sz])\b",
        "checkpoint": r"\b(assert|pytest|unittest|describe\(|it\(|test case)\b",
    }
    for category, pattern in patterns.items():
        if re.search(pattern, haystack):
            scores[category] += 3
    if diff.count("new file mode"):
        scores["newworld"] += min(4, diff.count("new file mode") * 2)
    if diff.count("deleted file mode") or (removed and not added):
        scores["blueprint"] += 2
    ranked = sorted(scores, key=lambda name: (-scores[name], list(PREFIXES).index(name)))
    top = scores[ranked[0]]
    close = [name for name in ranked if top > 0 and scores[name] >= max(1, top - 3)]
    return ranked[0] if top else "newworld", close


def describe(paths: list[str], category: str, diff: str = "") -> str:
    if not paths:
        return "update repository"
    stems = [Path(p).stem.replace("_", " ").replace("-", " ") for p in paths]
    symbols = re.findall(r"^\+\s*(?:(?:async\s+)?def|class|(?:export\s+)?(?:async\s+)?function)\s+([A-Za-z_][A-Za-z_0-9]*)", diff, re.MULTILINE)
    if symbols and category in {"newworld", "unbreak", "brainwave", "blueprint", "tune", "experiment"}:
        target = symbols[0].replace("_", " ")
    elif len(paths) == 1:
        target = stems[0]
    else:
        parents = {str(Path(p).parent).replace("\\", "/") for p in paths}
        target = next(iter(parents)).replace("/", " ") if len(parents) == 1 and "." not in parents else f"{len(paths)} files"
    verbs = {
        "newworld": "add", "unbreak": "fix", "polish": "improve", "brainwave": "implement",
        "experiment": "prototype", "blueprint": "refactor", "scribble": "update",
        "tune": "optimize", "checkpoint": "test",
    }
    return f"{verbs[category]} {target}".strip()


def state_path() -> Path:
    return Path(git("rev-parse", "--git-path", "whacktool-suggestion.json").strip())


def pre_commit() -> int:
    paths, diff, digest = staged_changes()
    if not paths:
        print("No staged changes to classify.", file=sys.stderr)
        return 1
    category, close = classify(paths, diff)
    description = describe(paths, category, diff)
    if sys.stdin.isatty() and sys.stderr.isatty():
        print(f"Suggested: {category}: {description}", file=sys.stderr)
        if len(close) > 1:
            print("Possible categories: " + ", ".join(close), file=sys.stderr)
        choice = input("Category [Enter to accept]: ").strip().lower()
        if choice:
            if choice not in PREFIXES:
                print("Unknown category; commit cancelled.", file=sys.stderr)
                return 1
            category = choice
            description = describe(paths, category, diff)
        choice = input("Description [Enter to accept]: ").strip()
        if choice:
            description = choice
        if input(f"Use '{category}: {description}'? [Y/n] ").strip().lower() not in {"", "y", "yes"}:
            print("Commit cancelled; retry after reviewing changes.", file=sys.stderr)
            return 1
    else:
        print(f"Suggested commit: {category}: {description}", file=sys.stderr)
        if len(close) > 1:
            print("Also plausible: " + ", ".join(close[1:]), file=sys.stderr)
    state = state_path()
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({"digest": digest, "message": f"{category}: {description}"}), encoding="utf-8")
    return 0


def prepare_commit_msg(message_file: str, source: str = "") -> int:
    if source and source != "template":  # Explicit -m, merge, squash and amend messages are developer authored.
        return 0
    path = Path(message_file)
    current = path.read_text(encoding="utf-8-sig")
    if any(line.strip() and not line.lstrip().startswith("#") for line in current.splitlines()):
        return 0
    state = state_path()
    if not state.exists():
        return 0
    try:
        saved = json.loads(state.read_text(encoding="utf-8"))
        _, _, digest = staged_changes()
        if saved.get("digest") == digest:
            path.write_text(saved["message"] + "\n\n" + current, encoding="utf-8")
    except (OSError, ValueError, KeyError):
        pass
    return 0


def commit_msg(message_file: str) -> int:
    content = Path(message_file).read_text(encoding="utf-8-sig")
    first = next((line.strip() for line in content.splitlines() if line.strip() and not line.startswith("#")), "")
    if re.match(r"^(Merge |Revert |fixup! |squash! )", first):
        return 0
    if re.fullmatch(r"(" + "|".join(PREFIXES) + r"): .{3,}", first):
        return 0
    print("Commit subject must be '<prefix>: <description>'.", file=sys.stderr)
    print("Prefixes: " + ", ".join(PREFIXES), file=sys.stderr)
    return 1
