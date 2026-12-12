"""Shared read-only helpers for the lean-ch-law opaque-box E2E test suite.

All helpers are strictly read-only with respect to live workspace artifacts
(`tools/`, `ChLaw/`, `data/`, `results/`, `docs/`, `README.md`, `.github/`).
Any temporary XML/output files must be written inside pytest's `tmp_path`.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import xml.sax.saxutils as saxutils
from pathlib import Path
from typing import Any

REPO_ROOT = Path(os.environ.get("LEAN_CH_LAW_ROOT", Path(__file__).resolve().parent.parent))
DATA_DIR = REPO_ROOT / "data"
RESULTS_DIR = REPO_ROOT / "results"
DOCS_DIR = REPO_ROOT / "docs"
CHLAW_DIR = REPO_ROOT / "ChLaw"
TOOLS_DIR = REPO_ROOT / "tools"
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

_lean_env = os.environ.get("LEAN_BIN") or "lean"
_lean_found = shutil.which(_lean_env)
LEAN_BIN = Path(os.path.abspath(_lean_found)) if _lean_found else (
    Path(os.path.abspath(_lean_env)) if Path(_lean_env).exists() else Path(_lean_env)
)
LEAN_LIB_PATH = REPO_ROOT / ".lake" / "build" / "lib" / "lean"

AKN_NS = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
FEDLEX_NS = "http://fedlex.admin.ch/"


def make_akn_xml(
    *,
    articles_xml: str,
    preamble_xml: str = "",
    lang: str = "de",
    title: str = "Testgesetz",
    short_form: str = "TestG",
    sr: str = "999.999",
    eli: str = "https://fedlex.data.admin.ch/eli/cc/2025/999/20260101",
    date_doc: str = "2025-01-01",
    date_entry: str = "2026-01-01",
) -> str:
    """Build a valid Fedlex Akoma Ntoso 3.0 XML document for isolated tmp_path tests."""
    preamble_block = f"<preamble>{preamble_xml}</preamble>" if preamble_xml else ""
    t_esc = saxutils.quoteattr(title)
    sf_esc = saxutils.quoteattr(short_form)
    eli_esc = saxutils.quoteattr(eli)
    sr_esc = saxutils.quoteattr(sr)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<akomaNtoso xmlns="{AKN_NS}" xmlns:fedlex="{FEDLEX_NS}">'
        '<act name="publicLaw">'
        "<meta>"
        '<identification source="#ch.bk">'
        "<FRBRWork>"
        f'<FRBRthis value={saxutils.quoteattr(eli + "/main-text")}/>'
        f"<FRBRuri value={eli_esc}/>"
        f'<FRBRdate date={saxutils.quoteattr(date_doc)} name="jolux:dateDocument"/>'
        f'<FRBRdate date={saxutils.quoteattr(date_entry)} name="jolux:dateEntryInForce"/>'
        f'<FRBRnumber value={sr_esc}/>'
        f'<FRBRname xml:lang={saxutils.quoteattr(lang)} value={t_esc} shortForm={sf_esc}/>'
        "</FRBRWork>"
        "</identification>"
        "</meta>"
        f"{preamble_block}"
        f"<body>{articles_xml}</body>"
        "</act>"
        "</akomaNtoso>"
    )


def make_article_xml(
    eid: str,
    num_html: str,
    *,
    heading_html: str = "",
    body_xml: str = "",
) -> str:
    """Build an Akoma Ntoso `<article>` element."""
    heading_part = f"<heading>{heading_html}</heading>" if heading_html else ""
    return f'<article eId="{eid}"><num>{num_html}</num>{heading_part}{body_xml}</article>'


def make_para_xml(
    art_eid: str,
    para_num: str,
    content_html: str,
    *,
    para_eid: str | None = None,
) -> str:
    """Build an Akoma Ntoso `<paragraph>` element."""
    eid = para_eid or f"{art_eid}/para_{para_num}"
    return (
        f'<paragraph eId="{eid}">'
        f"<num>{para_num}</num>"
        f"<content><p>{content_html}</p></content>"
        "</paragraph>"
    )


@functools.lru_cache(maxsize=128)
def run_lean_stdin(lean_code: str, timeout: int = 45) -> tuple[int, str, str]:
    """Run a read-only Lean 4 snippet via `lean --stdin` against prebuilt `.lake` oleans.

    Never invokes `lake build` and never mutates workspace files.
    """
    assert LEAN_BIN.exists(), f"Lean 4 binary not found at {LEAN_BIN}"
    assert LEAN_LIB_PATH.is_dir(), f"Lean build output missing at {LEAN_LIB_PATH}; run `lake build`"
    env = dict(os.environ)
    existing = env.get("LEAN_PATH", "")
    env["LEAN_PATH"] = (
        f"{LEAN_LIB_PATH}:{existing}" if existing else str(LEAN_LIB_PATH)
    )
    proc = subprocess.run(
        [str(LEAN_BIN), "--stdin"],
        input=lean_code,
        text=True,
        capture_output=True,
        env=env,
        cwd=str(REPO_ROOT),
        timeout=timeout,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def assert_lean_proves(lean_code: str, msg: str = "") -> None:
    """Assert that the Lean 4 kernel accepts `lean_code` with exit code 0."""
    rc, out, err = run_lean_stdin(lean_code)
    detail = f"{msg}\n" if msg else ""
    assert rc == 0, (
        f"{detail}Expected Lean 4 kernel to accept probe (rc=0), got rc={rc}.\n"
        f"stdout:\n{out}\nstderr:\n{err}"
    )


def assert_lean_rejects(lean_code: str, msg: str = "") -> None:
    """Assert that the Lean 4 kernel rejects `lean_code` with non-zero exit code."""
    rc, out, err = run_lean_stdin(lean_code)
    detail = f"{msg}\n" if msg else ""
    assert rc != 0, (
        f"{detail}Expected Lean 4 kernel to reject probe (rc!=0), but it succeeded.\n"
        f"stdout:\n{out}\nstderr:\n{err}"
    )
    combined = (out + "\n" + err).lower()
    for infra_err in ("unknown module prefix", "object file", "failed to read", "no such file"):
        assert infra_err not in combined, (
            f"{detail}Lean probe failed due to environment/import error ({infra_err!r}), not kernel rejection.\n"
            f"stdout:\n{out}\nstderr:\n{err}"
        )


def extract_js_const(html: str, const_name: str) -> Any:
    """Extract and parse a JSON literal assigned to `const <const_name> = ...;` in HTML."""
    m = re.search(rf"const\s+{re.escape(const_name)}\s*=\s*", html)
    assert m is not None, f"Could not find JS declaration `const {const_name} =` in HTML"
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(html, m.end())
    return obj


def find_faults(
    faults: list[dict[str, Any]],
    *,
    sr: str | None = None,
    kind: str | None = None,
    dst_sr: str | None = None,
    basis: str | None = None,
    art_num: str | None = None,
    site_contains: str | None = None,
    detail_contains: str | None = None,
    quote_contains: str | None = None,
) -> list[dict[str, Any]]:
    """Filter a list of fault records by opaque-box observable fields."""
    out: list[dict[str, Any]] = []
    for f in faults:
        if sr is not None and f.get("sr") != sr:
            continue
        if kind is not None and f.get("kind") != kind:
            continue
        if dst_sr is not None and f.get("dst_sr") != dst_sr:
            continue
        if basis is not None and f.get("basis") != basis:
            continue
        if art_num is not None and str(f.get("art_num", "")) != str(art_num):
            continue
        if site_contains is not None and site_contains not in str(f.get("site", "")):
            continue
        if detail_contains is not None and detail_contains not in str(f.get("detail", "")):
            continue
        if quote_contains is not None and quote_contains not in str(f.get("quote", "")):
            continue
        out.append(f)
    return out


def get_article(doc: dict[str, Any] | None, art_num: str) -> dict[str, Any] | None:
    """Find an article in a parsed act JSON by exact `num` or `expanded_nums` membership."""
    if not doc:
        return None
    target = str(art_num).lower()
    for art in doc.get("articles", []):
        if str(art.get("num", "")).lower() == target:
            return art
        expanded = [str(x).lower() for x in art.get("expanded_nums", [])]
        if target in expanded:
            return art
    return None


def get_sub_status(art: dict[str, Any] | None, sub_path: str) -> str | None:
    """Return the status string of subdivision `sub_path` in a parsed article dict."""
    if not art:
        return None
    for entry in art.get("subs", []):
        if isinstance(entry, (list, tuple)) and len(entry) >= 2 and str(entry[0]) == sub_path:
            return str(entry[1])
    return None


def sr_shard_name(sr: str) -> str:
    """Return the ChLaw/Acts shard stem (`SrXX`) matching `tools/emit_lean.py:sr_bucket`."""
    clean = re.sub(r"[^0-9]", "", sr)
    return f"Sr{clean[:2] if len(clean) >= 2 else (clean or '0')}"


_LEAN_ART_DEF_RE = re.compile(
    r"def\s+(?P<ident>[A-Za-z0-9_]+)\s*:\s*Art\s*:=\s*\{(?P<body>[^}]*)\}",
    re.S,
)


def find_lean_art_defs(
    shard_txt: str,
    sr: str,
    art_num: str | None = None,
) -> list[dict[str, str]]:
    """Extract Lean `def <ident> : Art := { ... }` blocks for `sr` (single-line or multi-line).

    When `art_num` is provided, matches exact `num` OR range `num` (e.g. `"6-8"` covers `"8"`).
    """
    out: list[dict[str, str]] = []
    sr_needle = f'sr := "{sr}"'
    for m in _LEAN_ART_DEF_RE.finditer(shard_txt):
        body = m.group("body")
        if sr_needle not in body:
            continue
        num_m = re.search(r'num\s*:=\s*"([^"]*)"', body)
        num_val = num_m.group(1) if num_m else ""
        if art_num is not None:
            target = art_num.lower()
            matched = num_val.lower() == target
            if not matched:
                rm = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", num_val)
                if rm and target.isdigit():
                    matched = int(rm.group(1)) <= int(target) <= int(rm.group(2))
            if not matched:
                continue
        out.append({"ident": m.group("ident"), "num": num_val, "body": body})
    return out


NON_KERNEL_FAULT_KINDS = frozenset(
    {
        "trilingualRefMismatch",
        "trilingualNumMismatch",
        "trilingualBoundFlip",
        "trilingualNegFlip",
        "trilingualPenalMismatch",
        "trilingualConjunctionFlip",
        "expired",
        "staleName",
        "refToRepealedAct",
    }
)


def is_clean_verified_case(case: dict[str, Any]) -> bool:
    """Return True for clean cases in `lean_verified_cases` (`clean_pass` or `clean`)."""
    return str(case.get("kind", "")).startswith("clean")


def load_upcoming_lean_sources(repo_root: Path) -> str:
    """Concatenate all `ChLaw/BillLint/Upcoming*.lean` files per Interface Contract §2."""
    files = sorted((repo_root / "ChLaw" / "BillLint").glob("Upcoming*.lean"))
    assert len(files) >= 1, "Expected at least one ChLaw/BillLint/Upcoming*.lean file"
    return "\n".join(p.read_text(encoding="utf-8") for p in files)


def fault_has_lean_fault_proof(fault: dict[str, Any], lean_src: str) -> bool:
    """Return True iff `lean_src` contains a Lean `Fault` record matching `kind`, `sr`, and `site`."""
    kind = str(fault.get("kind", ""))
    sr = str(fault.get("sr", ""))
    site = str(fault.get("site", ""))
    if not kind or not sr or not site:
        return False
    kind_tok = f"kind := .{kind}"
    sr_tok = f'sr := "{sr}"'
    site_tok = f'site := "{site}"'
    for m in re.finditer(r"\{\s*kind\s*:=", lean_src):
        i = m.start()
        depth = 0
        in_str = False
        n = len(lean_src)
        while i < n:
            ch = lean_src[i]
            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
            i += 1
        rec = lean_src[m.start():i]
        if kind_tok in rec and sr_tok in rec and site_tok in rec:
            return True
    return False


def lean_parens_unbalanced_expr(lean_string_literal: str) -> str:
    """Build a signature-agnostic Lean call to `ChLaw.parensUnbalanced` for `lean_string_literal`.

    Inspects `#check @ChLaw.parensUnbalanced` (cached via `run_lean_stdin`) so K3 probes work
    whether M2 keeps `Option Char`, switches to a `List Char` stack, uses `Nat` depth, uses
    `optParam` defaults, or exposes a 1-arg `List Char -> Bool` / `String -> Bool` wrapper.
    """
    rc, out, err = run_lean_stdin(
        "import ChLaw.Kernel.Fault\n#check @ChLaw.parensUnbalanced\n"
    )
    assert rc == 0, f"Could not inspect ChLaw.parensUnbalanced signature:\n{out}\n{err}"
    sig_m = re.search(
        r"@?ChLaw\.parensUnbalanced\s*:\s*(.+)",
        " ".join(out.splitlines()),
    )
    assert sig_m is not None, f"Unexpected #check output for parensUnbalanced: {out!r}"
    parts = [p.strip() for p in re.split(r"→|->", sig_m.group(1))]
    assert len(parts) >= 2 and parts[-1] == "Bool", (
        f"Unexpected parensUnbalanced return type: {sig_m.group(1)!r}"
    )
    args: list[str] = []
    for idx, raw_t in enumerate(parts[:-1]):
        if raw_t.startswith("optParam "):
            continue
        t = raw_t.strip("() ")
        if idx == 0 and t == "String":
            args.append(lean_string_literal)
        elif idx == 0 and t == "List Char":
            args.append(f"{lean_string_literal}.toList")
        elif t == "Option Char":
            args.append("none")
        elif t == "List Char":
            args.append("[]")
        elif t == "Nat":
            args.append("0")
        elif t == "Bool":
            args.append("false")
        else:
            raise AssertionError(
                f"Unhandled parameter type {raw_t!r} in ChLaw.parensUnbalanced : {sig_m.group(1)!r}"
            )
    return f"parensUnbalanced {' '.join(args)}"


def lean_evidence_parens_expr(art_expr: str, chars_expr: str) -> str:
    """Build an arg-order-agnostic `Evidence.parens ...` call by inspecting `#check @ChLaw.Evidence.parens`."""
    rc, out, err = run_lean_stdin(
        "import ChLaw.Kernel.Fault\n#check @ChLaw.Evidence.parens\n"
    )
    assert rc == 0, f"Could not inspect ChLaw.Evidence.parens:\n{out}\n{err}"
    sig_m = re.search(
        r"@?ChLaw\.Evidence\.parens\s*:\s*(.+)",
        " ".join(out.splitlines()),
    )
    assert sig_m is not None, f"Unexpected #check output for Evidence.parens: {out!r}"
    parts = [p.strip() for p in re.split(r"→|->", sig_m.group(1))]
    arg_types: list[str] = []
    for raw_t in parts[:-1]:
        t = raw_t.strip("() ")
        if t.startswith("optParam "):
            continue
        arg_types.append(t)
    assert any(t in ("Art", "ChLaw.Art") for t in arg_types), (
        f"Evidence.parens is not bound to Art: {sig_m.group(1)!r}"
    )
    args: list[str] = []
    for t in arg_types:
        if t in ("Art", "ChLaw.Art"):
            args.append(art_expr)
        elif t == "List Char":
            args.append(chars_expr)
        elif t == "String":
            args.append(f"(String.ofList {chars_expr})")
        else:
            raise AssertionError(
                f"Unhandled Evidence.parens arg type {t!r} in {sig_m.group(1)!r}"
            )
    return f"Evidence.parens {' '.join(args)}"


_LEAN_NO_BLOCK_RE = re.compile(
    r'--[^\n]*'
    r'|"(?:\\.|[^"\\])*"'
    r"|(?<![A-Za-z0-9_'])'(?:\\.|[^'\\\n])'"
)
_LEAN_LEX_RE = re.compile(
    r'--[^\n]*'
    r'|/-'
    r'|!"'
    r'|"(?:\\.|[^"\\])*"'
    r"|(?<![A-Za-z0-9_'])'(?:\\.|[^'\\\n])'"
)
_LEAN_LEX_INTERP_RE = re.compile(
    r'--[^\n]*'
    r'|/-'
    r'|!"'
    r'|"(?:\\.|[^"\\])*"'
    r"|(?<![A-Za-z0-9_'])'(?:\\.|[^'\\\n])'"
    r'|[{}]'
)


def _scan_lean_block_comment(src: str, start: int) -> int:
    """Return index immediately after the matching `-/` for a nested `/-` comment at `start`."""
    n = len(src)
    depth = 1
    i = start + 2
    while i < n and depth > 0:
        next_open = src.find("/-", i)
        next_close = src.find("-/", i)
        if next_close == -1:
            return n
        if next_open != -1 and next_open < next_close:
            depth += 1
            i = next_open + 2
        else:
            depth -= 1
            i = next_close + 2
    return i


def _scan_lean_interp_str(src: str, pos: int) -> tuple[str, int]:
    """Scan a Lean 4 interpolated string body after `!"`, stripping literal text while keeping `{...}` code."""
    n = len(src)
    out: list[str] = []
    while pos < n:
        ch = src[pos]
        if ch == "\\":
            if pos + 1 < n and src[pos + 1] == "\n":
                out.append("\n")
            pos += 2 if pos + 1 < n else 1
        elif ch == '"':
            pos += 1
            break
        elif ch == "{":
            inner, pos = _scan_lean_code(src, pos + 1, stop_on_rbrace=True)
            out.append(" {" + inner + " ")
        elif ch == "\n":
            out.append("\n")
            pos += 1
        else:
            pos += 1
    out.append('""')
    return "".join(out), pos


def _scan_lean_code(src: str, pos: int, *, stop_on_rbrace: bool) -> tuple[str, int]:
    """Single-pass Lean 4 scanner handling comments, plain strings, char literals, and `!"..."` interpolations."""
    pattern = _LEAN_LEX_INTERP_RE if stop_on_rbrace else _LEAN_LEX_RE
    out: list[str] = []
    brace_depth = 1 if stop_on_rbrace else 0
    while pos < len(src):
        m = pattern.search(src, pos)
        if m is None:
            out.append(src[pos:])
            pos = len(src)
            break
        start, end = m.span()
        if start > pos:
            out.append(src[pos:start])
        tok = m.group(0)
        if tok == "{":
            brace_depth += 1
            out.append("{")
            pos = end
        elif tok == "}":
            brace_depth -= 1
            out.append("}")
            pos = end
            if stop_on_rbrace and brace_depth == 0:
                break
        elif tok.startswith("--"):
            pos = end
        elif tok == "/-":
            i = _scan_lean_block_comment(src, start)
            nl = src[start:i].count("\n")
            out.append("\n" * nl if nl else " ")
            pos = i
        elif tok == '!"':
            inner_out, pos = _scan_lean_interp_str(src, end)
            out.append("!" + inner_out)
        elif tok.startswith('"'):
            out.append('""')
            pos = end
        else:
            out.append("''")
            pos = end
    return "".join(out), pos


def strip_lean_comments_and_strings(src: str) -> str:
    """Single-pass Lean 4 lexer stripping comments (`/- -/`, `--`), strings, and char literals.

    Preserves `{...}` interpolation expressions inside Lean 4 `!"..."` interpolated strings
    (e.g. `s!"{(sorry : Nat)}"`) so embedded proof-bypass tokens remain detectable.
    """
    if "/-" not in src and '!"' not in src:
        return _LEAN_NO_BLOCK_RE.sub(
            lambda m: '""' if m.group(0)[0] == '"' else ("''" if m.group(0)[0] == "'" else ""),
            src,
        )
    stripped, _ = _scan_lean_code(src, 0, stop_on_rbrace=False)
    return stripped


DARK_MODE_CONFIG_RE = re.compile(
    r"""darkMode\s*:\s*\[\s*['"](?:selector|class)['"]\s*,\s*['"]\[data-theme=(?:\\?["'])dark(?:\\?["'])\]['"]\s*\]"""
)


def strip_html_scripts(html: str) -> str:
    """Return HTML markup with all `<script>...</script>` blocks removed."""
    return re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S | re.I)


def extract_js_logic_without_data_consts(html: str) -> str:
    """Return inline `<script>` JS code with `const <UPPER_CONST> = <json>;` payloads stripped.

    Prevents assertions on JS rendering logic from falsely matching keys inside
    serialized JSON data literals such as `const FUTURE = {...};`.
    """
    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, flags=re.S | re.I)
    js_all = "\n".join(s for s in scripts if s.strip())
    decoder = json.JSONDecoder()
    chunks: list[str] = []
    pos = 0
    for m in re.finditer(r"\bconst\s+([A-Z][A-Z0-9_]*)\s*=\s*", js_all):
        if m.start() < pos:
            continue
        try:
            _, end = decoder.raw_decode(js_all, m.end())
        except json.JSONDecodeError:
            continue
        chunks.append(js_all[pos:m.start()])
        chunks.append(f"const {m.group(1)} = /*DATA*/")
        pos = end
    chunks.append(js_all[pos:])
    return "".join(chunks)
