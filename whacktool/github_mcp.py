"""Small stdio MCP server for GitHub repository and file operations.

Configure GH_TOKEN, GITHUB_OWNER and optionally GITHUB_REPO in the environment
or an ignored .env file in the server's working directory.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


def load_env() -> None:
    path = Path.cwd() / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key.strip() in {"GH_TOKEN", "GITHUB_OWNER", "GITHUB_REPO"}:
            os.environ.setdefault(key.strip(), value.strip().strip(chr(34) + chr(39)))


def api(method: str, endpoint: str, payload: dict | None = None):
    token = os.environ.get("GH_TOKEN", "").strip()
    if not token:
        raise ValueError("GH_TOKEN is not configured")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        "https://api.github.com" + endpoint,
        data=data,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "whacktool-mcp",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        try:
            message = json.load(exc).get("message", "GitHub API request failed")
        except (ValueError, OSError):
            message = "GitHub API request failed"
        raise ValueError(f"GitHub API {exc.code}: {message}") from None


def repo_name(args: dict) -> str:
    owner = os.environ.get("GITHUB_OWNER", "").strip() or api("GET", "/user")["login"]
    repo = str(args.get("repo") or os.environ.get("GITHUB_REPO", "")).strip()
    if not owner or not repo or not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        raise ValueError("Set GITHUB_OWNER and GITHUB_REPO, or provide a valid repo argument")
    return f"{owner}/{repo}"


def file_path(args: dict) -> str:
    path = str(args.get("path", "")).strip("/")
    if not path or any(part in {".", "..", ""} for part in path.split("/")) or "\\" in path:
        raise ValueError("Provide a safe repository-relative path")
    return path


def contents_endpoint(args: dict, path: str = "") -> str:
    return f"/repos/{repo_name(args)}/contents/{quote(path, safe='/')}"


def item(args: dict, path: str):
    endpoint = contents_endpoint(args, path)
    if args.get("branch"):
        endpoint += "?ref=" + quote(str(args["branch"]), safe="")
    return api("GET", endpoint)


def put_file(args: dict, content: str):
    path = file_path(args)
    try:
        current = item(args, path)
        if not isinstance(current, dict) or current.get("type") != "file":
            raise ValueError("Path is not a file")
        sha = current["sha"]
    except ValueError as exc:
        if not str(exc).startswith("GitHub API 404:"):
            raise
        sha = None
    body = {
        "message": str(args.get("message") or f"scribble: update {path}"),
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
    }
    if sha:
        body["sha"] = sha
    if args.get("branch"):
        body["branch"] = str(args["branch"])
    result = api("PUT", contents_endpoint(args, path), body)
    return {"path": path, "commit": result["commit"]["sha"]}


def list_folder(args: dict, path: str):
    data = item(args, path)
    if not isinstance(data, list):
        raise ValueError("Path is not a folder")
    return [{"name": entry["name"], "path": entry["path"], "type": entry["type"], "sha": entry["sha"]} for entry in data]


def execute(name: str, args: dict):
    if name == "create_repository":
        new_name = str(args.get("name") or os.environ.get("GITHUB_REPO", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", new_name):
            raise ValueError("Provide a valid repository name")
        authenticated = api("GET", "/user")["login"]
        expected = os.environ.get("GITHUB_OWNER", "").strip()
        if expected and authenticated.lower() != expected.lower():
            raise ValueError("GH_TOKEN belongs to a different account than GITHUB_OWNER")
        result = api("POST", "/user/repos", {"name": new_name, "private": bool(args.get("private", True)), "description": str(args.get("description", "")), "auto_init": True})
        return {"full_name": result["full_name"], "url": result["html_url"], "private": result["private"]}
    if name == "list_directory":
        return list_folder(args, str(args.get("path", "")).strip("/"))
    if name == "read_file":
        path = file_path(args)
        data = item(args, path)
        if data.get("type") != "file" or data.get("encoding") != "base64":
            raise ValueError("Path is not a readable text file")
        return {"path": path, "sha": data["sha"], "content": base64.b64decode(data["content"]).decode("utf-8")}
    if name == "create_or_update_file":
        return put_file(args, str(args["content"]))
    if name == "edit_file":
        path = file_path(args)
        data = execute("read_file", args)
        old, new = str(args["old_text"]), str(args["new_text"])
        if not old or data["content"].count(old) != 1:
            raise ValueError("old_text must appear exactly once")
        return put_file({**args, "path": path}, data["content"].replace(old, new, 1))
    if name == "delete_file":
        path = file_path(args)
        data = item(args, path)
        if data.get("type") != "file":
            raise ValueError("Path is not a file")
        body = {"message": str(args.get("message") or f"blueprint: remove {path}"), "sha": data["sha"]}
        if args.get("branch"):
            body["branch"] = str(args["branch"])
        result = api("DELETE", contents_endpoint(args, path), body)
        return {"path": path, "commit": result["commit"]["sha"]}
    if name == "create_folder":
        path = file_path(args)
        return put_file({**args, "path": path + "/.gitkeep", "message": args.get("message") or f"newworld: add {path} folder"}, "")
    if name == "delete_folder":
        path = file_path(args)
        pending = [path]
        files = []
        while pending:
            for entry in list_folder(args, pending.pop()):
                if entry["type"] == "dir":
                    pending.append(entry["path"])
                elif entry["type"] == "file":
                    files.append(entry["path"])
            if len(files) > 100:
                raise ValueError("Folder exceeds the 100-file deletion limit")
        deleted = []
        for current in files:
            execute("delete_file", {**args, "path": current})
            deleted.append(current)
        return {"deleted": deleted}
    raise ValueError("Unknown tool")


def schema(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"name": name, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": required or []}}


STRING = {"type": "string"}
REPO = {"repo": {"type": "string", "description": "Repository name; defaults to GITHUB_REPO"}}
PATH = {**REPO, "path": STRING}
TOOLS = [
    schema("create_repository", "Create a repository for the authenticated GitHub user", {"name": STRING, "private": {"type": "boolean", "default": True}, "description": STRING}),
    schema("list_directory", "List files and folders in a repository path", PATH),
    schema("read_file", "Read a UTF-8 file", PATH, ["path"]),
    schema("create_or_update_file", "Create or replace a UTF-8 file, including files in new folders", {**PATH, "content": STRING, "message": STRING, "branch": STRING}, ["path", "content"]),
    schema("edit_file", "Replace exactly one occurrence of text in a file", {**PATH, "old_text": STRING, "new_text": STRING, "message": STRING, "branch": STRING}, ["path", "old_text", "new_text"]),
    schema("delete_file", "Delete a file", {**PATH, "message": STRING, "branch": STRING}, ["path"]),
    schema("create_folder", "Create a folder with a .gitkeep file", {**PATH, "message": STRING}, ["path"]),
    schema("delete_folder", "Delete all files in a folder (up to 100 files)", {**PATH, "message": STRING}, ["path"]),
]


def serve() -> None:
    load_env()
    for line in sys.stdin:
        request = {}
        try:
            request = json.loads(line)
            method = request.get("method")
            request_id = request.get("id")
            if method == "initialize":
                result = {"protocolVersion": request.get("params", {}).get("protocolVersion", "2025-03-26"), "capabilities": {"tools": {}}, "serverInfo": {"name": "whacktool-github", "version": "0.1.0"}}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = request.get("params", {})
                try:
                    value = execute(params["name"], params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": json.dumps(value)}]}
                except (ValueError, KeyError, OSError) as exc:
                    result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            elif method == "ping":
                result = {}
            elif method == "notifications/initialized":
                continue
            else:
                if request_id is None:
                    continue
                response = {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}
                print(json.dumps(response), flush=True)
                continue
            if request_id is not None:
                print(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}), flush=True)
        except (ValueError, KeyError) as exc:
            if isinstance(request, dict) and request.get("id") is not None:
                print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": {"code": -32600, "message": str(exc)}}), flush=True)


if __name__ == "__main__":
    serve()
