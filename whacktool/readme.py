"""Generate a repository-specific README section while preserving authored content."""

from __future__ import annotations

from pathlib import Path
import json
import re

START = "<!-- whacktool:start -->"
END = "<!-- whacktool:end -->"
IGNORE = {".git", ".venv", "venv", "node_modules", "dist", "build", "__pycache__", ".next"}
SUFFIXES = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".ipynb": "Jupyter notebooks"}


def inventory(root: Path) -> list[Path]:
    found = []
    for path in root.rglob("*"):
        if any(part in IGNORE or (part.startswith(".") and part != ".github") for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            found.append(path.relative_to(root))
        if len(found) >= 600:
            break
    return sorted(found, key=lambda p: p.as_posix().lower())


def statement(root: Path) -> str:
    for name in ("problem-statement.md", "problem_statement.md", "implementation.md", "implementatiom.md", "PROJECT.md"):
        path = root / name
        if path.is_file():
            return path.read_text(encoding="utf-8-sig", errors="replace")[:30_000]
    return ""


def project_title(root: Path, source: str) -> str:
    headings = re.findall(r"^#{1,2}\s+(.+)$", source, re.MULTILINE)
    for heading in headings:
        clean = heading.strip(" *#")
        if clean.lower() not in {"problem statement", "ai project idea", "overview"}:
            return clean
    return root.name.replace("-", " ").replace("_", " ").title()


def purpose(source: str) -> str:
    match = re.search(r"^#+\s*Problem Statement\s*$([\s\S]*?)(?=^#+\s|\Z)", source, re.I | re.M)
    chunk = match.group(1) if match else source
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", chunk)]
    for item in paragraphs:
        if item and not item.startswith(("#", "|", "*", "-")) and len(item) > 35:
            return item[:500]
    return "Project details are described in the repository files."


def category(source: str, files: list[Path]) -> str:
    names = " ".join(p.as_posix().lower() for p in files)
    s = source.lower()
    scores = {
        "AI/ML project": sum(t in s or t in names for t in ("model", "dataset", "machine learning", "prediction", "training")),
        "Fintech project": sum(t in s or t in names for t in ("fintech", "payment", "transaction", "banking", "finance")),
        "Web application": sum(t in s or t in names for t in ("web application", "dashboard", "frontend", "website", "react")),
        "Developer tool": sum(t in s or t in names for t in ("developer", "cli", "hook", "github action", "repository")),
    }
    if "pre-commit hook" in s or "commit classification" in s or "github action" in s:
        scores["Developer tool"] += 3
    return max(scores, key=scores.get) if max(scores.values()) else "Software project"


def technologies(root: Path, files: list[Path]) -> list[str]:
    tech = {SUFFIXES[p.suffix.lower()] for p in files if p.suffix.lower() in SUFFIXES}
    names = {p.as_posix().lower() for p in files}
    if any(n.startswith(".github/workflows/") for n in names):
        tech.add("GitHub Actions")
    if "dockerfile" in names:
        tech.add("Docker")
    manifest = root / "package.json"
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            for package, label in (("react", "React"), ("next", "Next.js"), ("vue", "Vue"), ("express", "Express")):
                if package in deps:
                    tech.add(label)
        except (OSError, ValueError, TypeError):
            pass
    return sorted(tech)


def features(source: str) -> list[str]:
    lines = source.splitlines()
    found = []
    in_relevant_section = False
    for line in lines:
        if line.startswith("#"):
            in_relevant_section = bool(re.search(r"functionalit|feature|expected outcome", line, re.I))
        elif in_relevant_section:
            item = re.sub(r"^\s*[-*]\s*", "", line).strip()
            item = re.sub(r"\*\*", "", item)
            if line.lstrip().startswith(("- ", "* ")) and 12 <= len(item) <= 170:
                found.append(item.rstrip(". "))
    return list(dict.fromkeys(found))[:6]


def generated(root: Path) -> str:
    files = inventory(root)
    source = statement(root)
    kind = category(source, files)
    title = project_title(root, source)
    tech = technologies(root, files)
    parts = [f"# {title}", "", purpose(source), "", f"**Project type:** {kind}"]
    if tech:
        parts += [f"**Technologies:** {', '.join(tech)}"]
    items = features(source)
    if items:
        parts += ["", "## What it does", ""] + [f"- {item}" for item in items]
    if kind == "AI/ML project":
        parts += ["", "## Models and data", "", "See the project files for model and dataset details.", "", "## Evaluation", "", "Record evaluation metrics and the dataset split used for each run."]
    elif kind == "Fintech project":
        parts += ["", "## Transaction workflow", "", "Document the supported transaction flow and its failure handling.", "", "## Security", "", "Document authentication, data handling, and operational controls before production use."]
    elif kind == "Web application":
        parts += ["", "## Architecture", "", "See the application source for its components and routes."]
    elif kind == "Developer tool":
        parts += ["", "## Integration", "", "See the installation and usage instructions in this repository."]
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        parts += ["", "## Installation", "", "Install Python dependencies using the repository's Python project configuration."]
    elif (root / "package.json").exists():
        parts += ["", "## Installation", "", "Run `npm install` to install dependencies."]
    if any(p.parts[0] == "tests" for p in files):
        parts += ["", "## Testing", "", "Run the tests in `tests/` after making changes."]
    return "\n".join(parts).rstrip() + "\n"


def update(root: Path, content: str | None = None) -> bool:
    readme = root / "README.md"
    old = readme.read_text(encoding="utf-8") if readme.exists() else ""
    block = START + "\n" + (content if content is not None else generated(root)) + END
    if START in old and END in old and old.index(START) < old.index(END):
        new = old[:old.index(START)] + block + old[old.index(END) + len(END):]
    elif old.strip():
        new = old.rstrip() + "\n\n" + block + "\n"
    else:
        new = block + "\n"
    if new == old:
        return False
    readme.write_text(new, encoding="utf-8")
    return True
