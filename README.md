# Intelligent Commit Classification & Personalized README Generation

A reusable Git hook and GitHub Action toolkit based on the [project specification](implementation.md). It suggests commit subjects from staged changes and adds a repository-specific section to a README.

## Local credentials

Fill in the ignored `.env` file on your computer. `GH_TOKEN` is used by the local GitHub MCP server. Set `GITHUB_OWNER` and `GITHUB_REPO` to select the target repository; individual MCP tool calls can override the repository name. GitHub Actions uses its built-in `GITHUB_TOKEN` for README commits, so it does not need your personal token. Set `GEMINI_API_KEY` as a GitHub repository secret to enable AI-generated README content in the workflow.

## GitHub MCP server

Launch the local stdio server from this project directory:

```sh
python -m whacktool.github_mcp
```

Configure your MCP client to launch that command with this project as its working directory. The server provides `create_repository`, `list_directory`, `read_file`, `create_or_update_file`, `edit_file`, `delete_file`, `create_folder`, and `delete_folder`. GitHub represents folders through file paths; `create_folder` adds `.gitkeep`, while `delete_folder` removes files one by one, up to 100 files. A failed deletion can leave some files removed, so review the target folder first. File editing replaces a unique text match. Repository creation defaults to private.

## Commit hooks

Requires Python 3.11+ and Git. Install the package with `pip install .` from this checkout, then run from the target repository root:

```sh
python -m whacktool install-hooks
```

The installer will stop if any of the three hook names already exists. In that case, call `python -m whacktool pre-commit`, `python -m whacktool prepare-commit-msg "$1" "$2"`, and `python -m whacktool commit-msg "$1"` from your existing hooks.

On `git commit`, the pre-commit hook inspects staged changes. In an interactive terminal, it offers category and description edits and asks for approval. It then seeds Git's commit editor with the suggestion so the final message can be edited. `git commit -m` keeps the author's explicit subject; the commit-msg hook checks its format. For noninteractive commits, the classifier prints a suggestion and Git's editor or explicit `-m` message remains the approval point.

Accepted prefixes are `newworld`, `unbreak`, `polish`, `brainwave`, `experiment`, `blueprint`, `scribble`, `tune`, and `checkpoint`. When signals overlap, the hook presents other plausible categories. Classification uses path names and staged diff text, so developers should review the suggestion before committing.

## README generator

Run locally with:

```sh
python -m whacktool readme --root .
```

To use Gemini locally, export `GEMINI_API_KEY` and add `--gemini`. In GitHub Actions, add `GEMINI_API_KEY` under the repository's Actions secrets; the included workflow passes it to the action. The model defaults to `gemini-2.5-flash` and can be changed with `GEMINI_MODEL`.

The generator reads a problem statement file when present, scans source files and manifests, and adapts sections to AI/ML, fintech, web application, or developer tool projects. It writes only within `whacktool` markers. If a README has no markers, it appends a generated section, preserving existing content. Repeated runs are idempotent.

The included [composite action](action.yml) can also be used from another repository:

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: '3.11'
- uses: OWNER/REPOSITORY@v1
  with:
    root: .
```

Replace `OWNER/REPOSITORY@v1` with a published tag or commit from the repository containing this action. The provided [workflow](.github/workflows/readme.yml) runs on pushes to `main`, updates `README.md`, and commits it only when content changes. GitHub branch protection may require a pull request instead of a direct push.

## Tests

```sh
python -m unittest discover -s tests -v
```

<!-- whacktool:start -->
# Intelligent Commit Classification & Personalized README Generation

Git repositories often have inconsistent commit messages and generic documentation that fails to communicate what a project actually does.

**Project type:** Developer tool
**Technologies:** GitHub Actions, Python

## What it does

- Pre-commit hooks: Automatically understand code changes, classify them and suggest meaningful commit messages
- GitHub Actions: Automatically generate and maintain personalized README documentation based on the project's identity and contents

## Integration

See the installation and usage instructions in this repository.

## Installation

Install Python dependencies using the repository's Python project configuration.

## Testing

Run the tests in `tests/` after making changes.
<!-- whacktool:end -->
