#!/usr/bin/env python3
"""Deterministic file-by-file queue manager for the mrishab/code-style skill.

Tracks per-file progress in .code-style-state.json using SHA-256 content hashes
so interrupted runs resume cleanly, already-processed unchanged files are skipped,
and every file drains monotonically to completion across a module, PR, or repo.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

SKIP_DIRS = {
    ".git",
    ".smell-audit",
    "node_modules",
    "dist",
    "build",
    "vendor",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    ".next",
    ".nuxt",
    "coverage",
    "out",
    "migrations",
}

SKIP_SUFFIXES = (
    ".min.js",
    ".min.css",
    ".d.ts",
    ".generated.ts",
    ".pb.go",
    ".pb.py",
)

CODE_EXTS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".java",
    ".kt",
    ".go",
    ".cs",
    ".rb",
    ".php",
    ".cpp",
    ".cc",
    ".rs",
    ".swift",
}

COMPLETED_STATUSES = ("refactored", "clean", "skipped")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def count_lines(path: Path) -> int:
    with path.open("r", encoding="utf-8", errors="ignore") as fh:
        return sum(1 for _ in fh)


def is_eligible(path: Path, root: Path) -> bool:
    if not path.is_file():
        return False
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return False
    if any(part in SKIP_DIRS for part in rel_parts):
        return False
    if path.suffix not in CODE_EXTS:
        return False
    if any(path.name.endswith(s) for s in SKIP_SUFFIXES):
        return False
    return True


def _validate_root(raw_root: str) -> Path:
    root = Path(raw_root).resolve()
    if not root.exists():
        raise ValueError(f"Root path '{raw_root}' does not exist.")
    if not root.is_dir():
        raise ValueError(f"Root path '{raw_root}' is not a directory.")
    return root


def _git_toplevel(root: Path) -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            f"Not inside a git repository: '{root}'. "
            f"{proc.stderr.strip() or 'git rev-parse failed.'}"
        )
    return Path(proc.stdout.strip()).resolve()


def _discover_pr_files(root: Path, base: str) -> list[Path]:
    toplevel = _git_toplevel(root)
    proc = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}...HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git diff failed for base '{base}': {proc.stderr.strip() or 'invalid ref'}. "
            "Pass a valid --base ref (for example, origin/main or HEAD~1)."
        )
    candidates = [
        (toplevel / line.strip()).resolve()
        for line in proc.stdout.splitlines()
        if line.strip()
    ]
    return sorted({p for p in candidates if is_eligible(p, root)})


def discover_files(root: Path, target: str, mode: str, base: str) -> list[Path]:
    if mode == "pr":
        return _discover_pr_files(root, base)

    target_path = (root / target).resolve()
    try:
        target_path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Target path '{target}' resolves outside root '{root}'.") from exc
    if not target_path.exists():
        raise ValueError(f"Target path '{target}' does not exist under '{root}'.")
    if target_path.is_file():
        return [target_path] if is_eligible(target_path, root) else []
    return sorted(p for p in target_path.rglob("*") if is_eligible(p, root))


def load_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"version": 1, "files": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"Malformed or unreadable state file '{state_path}': {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("files", {}), dict):
        raise ValueError(f"Malformed state file '{state_path}': expected JSON object with 'files' map.")
    return data


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def compute_progress_hash(pending: list[tuple[str, dict[str, Any]]]) -> str:
    payload = "|".join(f"{k}:{v.get('hash', '')}" for k, v in pending)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _resolve_state_path(args: argparse.Namespace) -> tuple[Path, Path]:
    root = _validate_root(args.root)
    return root, (root / args.state).resolve()


def _load_required_state(args: argparse.Namespace) -> tuple[Path, Path, dict[str, Any]]:
    root, state_path = _resolve_state_path(args)
    if not state_path.exists():
        raise ValueError("State file not found. Run `queue_cli.py init` first.")
    return root, state_path, load_state(state_path)


def _merge_discovered_files(
    root: Path, discovered: list[Path], existing: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], int, int]:
    """Scope pending entries to discovered paths, drop deleted files, keep completed history."""
    merged: dict[str, dict[str, Any]] = {
        rel: info
        for rel, info in existing.items()
        if isinstance(info, dict)
        and info.get("status") in COMPLETED_STATUSES
        and (root / rel).is_file()
    }
    reused = 0
    queued = 0

    for p in discovered:
        rel = p.resolve().relative_to(root.resolve()).as_posix()
        file_hash = sha256_file(p)
        prev = existing.get(rel)
        if (
            isinstance(prev, dict)
            and prev.get("hash") == file_hash
            and prev.get("status") in COMPLETED_STATUSES
        ):
            merged[rel] = prev
            reused += 1
        else:
            merged[rel] = {
                "status": "pending",
                "hash": file_hash,
                "loc": count_lines(p),
                "rules": [],
                "note": "",
            }
            queued += 1
    return merged, queued, reused


def cmd_init(args: argparse.Namespace) -> int:
    try:
        root, state_path = _resolve_state_path(args)
        state = load_state(state_path)
        discovered = discover_files(root, args.target, args.mode, args.base)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    merged, queued, reused = _merge_discovered_files(root, discovered, state.get("files", {}))
    state["version"] = 1
    state["target"] = args.target
    state["mode"] = args.mode
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    state["files"] = merged
    save_state(state_path, state)

    print(
        f"discovered={len(discovered)} total_tracked={len(merged)} "
        f"pending={queued} reused_completed={reused} state={state_path}"
    )
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    if args.batch < 1:
        print("Error: --batch must be >= 1.", file=sys.stderr)
        return 2
    try:
        _, _, state = _load_required_state(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    files: dict[str, dict[str, Any]] = state.get("files", {})
    pending = sorted(
        ((k, v) for k, v in files.items() if v.get("status") == "pending"),
        key=lambda item: (-item[1].get("loc", 0), item[0]),
    )
    progress_hash = compute_progress_hash(pending)

    if not pending:
        print(f"DONE remaining=0 total={len(files)} progress_hash={progress_hash}")
        return 0

    batch = pending[: args.batch]
    if args.format == "json":
        print(
            json.dumps(
                {
                    "remaining": len(pending),
                    "total": len(files),
                    "progress_hash": progress_hash,
                    "batch": [{"file": k, **v} for k, v in batch],
                },
                indent=2,
            )
        )
    else:
        print(f"remaining={len(pending)} total={len(files)} progress_hash={progress_hash}")
        for idx, (rel, info) in enumerate(batch, start=1):
            print(f"{idx}. {rel} (loc={info.get('loc', 0)}, hash={info.get('hash', '')[:16]})")
    return 0


def cmd_complete(args: argparse.Namespace) -> int:
    try:
        root, state_path, state = _load_required_state(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    files: dict[str, dict[str, Any]] = state.get("files", {})
    try:
        rel = (root / args.file).resolve().relative_to(root).as_posix()
    except ValueError:
        print(f"Error: file '{args.file}' resolves outside root '{root}'.", file=sys.stderr)
        return 2

    if rel not in files:
        print(f"Error: file '{rel}' is not tracked in {state_path}.", file=sys.stderr)
        return 2

    target = root / rel
    new_hash = sha256_file(target) if target.is_file() else files[rel].get("hash", "")
    new_loc = count_lines(target) if target.is_file() else 0
    rules = [r.strip() for r in args.rules.split(",") if r.strip()] if args.rules else []

    files[rel] = {
        "status": args.status,
        "hash": new_hash,
        "loc": new_loc,
        "rules": rules,
        "note": args.note,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_state(state_path, state)

    remaining = sum(1 for v in files.values() if v.get("status") == "pending")
    print(f"updated={rel} status={args.status} remaining={remaining}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        _, state_path = _resolve_state_path(args)
        if not state_path.exists():
            print("No active queue state found.")
            return 0
        state = load_state(state_path)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    files: dict[str, dict[str, Any]] = state.get("files", {})
    counts = {"pending": 0, "refactored": 0, "clean": 0, "skipped": 0}
    rules_applied: dict[str, int] = {}
    for info in files.values():
        st = info.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1
        for r in info.get("rules", []):
            rules_applied[r] = rules_applied.get(r, 0) + 1

    print(
        f"total={len(files)} pending={counts['pending']} refactored={counts['refactored']} "
        f"clean={counts['clean']} skipped={counts['skipped']}"
    )
    if rules_applied:
        top_rules = sorted(rules_applied.items(), key=lambda x: (-x[1], x[0]))[:10]
        print("top_rules=" + ", ".join(f"{name}({cnt})" for name, cnt in top_rules))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="File-by-file queue manager for code-style.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--state", default=".code-style-state.json")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize or refresh the file queue.")
    p_init.add_argument("--target", default=".", help="Module path or directory.")
    p_init.add_argument("--mode", choices=["repo", "pr"], default="repo")
    p_init.add_argument("--base", default="main")
    p_init.set_defaults(func=cmd_init)

    p_next = sub.add_parser("next", help="Get the next pending file(s).")
    p_next.add_argument("--batch", type=int, default=1)
    p_next.add_argument("--format", choices=["summary", "json"], default="summary")
    p_next.set_defaults(func=cmd_next)

    p_done = sub.add_parser("complete", help="Mark a file refactored, clean, or skipped.")
    p_done.add_argument("--file", required=True)
    p_done.add_argument("--status", choices=["refactored", "clean", "skipped"], required=True)
    p_done.add_argument("--rules", default="", help="Comma-separated catalog rule names applied.")
    p_done.add_argument("--note", default="")
    p_done.set_defaults(func=cmd_complete)

    p_status = sub.add_parser("status", help="Show queue progress summary.")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
