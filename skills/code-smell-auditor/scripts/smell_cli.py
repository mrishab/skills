#!/usr/bin/env python3
"""Deterministic code-smell scanner with SARIF 2.1.0 output and hash-keyed waivers.

Supports PR mode (--mode pr, scanning full contents of files changed vs --base)
and whole-repo staged drain mode (--mode repo) across the 5 phases of the 23
Refactoring.Guru code smells. Uses Python's stdlib (ast + regex + git log) with
zero required third-party dependencies, and optionally delegates dead-code
scanning to `vulture` when available on PATH.

Automated checks:
- Python (.py): long-method, large-class, long-parameter-list, data-clumps,
  switch-statements (if/elif and match/case), refused-bequest, lazy-class,
  speculative-generality, comments, feature-envy, inappropriate-intimacy
  (private-member access), message-chains, middle-man, duplicate-code,
  dead-code (via vulture when installed), divergent-change, shotgun-surgery.
- Other languages: message-chains, switch-statements, long-parameter-list
  (including arrow functions), duplicate-code, divergent-change, shotgun-surgery.
- LLM/manual review required: primitive-obsession, temporary-field, data-class,
  alternative-classes-with-different-interfaces, incomplete-library-class,
  parallel-inheritance-hierarchies (plus bidirectional import cycles for
  inappropriate-intimacy).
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
ABSTRACT_BASE_NAMES = {"ABC", "Protocol", "ABCMeta"}
REFUSED_EXCEPTIONS = {"NotImplementedError", "UnsupportedOperationException"}
NON_FUNC_KEYWORDS = {
    "if",
    "elif",
    "else",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
    "do",
    "sizeof",
    "typeof",
}
GENERIC_TOPIC_VERBS = {
    "fix",
    "feat",
    "update",
    "updates",
    "updated",
    "chore",
    "refactor",
    "add",
    "added",
    "remove",
    "removed",
    "bump",
    "tweak",
    "change",
    "changes",
    "style",
    "docs",
    "test",
    "tests",
    "wip",
    "the",
    "and",
    "for",
    "with",
    "from",
    "into",
}

GENERIC_FUNC_DECL_RE = re.compile(
    r"^\s*(?:(?:export|default|public|private|protected|internal|static|async|override|final|virtual|suspend)\s+)*"
    r"(?:function\s+|def\s+|func\s+|fn\s+|fun\s+|[\w<>\[\], ?]+\s+)"
    r"([A-Za-z_]\w*)\s*(?:<[^>{}()]*>)?\s*\(([^()]*)\)\s*(?::\s*[^={;]+)?\s*(?:\{|=>)"
)
GENERIC_ARROW_FUNC_RE = re.compile(
    r"^\s*(?:(?:export|public|private|protected|readonly|static)\s+)*"
    r"(?:(?:const|let|var)\s+)?([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*"
    r"(?:async\s+)?(?:<[^>{}()]*>\s*)?\(([^()]*)\)\s*(?::\s*[^=]+)?=>"
)
CONVENTIONAL_COMMIT_RE = re.compile(r"^[a-z]+(?:\(([^)]+)\))?!?:")


@dataclass(frozen=True)
class ScanContext:
    rel_path: str
    lines: list[str]
    active: set[str]


@dataclass(frozen=True)
class ScanRequest:
    root: Path
    active: set[str]
    mode: str
    base: str
    allowed_files: set[str] | None = None


@dataclass(frozen=True)
class FunctionInfo:
    node: ast.FunctionDef | ast.AsyncFunctionDef
    params: list[str]
    exec_loc: int
    snippet: str


@dataclass(frozen=True)
class ClassInfo:
    node: ast.ClassDef
    methods: list[ast.FunctionDef | ast.AsyncFunctionDef]
    bases: list[str]
    snippet: str


@dataclass(frozen=True)
class WaiverEntry:
    rule_id: str
    fingerprint: str
    file_path: str
    reason: str


@dataclass
class ParamSetRecord:
    rel_path: str
    line: int
    symbol: str
    params: frozenset[str]


@dataclass
class ClassMeta:
    name: str
    rel_path: str
    line: int
    bases: list[str]
    is_abstract: bool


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


def _validate_root(raw_root: str) -> Path:
    root = Path(raw_root).resolve()
    if not root.exists():
        raise ValueError(f"Root path '{raw_root}' does not exist.")
    if not root.is_dir():
        raise ValueError(f"Root path '{raw_root}' is not a directory.")
    return root


def _rel_posix(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def is_skipped(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return True
    if any(part in SKIP_DIRS for part in rel_parts):
        return True
    return any(path.name.endswith(suffix) for suffix in SKIP_SUFFIXES)


def _is_test_path(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    name = Path(rel_path).name
    return (
        any(p in ("test", "tests", "__tests__") for p in parts)
        or name.startswith("test_")
        or name.endswith(("_test.py", ".test.ts", ".test.js", ".spec.ts", ".spec.js"))
    )


def _read_waiver_doc(waiver_path: Path) -> dict[str, Any]:
    if not waiver_path.exists():
        return {"version": 1, "waivers": []}
    try:
        data = json.loads(waiver_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"Malformed or unreadable waiver file '{waiver_path}': {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("waivers", []), list):
        raise ValueError(
            f"Malformed waiver file '{waiver_path}': expected JSON object with 'waivers' list."
        )
    return data


def load_waivers(waiver_path: Path) -> set[tuple[str, str]]:
    data = _read_waiver_doc(waiver_path)
    return {
        (entry["ruleId"], entry["fingerprint"])
        for entry in data.get("waivers", [])
        if isinstance(entry, dict) and entry.get("ruleId") and entry.get("fingerprint")
    }


def save_waiver(waiver_path: Path, entry: WaiverEntry) -> None:
    data = _read_waiver_doc(waiver_path)
    waivers = data.setdefault("waivers", [])
    for existing in waivers:
        if (
            isinstance(existing, dict)
            and existing.get("ruleId") == entry.rule_id
            and existing.get("fingerprint") == entry.fingerprint
        ):
            existing["reason"] = entry.reason
            existing["file"] = entry.file_path
            break
    else:
        waivers.append(
            {
                "ruleId": entry.rule_id,
                "fingerprint": entry.fingerprint,
                "file": entry.file_path,
                "reason": entry.reason,
            }
        )
    waiver_path.parent.mkdir(parents=True, exist_ok=True)
    waiver_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _git_toplevel(root: Path) -> Path | None:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    return Path(proc.stdout.strip()).resolve()


def _collect_pr_files(root: Path, base: str) -> list[Path]:
    toplevel = _git_toplevel(root)
    if toplevel is None:
        raise RuntimeError(f"Not inside a git repository: '{root}'.")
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
    paths = [
        (toplevel / line.strip()).resolve()
        for line in proc.stdout.splitlines()
        if line.strip()
    ]
    return sorted({p for p in paths if p.is_file() and p.suffix in CODE_EXTS and not is_skipped(p, root)})


def collect_files(root: Path, mode: str, base: str) -> list[Path]:
    if mode == "pr":
        return _collect_pr_files(root, base)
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
        elif ch in ">)]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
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


def _docstring_lines(body: list[ast.stmt]) -> set[int]:
    if not body:
        return set()
    first = body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        if isinstance(first.value.value, str):
            end = getattr(first, "end_lineno", first.lineno)
            return set(range(first.lineno, end + 1))
    return set()


def _executable_line_count(node: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str]) -> int:
    if not node.body:
        return 0
    doc_lines = _docstring_lines(node.body)
    start = node.body[0].lineno
    end = getattr(node, "end_lineno", start)
    count = 0
    for lineno in range(start, min(end, len(lines)) + 1):
        if lineno in doc_lines:
            continue
        stripped = lines[lineno - 1].strip()
        if stripped and not stripped.startswith("#"):
            count += 1
    return count


def _check_feature_envy(ctx: ScanContext, fn: FunctionInfo) -> Finding | None:
    self_access = 0
    foreign: Counter[str] = Counter()
    param_set = set(fn.params)
    for sub in ast.walk(fn.node):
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
    end = getattr(fn.node, "end_lineno", fn.node.lineno)
    return Finding(
        smell_id="feature-envy",
        file=ctx.rel_path,
        start_line=fn.node.lineno,
        end_line=end,
        symbol=fn.node.name,
        message=f"Method '{fn.node.name}' accesses '{top_obj}' {top_cnt}x vs self {self_access}x.",
        score=float(top_cnt - self_access),
        evidence={"foreign_object": top_obj, "foreign_accesses": top_cnt, "self_accesses": self_access},
        fingerprint=compute_fingerprint("feature-envy", ctx.rel_path, fn.node.name, fn.snippet),
    )


def _check_long_method(ctx: ScanContext, fn: FunctionInfo) -> Finding | None:
    if "long-method" not in ctx.active or fn.exec_loc <= 40:
        return None
    start = fn.node.lineno
    end = getattr(fn.node, "end_lineno", start)
    return Finding(
        smell_id="long-method",
        file=ctx.rel_path,
        start_line=start,
        end_line=end,
        symbol=fn.node.name,
        message=f"Method '{fn.node.name}' has {fn.exec_loc} executable lines (threshold: 40).",
        score=float(fn.exec_loc),
        evidence={"loc": fn.exec_loc},
        fingerprint=compute_fingerprint("long-method", ctx.rel_path, fn.node.name, fn.snippet),
    )


def _check_long_params(ctx: ScanContext, fn: FunctionInfo) -> Finding | None:
    if "long-parameter-list" not in ctx.active or len(fn.params) <= 4:
        return None
    start = fn.node.lineno
    return Finding(
        smell_id="long-parameter-list",
        file=ctx.rel_path,
        start_line=start,
        end_line=start,
        symbol=fn.node.name,
        message=f"Method '{fn.node.name}' takes {len(fn.params)} parameters (threshold: 4).",
        score=float(len(fn.params)),
        evidence={"param_count": len(fn.params), "params": fn.params},
        fingerprint=compute_fingerprint(
            "long-parameter-list", ctx.rel_path, fn.node.name, ",".join(fn.params)
        ),
    )


def _check_function_comments(ctx: ScanContext, fn: FunctionInfo) -> Finding | None:
    if "comments" not in ctx.active or fn.exec_loc < 10:
        return None
    start = fn.node.lineno
    end = getattr(fn.node, "end_lineno", start)
    comment_lines = sum(1 for ln in ctx.lines[start:end] if ln.strip().startswith("#"))
    ratio = comment_lines / max(1, fn.exec_loc + comment_lines)
    if comment_lines < 5 or ratio <= 0.25:
        return None
    return Finding(
        smell_id="comments",
        file=ctx.rel_path,
        start_line=start,
        end_line=end,
        symbol=fn.node.name,
        message=f"Method '{fn.node.name}' has {comment_lines} inline comments ({ratio:.0%}).",
        score=ratio * 100,
        evidence={"comment_lines": comment_lines, "ratio": round(ratio, 2)},
        fingerprint=compute_fingerprint("comments", ctx.rel_path, fn.node.name, fn.snippet),
    )


def _check_inappropriate_intimacy(ctx: ScanContext, fn: FunctionInfo) -> Finding | None:
    if "inappropriate-intimacy" not in ctx.active:
        return None
    priv_hits = sorted(
        {
            f"{sub.value.id}.{sub.attr}"
            for sub in ast.walk(fn.node)
            if isinstance(sub, ast.Attribute)
            and isinstance(sub.value, ast.Name)
            and sub.value.id not in ("self", "cls")
            and sub.attr.startswith("_")
            and not sub.attr.startswith("__")
        }
    )
    if not priv_hits:
        return None
    end = getattr(fn.node, "end_lineno", fn.node.lineno)
    return Finding(
        smell_id="inappropriate-intimacy",
        file=ctx.rel_path,
        start_line=fn.node.lineno,
        end_line=end,
        symbol=fn.node.name,
        message=f"Accesses private member(s) of another object: {', '.join(priv_hits[:3])}.",
        score=float(len(priv_hits)),
        evidence={"private_accesses": priv_hits},
        fingerprint=compute_fingerprint(
            "inappropriate-intimacy", ctx.rel_path, fn.node.name, ",".join(priv_hits)
        ),
    )


@dataclass
class _SwitchWalker:
    ctx: ScanContext
    symbol: str
    out: list[Finding] = field(default_factory=list)

    def check_if_chain(self, stmt: ast.If) -> None:
        depth, cur = 1, stmt
        self.walk(cur.body)
        while len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
            depth += 1
            cur = cur.orelse[0]
            self.walk(cur.body)
        self.walk(cur.orelse)
        if depth >= 4:
            self.out.append(
                Finding(
                    smell_id="switch-statements",
                    file=self.ctx.rel_path,
                    start_line=stmt.lineno,
                    end_line=getattr(cur, "end_lineno", stmt.lineno),
                    symbol=self.symbol,
                    message=f"Long if/elif chain ({depth} branches) in '{self.symbol}'.",
                    score=float(depth),
                    evidence={"branches": depth},
                    fingerprint=compute_fingerprint(
                        "switch-statements", self.ctx.rel_path, self.symbol, self.ctx.lines[stmt.lineno - 1]
                    ),
                )
            )

    def check_match_stmt(self, stmt: ast.stmt) -> None:
        cases = getattr(stmt, "cases", [])
        if len(cases) >= 4:
            self.out.append(
                Finding(
                    smell_id="switch-statements",
                    file=self.ctx.rel_path,
                    start_line=stmt.lineno,
                    end_line=getattr(stmt, "end_lineno", stmt.lineno),
                    symbol=self.symbol,
                    message=f"Match statement ({len(cases)} cases) in '{self.symbol}'.",
                    score=float(len(cases)),
                    evidence={"cases": len(cases)},
                    fingerprint=compute_fingerprint(
                        "switch-statements", self.ctx.rel_path, self.symbol, self.ctx.lines[stmt.lineno - 1]
                    ),
                )
            )
        for case in cases:
            self.walk(case.body)

    def walk(self, stmts: list[ast.stmt]) -> None:
        match_cls = getattr(ast, "Match", None)
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(stmt, ast.If):
                self.check_if_chain(stmt)
            elif match_cls is not None and isinstance(stmt, match_cls):
                self.check_match_stmt(stmt)
            else:
                for field_name in ("body", "orelse", "finalbody"):
                    child = getattr(stmt, field_name, None)
                    if isinstance(child, list):
                        self.walk(child)
                for handler in getattr(stmt, "handlers", []):
                    self.walk(handler.body)


def _check_switch_statements(ctx: ScanContext, fn: FunctionInfo) -> list[Finding]:
    if "switch-statements" not in ctx.active:
        return []
    walker = _SwitchWalker(ctx=ctx, symbol=fn.node.name)
    walker.walk(fn.node.body)
    return walker.out


def _check_function_smells(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    ctx: ScanContext,
    is_method: bool,
    param_sets: list[ParamSetRecord],
) -> list[Finding]:
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    snippet = "\n".join(ctx.lines[start - 1 : min(end, start + 30)])
    raw_args = [a.arg for a in node.args.posonlyargs] + [a.arg for a in node.args.args]
    params = [a for a in raw_args if a not in ("self", "cls")] + [
        a.arg for a in node.args.kwonlyargs
    ]
    if len(params) >= 3:
        param_sets.append(ParamSetRecord(ctx.rel_path, start, node.name, frozenset(params)))

    fn = FunctionInfo(
        node=node,
        params=params,
        exec_loc=_executable_line_count(node, ctx.lines),
        snippet=snippet,
    )
    candidates = [
        _check_long_method(ctx, fn),
        _check_long_params(ctx, fn),
        _check_function_comments(ctx, fn),
        _check_feature_envy(ctx, fn) if "feature-envy" in ctx.active and is_method else None,
        _check_inappropriate_intimacy(ctx, fn),
    ]
    findings = [item for item in candidates if item is not None]
    findings.extend(_check_switch_statements(ctx, fn))
    return findings


def _base_simple_name(base_expr: str) -> str:
    return base_expr.split("[", 1)[0].split(".")[-1].strip()


def _has_decorator(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, names: set[str]) -> bool:
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Name) and target.id in names:
            return True
        if isinstance(target, ast.Attribute) and target.attr in names:
            return True
    return False


def _is_dto_or_exempt_class(node: ast.ClassDef, bases: list[str]) -> bool:
    if any(_base_simple_name(b).endswith(EXEMPT_LAZY_BASES) for b in bases):
        return True
    return _has_decorator(node, DTO_DECORATORS)


def _is_abstract_class(node: ast.ClassDef, bases: list[str]) -> bool:
    if node.name.startswith(("Abstract", "Base")):
        return True
    if any(_base_simple_name(b) in ABSTRACT_BASE_NAMES for b in bases):
        return True
    for kw in node.keywords:
        if kw.arg == "metaclass" and ast.unparse(kw.value).endswith("ABCMeta"):
            return True
    return any(
        isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
        and _has_decorator(m, {"abstractmethod"})
        for m in node.body
    )


def _count_class_fields(cls: ClassInfo) -> int:
    fields: set[str] = set()
    for stmt in cls.node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if not stmt.target.id.startswith("__"):
                fields.add(stmt.target.id)
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("__") and not target.id.isupper():
                    fields.add(target.id)
    for method in cls.methods:
        if method.name != "__init__":
            continue
        for sub in ast.walk(method):
            if (
                isinstance(sub, ast.Assign)
                or isinstance(sub, ast.AnnAssign)
            ):
                targets = sub.targets if isinstance(sub, ast.Assign) else [sub.target]
                for target in targets:
                    if (
                        isinstance(target, ast.Attribute)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == "self"
                        and not target.attr.startswith("__")
                    ):
                        fields.add(target.attr)
    return len(fields)


def _check_large_class(ctx: ScanContext, cls: ClassInfo) -> Finding | None:
    if "large-class" not in ctx.active:
        return None
    start = cls.node.lineno
    end = getattr(cls.node, "end_lineno", start)
    loc = end - start + 1
    field_count = _count_class_fields(cls)
    if loc <= 300 and len(cls.methods) <= 15 and field_count <= 10:
        return None
    return Finding(
        smell_id="large-class",
        file=ctx.rel_path,
        start_line=start,
        end_line=end,
        symbol=cls.node.name,
        message=(
            f"Class '{cls.node.name}' has {loc} lines, {len(cls.methods)} methods, "
            f"and {field_count} fields."
        ),
        score=float(loc + len(cls.methods) * 10 + field_count * 10),
        evidence={"loc": loc, "methods": len(cls.methods), "fields": field_count},
        fingerprint=compute_fingerprint("large-class", ctx.rel_path, cls.node.name, cls.snippet),
    )


def _check_lazy_class(ctx: ScanContext, cls: ClassInfo) -> Finding | None:
    if "lazy-class" not in ctx.active:
        return None
    start = cls.node.lineno
    end = getattr(cls.node, "end_lineno", start)
    loc = end - start + 1
    if loc >= 15 or len(cls.methods) > 1 or _is_dto_or_exempt_class(cls.node, cls.bases):
        return None
    return Finding(
        smell_id="lazy-class",
        file=ctx.rel_path,
        start_line=start,
        end_line=end,
        symbol=cls.node.name,
        message=f"Class '{cls.node.name}' has only {len(cls.methods)} method(s) and {loc} lines.",
        score=float(20 - loc),
        evidence={"loc": loc, "methods": len(cls.methods)},
        fingerprint=compute_fingerprint("lazy-class", ctx.rel_path, cls.node.name, cls.snippet),
    )


def _exception_name(exc: ast.expr | None) -> str:
    if exc is None:
        return ""
    target = exc.func if isinstance(exc, ast.Call) else exc
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return ""


def _is_refused_override(method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if _has_decorator(method, {"abstractmethod"}):
        return False
    doc_lines = _docstring_lines(method.body)
    stmts = [s for s in method.body if s.lineno not in doc_lines]
    if not stmts:
        return True
    if len(stmts) != 1:
        return False
    only = stmts[0]
    if isinstance(only, ast.Pass):
        return True
    if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis:
        return True
    return isinstance(only, ast.Raise) and _exception_name(only.exc) in REFUSED_EXCEPTIONS


def _check_refused_bequest(ctx: ScanContext, cls: ClassInfo) -> Finding | None:
    if "refused-bequest" not in ctx.active or not cls.bases:
        return None
    refused = [m.name for m in cls.methods if _is_refused_override(m)]
    if not refused:
        return None
    end = getattr(cls.node, "end_lineno", cls.node.lineno)
    return Finding(
        smell_id="refused-bequest",
        file=ctx.rel_path,
        start_line=cls.node.lineno,
        end_line=end,
        symbol=cls.node.name,
        message=f"Subclass '{cls.node.name}' has empty/unsupported overrides: {', '.join(refused)}.",
        score=float(len(refused)),
        evidence={"refused_methods": refused},
        fingerprint=compute_fingerprint(
            "refused-bequest", ctx.rel_path, cls.node.name, ",".join(refused)
        ),
    )


def _extract_delegate_target(method: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    if len(method.body) != 1 or not isinstance(method.body[0], ast.Return):
        return None
    value = method.body[0].value
    if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute):
        return None
    owner = value.func.value
    if (
        isinstance(owner, ast.Attribute)
        and isinstance(owner.value, ast.Name)
        and owner.value.id in ("self", "cls")
    ):
        return owner.attr
    return None


def _check_middle_man(ctx: ScanContext, cls: ClassInfo) -> Finding | None:
    if "middle-man" not in ctx.active:
        return None
    non_dunder = [m for m in cls.methods if not m.name.startswith("__")]
    if len(non_dunder) < 3:
        return None
    targets = Counter(t for m in non_dunder if (t := _extract_delegate_target(m)) is not None)
    if not targets:
        return None
    delegate, delegating = targets.most_common(1)[0]
    if (delegating / len(non_dunder)) < 0.5:
        return None
    end = getattr(cls.node, "end_lineno", cls.node.lineno)
    return Finding(
        smell_id="middle-man",
        file=ctx.rel_path,
        start_line=cls.node.lineno,
        end_line=end,
        symbol=cls.node.name,
        message=(
            f"Class '{cls.node.name}' delegates {delegating}/{len(non_dunder)} methods "
            f"to 'self.{delegate}'."
        ),
        score=float(delegating),
        evidence={"delegate": delegate, "delegating": delegating, "total": len(non_dunder)},
        fingerprint=compute_fingerprint("middle-man", ctx.rel_path, cls.node.name, delegate),
    )


def _check_class_smells(
    node: ast.ClassDef, ctx: ScanContext, classes_out: list[ClassMeta]
) -> list[Finding]:
    start = node.lineno
    end = getattr(node, "end_lineno", start)
    methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
    classes_out.append(
        ClassMeta(
            name=node.name,
            rel_path=ctx.rel_path,
            line=start,
            bases=[_base_simple_name(b) for b in bases],
            is_abstract=_is_abstract_class(node, bases),
        )
    )
    cls = ClassInfo(
        node=node,
        methods=methods,
        bases=bases,
        snippet="\n".join(ctx.lines[start - 1 : min(end, start + 25)]),
    )
    candidates = [
        _check_large_class(ctx, cls),
        _check_lazy_class(ctx, cls),
        _check_refused_bequest(ctx, cls),
        _check_middle_man(ctx, cls),
    ]
    return [item for item in candidates if item is not None]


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


def _strip_comments_and_strings(source: str) -> str:
    """Replace C-family comments and string literals with spaces, preserving newlines."""
    out: list[str] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == "/" and nxt == "*":
            out.extend([" ", " "])
            i += 2
            while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            if i < n:
                out.extend([" ", " "])
                i += 2
        elif ch in ('"', "'", "`"):
            quote = ch
            out.append(" ")
            i += 1
            while i < n and source[i] != quote:
                if source[i] == "\\" and i + 1 < n:
                    out.append("\n" if source[i + 1] == "\n" else " ")
                    i += 2
                    continue
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append(" ")
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _find_switch_body_span(cleaned: str, start_pos: int) -> tuple[int, int] | None:
    """Return (open_brace_idx, close_brace_idx) for the switch statement starting at start_pos."""
    paren = cleaned.find("(", start_pos)
    if paren == -1:
        return None
    depth = 0
    pos = paren
    while pos < len(cleaned):
        if cleaned[pos] == "(":
            depth += 1
        elif cleaned[pos] == ")":
            depth -= 1
            if depth == 0:
                break
        pos += 1
    brace = cleaned.find("{", pos + 1)
    if brace == -1:
        return None
    between = cleaned[pos + 1 : brace]
    if ";" in between:
        return None
    bdepth = 0
    end = brace
    while end < len(cleaned):
        if cleaned[end] == "{":
            bdepth += 1
        elif cleaned[end] == "}":
            bdepth -= 1
            if bdepth == 0:
                return brace, end
        end += 1
    return None


def _count_direct_switch_cases(body: str) -> int:
    cases = 0
    depth = 0
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth == 0 and body.startswith("case", i):
            prev_ok = i == 0 or not (body[i - 1].isalnum() or body[i - 1] == "_")
            after = i + 4
            next_ok = after >= len(body) or not (body[after].isalnum() or body[after] == "_")
            if prev_ok and next_ok:
                cases += 1
                i = after
                continue
        i += 1
    return cases


def _scan_generic_switches(rel_path: str, lines: list[str]) -> list[Finding]:
    source = "\n".join(lines)
    cleaned = _strip_comments_and_strings(source)
    findings: list[Finding] = []
    for match in re.finditer(r"\bswitch\s*\(", cleaned):
        span = _find_switch_body_span(cleaned, match.start())
        if span is None:
            continue
        brace, end = span
        cases = _count_direct_switch_cases(cleaned[brace + 1 : end])
        if cases < 4:
            continue
        idx = cleaned.count("\n", 0, match.start()) + 1
        findings.append(
            Finding(
                smell_id="switch-statements",
                file=rel_path,
                start_line=idx,
                end_line=cleaned.count("\n", 0, end) + 1,
                symbol="switch",
                message=f"Switch statement with {cases} cases.",
                score=float(cases),
                evidence={"cases": cases},
                fingerprint=compute_fingerprint("switch-statements", rel_path, "switch", lines[idx - 1]),
            )
        )
    return findings


def _scan_generic_long_params(rel_path: str, lines: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "*", "#")):
            continue
        match = GENERIC_ARROW_FUNC_RE.match(line) or GENERIC_FUNC_DECL_RE.match(line)
        if not match:
            continue
        name, raw_params = match.group(1), match.group(2)
        if name in NON_FUNC_KEYWORDS:
            continue
        params = split_top_level_params(raw_params)
        if len(params) <= 4:
            continue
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


def scan_python_file(
    rel_path: str, source: str, active: set[str]
) -> tuple[list[Finding], dict[str, Any]]:
    findings: list[Finding] = []
    meta: dict[str, Any] = {"param_sets": [], "classes": []}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings, meta

    lines = source.splitlines()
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
            raw_args = [a.arg for a in node.args.posonlyargs] + [a.arg for a in node.args.args]
            is_method = id(node) in class_methods and bool(raw_args) and raw_args[0] in ("self", "cls")
            findings.extend(_check_function_smells(node, ctx, is_method, meta["param_sets"]))
        elif isinstance(node, ast.ClassDef):
            findings.extend(_check_class_smells(node, ctx, meta["classes"]))

    if "message-chains" in active:
        findings.extend(
            _check_message_chains(rel_path, lines, r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*\([^()]*\)){3,}")
        )
    return findings, meta


def _collect_repo_classes(root: Path, files: list[Path]) -> list[ClassMeta]:
    classes: list[ClassMeta] = []
    for p in files:
        if p.suffix != ".py":
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, SyntaxError):
            continue
        rel = _rel_posix(p, root)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
                classes.append(
                    ClassMeta(
                        name=node.name,
                        rel_path=rel,
                        line=node.lineno,
                        bases=[_base_simple_name(b) for b in bases],
                        is_abstract=_is_abstract_class(node, bases),
                    )
                )
    return classes


def scan_generic_file(rel_path: str, lines: list[str], active: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    if "message-chains" in active:
        findings.extend(
            _check_message_chains(
                rel_path, lines, r"\b[A-Za-z_]\w*(?:(?:\.|->)[A-Za-z_]\w*\([^()]*\)){3,}"
            )
        )
    if "switch-statements" in active:
        findings.extend(_scan_generic_switches(rel_path, lines))
    if "long-parameter-list" in active:
        findings.extend(_scan_generic_long_params(rel_path, lines))
    return findings


def _collect_duplicate_buckets(
    root: Path, files: list[Path], min_lines: int
) -> dict[str, list[tuple[str, int, int]]]:
    buckets: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    for p in files:
        rel = _rel_posix(p, root)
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
            buckets[digest].append((rel, window[0][0], window[-1][0]))
    return buckets


def _build_pair_ranges(
    buckets: dict[str, list[tuple[str, int, int]]],
    allowed_files: set[str] | None,
) -> dict[tuple[str, str], list[tuple[int, int, int, int, str]]]:
    pair_ranges: dict[tuple[str, str], list[tuple[int, int, int, int, str]]] = defaultdict(list)
    for digest, hits in buckets.items():
        if len(hits) < 2:
            continue
        if allowed_files is not None:
            if not any(h[0] in allowed_files for h in hits):
                continue
            ordered = sorted(hits, key=lambda h: (0 if h[0] in allowed_files else 1, h[0], h[1]))
        else:
            ordered = sorted(hits)
        f1, s1, e1 = ordered[0]
        for f2, s2, e2 in ordered[1:]:
            if (f1, s1) == (f2, s2):
                continue
            pair_ranges[(f1, f2)].append((s1, e1, s2, e2, digest))
    return pair_ranges


def _merge_single_pair_ranges(
    ranges: list[tuple[int, int, int, int, str]]
) -> list[tuple[int, int, int, int, set[str]]]:
    merged: list[list[Any]] = []
    for s1, e1, s2, e2, digest in sorted(ranges):
        matched = None
        for cluster in reversed(merged):
            ps1, pe1, ps2, pe2, _ = cluster
            if pe1 + 2 < s1:
                break
            if ps1 <= s1 <= pe1 + 2 and ps2 <= s2 <= pe2 + 2 and e2 >= pe2:
                matched = cluster
                break
        if matched is not None:
            matched[1] = max(matched[1], e1)
            matched[3] = max(matched[3], e2)
            matched[4].add(digest)
        else:
            merged.append([s1, e1, s2, e2, {digest}])
    return [(c[0], c[1], c[2], c[3], c[4]) for c in merged]


def _merge_duplicate_ranges(
    buckets: dict[str, list[tuple[str, int, int]]],
    allowed_files: set[str] | None = None,
) -> list[Finding]:
    pair_ranges = _build_pair_ranges(buckets, allowed_files)
    findings: list[Finding] = []
    for (f1, f2), ranges in pair_ranges.items():
        for s1, e1, s2, e2, digests in _merge_single_pair_ranges(ranges):
            span = e1 - s1 + 1
            content_sig = hashlib.sha256(",".join(sorted(digests)).encode("utf-8")).hexdigest()[:16]
            fp = compute_fingerprint("duplicate-code", f1, f2, content_sig)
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


def scan_duplicates(
    root: Path, files: list[Path], min_lines: int = 6, allowed_files: set[str] | None = None
) -> list[Finding]:
    buckets = _collect_duplicate_buckets(root, files, min_lines)
    return _merge_duplicate_ranges(buckets, allowed_files)


def _extract_commit_topic(subject: str) -> str:
    clean = subject.strip()
    match = CONVENTIONAL_COMMIT_RE.match(clean)
    if match:
        scope = match.group(1)
        if scope:
            return scope.strip().lower()
        clean = clean[match.end() :]
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", clean)]
    for word in words:
        if word not in GENERIC_TOPIC_VERBS:
            return word
    return words[0] if words else "general"


def _parse_git_commits(
    stdout: str, root: Path, toplevel: Path
) -> list[tuple[str, list[str]]]:
    commits: list[tuple[str, list[str]]] = []
    topic = "general"
    current: list[str] = []
    root_resolved = root.resolve()
    for line in stdout.splitlines():
        if line.startswith("COMMIT:"):
            if current:
                commits.append((topic, current))
            _, _, subject = line.partition("\x1f")
            topic = _extract_commit_topic(subject)
            current = []
        elif line.strip():
            candidate = (toplevel / line.strip()).resolve()
            try:
                rel = candidate.relative_to(root_resolved).as_posix()
            except ValueError:
                continue
            if not is_skipped(candidate, root_resolved):
                current.append(rel)
    if current:
        commits.append((topic, current))
    return commits


def _compute_churn_and_cochange(
    commits: list[tuple[str, list[str]]],
) -> tuple[Counter[str], dict[str, set[str]], dict[str, Counter[str]]]:
    churn: Counter[str] = Counter()
    topics: dict[str, set[str]] = defaultdict(set)
    cochange: dict[str, Counter[str]] = defaultdict(Counter)
    for topic, cfiles in commits:
        unique = sorted(set(cfiles))
        for f in unique:
            churn[f] += 1
            topics[f].add(topic)
        if 2 <= len(unique) <= 20:
            for f in unique:
                for other in unique:
                    if f != other:
                        cochange[f][other] += 1
    return churn, topics, cochange


def _find_divergent_change(
    req: ScanRequest, churn: Counter[str], topics: dict[str, set[str]]
) -> list[Finding]:
    findings: list[Finding] = []
    for f, count in churn.most_common(50):
        if req.allowed_files is not None and f not in req.allowed_files:
            continue
        file_topics = sorted(topics.get(f, set()))
        if count >= 15 and len(file_topics) >= 3 and (req.root / f).is_file():
            findings.append(
                Finding(
                    smell_id="divergent-change",
                    file=f,
                    start_line=1,
                    end_line=1,
                    symbol=Path(f).name,
                    message=(
                        f"File '{f}' changed in {count} commits across "
                        f"{len(file_topics)} topics over 6 months."
                    ),
                    score=float(count),
                    evidence={
                        "commits_6m": count,
                        "topic_count": len(file_topics),
                        "distinct_topics": file_topics[:10],
                    },
                    fingerprint=compute_fingerprint("divergent-change", f, Path(f).name, f),
                )
            )
    return findings


def _find_shotgun_surgery(
    req: ScanRequest, churn: Counter[str], cochange: dict[str, Counter[str]]
) -> list[Finding]:
    findings: list[Finding] = []
    for f, peers in cochange.items():
        if req.allowed_files is not None and f not in req.allowed_files:
            continue
        total = churn[f]
        if total < 5 or not (req.root / f).is_file():
            continue
        coupled = sorted(p for p, cnt in peers.items() if cnt / total >= 0.5)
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
                        "shotgun-surgery", f, Path(f).name, ",".join(coupled[:8])
                    ),
                )
            )
    return findings


def scan_git_history(req: ScanRequest) -> list[Finding]:
    toplevel = _git_toplevel(req.root)
    if toplevel is None:
        return []
    proc = subprocess.run(
        ["git", "log", "--since=6 months ago", "--name-only", "--pretty=format:COMMIT:%H%x1f%s"],
        cwd=req.root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []

    churn, topics, cochange = _compute_churn_and_cochange(
        _parse_git_commits(proc.stdout, req.root, toplevel)
    )
    findings: list[Finding] = []
    if "divergent-change" in req.active:
        findings.extend(_find_divergent_change(req, churn, topics))
    if "shotgun-surgery" in req.active:
        findings.extend(_find_shotgun_surgery(req, churn, cochange))
    return findings


def _parse_vulture_line(line: str, req: ScanRequest) -> Finding | None:
    match = re.match(r"^(.+?):(\d+):\s+(.*)$", line)
    if not match:
        return None
    fpath, ln, msg = match.group(1), int(match.group(2)), match.group(3)
    p = Path(fpath).resolve()
    if is_skipped(p, req.root):
        return None
    rel = _rel_posix(p, req.root)
    if req.allowed_files is not None and rel not in req.allowed_files:
        return None
    return Finding(
        smell_id="dead-code",
        file=rel,
        start_line=ln,
        end_line=ln,
        symbol="unused",
        message=msg,
        score=10.0,
        fingerprint=compute_fingerprint("dead-code", rel, "unused", msg),
    )


def run_optional_external(req: ScanRequest) -> list[Finding]:
    if "dead-code" not in req.active:
        return []
    if not shutil.which("vulture"):
        print("Note: 'vulture' not found on PATH; skipping Python dead-code scan.", file=sys.stderr)
        return []
    proc = subprocess.run(
        ["vulture", str(req.root), "--min-confidence", "80"],
        capture_output=True,
        text=True,
        check=False,
    )
    return [f for line in proc.stdout.splitlines() if (f := _parse_vulture_line(line, req))]


def _sarif_result(f: Finding) -> dict[str, Any]:
    return {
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


def to_sarif(findings: list[Finding]) -> dict[str, Any]:
    rules: dict[str, dict[str, Any]] = {}
    for f in findings:
        rules.setdefault(
            f.rule_id,
            {"id": f.rule_id, "name": f.smell_id, "shortDescription": {"text": f.smell_id}},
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
                "results": [_sarif_result(f) for f in findings],
            }
        ],
    }


def _build_clump_support(param_sets: list[ParamSetRecord]) -> dict[frozenset[int], frozenset[str]]:
    combo_support: dict[tuple[str, ...], set[int]] = defaultdict(set)
    for idx, rec in enumerate(param_sets):
        if len(rec.params) <= 20:
            for combo in itertools.combinations(sorted(rec.params), 3):
                combo_support[combo].add(idx)
        else:
            for other_idx in range(idx + 1, len(param_sets)):
                shared = rec.params & param_sets[other_idx].params
                if len(shared) >= 3:
                    key = tuple(sorted(shared))
                    combo_support[key].update((idx, other_idx))
    by_support: dict[frozenset[int], frozenset[str]] = {}
    for support in (frozenset(idxs) for idxs in combo_support.values() if len(idxs) >= 3):
        if support in by_support:
            continue
        shared_all = frozenset.intersection(*(param_sets[i].params for i in support))
        if len(shared_all) >= 3:
            by_support[support] = shared_all
    return by_support


def _find_data_clumps(param_sets: list[ParamSetRecord]) -> list[Finding]:
    by_support = _build_clump_support(param_sets)
    findings: list[Finding] = []
    for support, shared_params in by_support.items():
        idxs = sorted(support)
        first = param_sets[idxs[0]]
        key = ",".join(sorted(shared_params))
        locs = [f"{param_sets[i].rel_path}:{param_sets[i].line}({param_sets[i].symbol})" for i in idxs]
        findings.append(
            Finding(
                smell_id="data-clumps",
                file=first.rel_path,
                start_line=first.line,
                end_line=first.line,
                symbol=key,
                message=f"Parameter clump ({', '.join(sorted(shared_params))}) repeated {len(idxs)} times.",
                score=float(len(idxs) * len(shared_params)),
                evidence={"locations": locs[:6], "count": len(idxs), "params": sorted(shared_params)},
                fingerprint=compute_fingerprint("data-clumps", first.rel_path, key, key),
            )
        )
    return findings


def _find_speculative_generality(
    all_classes: list[ClassMeta], allowed_files: set[str] | None
) -> list[Finding]:
    subclasses: dict[str, list[ClassMeta]] = defaultdict(list)
    for cls in all_classes:
        for base in cls.bases:
            subclasses[base].append(cls)

    findings: list[Finding] = []
    for cls in all_classes:
        if not cls.is_abstract or cls.name in ABSTRACT_BASE_NAMES:
            continue
        if allowed_files is not None and cls.rel_path not in allowed_files:
            continue
        subs = subclasses.get(cls.name, [])
        prod_subs = [s for s in subs if not _is_test_path(s.rel_path)]
        test_subs = [s for s in subs if _is_test_path(s.rel_path)]
        if len(prod_subs) > 1:
            continue
        desc = (
            "no concrete subclasses"
            if not prod_subs
            else f"only 1 concrete subclass ('{prod_subs[0].name}')"
        )
        findings.append(
            Finding(
                smell_id="speculative-generality",
                file=cls.rel_path,
                start_line=cls.line,
                end_line=cls.line,
                symbol=cls.name,
                message=f"Abstract/base class '{cls.name}' has {desc}.",
                score=6.0 if not prod_subs else 5.0,
                evidence={
                    "subclasses": [s.name for s in prod_subs],
                    "test_subclasses": [s.name for s in test_subs],
                },
                fingerprint=compute_fingerprint("speculative-generality", cls.rel_path, cls.name, cls.name),
            )
        )
    return findings


def _collect_all_findings(req: ScanRequest, files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    all_param_sets: list[ParamSetRecord] = []
    all_classes: list[ClassMeta] = []

    for p in files:
        rel = _rel_posix(p, req.root)
        try:
            source = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if p.suffix == ".py":
            f_list, meta = scan_python_file(rel, source, req.active)
            findings.extend(f_list)
            all_param_sets.extend(meta["param_sets"])
            all_classes.extend(meta["classes"])
        else:
            findings.extend(scan_generic_file(rel, source.splitlines(), req.active))

    repo_files: list[Path] | None = None
    if req.allowed_files is not None and (req.active & {"duplicate-code", "speculative-generality"}):
        repo_files = collect_files(req.root, "repo", req.base)

    if "data-clumps" in req.active:
        findings.extend(_find_data_clumps(all_param_sets))
    if "speculative-generality" in req.active:
        classes_for_graph = _collect_repo_classes(req.root, repo_files) if repo_files is not None else all_classes
        findings.extend(_find_speculative_generality(classes_for_graph, req.allowed_files))
    if "duplicate-code" in req.active:
        corpus = repo_files if repo_files is not None else files
        findings.extend(scan_duplicates(req.root, corpus, allowed_files=req.allowed_files))
    if req.active & {"divergent-change", "shotgun-surgery"}:
        findings.extend(scan_git_history(req))
    findings.extend(run_optional_external(req))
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


def _resolve_active_smells(args: argparse.Namespace) -> set[str]:
    if args.smell:
        if args.smell not in ALL_SMELLS:
            raise ValueError(
                f"unknown smell '{args.smell}'. Valid slugs: {', '.join(sorted(ALL_SMELLS))}"
            )
        if args.smell in MANUAL_REVIEW_SMELLS:
            print(
                f"Note: '{args.smell}' requires LLM/manual semantic review (no static detector implemented).",
                file=sys.stderr,
            )
        return {args.smell}
    return set(PHASES[args.phase]) if args.phase else set(ALL_SMELLS)


def _handle_add_waiver(args: argparse.Namespace, waiver_path: Path) -> int:
    if not (args.rule_id and args.fingerprint and args.reason):
        print("Error: --add-waiver requires --rule-id, --fingerprint, and --reason", file=sys.stderr)
        return 2
    entry = WaiverEntry(args.rule_id, args.fingerprint, args.waiver_file, args.reason)
    save_waiver(waiver_path, entry)
    print(f"Recorded waiver for {entry.rule_id} ({entry.fingerprint}) in {waiver_path}")
    return 0


def _write_output(args: argparse.Namespace, output: str) -> None:
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
    else:
        print(output)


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
    try:
        root = _validate_root(args.root)
        waiver_path = (root / args.waivers).resolve()
        if args.add_waiver:
            return _handle_add_waiver(args, waiver_path)
        if args.top is not None and args.top < 0:
            raise ValueError("--top must be >= 0 (use 0 for all findings).")
        active = _resolve_active_smells(args)
        files = collect_files(root, args.mode, args.base)
        allowed = {_rel_posix(p, root) for p in files} if args.mode == "pr" else None
        req = ScanRequest(root=root, active=active, mode=args.mode, base=args.base, allowed_files=allowed)
        findings = _collect_all_findings(req, files)
        waived = load_waivers(waiver_path)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    filtered = sorted(
        (f for f in findings if (f.rule_id, f.fingerprint) not in waived),
        key=lambda f: (-f.score, f.file, f.start_line),
    )
    effective_top = (0 if args.format == "sarif" else 10) if args.top is None else args.top
    top_findings = filtered[:effective_top] if effective_top > 0 else filtered
    progress_hash = hashlib.sha256(
        "|".join(f"{f.rule_id}:{f.fingerprint}" for f in filtered).encode("utf-8")
    ).hexdigest()[:12]
    _write_output(args, _format_output(args.format, filtered, top_findings, progress_hash))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
