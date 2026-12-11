#!/usr/bin/env python3
"""Synchronize the README TODO section with TODOs in main-to-dev changed Python files."""

from __future__ import annotations

import io
import os
import re
import subprocess
import tokenize
from pathlib import Path

ROOT = Path.cwd()
README_PATH = ROOT / "README.md"
TITLE = "### 📝 Complete TODO List"
SECTION_END_RE = re.compile(r"^##\s+")
ENTRY_RE = re.compile(r"^- \[ \] \*\*(?P<path>.+):(?P<line>\d+)\*\* - (?P<text>.*)$")
TODO_TEXT_RE = re.compile(r"TODO\b\s*:?\s*(.*)", re.IGNORECASE)
DEFAULT_CHANGED = [
    "luffy/deepscaler/utils.py",
    "luffy/verl/verl/protocol.py",
]


def run_git(*args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "git command failed")
    return proc.stdout.strip()


def changed_python_files() -> list[str]:
    try:
        run_git("fetch", "origin", "main", "dev", "--no-tags", check=False)
        out = run_git(
            "diff",
            "--name-only",
            "--diff-filter=ACMR",
            "origin/main...origin/dev",
            "--",
            "luffy",
        )
        files: list[str] = []
        for line in out.splitlines():
            line = line.strip().replace("\\", "/")
            if line.endswith(".py") and (ROOT / line).is_file():
                files.append(line)
        if files:
            return sorted(set(files))
    except Exception as exc:
        print(f"WARNING: failed to determine changed files from git: {exc}")
    print("WARNING: using fallback changed files:", DEFAULT_CHANGED)
    return DEFAULT_CHANGED[:]


def extract_todos(rel_path: str) -> list[tuple[int, str]]:
    path = ROOT / rel_path
    text = path.read_text(encoding="utf-8", errors="replace")
    todos: list[tuple[int, str]] = []

    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type == tokenize.COMMENT and "TODO" in token.string:
                match = TODO_TEXT_RE.search(token.string)
                if match:
                    todo_text = re.sub(r"\s+", " ", match.group(1)).strip()
                    if todo_text:
                        todos.append((token.start[0], todo_text))
    except Exception:
        for line_no, line in enumerate(text.splitlines(), start=1):
            match = re.match(
                r"^\s*#\s*TODO\b\s*:?\s*(.*?)\s*$",
                line,
                flags=re.IGNORECASE,
            )
            if match and match.group(1).strip():
                todos.append((line_no, re.sub(r"\s+", " ", match.group(1)).strip()))

    by_line: dict[int, str] = {}
    for line_no, todo_text in todos:
        by_line[line_no] = todo_text
    return sorted(by_line.items())


def scan_all_python_files() -> int:
    skip = {
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        ".mypy_cache",
        ".pytest_cache",
    }
    py_files = 0
    todo_count = 0
    for path in ROOT.rglob("*.py"):
        relative_parts = path.relative_to(ROOT).parts
        if any(part in skip for part in relative_parts):
            continue
        py_files += 1
        todo_count += len(extract_todos(path.relative_to(ROOT).as_posix()))
    print(f"Scanned {py_files} Python files; found {todo_count} TODO comment(s) in total.")
    return todo_count


def update_readme(changed_files: list[str]) -> None:
    readme_text = README_PATH.read_text(encoding="utf-8")
    lines = readme_text.splitlines()

    title_index = next(i for i, line in enumerate(lines) if line.strip() == TITLE)
    section_end = len(lines)
    for i in range(title_index + 1, len(lines)):
        if SECTION_END_RE.match(lines[i]):
            section_end = i
            break

    entry_indices = [
        i for i in range(title_index + 1, section_end) if ENTRY_RE.match(lines[i])
    ]
    if not entry_indices:
        raise RuntimeError("No README TODO entries found in the Complete TODO List section")

    first_entry = entry_indices[0]
    last_entry = entry_indices[-1]

    existing: list[dict[str, object]] = []
    for index in entry_indices:
        match = ENTRY_RE.match(lines[index])
        assert match is not None
        existing.append(
            {
                "raw": lines[index],
                "path": match.group("path"),
                "line": int(match.group("line")),
                "text": match.group("text"),
            }
        )

    changed_set = set(changed_files)
    kept_raw = [entry["raw"] for entry in existing if entry["path"] not in changed_set]

    generated_blocks: dict[str, list[str]] = {}
    for rel_path in changed_files:
        todos = extract_todos(rel_path)
        generated_blocks[rel_path] = [
            f"- [ ] **{rel_path}:{line_no}** - {todo_text}"
            for line_no, todo_text in todos
        ]
        print(f"Changed file {rel_path}: {len(todos)} current TODO(s)")
        for line_no, todo_text in todos:
            print(f"  {line_no}: {todo_text}")

    final_raw = kept_raw[:]
    for rel_path in sorted(changed_files):
        block = generated_blocks[rel_path]
        insert_at = len(final_raw)
        for index, raw in enumerate(final_raw):
            match = ENTRY_RE.match(raw)
            if match and match.group("path") > rel_path:
                insert_at = index
                break
        final_raw[insert_at:insert_at] = block

    new_lines = (
        lines[: title_index + 1]
        + lines[title_index + 1 : first_entry]
        + final_raw
        + lines[last_entry + 1 : section_end]
        + lines[section_end:]
    )
    new_text = "\n".join(new_lines)
    if readme_text.endswith("\n"):
        new_text += "\n"
    README_PATH.write_text(new_text, encoding="utf-8")
    print(f"README TODO entries: {len(existing)} before, {len(final_raw)} after.")


def main() -> int:
    os.chdir(ROOT)
    changed_files = changed_python_files()
    print("Changed Python files used for README synchronization:", changed_files)
    scan_all_python_files()
    update_readme(changed_files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
