"""Unit tests for skills/code-smell-auditor/scripts/smell_cli.py."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SMELL_CLI = REPO_ROOT / "skills" / "code-smell-auditor" / "scripts" / "smell_cli.py"

SPEC = importlib.util.spec_from_file_location("smell_cli", SMELL_CLI)
assert SPEC and SPEC.loader
smell_cli = importlib.util.module_from_spec(SPEC)
sys.modules["smell_cli"] = smell_cli
SPEC.loader.exec_module(smell_cli)


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SMELL_CLI), *args],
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


CLONE_BLOCK_A = "\n".join(
    [
        "def compute_alpha_total(records, multiplier, discount_rate):",
        "    subtotal_amount = sum(item.price * item.quantity for item in records)",
        "    adjusted_amount = subtotal_amount * multiplier",
        "    discounted_value = adjusted_amount * (1.0 - discount_rate)",
        "    taxable_balance = max(0.0, discounted_value - 15.0)",
        "    return round(taxable_balance * 1.0825, 2)",
    ]
) + "\n"

CLONE_BLOCK_B = "\n".join(
    [
        "def compute_beta_shipping(packages, weight_factor, region_surcharge):",
        "    base_shipping_cost = sum(pkg.weight * weight_factor for pkg in packages)",
        "    handling_overhead = base_shipping_cost * 0.12 + 4.50",
        "    express_adjustment = handling_overhead + region_surcharge",
        "    capped_shipping_fee = min(250.0, max(5.0, express_adjustment))",
        "    return round(capped_shipping_fee, 2)",
    ]
) + "\n"


class SmellCliDetectorTests(unittest.TestCase):
    def test_refused_bequest_ignores_value_error_and_flags_unsupported(self) -> None:
        source = (
            "from abc import abstractmethod\n"
            "class Animal:\n"
            "    def speak(self): pass\n"
            "class Dog(Animal):\n"
            "    def speak(self):\n"
            "        raise ValueError('invalid state')\n"
            "class Cat(Animal):\n"
            "    def speak(self):\n"
            "        raise NotImplementedError('no')\n"
            "class Bird(Animal):\n"
            "    @abstractmethod\n"
            "    def speak(self):\n"
            "        pass\n"
            "class Fish(Animal):\n"
            "    def speak(self):\n"
            "        '''silent'''\n"
            "        pass\n"
        )
        findings, _ = smell_cli.scan_python_file("a.py", source, {"refused-bequest"})
        symbols = sorted(f.symbol for f in findings)
        self.assertEqual(symbols, ["Cat", "Fish"])

    def test_middle_man_requires_same_delegate_field(self) -> None:
        source = (
            "class Mixed:\n"
            "    def a(self): return self.one.foo()\n"
            "    def b(self): return self.two.bar()\n"
            "    def c(self): return self.three.baz()\n"
            "class Wrapper:\n"
            "    def a(self): return self.svc.foo()\n"
            "    def b(self): return self.svc.bar()\n"
            "    def c(self): return self.svc.baz()\n"
            "    def d(self): return 42\n"
        )
        findings, _ = smell_cli.scan_python_file("m.py", source, {"middle-man"})
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].symbol, "Wrapper")
        self.assertEqual(findings[0].evidence["delegate"], "svc")

    def test_switch_statements_multiple_chains_and_match(self) -> None:
        source = (
            "def f(x, y):\n"
            "    if x == 1: pass\n"
            "    elif x == 2: pass\n"
            "    elif x == 3: pass\n"
            "    elif x == 4: pass\n"
            "    elif x == 5: pass\n"
            "    if y == 1: pass\n"
            "    elif y == 2: pass\n"
            "    elif y == 3: pass\n"
            "    elif y == 4: pass\n"
        )
        if sys.version_info >= (3, 10):
            source += (
                "    match x:\n"
                "        case 1: return 1\n"
                "        case 2: return 2\n"
                "        case 3: return 3\n"
                "        case _: return 4\n"
            )
        findings, _ = smell_cli.scan_python_file("s.py", source, {"switch-statements"})
        expected = 3 if sys.version_info >= (3, 10) else 2
        self.assertEqual(len(findings), expected)
        self.assertEqual(findings[0].evidence["branches"], 5)
        self.assertEqual(findings[1].evidence["branches"], 4)
        if sys.version_info >= (3, 10):
            self.assertEqual(findings[2].evidence["cases"], 4)

    def test_generic_switch_ignores_comments_strings_and_next_block(self) -> None:
        source = (
            "function classify(x) {\n"
            "  switch (x) {\n"
            "    // case 1: case 2: case 3: case 4:\n"
            "    case 'case A case B': return 1;\n"
            "    default: return 0;\n"
            "  }\n"
            "  switch (y) {\n"
            "    case 1: return 1;\n"
            "    case 2: return 2;\n"
            "    case 3: return 3;\n"
            "    case 4: return 4;\n"
            "  }\n"
            "}\n"
        )
        findings = smell_cli.scan_generic_file("a.js", source.splitlines(), {"switch-statements"})
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].start_line, 7)
        self.assertEqual(findings[0].evidence["cases"], 4)

    def test_generic_long_params_short_names_and_arrow_functions(self) -> None:
        source = (
            "function f(a,b,c,d,e) {}\n"
            "export const g = (a, b, c, d, e) => a + b;\n"
            "if (a, b, c, d, e) {}\n"
            "const ok = (a, b, c) => a;\n"
        )
        findings = smell_cli.scan_generic_file("p.ts", source.splitlines(), {"long-parameter-list"})
        self.assertEqual(sorted(f.symbol for f in findings), ["f", "g"])

    def test_long_method_counts_executable_lines_only(self) -> None:
        padded = (
            ["def padded():", '    """' + "\n" + "    line\n" * 18 + '    """']
            + ["    # comment"] * 10
            + [""] * 10
            + [f"    x{i} = {i}" for i in range(25)]
        )
        long_fn = ["def big():"] + [f"    y{i} = {i}" for i in range(41)]
        findings, _ = smell_cli.scan_python_file(
            "lm.py", "\n".join(padded + long_fn), {"long-method"}
        )
        self.assertEqual([f.symbol for f in findings], ["big"])

    def test_large_class_counts_fields(self) -> None:
        inits = "\n".join(f"        self.f{i} = {i}" for i in range(11))
        source = f"class Wide:\n    def __init__(self):\n{inits}\n"
        findings, _ = smell_cli.scan_python_file("c.py", source, {"large-class"})
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].evidence["fields"], 11)

    def test_data_clumps_collapses_combinations(self) -> None:
        records = [
            smell_cli.ParamSetRecord("a.py", i, f"fn{i}", frozenset({"a", "b", "c", "d", "e", "f"}))
            for i in range(3)
        ]
        findings = smell_cli._find_data_clumps(records)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].symbol, "a,b,c,d,e,f")


class SmellCliIntegrationTests(unittest.TestCase):
    def test_duplicate_code_pr_corpus_fingerprint_stability_and_no_overmerge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            write_file(root / "existing.py", CLONE_BLOCK_A)
            write_file(root / "unchanged1.py", CLONE_BLOCK_B)
            write_file(root / "unchanged2.py", CLONE_BLOCK_B)
            git(root, "add", ".")
            git(root, "commit", "-m", "base")

            git(root, "checkout", "-b", "feat")
            write_file(root / "changed.py", CLONE_BLOCK_A)
            git(root, "add", ".")
            git(root, "commit", "-m", "copy block")

            # PR mode finds clone against unchanged existing.py anchored to changed.py,
            # and ignores unchanged1.py vs unchanged2.py.
            res = run_cli("--root", str(root), "--mode", "pr", "--base", "main", "--smell", "duplicate-code", "--format", "json")
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(len(payload["findings"]), 1)
            finding = payload["findings"][0]
            self.assertEqual(finding["file"], "changed.py")
            self.assertTrue(finding["evidence"]["duplicate_of"].startswith("existing.py:"))
            fp_before = finding["fingerprint"]

            # Inserting lines above either clone preserves fingerprint.
            write_file(root / "changed.py", "# header\n\n" + CLONE_BLOCK_A)
            write_file(root / "existing.py", "# other\n" + CLONE_BLOCK_A)
            git(root, "add", ".")
            git(root, "commit", "-m", "shift lines")
            res2 = run_cli("--root", str(root), "--mode", "pr", "--base", "main", "--smell", "duplicate-code", "--format", "json")
            fp_after = json.loads(res2.stdout)["findings"][0]["fingerprint"]
            self.assertEqual(fp_before, fp_after)

            # Interleaved X/Z clones in one file do not over-merge.
            interleaved = "\n".join([CLONE_BLOCK_A, CLONE_BLOCK_B, CLONE_BLOCK_B, CLONE_BLOCK_A])
            write_file(root / "inter.py", interleaved)
            buckets = smell_cli._collect_duplicate_buckets(root, [root / "inter.py"], 6)
            for hits in buckets.values():
                for entry in hits:
                    self.assertEqual(len(entry), 3)  # No full snippet text retained.
            merged = smell_cli._merge_duplicate_ranges(buckets)
            self.assertEqual(len(merged), 2)

    def test_speculative_generality_zero_and_one_subclass_and_pr_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_git_repo(root)
            write_file(
                root / "impls.py",
                "from abc import ABC\n"
                "class Storage(ABC): pass\n"
                "class S3Storage(Storage): pass\n"
                "class LocalStorage(Storage): pass\n",
            )
            git(root, "add", ".")
            git(root, "commit", "-m", "base")

            git(root, "checkout", "-b", "feat")
            write_file(
                root / "new_abs.py",
                "from abc import ABC, abstractmethod\n"
                "from typing import Protocol\n"
                "class Orphan(ABC):\n"
                "    @abstractmethod\n"
                "    def run(self): pass\n"
                "class IRepo(Protocol): pass\n"
                "class SqlRepo(IRepo): pass\n",
            )
            write_file(root / "impls.py", "from abc import ABC\nclass Storage(ABC): pass\nclass S3Storage(Storage): pass\nclass LocalStorage(Storage): pass\n# edit\n")
            git(root, "add", ".")
            git(root, "commit", "-m", "add abstracts")

            res = run_cli("--root", str(root), "--mode", "pr", "--base", "main", "--smell", "speculative-generality", "--format", "json")
            self.assertEqual(res.returncode, 0, res.stderr)
            syms = sorted(f["symbol"] for f in json.loads(res.stdout)["findings"])
            self.assertEqual(syms, ["IRepo", "Orphan"])

    def test_subdir_root_pr_and_git_history_and_divergent_topics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_git_repo(repo)
            api_file = repo / "packages" / "api" / "app.py"
            single_topic = repo / "packages" / "api" / "single.py"
            write_file(api_file, "x = 0\n")
            write_file(single_topic, "y = 0\n")
            git(repo, "add", ".")
            git(repo, "commit", "-m", "chore(setup): initial")

            scopes = ["auth", "billing", "export"]
            for i in range(15):
                write_file(api_file, f"x = {i + 1}\n")
                write_file(single_topic, f"y = {i + 1}\n")
                git(repo, "add", str(api_file))
                git(repo, "commit", "-m", f"feat({scopes[i % 3]}): update {i}")
                git(repo, "add", str(single_topic))
                git(repo, "commit", "-m", f"fix(auth): tweak {i}")

            git(repo, "checkout", "-b", "feat")
            write_file(api_file, "def f(a, b, c, d, e):\n    return a\n")
            git(repo, "add", str(api_file))
            git(repo, "commit", "-m", "feat(api): add params")

            api_root = repo / "packages" / "api"
            res_pr = run_cli("--root", str(api_root), "--mode", "pr", "--base", "main", "--smell", "long-parameter-list", "--format", "json")
            self.assertEqual(res_pr.returncode, 0, res_pr.stderr)
            pr_findings = json.loads(res_pr.stdout)["findings"]
            self.assertEqual(len(pr_findings), 1)
            self.assertEqual(pr_findings[0]["file"], "app.py")

            res_div = run_cli("--root", str(api_root), "--mode", "repo", "--smell", "divergent-change", "--format", "json")
            self.assertEqual(res_div.returncode, 0, res_div.stderr)
            div_findings = json.loads(res_div.stdout)["findings"]
            self.assertEqual([f["file"] for f in div_findings], ["app.py"])
            self.assertGreaterEqual(div_findings[0]["evidence"]["topic_count"], 3)

    def test_waivers_sarif_invalid_inputs_and_skip_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_file(root / "src.py", "def f(a, b, c, d, e):\n    return a\n")
            write_file(root / "migrations" / "m.py", "def g(a, b, c, d, e):\n    return a\n")
            write_file(root / "bundle.min.js", "function h(a,b,c,d,e){}\n")
            write_file(root / "App.swift", "func s(a: Int, b: Int, c: Int, d: Int, e: Int) {\n}\n")

            self.assertEqual(run_cli("--root", str(root / "missing")).returncode, 2)
            self.assertEqual(run_cli("--root", str(root), "--top", "-1").returncode, 2)

            sarif_res = run_cli("--root", str(root), "--smell", "long-parameter-list", "--format", "sarif")
            self.assertEqual(sarif_res.returncode, 0, sarif_res.stderr)
            sarif = json.loads(sarif_res.stdout)
            self.assertEqual(sarif["version"], "2.1.0")
            results = sarif["runs"][0]["results"]
            uris = sorted(r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in results)
            self.assertEqual(uris, ["App.swift", "src.py"])

            src_res = next(r for r in results if r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "src.py")
            fp = src_res["partialFingerprints"]["primaryLocationLineHash"]
            waive = run_cli(
                "--root",
                str(root),
                "--add-waiver",
                "--rule-id",
                "smell/long-parameter-list",
                "--fingerprint",
                fp,
                "--file",
                "src.py",
                "--reason",
                "Intentional signature",
            )
            self.assertEqual(waive.returncode, 0, waive.stderr)

            after = run_cli("--root", str(root), "--smell", "long-parameter-list", "--format", "json")
            self.assertEqual([f["file"] for f in json.loads(after.stdout)["findings"]], ["App.swift"])

            waiver_file = root / ".smell-waivers.json"
            waiver_file.write_text("{corrupt", encoding="utf-8")
            self.assertEqual(run_cli("--root", str(root), "--smell", "long-parameter-list").returncode, 2)
            self.assertEqual(
                run_cli(
                    "--root",
                    str(root),
                    "--add-waiver",
                    "--rule-id",
                    "smell/x",
                    "--fingerprint",
                    "abc",
                    "--reason",
                    "test",
                ).returncode,
                2,
            )
            self.assertEqual(waiver_file.read_text(encoding="utf-8"), "{corrupt")


if __name__ == "__main__":
    unittest.main()
