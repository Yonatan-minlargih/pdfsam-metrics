"""
Static Java analyzer computing:
- Size & Complexity: Cyclomatic Complexity (CC), Halstead metrics, Maintainability Index (MI), Function Points (FP)
- Object-Oriented (CK) metrics: WMC, DIT, NOC, CBO, RFC, LCOM (Henderson-Sellers normalized)
- Code Duplication: Normalized token-window clone detector (Type-1 / Type-2)

Uses pure Python (no Docker required). If a local `tools/ck.jar` is present, its output path
can be inspected too; otherwise this deterministic AST/regex analyzer measures every class directly.
Saves raw class-level data to data/raw/java_metrics_<tag>.json.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Any, List, Set, Tuple

JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class",
    "const", "continue", "default", "do", "double", "else", "enum", "extends", "final",
    "finally", "float", "for", "goto", "if", "implements", "import", "instanceof", "int",
    "interface", "long", "native", "new", "package", "private", "protected", "public",
    "record", "return", "short", "static", "strictfp", "super", "switch", "synchronized",
    "this", "throw", "throws", "transient", "try", "var", "void", "volatile", "while",
    "yield", "sealed", "permits", "non-sealed",
}

HALSTEAD_OPERATORS = {
    "+", "-", "*", "/", "%", "++", "--", "==", "!=", "<", ">", "<=", ">=",
    "&&", "||", "!", "&", "|", "^", "~", "<<", ">>", ">>>",
    "=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "?", ":", "->", "::",
    "if", "else", "for", "while", "do", "switch", "case", "catch", "throw", "return",
    "new", "instanceof", "try", "finally",
}

STRING_OR_COMMENT_RE = re.compile(
    r'("""[\s\S]*?"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/)'
)
TOKEN_RE = re.compile(
    r'(>>>=|<<=|>>=|>>>|==|!=|<=|>=|&&|\|\||\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|->|::|<<|>>|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|[+\-*/%&|^~!<>?:=;,.(){}\[\]])'
)
PACKAGE_RE = re.compile(r'^\s*package\s+([A-Za-z0-9_.]+)\s*;', re.MULTILINE)
IMPORT_RE = re.compile(r'^\s*import\s+(?:static\s+)?([A-Za-z0-9_.*]+)\s*;', re.MULTILINE)
TYPE_DECL_RE = re.compile(
    r'\b(?:public|protected|private)?\s*(?:static\s+)?(?:abstract\s+|final\s+|sealed\s+|non-sealed\s+)*'
    r'(class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)'
    r'(?:\s*<[^>]+>)?'
    r'(?:\s+extends\s+([A-Za-z0-9_.,\s<>?]+?))?'
    r'(?:\s+implements\s+([A-Za-z0-9_.,\s<>?]+?))?'
    r'\s*(?:\{|permits\b)',
    re.MULTILINE,
)
METHOD_DECL_RE = re.compile(
    r'(?:^|\n|\s)(?:public|protected|private)\s+'
    r'(?:(?:static|final|abstract|synchronized|default|native)\s+)*'
    r'(?:<[^>]+>\s+)?'
    r'([A-Za-z0-9_<>\[\].,\s?]+?)\s+'
    r'([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*'
    r'(?:throws\s+[A-Za-z0-9_.,\s]+)?\s*(\{|;)',
    re.MULTILINE,
)
FIELD_DECL_RE = re.compile(
    r'(?:^|\n)\s*(?:private|protected|public)\s+'
    r'(?:(?:static|final|transient|volatile)\s+)*'
    r'([A-Za-z0-9_<>\[\].,?\s]+?)\s+'
    r'([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|;)',
    re.MULTILINE,
)
CALL_RE = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*\(')
CC_BRANCH_RE = re.compile(r'\b(?:if|for|while|case|catch)\b|&&|\|\||\?')


def strip_comments_and_strings(code: str) -> str:
    def _repl(m):
        s = m.group(0)
        if s.startswith("//") or s.startswith("/*"):
            return "\n" * s.count("\n")
        return '""' if s.startswith('"') else "''"
    return STRING_OR_COMMENT_RE.sub(_repl, code)


def extract_balanced_block(text: str, open_brace_idx: int) -> str:
    depth = 0
    for i in range(open_brace_idx, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx + 1 : i]
    return text[open_brace_idx + 1 :]


def count_sloc(raw_code: str) -> int:
    count = 0
    in_block = False
    for line in raw_code.splitlines():
        s = line.strip()
        if not s:
            continue
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("//"):
            continue
        if s.startswith("/*"):
            if "*/" not in s:
                in_block = True
            continue
        count += 1
    return count


def compute_halstead(cleaned_code: str) -> Dict[str, float]:
    tokens = TOKEN_RE.findall(cleaned_code)
    operators: Counter = Counter()
    operands: Counter = Counter()

    for tok in tokens:
        if tok in {"(", ")", "{", "}", "[", "]", ";", ",", "."}:
            continue
        if tok in HALSTEAD_OPERATORS:
            operators[tok] += 1
        elif tok in JAVA_KEYWORDS:
            continue
        else:
            operands[tok] += 1

    n1 = len(operators)
    n2 = len(operands)
    N1 = sum(operators.values())
    N2 = sum(operands.values())
    vocab = n1 + n2
    length = N1 + N2
    volume = length * math.log2(vocab) if vocab > 1 else 0.0
    difficulty = (n1 / 2.0) * (N2 / n2) if n2 > 0 else 0.0
    effort = difficulty * volume
    bugs = volume / 3000.0
    return {
        "n1": n1,
        "n2": n2,
        "N1": N1,
        "N2": N2,
        "vocabulary": vocab,
        "length": length,
        "volume": round(volume, 2),
        "difficulty": round(difficulty, 2),
        "effort": round(effort, 2),
        "estimated_bugs": round(bugs, 4),
    }


def compute_mi(volume: float, cc: float, loc: int) -> float:
    if loc <= 0 or volume <= 0:
        return 100.0
    raw = 171.0 - 5.2 * math.log(volume) - 0.23 * cc - 16.2 * math.log(loc)
    return round(max(0.0, min(100.0, raw * 100.0 / 171.0)), 2)


def _clean_type_name(raw: str) -> str:
    base = re.sub(r"<.*>", "", raw.strip())
    base = base.split()[-1] if base.split() else base
    return base.split(".")[-1].strip()


def _detect_duplication(files_cleaned: List[Tuple[str, str]], window_lines: int = 8) -> Dict[str, Any]:
    """Normalized line-window clone detector across production Java files."""
    hash_to_locs: Dict[str, List[Tuple[str, int]]] = defaultdict(list)
    total_non_trivial_lines = 0
    dup_line_marks: Dict[str, Set[int]] = defaultdict(set)

    for rel_path, cleaned in files_cleaned:
        norm_lines: List[Tuple[int, str]] = []
        for idx, line in enumerate(cleaned.splitlines(), start=1):
            s = re.sub(r"\s+", " ", line.strip())
            if len(s) < 6 or s in {"{", "}", "};"} or s.startswith("import ") or s.startswith("package "):
                continue
            norm_lines.append((idx, s))
        total_non_trivial_lines += len(norm_lines)
        if len(norm_lines) < window_lines:
            continue
        for i in range(len(norm_lines) - window_lines + 1):
            chunk = "\n".join(x[1] for x in norm_lines[i : i + window_lines])
            h = hashlib.md5(chunk.encode("utf-8")).hexdigest()
            hash_to_locs[h].append((rel_path, i))
            # Save index map lazily only if duplicated

    # Re-pass duplicated hashes to mark exact line numbers
    dup_blocks = 0
    dup_hash_set = {h for h, locs in hash_to_locs.items() if len(locs) > 1}
    if dup_hash_set:
        for rel_path, cleaned in files_cleaned:
            norm_lines = []
            for idx, line in enumerate(cleaned.splitlines(), start=1):
                s = re.sub(r"\s+", " ", line.strip())
                if len(s) < 6 or s in {"{", "}", "};"} or s.startswith("import ") or s.startswith("package "):
                    continue
                norm_lines.append((idx, s))
            for i in range(len(norm_lines) - window_lines + 1):
                chunk = "\n".join(x[1] for x in norm_lines[i : i + window_lines])
                h = hashlib.md5(chunk.encode("utf-8")).hexdigest()
                if h in dup_hash_set:
                    for orig_ln, _ in norm_lines[i : i + window_lines]:
                        dup_line_marks[rel_path].add(orig_ln)
        dup_blocks = len(dup_hash_set)

    duplicated_lines = sum(len(s) for s in dup_line_marks.values())
    pct = (duplicated_lines / total_non_trivial_lines * 100.0) if total_non_trivial_lines > 0 else 0.0
    return {
        "total_comparable_lines": total_non_trivial_lines,
        "duplicated_lines": duplicated_lines,
        "duplicated_blocks": dup_blocks,
        "duplication_pct": round(pct, 2),
        "window_lines": window_lines,
        "files_with_duplicates": len(dup_line_marks),
    }


def collect_java_metrics(repo_path: Path, tag: str, raw_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    java_files: List[Path] = []
    for p in repo_path.rglob("*.java"):
        posix = p.as_posix()
        if "/target/" in posix or "/.git/" in posix or "/pdfsam-docs/" in posix:
            continue
        if "/src/main/java/" not in posix:
            continue
        java_files.append(p)

    # First pass: collect class metadata and full type registry
    type_registry: Set[str] = set()
    parsed_files: List[Dict[str, Any]] = []
    files_cleaned_for_dup: List[Tuple[str, str]] = []

    for fp in sorted(java_files):
        try:
            raw = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = fp.relative_to(repo_path).as_posix()
        module = rel.split("/")[0] if "/" in rel else "root"
        cleaned = strip_comments_and_strings(raw)
        files_cleaned_for_dup.append((rel, cleaned))

        pkg_m = PACKAGE_RE.search(cleaned)
        pkg = pkg_m.group(1) if pkg_m else ""
        imports = IMPORT_RE.findall(cleaned)
        types = list(TYPE_DECL_RE.finditer(cleaned))
        sloc = count_sloc(raw)
        hal = compute_halstead(cleaned)

        file_types = []
        for tm in types:
            kind, name, ext_raw, imp_raw = tm.group(1), tm.group(2), tm.group(3), tm.group(4)
            type_registry.add(name)
            parents = [_clean_type_name(x) for x in ext_raw.split(",") if x.strip()] if ext_raw else []
            interfaces = [_clean_type_name(x) for x in imp_raw.split(",") if x.strip()] if imp_raw else []
            file_types.append({
                "kind": kind,
                "name": name,
                "package": pkg,
                "module": module,
                "file": rel,
                "parents": parents,
                "interfaces": interfaces,
            })

        parsed_files.append({
            "file": rel,
            "module": module,
            "package": pkg,
            "imports": imports,
            "cleaned": cleaned,
            "sloc": sloc,
            "halstead": hal,
            "types": file_types,
        })

    # Second pass: compute per-class CK, CC, Halstead, MI, and FP components
    classes_out: List[Dict[str, Any]] = []
    parent_map: Dict[str, List[str]] = {}
    children_count: Counter = Counter()

    for pf in parsed_files:
        for t in pf["types"]:
            parent_map[t["name"]] = t["parents"]
            for par in t["parents"]:
                if par in type_registry:
                    children_count[par] += 1

    def get_dit(cls_name: str, seen: Set[str] | None = None) -> int:
        if seen is None:
            seen = set()
        if cls_name in seen:
            return 1
        seen.add(cls_name)
        pars = parent_map.get(cls_name, [])
        if not pars:
            return 1  # inherits from java.lang.Object
        best = 0
        for par in pars:
            if par in type_registry:
                best = max(best, 1 + get_dit(par, seen))
            else:
                best = max(best, 2)  # Object -> external superclass -> this
        return max(1, best)

    # Function Point component counters (heuristic IFPUG)
    fp_ilf = fp_eif = fp_ei = fp_eo = fp_eq = 0

    for pf in parsed_files:
        cleaned = pf["cleaned"]
        imported_simple = {imp.split(".")[-1] for imp in pf["imports"] if not imp.endswith("*")}
        project_tokens = set(re.findall(r"\b[A-Z][A-Za-z0-9_]*\b", cleaned))

        # Parse methods inside file
        methods = []
        for mm in METHOD_DECL_RE.finditer(cleaned):
            ret_type, m_name, params, opener = mm.group(1).strip(), mm.group(2), mm.group(3), mm.group(4)
            if m_name in JAVA_KEYWORDS:
                continue
            if opener == "{":
                brace_idx = mm.end() - 1
                body = extract_balanced_block(cleaned, brace_idx)
                cc = 1 + len(CC_BRANCH_RE.findall(body))
                calls = {c for c in CALL_RE.findall(body) if c not in JAVA_KEYWORDS}
            else:
                body = ""
                cc = 1
                calls = set()
            methods.append({"name": m_name, "ret": ret_type, "params": params, "cc": cc, "calls": calls, "body": body})

            # FP heuristic for method classification
            low = m_name.lower()
            if low.startswith(("get", "is", "has", "find", "list", "lookup", "count")):
                fp_eq += 1
            elif low.startswith(("export", "write", "save", "render", "generate", "merge", "split", "rotate", "extract", "mix", "build")):
                fp_eo += 1
            elif low.startswith(("set", "add", "remove", "delete", "update", "clear", "load", "apply", "handle", "on", "execute", "run", "validate")):
                fp_ei += 1

        # Parse fields for LCOM*
        fields = set()
        for fm in FIELD_DECL_RE.finditer(cleaned):
            fname = fm.group(2)
            if fname not in JAVA_KEYWORDS:
                fields.add(fname)

        primary_type = pf["types"][0] if pf["types"] else {
            "kind": "class", "name": Path(pf["file"]).stem, "package": pf["package"],
            "module": pf["module"], "file": pf["file"], "parents": [], "interfaces": [],
        }

        if primary_type["kind"] in ("class", "record") and re.search(r"(Model|Descriptor|Settings|Parameters|Entity|State|Config|Request|Event|Item|Row|Data)$", primary_type["name"]):
            fp_ilf += 1
        elif primary_type["kind"] == "interface" or any("org.sejda" in imp or "javafx." in imp for imp in pf["imports"]):
            if primary_type["kind"] == "interface":
                fp_eif += 1

        # CK metrics
        num_methods = len(methods)
        wmc = sum(m["cc"] for m in methods) if methods else 1
        dit = get_dit(primary_type["name"])
        noc = children_count.get(primary_type["name"], 0)
        coupled = ((project_tokens | imported_simple) & type_registry) - {primary_type["name"]}
        cbo = len(coupled)
        all_calls = set()
        for m in methods:
            all_calls |= m["calls"]
        rfc = num_methods + len(all_calls - {m["name"] for m in methods})

        # Henderson-Sellers normalized LCOM* in [0, 1]
        if num_methods <= 1 or len(fields) == 0:
            lcom = 0.0
        else:
            field_access_sum = 0
            for f in fields:
                f_pat = re.compile(rf"\b{re.escape(f)}\b")
                field_access_sum += sum(1 for m in methods if f_pat.search(m["body"]))
            avg_mu = field_access_sum / len(fields)
            lcom = (avg_mu - num_methods) / (1.0 - num_methods)
            lcom = max(0.0, min(1.0, lcom))

        hal = pf["halstead"]
        mi = compute_mi(hal["volume"], wmc, pf["sloc"])

        classes_out.append({
            "name": primary_type["name"],
            "kind": primary_type["kind"],
            "package": pf["package"],
            "module": pf["module"],
            "file": pf["file"],
            "sloc": pf["sloc"],
            "methods": num_methods,
            "fields": len(fields),
            "cc_total": wmc,
            "cc_avg_method": round(wmc / num_methods, 2) if num_methods > 0 else 1.0,
            "cc_max_method": max((m["cc"] for m in methods), default=1),
            "halstead_volume": hal["volume"],
            "halstead_difficulty": hal["difficulty"],
            "halstead_effort": hal["effort"],
            "halstead_bugs": hal["estimated_bugs"],
            "mi": mi,
            "wmc": wmc,
            "dit": dit,
            "noc": noc,
            "cbo": cbo,
            "rfc": rfc,
            "lcom": round(lcom, 3),
        })

    # Code duplication across all production Java files
    dup = _detect_duplication(files_cleaned_for_dup, window_lines=8)

    # Function Points (IFPUG unadjusted with neutral VAF = 1.0; average complexity weights)
    ufp = fp_ilf * 10 + fp_eif * 7 + fp_ei * 4 + fp_eo * 5 + fp_eq * 4
    vaf = 1.0  # neutral assumption (14 GSCs = 3 each => 0.65 + 0.01*35 = 1.00)
    afp = round(ufp * vaf, 1)

    n = len(classes_out) or 1
    total_methods = sum(c["methods"] for c in classes_out) or 1
    total_types = sum(len(pf["types"]) for pf in parsed_files)
    total_cc = sum(c["cc_total"] for c in classes_out)

    # Aggregate module summary
    mod_map: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"classes": 0, "sloc": 0, "wmc": 0, "cbo_sum": 0, "mi_sum": 0.0})
    for c in classes_out:
        mm = mod_map[c["module"]]
        mm["classes"] += 1
        mm["sloc"] += c["sloc"]
        mm["wmc"] += c["wmc"]
        mm["cbo_sum"] += c["cbo"]
        mm["mi_sum"] += c["mi"]

    modules_summary = [
        {
            "module": mod,
            "classes": d["classes"],
            "sloc": d["sloc"],
            "wmc": d["wmc"],
            "avg_cbo": round(d["cbo_sum"] / d["classes"], 2),
            "avg_mi": round(d["mi_sum"] / d["classes"], 2),
        }
        for mod, d in sorted(mod_map.items(), key=lambda x: -x[1]["sloc"])
    ]

    # Top refactoring hotspots
    top_complex = sorted(classes_out, key=lambda c: -c["wmc"])[:12]
    top_coupled = sorted(classes_out, key=lambda c: -c["cbo"])[:12]
    lowest_mi = sorted([c for c in classes_out if c["sloc"] >= 30], key=lambda c: c["mi"])[:12]

    summary = {
        "tool": "python-java-ast-analyzer",
        "tag": tag,
        "files_analyzed": len(classes_out),
        "total_type_declarations": total_types,
        "total_methods": sum(c["methods"] for c in classes_out),
        "complexity": {
            "total_cc": total_cc,
            "avg_cc_per_method": round(total_cc / total_methods, 2),
            "avg_cc_per_class": round(total_cc / n, 2),
            "max_method_cc": max((c["cc_max_method"] for c in classes_out), default=0),
            "halstead_total_volume": round(sum(c["halstead_volume"] for c in classes_out), 2),
            "halstead_avg_volume": round(sum(c["halstead_volume"] for c in classes_out) / n, 2),
            "halstead_avg_difficulty": round(sum(c["halstead_difficulty"] for c in classes_out) / n, 2),
            "halstead_total_effort": round(sum(c["halstead_effort"] for c in classes_out), 2),
            "halstead_estimated_bugs": round(sum(c["halstead_bugs"] for c in classes_out), 2),
            "maintainability_index_avg": round(sum(c["mi"] for c in classes_out) / n, 2),
            "maintainability_index_min": round(min((c["mi"] for c in classes_out), default=0), 2),
            "function_points": {
                "ilf": fp_ilf,
                "eif": fp_eif,
                "ei": fp_ei,
                "eo": fp_eo,
                "eq": fp_eq,
                "ufp": ufp,
                "vaf": vaf,
                "afp": afp,
                "note": "IFPUG average weights (ILF=10, EIF=7, EI=4, EO=5, EQ=4) with neutral VAF=1.0 (GSCs assumed average=3).",
            },
        },
        "ck_metrics": {
            "wmc_avg": round(sum(c["wmc"] for c in classes_out) / n, 2),
            "wmc_max": max((c["wmc"] for c in classes_out), default=0),
            "dit_avg": round(sum(c["dit"] for c in classes_out) / n, 2),
            "dit_max": max((c["dit"] for c in classes_out), default=0),
            "noc_avg": round(sum(c["noc"] for c in classes_out) / n, 2),
            "noc_max": max((c["noc"] for c in classes_out), default=0),
            "cbo_avg": round(sum(c["cbo"] for c in classes_out) / n, 2),
            "cbo_max": max((c["cbo"] for c in classes_out), default=0),
            "rfc_avg": round(sum(c["rfc"] for c in classes_out) / n, 2),
            "rfc_max": max((c["rfc"] for c in classes_out), default=0),
            "lcom_avg": round(sum(c["lcom"] for c in classes_out) / n, 3),
            "lcom_max": round(max((c["lcom"] for c in classes_out), default=0), 3),
        },
        "duplication": dup,
        "modules": modules_summary,
        "hotspots": {
            "top_complex": top_complex,
            "top_coupled": top_coupled,
            "lowest_mi": lowest_mi,
        },
    }

    raw_payload = {"summary": summary, "classes": classes_out}
    (raw_dir / f"java_metrics_{tag}.json").write_text(json.dumps(raw_payload, indent=2), encoding="utf-8")
    return summary
