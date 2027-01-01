"""Unit tests for skills/code-style/scripts/queue_cli.py."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
QUEUE_CLI = REPO_ROOT / "skills" / "code-style" / "scripts" / "queue_cli.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(QUEUE_CLI), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}")


def init_git_repo(root: Path) -> None:
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test User")


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class QueueCliTests(unittest.TestCase):
    def test_full_lifecycle_full_sha256_and_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "src" / "app.py"
            content = "def hello():\n    return 1\n"
            write_file(target, content)

            res = run_cli("--root", str(root), "init", "--target", "src")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("discovered=1", res.stdout)

            state = json.loads((root / ".code-style-state.json").read_text(encoding="utf-8"))
            expected_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            self.assertEqual(len(expected_hash), 64)
            self.assertEqual(state["files"]["src/app.py"]["hash"], expected_hash)

            nxt = run_cli("--root", str(root), "next", "--format", "json")
            self.assertEqual(nxt.returncode, 0, nxt.stderr)
            payload = json.loads(nxt.stdout)
            self.assertEqual(payload["remaining"], 1)
            self.assertEqual(payload["batch"][0]["file"], "src/app.py")

            done = run_cli(
                "--root",
                str(root),
                "complete",
                "--file",
                "src/app.py",
                "--status",
                "refactored",
                "--rules",
                "Extract Function",
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("remaining=0", done.stdout)

            reinit = run_cli("--root", str(root), "init", "--target", "src")
            self.assertEqual(reinit.returncode, 0, reinit.stderr)
            self.assertIn("reused_completed=1", reinit.stdout)
            self.assertIn("pending=0", reinit.stdout)

            nxt_done = run_cli("--root", str(root), "next")
            self.assertIn("DONE remaining=0", nxt_done.stdout)

            # Changing content re-queues the file.
            write_file(target, content + "# changed\n")
            reinit2 = run_cli("--root", str(root), "init", "--target", "src")
            self.assertEqual(reinit2.returncode, 0, reinit2.stderr)
            self.assertIn("pending=1", reinit2.stdout)

    def test_pr_init_drops_out_of_scope_pending_from_repo_init(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            write_file(root / "src" / "legacy.py", "a = 1\n" * 20)
            write_file(root / "src" / "current.py", "b = 1\n")
            git(root, "add", ".")
            git(root, "commit", "-m", "init")

            git(root, "checkout", "-b", "feature")
            write_file(root / "src" / "current.py", "b = 2\n")
            git(root, "add", ".")
            git(root, "commit", "-m", "update current")

            # Repo init leaves legacy.py and current.py pending.
            res1 = run_cli("--root", str(root), "init", "--target", ".")
            self.assertEqual(res1.returncode, 0, res1.stderr)
            self.assertIn("pending=2", res1.stdout)

            # PR init must drop out-of-scope pending legacy.py.
            res2 = run_cli("--root", str(root), "init", "--mode", "pr", "--base", "main")
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("discovered=1", res2.stdout)
            self.assertIn("total_tracked=1", res2.stdout)

            nxt = run_cli("--root", str(root), "next", "--format", "json")
            self.assertEqual(nxt.returncode, 0, nxt.stderr)
            payload = json.loads(nxt.stdout)
            self.assertEqual(payload["remaining"], 1)
            self.assertEqual(payload["total"], 1)
            self.assertEqual(payload["batch"][0]["file"], "src/current.py")

    def test_preserves_existing_completed_and_prunes_deleted_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "src" / "a" / "keep.py", "x = 1\n")
            write_file(root / "src" / "a" / "gone.py", "y = 1\n")
            write_file(root / "src" / "a" / "pend.py", "z = 1\n")
            write_file(root / "src" / "b" / "new.py", "w = 1\n")

            self.assertEqual(run_cli("--root", str(root), "init", "--target", "src/a").returncode, 0)
            self.assertEqual(
                run_cli("--root", str(root), "complete", "--file", "src/a/keep.py", "--status", "clean").returncode,
                0,
            )
            self.assertEqual(
                run_cli("--root", str(root), "complete", "--file", "src/a/gone.py", "--status", "clean").returncode,
                0,
            )
            (root / "src" / "a" / "gone.py").unlink()

            res = run_cli("--root", str(root), "init", "--target", "src/b")
            self.assertEqual(res.returncode, 0, res.stderr)
            state = json.loads((root / ".code-style-state.json").read_text(encoding="utf-8"))
            self.assertIn("src/a/keep.py", state["files"])
            self.assertNotIn("src/a/gone.py", state["files"])
            self.assertNotIn("src/a/pend.py", state["files"])
            self.assertIn("src/b/new.py", state["files"])

    def test_pr_mode_with_subdirectory_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            write_file(repo / "packages" / "api" / "handler.py", "def h(): return 1\n")
            write_file(repo / "packages" / "web" / "index.ts", "export const x = 1;\n")
            git(repo, "add", ".")
            git(repo, "commit", "-m", "base")

            git(repo, "checkout", "-b", "feat")
            write_file(repo / "packages" / "api" / "handler.py", "def h(): return 2\n")
            write_file(repo / "packages" / "web" / "index.ts", "export const x = 2;\n")
            git(repo, "add", ".")
            git(repo, "commit", "-m", "change both")

            api_root = repo / "packages" / "api"
            res = run_cli("--root", str(api_root), "init", "--mode", "pr", "--base", "main")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("discovered=1", res.stdout)

            nxt = run_cli("--root", str(api_root), "next", "--format", "json")
            payload = json.loads(nxt.stdout)
            self.assertEqual([b["file"] for b in payload["batch"]], ["handler.py"])

    def test_invalid_inputs_and_malformed_state_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "ok.py", "x = 1\n")

            self.assertEqual(run_cli("--root", str(root / "missing-root"), "init").returncode, 2)
            self.assertEqual(run_cli("--root", str(root), "init", "--target", "does-not-exist").returncode, 2)
            self.assertEqual(run_cli("--root", str(root), "init", "--target", "../escape").returncode, 2)

            self.assertEqual(run_cli("--root", str(root), "init", "--target", ".").returncode, 0)
            self.assertEqual(run_cli("--root", str(root), "next", "--batch", "0").returncode, 2)
            self.assertEqual(run_cli("--root", str(root), "next", "--batch", "-3").returncode, 2)

            state_file = root / ".code-style-state.json"
            state_file.write_text("{broken json", encoding="utf-8")
            bad = run_cli("--root", str(root), "init", "--target", ".")
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(state_file.read_text(encoding="utf-8"), "{broken json")

            state_file.write_text("[]", encoding="utf-8")
            self.assertEqual(run_cli("--root", str(root), "status").returncode, 2)

    def test_skip_lists_and_swift_support(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "migrations" / "001.py", "x = 1\n")
            write_file(root / "bundle.min.js", "var a=1;\n")
            write_file(root / "types.d.ts", "export type T = string;\n")
            write_file(root / "App.swift", "let x = 1\n")

            res = run_cli("--root", str(root), "init", "--target", ".")
            self.assertEqual(res.returncode, 0, res.stderr)
            state = json.loads((root / ".code-style-state.json").read_text(encoding="utf-8"))
            self.assertEqual(list(state["files"].keys()), ["App.swift"])


if __name__ == "__main__":
    unittest.main()
