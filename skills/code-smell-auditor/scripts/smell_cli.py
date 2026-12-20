#!/usr/bin/env python3
"""Deterministic code-smell scanner with SARIF 2.1.0 output and hash-keyed waivers.

Supports PR ratchet mode (--mode pr) and whole-repo staged drain mode (--mode repo)
across the 5 phases of the 23 Refactoring.Guru code smells. Uses Python's stdlib
(ast + regex + git log) with zero required third-party dependencies, and optionally
delegates dead-code scanning to `vulture` when available on PATH.

Automated checks:
- Python (.py): long-method, large-class, long-parameter-list, data-clumps,
  switch-statements, refused-bequest, lazy-class, speculative-generality,
  comments, feature-envy, inappropriate-intimacy, message-chains, middle-man,
  duplicate-code, dead-code (via vulture when installed), divergent-change,
  shotgun-surgery.
- Other languages: message-chains, switch-statements, long-parameter-list,
  duplicate-code, divergent-change, shotgun-surgery.
- LLM/manual review required (not yet statically implemented): primitive-obsession,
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


def load_waivers(waiver_path: Path) -> set[tuple[str, str]]:
    if not waiver_path.exists():
        return set()
    try:
        data = json.loads(waiver_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return set()
    waived: set[tuple[str, str]] = set()
    for entry in data.get("waivers", []):
        rule_id = entry.get("ruleId", "")
        fp = entry.get("fingerprint", "")
        if rule_id and fp:
            waived.add((rule_id, fp))
    return waived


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
        {
            "ruleId": rule_id,
            "fingerprint": fingerprint,
            "file": file_path,
            "reason": reason,
        }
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
            print(
                f"Warning: git base '{base}' not found; falling back to uncommitted changes against HEAD.",
                file=sys.stderr,
            )
            proc = subprocess.run(
                ["git", "diff", "--name-only", "--diff-filter=ACMR", "HEAD"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
        paths = []
        for line in proc.stdout.splitlines():
            p = (root / line.strip()).resolve()
            if p.is_file() and p.suffix in CODE_EXTS and not any(
                part in SKIP_DIRS for part in p.parts
            ):
                paths.append(p)
        return sorted(set(paths))

    files: list[Path] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix in CODE_EXTS:
            files.append(p)
    return sorted(files)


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


def scan_python_file(
    rel_path: str, source: str, lines: list[str], active: set[str]
) -> tuple[list[Finding], dict[str, Any]]:
    findings: list[Finding] = []
    meta: dict[str, Any] = {
        "param_sets": [],
        "bases": [],
        "class_fingerprints": [],
    }
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings, meta

    class_methods: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    class_methods.add(id(child))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno
            end = getattr(node, "end_lineno", start)
            loc = end - start + 1
            snippet = "\n".join(lines[start - 1 : min(end, start + 30)])
            raw_args = [a.arg for a in node.args.args]
            is_method = id(node) in class_methods and bool(raw_args) and raw_args[0] in ("self", "cls")
            params = [a for a in raw_args if a not in ("self", "cls")] + [
                a.arg for a in node.args.kwonlyargs
            ]
            if len(params) >= 3:
                meta["param_sets"].append((rel_path, start, node.name, tuple(sorted(params))))

            if "long-method" in active and loc > 40:
                findings.append(
                    Finding(
                        smell_id="long-method",
                        file=rel_path,
                        start_line=start,
                        end_line=end,
                        symbol=node.name,
                        message=f"Method '{node.name}' is {loc} lines (threshold: 40).",
                        score=float(loc),
                        evidence={"loc": loc},
                        fingerprint=compute_fingerprint("long-method", rel_path, node.name, snippet),
                    )
                )

            if "long-parameter-list" in active and len(params) > 4:
                findings.append(
                    Finding(
                        smell_id="long-parameter-list",
                        file=rel_path,
                        start_line=start,
                        end_line=start,
                        symbol=node.name,
                        message=f"Method '{node.name}' takes {len(params)} parameters (threshold: 4).",
                        score=float(len(params)),
                        evidence={"param_count": len(params), "params": params},
                        fingerprint=compute_fingerprint(
                            "long-parameter-list", rel_path, node.name, ",".join(params)
                        ),
                    )
                )

            if "comments" in active and loc >= 10:
                body_lines = lines[start:end]
                comment_lines = sum(1 for ln in body_lines if ln.strip().startswith("#"))
                ratio = comment_lines / max(1, loc)
                if comment_lines >= 5 and ratio > 0.25:
                    findings.append(
                        Finding(
                            smell_id="comments",
                            file=rel_path,
                            start_line=start,
                            end_line=end,
                            symbol=node.name,
                            message=f"Method '{node.name}' has {comment_lines} inline comments ({ratio:.0%}).",
                            score=ratio * 100,
                            evidence={"comment_lines": comment_lines, "ratio": round(ratio, 2)},
                            fingerprint=compute_fingerprint("comments", rel_path, node.name, snippet),
                        )
                    )

            if "feature-envy" in active and is_method:
                self_access = 0
                foreign: Counter[str] = Counter()
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
                        if sub.value.id in ("self", "cls"):
                            self_access += 1
                        elif sub.value.id not in ("os", "sys", "re", "json", "math", "Path"):
                            foreign[sub.value.id] += 1
                if foreign:
                    top_obj, top_cnt = foreign.most_common(1)[0]
                    if top_cnt >= 4 and top_cnt > self_access:
                        findings.append(
                            Finding(
                                smell_id="feature-envy",
                                file=rel_path,
                                start_line=start,
                                end_line=end,
                                symbol=node.name,
                                message=(
                                    f"Method '{node.name}' accesses '{top_obj}' {top_cnt}x "
                                    f"vs self {self_access}x."
                                ),
                                score=float(top_cnt - self_access),
                                evidence={
                                    "foreign_object": top_obj,
                                    "foreign_accesses": top_cnt,
                                    "self_accesses": self_access,
                                },
                                fingerprint=compute_fingerprint("feature-envy", rel_path, node.name, snippet),
                            )
                        )

            if "inappropriate-intimacy" in active:
                priv_hits = []
                for sub in ast.walk(node):
                    if (
                        isinstance(sub, ast.Attribute)
                        and isinstance(sub.value, ast.Name)
                        and sub.value.id not in ("self", "cls")
                        and sub.attr.startswith("_")
                        and not sub.attr.startswith("__")
                    ):
                        priv_hits.append(f"{sub.value.id}.{sub.attr}")
                if priv_hits:
                    findings.append(
                        Finding(
                            smell_id="inappropriate-intimacy",
                            file=rel_path,
                            start_line=start,
                            end_line=end,
                            symbol=node.name,
                            message=(
                                "Accesses private member(s) of another object: "
                                f"{', '.join(sorted(set(priv_hits))[:3])}."
                            ),
                            score=float(len(priv_hits)),
                            evidence={"private_accesses": sorted(set(priv_hits))},
                            fingerprint=compute_fingerprint(
                                "inappropriate-intimacy",
                                rel_path,
                                node.name,
                                ",".join(sorted(set(priv_hits))),
                            ),
                        )
                    )

            if "switch-statements" in active:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.If):
                        depth = 1
                        cur = sub
                        while len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
                            depth += 1
                            cur = cur.orelse[0]
                        if depth >= 4:
                            findings.append(
                                Finding(
                                    smell_id="switch-statements",
                                    file=rel_path,
                                    start_line=sub.lineno,
                                    end_line=getattr(sub, "end_lineno", sub.lineno),
                                    symbol=node.name,
                                    message=f"Long if/elif chain ({depth} branches) in '{node.name}'.",
                                    score=float(depth),
                                    evidence={"branches": depth},
                                    fingerprint=compute_fingerprint(
                                        "switch-statements", rel_path, node.name, lines[sub.lineno - 1]
                                    ),
                                )
                            )
                            break

        elif isinstance(node, ast.ClassDef):
            start = node.lineno
            end = getattr(node, "end_lineno", start)
            loc = end - start + 1
            methods = [
                n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
            for b in bases:
                meta["bases"].append((b, node.name, rel_path, start))

            snippet = "\n".join(lines[start - 1 : min(end, start + 25)])
            if "large-class" in active and (loc > 300 or len(methods) > 15):
                findings.append(
                    Finding(
                        smell_id="large-class",
                        file=rel_path,
                        start_line=start,
                        end_line=end,
                        symbol=node.name,
                        message=f"Class '{node.name}' has {loc} lines and {len(methods)} methods.",
                        score=float(loc + len(methods) * 10),
                        evidence={"loc": loc, "methods": len(methods)},
                        fingerprint=compute_fingerprint("large-class", rel_path, node.name, snippet),
                    )
                )

            if "lazy-class" in active and loc < 15 and len(methods) <= 1:
                if not any(b.endswith(("Error", "Exception", "Protocol", "ABC")) for b in bases):
                    findings.append(
                        Finding(
                            smell_id="lazy-class",
                            file=rel_path,
                            start_line=start,
                            end_line=end,
                            symbol=node.name,
                            message=f"Class '{node.name}' has only {len(methods)} method(s) and {loc} lines.",
                            score=float(20 - loc),
                            evidence={"loc": loc, "methods": len(methods)},
                            fingerprint=compute_fingerprint("lazy-class", rel_path, node.name, snippet),
                        )
                    )

            if "refused-bequest" in active and bases:
                refused = []
                for m in methods:
                    if len(m.body) == 1 and isinstance(m.body[0], (ast.Pass, ast.Raise)):
                        refused.append(m.name)
                if refused:
                    findings.append(
                        Finding(
                            smell_id="refused-bequest",
                            file=rel_path,
                            start_line=start,
                            end_line=end,
                            symbol=node.name,
                            message=f"Subclass '{node.name}' has empty/raising overrides: {', '.join(refused)}.",
                            score=float(len(refused)),
                            evidence={"refused_methods": refused},
                            fingerprint=compute_fingerprint("refused-bequest", rel_path, node.name, ",".join(refused)),
                        )
                    )

            if "middle-man" in active and len(methods) >= 3:
                delegating = 0
                for m in methods:
                    if m.name.startswith("__"):
                        continue
                    if (
                        len(m.body) == 1
                        and isinstance(m.body[0], ast.Return)
                        and isinstance(m.body[0].value, ast.Call)
                        and isinstance(m.body[0].value.func, ast.Attribute)
                    ):
                        delegating += 1
                non_dunder = sum(1 for m in methods if not m.name.startswith("__"))
                if non_dunder >= 3 and (delegating / non_dunder) >= 0.5:
                    findings.append(
                        Finding(
                            smell_id="middle-man",
                            file=rel_path,
                            start_line=start,
                            end_line=end,
                            symbol=node.name,
                            message=f"Class '{node.name}' delegates {delegating}/{non_dunder} methods directly.",
                            score=float(delegating),
                            evidence={"delegating": delegating, "total": non_dunder},
                            fingerprint=compute_fingerprint("middle-man", rel_path, node.name, snippet),
                        )
                    )

    if "message-chains" in active:
        for idx, line in enumerate(lines, start=1):
            for match in re.finditer(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*\([^()]*\)){3,}", line):
                chain = match.group(0)
                parts = re.findall(r"\.([A-Za-z_]\w*)\(", chain)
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

    return findings, meta


def scan_generic_file(
    rel_path: str, lines: list[str], active: set[str]
) -> list[Finding]:
    findings: list[Finding] = []
    if "message-chains" in active:
        for idx, line in enumerate(lines, start=1):
            for match in re.finditer(r"\b[A-Za-z_]\w*(?:(?:\.|->)[A-Za-z_]\w*\([^()]*\)){3,}", line):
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
        decl_re = re.compile(
            r"^\s*(?:(?:export|default|public|private|protected|internal|static|async|override|final|virtual|suspend)\s+)*"
            r"(?:function\s+|def\s+|func\s+|fn\s+|fun\s+|[\w<>\[\], ?]+\s+)"
            r"([A-Za-z_]\w*)\s*(?:<[^>{}()]*>)?\s*\(([^()]{15,})\)\s*(?::\s*[^={;]+)?\s*(?:\{|=>|:)"
        )
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "*", "#")):
                continue
            m = decl_re.match(line)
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


def scan_duplicates(root: Path, files: list[Path], min_lines: int = 6) -> list[Finding]:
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

    findings: list[Finding] = []
    seen_pairs: set[tuple[str, int]] = set()
    for digest, hits in buckets.items():
        if len(hits) < 2:
            continue
        first_file, first_line, first_end, _ = hits[0]
        others = [
            f"{f}:{ln}" for f, ln, _, _ in hits[1:4] if (f, ln) != (first_file, first_line)
        ]
        if not others or (first_file, first_line) in seen_pairs:
            continue
        seen_pairs.add((first_file, first_line))
        findings.append(
            Finding(
                smell_id="duplicate-code",
                file=first_file,
                start_line=first_line,
                end_line=first_end,
                symbol=f"clone-{digest[:6]}",
                message=f"Duplicate block ({min_lines}+ lines) also found at {', '.join(others)}.",
                score=float(len(hits) * min_lines),
                evidence={"occurrences": len(hits), "locations": others},
                fingerprint=digest,
            )
        )
    return findings


def scan_git_history(
    root: Path, active: set[str], allowed_files: set[str] | None = None
) -> list[Finding]:
    findings: list[Finding] = []
    proc = subprocess.run(
        ["git", "log", "--since=6 months ago", "--name-only", "--pretty=format:COMMIT:%H"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return findings

    commits: list[list[str]] = []
    current: list[str] = []
    for line in proc.stdout.splitlines():
        if line.startswith("COMMIT:"):
            if current:
                commits.append(current)
            current = []
        elif line.strip():
            current.append(line.strip())
    if current:
        commits.append(current)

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

    if "divergent-change" in active:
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

    if "shotgun-surgery" in active:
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


def run_optional_external(
    root: Path, active: set[str], allowed_files: set[str] | None = None
) -> list[Finding]:
    findings: list[Finding] = []
    if "dead-code" in active and shutil.which("vulture"):
        proc = subprocess.run(
            ["vulture", str(root), "--min-confidence", "80"],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in proc.stdout.splitlines():
            m = re.match(r"^(.+?):(\d+):\s+(.*)$", line)
            if m:
                fpath, ln, msg = m.group(1), int(m.group(2)), m.group(3)
                if any(part in SKIP_DIRS for part in Path(fpath).parts):
                    continue
                try:
                    rel = str(Path(fpath).resolve().relative_to(root.resolve()))
                except ValueError:
                    continue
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


def main() -> int:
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
        help="Top N highest-priority findings (defaults to 0/all for sarif, 10 for summary/json).",
    )
    parser.add_argument("--waivers", default=".smell-waivers.json")
    parser.add_argument("--format", choices=["summary", "sarif", "json"], default="summary")
    parser.add_argument("--out", default=None, help="Optional output file path.")
    parser.add_argument("--add-waiver", action="store_true")
    parser.add_argument("--rule-id", default="")
    parser.add_argument("--fingerprint", default="")
    parser.add_argument("--file", dest="waiver_file", default="")
    parser.add_argument("--reason", default="")
    args = parser.parse_args()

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
            print(
                f"Error: unknown smell '{args.smell}'. Valid slugs: {', '.join(sorted(ALL_SMELLS))}",
                file=sys.stderr,
            )
            return 2
        if args.smell in MANUAL_REVIEW_SMELLS:
            print(
                f"Note: '{args.smell}' requires LLM/manual semantic review (no static detector implemented).",
                file=sys.stderr,
            )
        active = {args.smell}
    elif args.phase:
        active = set(PHASES[args.phase])
    else:
        active = set(ALL_SMELLS)

    files = collect_files(root, args.mode, args.base)
    allowed_files: set[str] | None = (
        {str(p.relative_to(root)) for p in files} if args.mode == "pr" else None
    )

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
            unique_params = sorted(set(params))
            if len(unique_params) >= 3:
                for combo in itertools.combinations(unique_params, 3):
                    clump_counts[combo] += 1
                    clump_locs[combo].append(f"{rel}:{ln}({fn})")
        for key, cnt in clump_counts.items():
            if cnt >= 3:
                first = clump_locs[key][0]
                fpath, rest = first.split(":", 1)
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

    waived = load_waivers(waiver_path)
    filtered = [f for f in findings if (f.rule_id, f.fingerprint) not in waived]
    filtered.sort(key=lambda f: (-f.score, f.file, f.start_line))

    effective_top = (0 if args.format == "sarif" else 10) if args.top is None else args.top
    top_findings = filtered[:effective_top] if effective_top > 0 else filtered

    progress_payload = "|".join(f"{f.rule_id}:{f.fingerprint}" for f in filtered)
    progress_hash = hashlib.sha256(progress_payload.encode("utf-8")).hexdigest()[:12]

    if args.format == "sarif":
        output = json.dumps(to_sarif(top_findings), indent=2)
    elif args.format == "json":
        output = json.dumps(
            {
                "total_remaining": len(filtered),
                "progress_hash": progress_hash,
                "findings": [f.__dict__ for f in top_findings],
            },
            indent=2,
        )
    else:
        rows = [
            f"total_remaining={len(filtered)} showing={len(top_findings)} progress_hash={progress_hash}"
        ]
        for idx, f in enumerate(top_findings, start=1):
            rows.append(
                f"{idx}. [{f.rule_id}] {f.file}:{f.start_line} ({f.symbol}) fp={f.fingerprint} - {f.message}"
            )
        output = "\n".join(rows)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
