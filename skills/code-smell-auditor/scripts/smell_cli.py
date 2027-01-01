#!/usr/bin/env python3
"""Deterministic code-smell scanner with SARIF 2.1.0 output and hash-keyed waivers.

Supports PR mode (--mode pr, scanning full contents of files changed vs --base)
and whole-repo staged drain mode (--mode repo) across the 5 phases of the 23
Refactoring.Guru code smells. Uses Python's stdlib (ast + regex + git log) with
zero required third-party dependencies, and optionally delegates dead-code
scanning to `vulture` when available on PATH.

Automated checks:
- Python (.py): long-method, large-class, long-parameter-list, data-clumps,
  switch-statements, refused-bequest, lazy-class, speculative-generality,
  comments, feature-envy, inappropriate-intimacy, message-chains, middle-man,
  duplicate-code, dead-code (via vulture when installed), divergent-change,
  shotgun-surgery.
- Other languages: message-chains, switch-statements, long-parameter-list,
  duplicate-code, divergent-change, shotgun-surgery.
- LLM/manual review required (not statically implemented): primitive-obsession,
  temporary-field, data-class, alternative-classes-with-different-interfaces,
  incomplete-library-class, parallel-inheritance-hierarchies.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import itertools
import json
from pathlib import Path
import re
import shutil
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
}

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
}

PHASES: dict[int, list[str]] = {
    1: ["dead-code", "duplicate-code"],
    2: [
        "long-method",
        "large-class",
        "long-parameter-list",
        "data-clumps",
        "primitive-obsession",
    ],
    3: [
        "switch-statements",
        "temporary-field",
        "refused-bequest",
        "data-class",
        "lazy-class",
        "speculative-generality",
        "comments",
    ],
    4: [
        "feature-envy",
        "inappropriate-intimacy",
        "message-chains",
        "middle-man",
        "alternative-classes-with-different-interfaces",
        "incomplete-library-class",
    ],
    5: [
        "divergent-change",
        "shotgun-surgery",
        "parallel-inheritance-hierarchies",
    ],
}

ALL_SMELLS: set[str] = {s for group in PHASES.values() for s in group}

MANUAL_REVIEW_SMELLS: set[str] = {
    "primitive-obsession",
    "temporary-field",
    "data-class",
    "alternative-classes-with-different-interfaces",
    "incomplete-library-class",
    "parallel-inheritance-hierarchies",
}

FLUENT_METHODS = {
    "map",
    "filter",
    "reduce",
    "forEach",
    "flatMap",
    "sort",
    "slice",
    "join",
    "then",
    "catch",
    "finally",
    "pipe",
    "collect",
    "stream",
    "where",
    "select",
    "orderBy",
    "limit",
    "toList",
}

DTO_DECORATORS = {"dataclass", "define", "frozen", "mutable", "attrs", "s"}
EXEMPT_LAZY_BASES = (
    "Error",
    "Exception",
    "Protocol",
    "ABC",
    "NamedTuple",
    "TypedDict",
    "BaseModel",
    "Enum",
    "IntEnum",
    "StrEnum",
)

GENERIC_FUNC_DECL_RE = re.compile(
    r"^\s*(?:(?:export|default|public|private|protected|internal|static|async|override|final|virtual|suspend)\s+)*"
    r"(?:function\s+|def\s+|func\s+|fn\s+|fun\s+|[\w<>\[\], ?]+\s+)"
    r"([A-Za-z_]\w*)\s*(?:<[^>{}()]*>)?\s*\(([^()]{15,})\)\s*(?::\s*[^={;]+)?\s*(?:\{|=>|:)"
)


@dataclass(frozen=True)
class ScanContext:
    rel_path: str
    lines: list[str]
    active: set[str]


@dataclass
class Finding:
    smell_id: str
    file: str
    start_line: int
    end_line: int
    symbol: str
    message: str
    severity: str = "warning"
    score: float = 1.0
    evidence: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""

    @property
    def rule_id(self) -> str:
        return f"smell/{self.smell_id}"


def compute_fingerprint(smell_id: str, file_path: str, symbol: str, snippet: str) -> str:
    normalized = re.sub(r"\s+", " ", snippet.strip())
    payload = f"{smell_id}|{file_path}|{symbol}|{normalized}".encode("utf-8", "ignore")
    return hashlib.sha256(payload).hexdigest()[:16]


def is_skipped(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return True
    return any(part in SKIP_DIRS for part in rel_parts)


def load_waivers(waiver_path: Path) -> set[tuple[str, str]]:
    if not waiver_path.exists():
        return set()
    try:
        data = json.loads(waiver_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return set()
    return {
        (entry["ruleId"], entry["fingerprint"])
        for entry in data.get("waivers", [])
        if entry.get("ruleId") and entry.get("fingerprint")
    }


def save_waiver(
    waiver_path: Path, rule_id: str, fingerprint: str, file_path: str, reason: str
) -> None:
    data: dict[str, Any] = {"version": 1, "waivers": []}
    if waiver_path.exists():
        try:
            data = json.loads(waiver_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    waivers = data.setdefault("waivers", [])
    for entry in waivers:
        if entry.get("ruleId") == rule_id and entry.get("fingerprint") == fingerprint:
            entry["reason"] = reason
            waiver_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            return
    waivers.append(
        {"ruleId": rule_id, "fingerprint": fingerprint, "file": file_path, "reason": reason}
    )
    waiver_path.parent.mkdir(parents=True, exist_ok=True)
    waiver_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def collect_files(root: Path, mode: str, base: str) -> list[Path]:
    if mode == "pr":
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
        paths = []
        for line in proc.stdout.splitlines():
            p = (root / line.strip()).resolve()
            if p.is_file() and p.suffix in CODE_EXTS and not is_skipped(p, root):
                paths.append(p)
        return sorted(set(paths))

    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and p.suffix in CODE_EXTS and not is_skipped(p, root)
    )


def split_top_level_params(raw_params: str) -> list[str]:
    """Split a parameter list by top-level commas, ignoring nested <>, (), [], {}."""
    params: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in raw_params:
        if ch in "<([{":
            depth += 1
            buf.append(ch)
        elif ch in ">)]}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            token = "".join(buf).strip()
            if token:
                params.append(token)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        params.append(tail)
    return params


def _check_feature_envy(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    snippet: str,
    params: list[str],
) -> Finding | None:
    self_access = 0
    foreign: Counter[str] = Counter()
    param_set = set(params)
    for sub in ast.walk(node):
        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
            if sub.value.id in ("self", "cls"):
                self_access += 1
            elif sub.value.id in param_set:
                foreign[sub.value.id] += 1
    if not foreign:
        return None
    top_obj, top_cnt = foreign.most_common(1)[0]
    if top_cnt < 4 or top_cnt <= self_access:
        return None
    end = getattr(node, "end_lineno", node.lineno)
    return Finding(
        smell_id="feature-envy",
        file=rel_path,
        start_line=node.lineno,
        end_line=end,
        symbol=node.name,
        message=f"Method '{node.name}' accesses '{top_obj}' {top_cnt}x vs self {self_access}x.",
        score=float(top_cnt - self_access),
        evidence={
            "foreign_object": top_obj,
            "foreign_accesses": top_cnt,
            "self_accesses": self_access,
        },
        fingerprint=compute_fingerprint("feature-envy", rel_path, node.name, snippet),
    )


def _check_long_method_and_params(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
    params: list[str],
    loc: int,
    snippet: str,
) -> list[Finding]:
    findings: list[Finding] = []
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    if "long-method" in ctx.active and loc > 40:
        findings.append(
            Finding(
                smell_id="long-method",
                file=ctx.rel_path,
                start_line=start,
                end_line=end,
                symbol=node.name,
                message=f"Method '{node.name}' is {loc} lines (threshold: 40).",
                score=float(loc),
                evidence={"loc": loc},
                fingerprint=compute_fingerprint("long-method", ctx.rel_path, node.name, snippet),
            )
        )
    if "long-parameter-list" in ctx.active and len(params) > 4:
        findings.append(
            Finding(
                smell_id="long-parameter-list",
                file=ctx.rel_path,
                start_line=start,
                end_line=start,
                symbol=node.name,
                message=f"Method '{node.name}' takes {len(params)} parameters (threshold: 4).",
                score=float(len(params)),
                evidence={"param_count": len(params), "params": params},
                fingerprint=compute_fingerprint(
                    "long-parameter-list", ctx.rel_path, node.name, ",".join(params)
                ),
            )
        )
    return findings


def _check_function_comments(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
    loc: int,
    snippet: str,
) -> Finding | None:
    if "comments" not in ctx.active or loc < 10:
        return None
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    comment_lines = sum(1 for ln in ctx.lines[start:end] if ln.strip().startswith("#"))
    ratio = comment_lines / max(1, loc)
    if comment_lines < 5 or ratio <= 0.25:
        return None
    return Finding(
        smell_id="comments",
        file=ctx.rel_path,
        start_line=start,
        end_line=end,
        symbol=node.name,
        message=f"Method '{node.name}' has {comment_lines} inline comments ({ratio:.0%}).",
        score=ratio * 100,
        evidence={"comment_lines": comment_lines, "ratio": round(ratio, 2)},
        fingerprint=compute_fingerprint("comments", ctx.rel_path, node.name, snippet),
    )


def _check_inappropriate_intimacy(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
) -> Finding | None:
    if "inappropriate-intimacy" not in ctx.active:
        return None
    priv_hits = sorted(
        {
            f"{sub.value.id}.{sub.attr}"
            for sub in ast.walk(node)
            if isinstance(sub, ast.Attribute)
            and isinstance(sub.value, ast.Name)
            and sub.value.id not in ("self", "cls")
            and sub.attr.startswith("_")
            and not sub.attr.startswith("__")
        }
    )
    if not priv_hits:
        return None
    end = getattr(node, "end_lineno", node.lineno)
    return Finding(
        smell_id="inappropriate-intimacy",
        file=ctx.rel_path,
        start_line=node.lineno,
        end_line=end,
        symbol=node.name,
        message=f"Accesses private member(s) of another object: {', '.join(priv_hits[:3])}.",
        score=float(len(priv_hits)),
        evidence={"private_accesses": priv_hits},
        fingerprint=compute_fingerprint(
            "inappropriate-intimacy", ctx.rel_path, node.name, ",".join(priv_hits)
        ),
    )


def _check_switch_statements(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
) -> Finding | None:
    if "switch-statements" not in ctx.active:
        return None
    for sub in ast.walk(node):
        if isinstance(sub, ast.If):
            depth, cur = 1, sub
            while len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
                depth += 1
                cur = cur.orelse[0]
            if depth >= 4:
                return Finding(
                    smell_id="switch-statements",
                    file=ctx.rel_path,
                    start_line=sub.lineno,
                    end_line=getattr(sub, "end_lineno", sub.lineno),
                    symbol=node.name,
                    message=f"Long if/elif chain ({depth} branches) in '{node.name}'.",
                    score=float(depth),
                    evidence={"branches": depth},
                    fingerprint=compute_fingerprint(
                        "switch-statements", ctx.rel_path, node.name, ctx.lines[sub.lineno - 1]
                    ),
                )
    return None


def _check_function_smells(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
    is_method: bool,
    param_sets: list[tuple[str, int, str, tuple[str, ...]]],
) -> list[Finding]:
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    loc = end - start + 1
    snippet = "\n".join(ctx.lines[start - 1 : min(end, start + 30)])
    raw_args = [a.arg for a in node.args.args]
    params = [a for a in raw_args if a not in ("self", "cls")] + [
        a.arg for a in node.args.kwonlyargs
    ]
    if len(params) >= 3:
        param_sets.append((ctx.rel_path, start, node.name, tuple(sorted(params))))

    findings = _check_long_method_and_params(node, ctx, params, loc, snippet)
    for finding in (
        _check_function_comments(node, ctx, loc, snippet),
        _check_feature_envy(node, ctx.rel_path, snippet, params)
        if "feature-envy" in ctx.active and is_method
        else None,
        _check_inappropriate_intimacy(node, ctx),
        _check_switch_statements(node, ctx),
    ):
        if finding:
            findings.append(finding)
    return findings


def _is_dto_or_exempt_class(node: ast.ClassDef, bases: list[str]) -> bool:
    if any(b.endswith(EXEMPT_LAZY_BASES) for b in bases):
        return True
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Name) and target.id in DTO_DECORATORS:
            return True
        if isinstance(target, ast.Attribute) and target.attr in DTO_DECORATORS:
            return True
    return False


def _check_middle_man(
    node: ast.ClassDef,
    ctx: ScanContext,
    methods: list[ast.FunctionDef | ast.AsyncFunctionDef],
    snippet: str,
) -> Finding | None:
    if "middle-man" not in ctx.active or len(methods) < 3:
        return None
    non_dunder = [m for m in methods if not m.name.startswith("__")]
    delegating = sum(
        1
        for m in non_dunder
        if len(m.body) == 1
        and isinstance(m.body[0], ast.Return)
        and isinstance(m.body[0].value, ast.Call)
        and isinstance(m.body[0].value.func, ast.Attribute)
    )
    if len(non_dunder) < 3 or (delegating / len(non_dunder)) < 0.5:
        return None
    end = getattr(node, "end_lineno", node.lineno)
    return Finding(
        smell_id="middle-man",
        file=ctx.rel_path,
        start_line=node.lineno,
        end_line=end,
        symbol=node.name,
        message=f"Class '{node.name}' delegates {delegating}/{len(non_dunder)} methods directly.",
        score=float(delegating),
        evidence={"delegating": delegating, "total": len(non_dunder)},
        fingerprint=compute_fingerprint("middle-man", ctx.rel_path, node.name, snippet),
    )


def _check_class_smells(
    node: ast.ClassDef,
    ctx: ScanContext,
    bases_out: list[tuple[str, str, str, int]],
) -> list[Finding]:
    findings: list[Finding] = []
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    loc = end - start + 1
    methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
    for b in bases:
        bases_out.append((b, node.name, ctx.rel_path, start))

    snippet = "\n".join(ctx.lines[start - 1 : min(end, start + 25)])
    if "large-class" in ctx.active and (loc > 300 or len(methods) > 15):
        findings.append(
            Finding(
                smell_id="large-class",
                file=ctx.rel_path,
                start_line=start,
                end_line=end,
                symbol=node.name,
                message=f"Class '{node.name}' has {loc} lines and {len(methods)} methods.",
                score=float(loc + len(methods) * 10),
                evidence={"loc": loc, "methods": len(methods)},
                fingerprint=compute_fingerprint("large-class", ctx.rel_path, node.name, snippet),
            )
        )

    if "lazy-class" in ctx.active and loc < 15 and len(methods) <= 1:
        if not _is_dto_or_exempt_class(node, bases):
            findings.append(
                Finding(
                    smell_id="lazy-class",
                    file=ctx.rel_path,
                    start_line=start,
                    end_line=end,
                    symbol=node.name,
                    message=f"Class '{node.name}' has only {len(methods)} method(s) and {loc} lines.",
                    score=float(20 - loc),
                    evidence={"loc": loc, "methods": len(methods)},
                    fingerprint=compute_fingerprint("lazy-class", ctx.rel_path, node.name, snippet),
                )
            )

    if "refused-bequest" in ctx.active and bases:
        refused = [
            m.name for m in methods if len(m.body) == 1 and isinstance(m.body[0], (ast.Pass, ast.Raise))
        ]
        if refused:
            findings.append(
                Finding(
                    smell_id="refused-bequest",
                    file=ctx.rel_path,
                    start_line=start,
                    end_line=end,
                    symbol=node.name,
                    message=f"Subclass '{node.name}' has empty/raising overrides: {', '.join(refused)}.",
                    score=float(len(refused)),
                    evidence={"refused_methods": refused},
                    fingerprint=compute_fingerprint("refused-bequest", ctx.rel_path, node.name, ",".join(refused)),
                )
            )

    middle_man = _check_middle_man(node, ctx, methods, snippet)
    if middle_man:
        findings.append(middle_man)
    return findings


def _check_message_chains(rel_path: str, lines: list[str], pattern: str) -> list[Finding]:
    findings: list[Finding] = []
    for idx, line in enumerate(lines, start=1):
        for match in re.finditer(pattern, line):
            chain = match.group(0)
            parts = re.findall(r"(?:\.|->)([A-Za-z_]\w*)\(", chain)
            if parts and not all(p in FLUENT_METHODS for p in parts):
                findings.append(
                    Finding(
                        smell_id="message-chains",
                        file=rel_path,
                        start_line=idx,
                        end_line=idx,
                        symbol=parts[0],
                        message=f"Message chain of depth {len(parts)}: '{chain[:60]}'.",
                        score=float(len(parts)),
                        evidence={"depth": len(parts)},
                        fingerprint=compute_fingerprint("message-chains", rel_path, parts[0], chain),
                    )
                )
    return findings


def scan_python_file(
    rel_path: str, source: str, lines: list[str], active: set[str]
) -> tuple[list[Finding], dict[str, Any]]:
    findings: list[Finding] = []
    meta: dict[str, Any] = {"param_sets": [], "bases": []}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings, meta

    class_methods = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for child in node.body
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    ctx = ScanContext(rel_path=rel_path, lines=lines, active=active)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            raw_args = [a.arg for a in node.args.args]
            is_method = id(node) in class_methods and bool(raw_args) and raw_args[0] in ("self", "cls")
            findings.extend(_check_function_smells(node, ctx, is_method, meta["param_sets"]))
        elif isinstance(node, ast.ClassDef):
            findings.extend(_check_class_smells(node, ctx, meta["bases"]))

    if "message-chains" in active:
        findings.extend(
            _check_message_chains(rel_path, lines, r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*\([^()]*\)){3,}")
        )
    return findings, meta


def scan_generic_file(rel_path: str, lines: list[str], active: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    if "message-chains" in active:
        findings.extend(
            _check_message_chains(
                rel_path, lines, r"\b[A-Za-z_]\w*(?:(?:\.|->)[A-Za-z_]\w*\([^()]*\)){3,}"
            )
        )

    if "switch-statements" in active:
        for idx, line in enumerate(lines, start=1):
            if re.search(r"\bswitch\s*\(", line):
                window = "\n".join(lines[idx - 1 : min(len(lines), idx + 60)])
                cases = len(re.findall(r"\bcase\b", window))
                if cases >= 4:
                    findings.append(
                        Finding(
                            smell_id="switch-statements",
                            file=rel_path,
                            start_line=idx,
                            end_line=idx,
                            symbol="switch",
                            message=f"Switch statement with {cases} cases.",
                            score=float(cases),
                            evidence={"cases": cases},
                            fingerprint=compute_fingerprint("switch-statements", rel_path, "switch", line),
                        )
                    )

    if "long-parameter-list" in active:
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "*", "#")):
                continue
            m = GENERIC_FUNC_DECL_RE.match(line)
            if not m:
                continue
            name, raw_params = m.group(1), m.group(2)
            if name in ("if", "for", "while", "switch", "catch", "return", "new"):
                continue
            params = split_top_level_params(raw_params)
            if len(params) > 4:
                findings.append(
                    Finding(
                        smell_id="long-parameter-list",
                        file=rel_path,
                        start_line=idx,
                        end_line=idx,
                        symbol=name,
                        message=f"Function '{name}' has {len(params)} parameters (threshold: 4).",
                        score=float(len(params)),
                        evidence={"param_count": len(params)},
                        fingerprint=compute_fingerprint("long-parameter-list", rel_path, name, raw_params),
                    )
                )
    return findings


def _collect_duplicate_buckets(
    root: Path, files: list[Path], min_lines: int
) -> dict[str, list[tuple[str, int, int, str]]]:
    buckets: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    for p in files:
        rel = str(p.relative_to(root))
        try:
            raw_lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        cleaned = [
            (i + 1, re.sub(r"\s+", " ", ln.strip()))
            for i, ln in enumerate(raw_lines)
            if ln.strip() and not ln.strip().startswith(("#", "//", "/*", "*"))
        ]
        for i in range(0, max(0, len(cleaned) - min_lines + 1)):
            window = cleaned[i : i + min_lines]
            text = "\n".join(x[1] for x in window)
            if len(text) < 120:
                continue
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            buckets[digest].append((rel, window[0][0], window[-1][0], text))
    return buckets


def _merge_duplicate_ranges(
    buckets: dict[str, list[tuple[str, int, int, str]]]
) -> list[Finding]:
    pair_ranges: dict[tuple[str, str], list[tuple[int, int, int, int]]] = defaultdict(list)
    for hits in buckets.values():
        if len(hits) < 2:
            continue
        f1, s1, e1, _ = hits[0]
        for f2, s2, e2, _ in hits[1:]:
            if (f1, s1) == (f2, s2):
                continue
            pair_ranges[(f1, f2)].append((s1, e1, s2, e2))

    findings: list[Finding] = []
    for (f1, f2), ranges in pair_ranges.items():
        ranges.sort()
        merged: list[list[int]] = []
        for s1, e1, s2, e2 in ranges:
            if merged and s1 <= merged[-1][1] + 2 and s2 <= merged[-1][3] + 2:
                merged[-1][1] = max(merged[-1][1], e1)
                merged[-1][3] = max(merged[-1][3], e2)
            else:
                merged.append([s1, e1, s2, e2])
        for s1, e1, s2, e2 in merged:
            span = e1 - s1 + 1
            fp = compute_fingerprint("duplicate-code", f1, f"{f2}:{s2}", f"{f1}:{s1}-{e1}|{f2}:{s2}-{e2}")
            findings.append(
                Finding(
                    smell_id="duplicate-code",
                    file=f1,
                    start_line=s1,
                    end_line=e1,
                    symbol=f"clone-{fp[:6]}",
                    message=f"Duplicate block ({span} lines) also found at {f2}:{s2}-{e2}.",
                    score=float(span),
                    evidence={"duplicate_of": f"{f2}:{s2}-{e2}", "span_lines": span},
                    fingerprint=fp,
                )
            )
    return findings


def scan_duplicates(root: Path, files: list[Path], min_lines: int = 6) -> list[Finding]:
    buckets = _collect_duplicate_buckets(root, files, min_lines)
    return _merge_duplicate_ranges(buckets)


def _parse_git_commits(stdout: str) -> list[list[str]]:
    commits: list[list[str]] = []
    current: list[str] = []
    for line in stdout.splitlines():
        if line.startswith("COMMIT:"):
            if current:
                commits.append(current)
            current = []
        elif line.strip():
            current.append(line.strip())
    if current:
        commits.append(current)
    return commits


def _compute_churn_and_cochange(
    commits: list[list[str]],
) -> tuple[Counter[str], dict[str, Counter[str]]]:
    churn: Counter[str] = Counter()
    cochange: dict[str, Counter[str]] = defaultdict(Counter)
    for cfiles in commits:
        unique = sorted(set(cfiles))
        for f in unique:
            churn[f] += 1
        if 2 <= len(unique) <= 20:
            for f in unique:
                for other in unique:
                    if f != other:
                        cochange[f][other] += 1
    return churn, cochange


def _find_divergent_change(
    root: Path, churn: Counter[str], allowed_files: set[str] | None
) -> list[Finding]:
    findings: list[Finding] = []
    for f, count in churn.most_common(50):
        if allowed_files is not None and f not in allowed_files:
            continue
        if count >= 15 and (root / f).is_file():
            findings.append(
                Finding(
                    smell_id="divergent-change",
                    file=f,
                    start_line=1,
                    end_line=1,
                    symbol=Path(f).name,
                    message=f"File '{f}' changed in {count} commits over 6 months (high churn).",
                    score=float(count),
                    evidence={"commits_6m": count},
                    fingerprint=compute_fingerprint("divergent-change", f, Path(f).name, f),
                )
            )
    return findings


def _find_shotgun_surgery(
    root: Path,
    churn: Counter[str],
    cochange: dict[str, Counter[str]],
    allowed_files: set[str] | None,
) -> list[Finding]:
    findings: list[Finding] = []
    for f, peers in cochange.items():
        if allowed_files is not None and f not in allowed_files:
            continue
        total = churn[f]
        if total < 5 or not (root / f).is_file():
            continue
        coupled = [p for p, cnt in peers.items() if cnt / total >= 0.5]
        if len(coupled) >= 4:
            findings.append(
                Finding(
                    smell_id="shotgun-surgery",
                    file=f,
                    start_line=1,
                    end_line=1,
                    symbol=Path(f).name,
                    message=f"Editing '{f}' co-changes {len(coupled)} other files in >=50% of commits.",
                    score=float(len(coupled)),
                    evidence={"coupled_files": coupled[:8], "commits": total},
                    fingerprint=compute_fingerprint(
                        "shotgun-surgery", f, Path(f).name, ",".join(sorted(coupled[:8]))
                    ),
                )
            )
    return findings


def scan_git_history(
    root: Path, active: set[str], allowed_files: set[str] | None = None
) -> list[Finding]:
    proc = subprocess.run(
        ["git", "log", "--since=6 months ago", "--name-only", "--pretty=format:COMMIT:%H"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []

    churn, cochange = _compute_churn_and_cochange(_parse_git_commits(proc.stdout))
    findings: list[Finding] = []
    if "divergent-change" in active:
        findings.extend(_find_divergent_change(root, churn, allowed_files))
    if "shotgun-surgery" in active:
        findings.extend(_find_shotgun_surgery(root, churn, cochange, allowed_files))
    return findings


def run_optional_external(
    root: Path, active: set[str], allowed_files: set[str] | None = None
) -> list[Finding]:
    findings: list[Finding] = []
    if "dead-code" not in active:
        return findings
    if not shutil.which("vulture"):
        print(
            "Note: 'vulture' not found on PATH; skipping Python dead-code scan.",
            file=sys.stderr,
        )
        return findings

    proc = subprocess.run(
        ["vulture", str(root), "--min-confidence", "80"],
        capture_output=True,
        text=True,
        check=False,
    )
    for line in proc.stdout.splitlines():
        m = re.match(r"^(.+?):(\d+):\s+(.*)$", line)
        if not m:
            continue
        fpath, ln, msg = m.group(1), int(m.group(2)), m.group(3)
        p = Path(fpath).resolve()
        if is_skipped(p, root):
            continue
        rel = str(p.relative_to(root.resolve()))
        if allowed_files is not None and rel not in allowed_files:
            continue
        findings.append(
            Finding(
                smell_id="dead-code",
                file=rel,
                start_line=ln,
                end_line=ln,
                symbol="unused",
                message=msg,
                score=10.0,
                fingerprint=compute_fingerprint("dead-code", rel, "unused", msg),
            )
        )
    return findings


def to_sarif(findings: list[Finding]) -> dict[str, Any]:
    rules = {}
    results = []
    for f in findings:
        rules.setdefault(
            f.rule_id,
            {"id": f.rule_id, "name": f.smell_id, "shortDescription": {"text": f.smell_id}},
        )
        results.append(
            {
                "ruleId": f.rule_id,
                "level": f.severity,
                "message": {"text": f.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.file},
                            "region": {"startLine": f.start_line, "endLine": f.end_line},
                        }
                    }
                ],
                "partialFingerprints": {"primaryLocationLineHash": f.fingerprint},
                "properties": {"symbol": f.symbol, "score": f.score, "evidence": f.evidence},
            }
        )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "code-smell-auditor",
                        "version": "1.0.0",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
            }
        ],
    }


def _collect_all_findings(
    root: Path, files: list[Path], active: set[str], allowed_files: set[str] | None
) -> list[Finding]:
    findings: list[Finding] = []
    all_param_sets: list[tuple[str, int, str, tuple[str, ...]]] = []
    all_bases: dict[str, list[tuple[str, str, int]]] = defaultdict(list)

    for p in files:
        rel = str(p.relative_to(root))
        try:
            source = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = source.splitlines()
        if p.suffix == ".py":
            f_list, meta = scan_python_file(rel, source, lines, active)
            findings.extend(f_list)
            all_param_sets.extend(meta["param_sets"])
            for base_name, cls_name, fpath, ln in meta["bases"]:
                all_bases[base_name].append((cls_name, fpath, ln))
        else:
            findings.extend(scan_generic_file(rel, lines, active))

    if "data-clumps" in active:
        clump_counts: Counter[tuple[str, ...]] = Counter()
        clump_locs: dict[tuple[str, ...], list[str]] = defaultdict(list)
        for rel, ln, fn, params in all_param_sets:
            for combo in itertools.combinations(sorted(set(params)), 3):
                clump_counts[combo] += 1
                clump_locs[combo].append(f"{rel}:{ln}({fn})")
        for key, cnt in clump_counts.items():
            if cnt >= 3:
                fpath, rest = clump_locs[key][0].split(":", 1)
                ln = int(rest.split("(")[0])
                findings.append(
                    Finding(
                        smell_id="data-clumps",
                        file=fpath,
                        start_line=ln,
                        end_line=ln,
                        symbol=",".join(key),
                        message=f"Parameter clump ({', '.join(key)}) repeated {cnt} times.",
                        score=float(cnt * 3),
                        evidence={"locations": clump_locs[key][:6]},
                        fingerprint=compute_fingerprint("data-clumps", fpath, ",".join(key), str(key)),
                    )
                )

    if "speculative-generality" in active:
        for base_name, subs in all_bases.items():
            if len(subs) == 1 and base_name.startswith(("Abstract", "Base")):
                cls_name, fpath, ln = subs[0]
                findings.append(
                    Finding(
                        smell_id="speculative-generality",
                        file=fpath,
                        start_line=ln,
                        end_line=ln,
                        symbol=base_name,
                        message=f"Abstract/base class '{base_name}' has only 1 subclass ('{cls_name}').",
                        score=5.0,
                        evidence={"subclass": cls_name},
                        fingerprint=compute_fingerprint("speculative-generality", fpath, base_name, cls_name),
                    )
                )

    if "duplicate-code" in active:
        findings.extend(scan_duplicates(root, files))
    if active & {"divergent-change", "shotgun-surgery"}:
        findings.extend(scan_git_history(root, active, allowed_files))
    findings.extend(run_optional_external(root, active, allowed_files))
    return findings


def _format_output(
    fmt: str, filtered: list[Finding], top_findings: list[Finding], progress_hash: str
) -> str:
    if fmt == "sarif":
        return json.dumps(to_sarif(top_findings), indent=2)
    if fmt == "json":
        return json.dumps(
            {
                "total_remaining": len(filtered),
                "progress_hash": progress_hash,
                "findings": [f.__dict__ for f in top_findings],
            },
            indent=2,
        )
    rows = [f"total_remaining={len(filtered)} showing={len(top_findings)} progress_hash={progress_hash}"]
    for idx, f in enumerate(top_findings, start=1):
        rows.append(
            f"{idx}. [{f.rule_id}] {f.file}:{f.start_line} ({f.symbol}) fp={f.fingerprint} - {f.message}"
        )
    return "\n".join(rows)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deterministic code-smell scanner.")
    parser.add_argument("--mode", choices=["pr", "repo"], default="repo")
    parser.add_argument("--root", default=".")
    parser.add_argument("--base", default="main")
    parser.add_argument("--phase", type=int, choices=[1, 2, 3, 4, 5], default=None)
    parser.add_argument("--smell", default=None, help="Single smell slug to scan.")
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        help="Top N findings (defaults to 0/all for sarif, 10 for summary/json).",
    )
    parser.add_argument("--waivers", default=".smell-waivers.json")
    parser.add_argument("--format", choices=["summary", "sarif", "json"], default="summary")
    parser.add_argument("--out", default=None, help="Optional output file path.")
    parser.add_argument("--add-waiver", action="store_true")
    parser.add_argument("--rule-id", default="")
    parser.add_argument("--fingerprint", default="")
    parser.add_argument("--file", dest="waiver_file", default="")
    parser.add_argument("--reason", default="")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    root = Path(args.root).resolve()
    waiver_path = (root / args.waivers).resolve()

    if args.add_waiver:
        if not (args.rule_id and args.fingerprint and args.reason):
            print("Error: --add-waiver requires --rule-id, --fingerprint, and --reason", file=sys.stderr)
            return 2
        save_waiver(waiver_path, args.rule_id, args.fingerprint, args.waiver_file, args.reason)
        print(f"Recorded waiver for {args.rule_id} ({args.fingerprint}) in {waiver_path}")
        return 0

    if args.smell:
        if args.smell not in ALL_SMELLS:
            print(f"Error: unknown smell '{args.smell}'. Valid slugs: {', '.join(sorted(ALL_SMELLS))}", file=sys.stderr)
            return 2
        if args.smell in MANUAL_REVIEW_SMELLS:
            print(f"Note: '{args.smell}' requires LLM/manual semantic review (no static detector implemented).", file=sys.stderr)
        active = {args.smell}
    else:
        active = set(PHASES[args.phase]) if args.phase else set(ALL_SMELLS)

    try:
        files = collect_files(root, args.mode, args.base)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    allowed_files = {str(p.relative_to(root)) for p in files} if args.mode == "pr" else None
    findings = _collect_all_findings(root, files, active, allowed_files)
    waived = load_waivers(waiver_path)
    filtered = sorted(
        (f for f in findings if (f.rule_id, f.fingerprint) not in waived),
        key=lambda f: (-f.score, f.file, f.start_line),
    )

    effective_top = (0 if args.format == "sarif" else 10) if args.top is None else args.top
    top_findings = filtered[:effective_top] if effective_top > 0 else filtered
    progress_hash = hashlib.sha256(
        "|".join(f"{f.rule_id}:{f.fingerprint}" for f in filtered).encode("utf-8")
    ).hexdigest()[:12]

    output = _format_output(args.format, filtered, top_findings, progress_hash)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
