#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

CHECK_EXPORTS=0
for arg in "$@"; do
  case "$arg" in
    --check-exports) CHECK_EXPORTS=1 ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

if [ -d "/home/antigravity/.local/lean4/bin" ]; then
  export PATH="/home/antigravity/.local/lean4/bin:$PATH"
fi

echo "=== [1/5] Auditing ChLaw.lean and ChLaw/**/*.lean for forbidden proof shortcuts ==="
python3 - <<'EOF'
import re, sys
from pathlib import Path

BANNED_RE = re.compile(
    r"\b(sorry|admit|axiom|native_decide|implemented_by|extern|sorryAx|unsafe|partial|csimp|ofReduceBool|ofReduceNat|trustCompiler|interpolatedStr|skipKernelTC|run_elab|run_cmd|addDecl|modifyEnv|setEnv|initialize|builtin_initialize|opaque|bv_decide|macro|elab|syntax)\b"
)
INTERP_BANG_PREFIXES = {"s", "m", "f", "println"}

def strip_lean_comments_and_strings(src: str) -> str:
    """Single-pass recursive Lean 4 lexer stripping comments, regular strings, raw strings
    (`r#*"..."#*`), and char literals while preserving `<ident>!"...{expr}..."` interpolation
    bodies (recursively lexing `{...}` with the full Lean 4 lexer) and nested `/- ... -/` comments."""
    out: list[str] = []
    n = len(src)

    def is_ident_char(ch: str) -> bool:
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch in "_'?!":
            return True
        cp = ord(ch)
        # Lean.isLetterLike
        if (
            (945 <= cp <= 969 and cp != 955)
            or (913 <= cp <= 937 and cp != 928 and cp != 931)
            or (970 <= cp <= 1019)
            or (7936 <= cp <= 8190)
            or (8448 <= cp <= 8527)
            or (119964 <= cp <= 120223)
            or (192 <= cp <= 255 and cp != 215 and cp != 247)
            or (256 <= cp <= 383)
        ):
            return True
        # Lean.isSubScriptAlnum
        if (8320 <= cp <= 8329) or (8336 <= cp <= 8348) or (7522 <= cp <= 7530) or cp == 11388:
            return True
        return False

    def is_hex_digit(ch: str) -> bool:
        return ch in "0123456789abcdefABCDEF"

    def scan_raw_string(idx: int) -> int | None:
        # idx points to 'r' not preceded by an ident char; returns next index if raw string else None
        j = idx + 1
        while j < n and src[j] == "#":
            j += 1
        if j >= n or src[j] != '"':
            return None
        hashes = j - (idx + 1)
        out.append('""')
        k = j + 1
        closing_hashes = "#" * hashes
        while k < n:
            if src[k] == '"':
                if hashes == 0 or src[k + 1 : k + 1 + hashes] == closing_hashes:
                    return k + 1 + hashes
            elif src[k] == "\n":
                out.append("\n")
            k += 1
        return n

    def scan_plain_string(idx: int) -> int:
        # idx points to opening '"'
        out.append('""')
        idx += 1
        while idx < n:
            if src[idx] == "\\" and idx + 1 < n:
                idx += 2
            elif src[idx] == '"':
                return idx + 1
            else:
                if src[idx] == "\n":
                    out.append("\n")
                idx += 1
        return n

    def char_lit_end(idx: int) -> int | None:
        # Pure helper: if `src[idx:]` starts a valid Lean 4 char literal, return its end index.
        if idx >= n or src[idx] != "'" or idx + 1 >= n:
            return None
        if src[idx + 1] == "\\":
            if (
                idx + 5 < n
                and src[idx + 2] == "x"
                and is_hex_digit(src[idx + 3])
                and is_hex_digit(src[idx + 4])
                and src[idx + 5] == "'"
            ):
                return idx + 6
            if (
                idx + 7 < n
                and src[idx + 2] == "u"
                and all(is_hex_digit(src[idx + 3 + k]) for k in range(4))
                and src[idx + 7] == "'"
            ):
                return idx + 8
            if idx + 3 < n and src[idx + 2] not in ("\n", "\r") and src[idx + 3] == "'":
                return idx + 4
            return None
        if idx + 2 < n and src[idx + 1] not in ("'", "\n", "\r", "\\") and src[idx + 2] == "'":
            return idx + 3
        return None

    def scan_char_literal(idx: int) -> int | None:
        # idx points to '\'' not preceded by an ident char or '»'
        end = char_lit_end(idx)
        if end is None:
            return None
        # At BOF or after whitespace / structural delimiters `([{,;`, accept unconditionally
        # (fixes e.g. `s!"{' '}'hello"` where `{` cannot end a `<sym>'` operator).
        # Otherwise (after a non-ident symbol like `=`, `+`, `*`, `/`, `.`, `⟨`, `≠`, `~`, etc.),
        # reject ONLY `<sym>' 'c'` where `'` at idx is a trailing prime followed by space +
        # another valid char literal at `idx + 2`.
        if idx > 0 and src[idx - 1] not in " \t\r\n([{,;":
            if end == idx + 3 and src[idx + 1] == " " and char_lit_end(idx + 2) is not None:
                return None
        out.append("''")
        return end

    def scan_block_comment(idx: int) -> int:
        # idx points to '/' of '/-'
        depth = 1
        idx += 2
        while idx < n and depth > 0:
            if src[idx] == "/" and idx + 1 < n and src[idx + 1] == "-":
                depth += 1
                idx += 2
            elif src[idx] == "-" and idx + 1 < n and src[idx + 1] == "/":
                depth -= 1
                idx += 2
            else:
                if src[idx] == "\n":
                    out.append("\n")
                idx += 1
        out.append(" ")
        return idx

    def scan_interp_string(idx: int) -> int:
        # idx points to opening '"' of `<ident>!"..."`
        out.append('""')
        idx += 1
        while idx < n:
            ch = src[idx]
            if ch == "\\" and idx + 1 < n:
                idx += 2
                continue
            if ch == '"':
                return idx + 1
            if ch == "{":
                out.append(" ")
                idx = scan_code(idx + 1, stop_at_rbrace=True)
                continue
            if ch == "\n":
                out.append("\n")
            idx += 1
        return n

    def scan_guillemet_ident(idx: int) -> int:
        # idx points to opening '«' of a Lean 4 guillemet-escaped identifier `«...»`
        start = idx + 1
        idx = start
        while idx < n and src[idx] != "»":
            idx += 1
        inner = src[start:idx]
        out.append(" ")
        for nl in range(inner.count("\n")):
            out.append("\n")
        if BANNED_RE.fullmatch(inner):
            out.append(inner)
        out.append(" ")
        return idx + 1 if idx < n else n

    def skip_trivia_peek(idx: int) -> int:
        # Advance past whitespace, `-- ...` line comments, and nested `/- ... -/` block comments
        # without mutating `out`, returning the index of the next non-trivia character.
        while idx < n:
            ch = src[idx]
            if ch in " \t\r\n":
                idx += 1
            elif ch == "-" and idx + 1 < n and src[idx + 1] == "-":
                idx += 2
                while idx < n and src[idx] != "\n":
                    idx += 1
            elif ch == "/" and idx + 1 < n and src[idx + 1] == "-":
                depth = 1
                idx += 2
                while idx < n and depth > 0:
                    if src[idx] == "/" and idx + 1 < n and src[idx + 1] == "-":
                        depth += 1
                        idx += 2
                    elif src[idx] == "-" and idx + 1 < n and src[idx + 1] == "/":
                        depth -= 1
                        idx += 2
                    else:
                        idx += 1
            else:
                break
        return idx

    def scan_code(idx: int, stop_at_rbrace: bool) -> int:
        brace_depth = 1 if stop_at_rbrace else 0
        while idx < n:
            ch = src[idx]
            if stop_at_rbrace:
                if ch == "{":
                    brace_depth += 1
                    out.append(ch)
                    idx += 1
                    continue
                if ch == "}":
                    brace_depth -= 1
                    if brace_depth == 0:
                        out.append(" ")
                        return idx + 1
                    out.append(ch)
                    idx += 1
                    continue
            # Guillemet-escaped identifier `«...»` (prevents embedded ", ', --, /-, { or } from corrupting lexer state)
            if ch == "«":
                idx = scan_guillemet_ident(idx)
                continue
            # Raw string literal r#*"..."#*
            if ch == "r" and (idx == 0 or (not is_ident_char(src[idx - 1]) and src[idx - 1] not in ".»")):
                next_i = scan_raw_string(idx)
                if next_i is not None:
                    idx = next_i
                    continue
            # Built-in non-`!` interpolated-string keyword `dbg_trace [trivia] "..."`
            if (
                ch == "d"
                and src.startswith("dbg_trace", idx)
                and (idx == 0 or (not is_ident_char(src[idx - 1]) and src[idx - 1] not in ".»"))
                and (idx + 9 == n or not is_ident_char(src[idx + 9]))
            ):
                next_q = skip_trivia_peek(idx + 9)
                if next_q < n and src[next_q] == '"':
                    out.append("dbg_trace")
                    nl_cnt = src[idx + 9 : next_q].count("\n")
                    if nl_cnt:
                        out.append("\n" * nl_cnt)
                    idx = scan_interp_string(next_q)
                    continue
            # Built-in `Init/MacroTrace.lean` interpolated string `Macro.trace[id] [trivia] "..."`
            if (
                ch == "M"
                and src.startswith("Macro.trace[", idx)
                and (idx == 0 or (not is_ident_char(src[idx - 1]) and src[idx - 1] not in ".»"))
            ):
                j = idx + 12
                while j < n and src[j] != "]":
                    if src[j] == "«":
                        j = src.find("»", j + 1)
                        if j == -1:
                            j = n
                            break
                    j += 1
                if j < n and src[j] == "]":
                    next_q = skip_trivia_peek(j + 1)
                    if next_q < n and src[next_q] == '"':
                        out.append(src[idx : j + 1])
                        nl_cnt = src[j + 1 : next_q].count("\n")
                        if nl_cnt:
                            out.append("\n" * nl_cnt)
                        idx = scan_interp_string(next_q)
                        continue
            # Built-in `!`-interpolated strings (`s!`, `m!`, `f!`, `println!`) + [trivia] + `"..."`
            if ch == "!" and idx > 0 and is_ident_char(src[idx - 1]):
                tok_start = idx - 1
                while tok_start > 0 and is_ident_char(src[tok_start - 1]):
                    tok_start -= 1
                tok = src[tok_start:idx]
                if tok in INTERP_BANG_PREFIXES and (tok_start == 0 or src[tok_start - 1] not in ".»"):
                    next_q = skip_trivia_peek(idx + 1)
                    if next_q < n and src[next_q] == '"':
                        out.append("!")
                        nl_cnt = src[idx + 1 : next_q].count("\n")
                        if nl_cnt:
                            out.append("\n" * nl_cnt)
                        idx = scan_interp_string(next_q)
                        continue
            # Regular string literal "..."
            if ch == '"':
                idx = scan_plain_string(idx)
                continue
            # Char literal '...' (do not confuse with primed identifiers like acc', f?', f!', f₁', or `«a»'`)
            if ch == "'" and (idx == 0 or (not is_ident_char(src[idx - 1]) and src[idx - 1] != "»")):
                next_i = scan_char_literal(idx)
                if next_i is not None:
                    idx = next_i
                    continue
            # Line comment -- ...
            if ch == "-" and idx + 1 < n and src[idx + 1] == "-":
                idx += 2
                while idx < n and src[idx] != "\n":
                    idx += 1
                continue
            # Nested block comment /- ... -/
            if ch == "/" and idx + 1 < n and src[idx + 1] == "-":
                idx = scan_block_comment(idx)
                continue
            out.append(ch)
            idx += 1
        return idx

    scan_code(0, stop_at_rbrace=False)
    return "".join(out)

IMPORT_RE = re.compile(r"(?<![A-Za-z0-9_.«])import\s+(?:all\s+)?([^\s;]+)")

lean_files = [Path("ChLaw.lean")] + sorted(Path("ChLaw").rglob("*.lean"))
bad = []
bad_imports = []
for p in lean_files:
    if not p.exists():
        bad.append((str(p), "MISSING_FILE"))
        continue
    stripped = strip_lean_comments_and_strings(p.read_text(encoding="utf-8"))
    for m in BANNED_RE.finditer(stripped):
        bad.append((str(p), m.group(1)))
    for m in IMPORT_RE.finditer(stripped):
        mod = m.group(1)
        if not (mod == "ChLaw" or mod.startswith("ChLaw.")):
            bad_imports.append((str(p), mod))

if bad or bad_imports:
    if bad:
        print("FAIL: Forbidden proof shortcuts found:", bad[:20])
    if bad_imports:
        print("FAIL: Non-ChLaw imports are forbidden in ChLaw modules:", bad_imports[:20])
    sys.exit(1)
print(f"OK: Zero forbidden tokens or external imports across {len(lean_files)} Lean files (including ChLaw.lean).")
EOF

echo "=== [2/5] Running full Lean 4 kernel build (lake build) ==="
lake build
echo "OK: Full Lean 4 kernel build succeeded."

echo "=== [3/5] Verifying module-import parity (ChLaw.lean vs ChLaw/**/*.lean) ==="
python3 - <<'EOF'
import re, sys
from pathlib import Path

def strip_comments_and_strings(src: str) -> str:
    out, i, n, depth = [], 0, len(src), 0
    while i < n:
        two = src[i:i + 2]
        if depth:
            if two == "/-":
                depth += 1; i += 2
            elif two == "-/":
                depth -= 1; i += 2
            else:
                if src[i] == "\n":
                    out.append("\n")
                i += 1
        elif two == "/-":
            depth = 1; i += 2
        elif two == "--":
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src[i] == "«":
            j = src.find("»", i + 1)
            out.append("«_»")
            i = n if j < 0 else j + 1
        elif src[i] == "r" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'.»")):
            j = i + 1
            while j < n and src[j] == "#":
                j += 1
            if j < n and src[j] == '"':
                hashes = j - i - 1
                close = '"' + "#" * hashes
                k = src.find(close, j + 1)
                out.append(" ")
                i = n if k < 0 else k + len(close)
            else:
                out.append(src[i]); i += 1
        elif src[i] == '"':
            i += 1
            while i < n and src[i] != '"':
                i += 2 if src[i] == "\\" else 1
            out.append(" ")
            i += 1
        else:
            out.append(src[i]); i += 1
    return "".join(out)

disk_mods = {
    "ChLaw." + ".".join(p.relative_to("ChLaw").with_suffix("").parts)
    for p in Path("ChLaw").rglob("*.lean")
}
root_txt = strip_comments_and_strings(Path("ChLaw.lean").read_text(encoding="utf-8"))
all_imports = re.findall(r"(?<![A-Za-z0-9_.«])import\s+(?:all\s+)?([^\s;]+)", root_txt)
imported_mods = {m for m in all_imports if m.startswith("ChLaw.")}
foreign_imports = sorted({m for m in all_imports if not m.startswith("ChLaw.")})

missing_from_root = sorted(disk_mods - imported_mods)
dangling_in_root = sorted(imported_mods - disk_mods)
if missing_from_root or dangling_in_root or foreign_imports:
    print("FAIL: Module-import parity mismatch:")
    if missing_from_root:
        print("  On disk but missing from ChLaw.lean:", missing_from_root[:20])
    if dangling_in_root:
        print("  Imported in ChLaw.lean but missing on disk:", dangling_in_root[:20])
    if foreign_imports:
        print("  Non-ChLaw imports in ChLaw.lean:", foreign_imports[:20])
    sys.exit(1)
print(f"OK: ChLaw.lean imports match all {len(disk_mods)} on-disk ChLaw/**/*.lean modules.")
EOF

echo "=== [4/5] Verifying Lean 4 Environment axioms (ALL ChLaw modules/decls) & #print axioms ==="
python3 - <<'EOF'
import os, re, subprocess, sys
from pathlib import Path

ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}

key_thms = [
    "ChLaw.Ref.all_sound",
    "ChLaw.Fault.all_sound",
    "ChLaw.Evidence.check_sound",
    "ChLaw.Evidence.check_imp_isProved",
    "ChLaw.SrCatalog.isRepealed_sound",
    "ChLaw.SrCatalog.lacks_sound",
    "ChLaw.Loc.inForce_valid",
    "ChLaw.Consol.stepFaults_nil_sound",
    "ChLaw.Formulas.violations_nil",
]

lean_script = r"""import Lean.CoreM
import Lean.Util.CollectAxioms
import Lean.Compiler.ExternAttr
import Lean.Compiler.ImplementedByAttr
import Lean.Compiler.CSimpAttr
import ChLaw

open Lean

private def stripForall : Expr → Expr
  | .forallE _ _ b _ => stripForall b
  | .mdata _ b => stripForall b
  | e => e

private def stripLamWithInfo (e : Expr) (cnt : Nat := 0) (lastDom : Option Expr := none) :
    Nat × Option Expr × Expr :=
  match e with
  | .mdata _ b => stripLamWithInfo b cnt lastDom
  | .lam _ d b _ => stripLamWithInfo b (cnt + 1) (some d.consumeMData)
  | e' => (cnt, lastDom, e')

private def stripLamBody : Expr → Expr
  | .mdata _ b => stripLamBody b
  | .lam _ _ b _ => stripLamBody b
  | e => e

/-- True ONLY for Lean 4's compiler-generated `<SafeNonPropInductive>.ctorIdx._impl`
whose type, lambda arity, innermost domain, exact `_impl` body (`getObjTagNat <ind> (.bvar 0)`),
and exact safe `casesOn` branch literals (`0 .. k-1`) match compiler-generated `<Ind>.ctorIdx`. -/
private def isAutoCtorIdxImpl (env : Environment) (name : Name) (cinfo : ConstantInfo) : Bool :=
  match name, cinfo with
  | .str (.str indName "ctorIdx") "_impl", .defnInfo di =>
    match env.find? indName, env.find? (.str indName "ctorIdx") with
    | some (.inductInfo indVal), some (.defnInfo ctorInfo) =>
      let isNonProp :=
        match stripForall indVal.type with
        | .sort u => !u.isZero
        | _ => false
      let p := indVal.numParams
      let ix := indVal.numIndices
      let k := indVal.ctors.length
      let expectedArgs := p + ix + 1
      let (lamCnt, lastDom?, body) := stripLamWithInfo di.value
      let (ctorLamCnt, _, ctorBody) := stripLamWithInfo ctorInfo.value
      let domOk :=
        match lastDom? with
        | some d => d.getAppFn.isConstOf indName
        | none => false
      let bodyOk :=
        match body with
        | .app (.app (.const `getObjTagNat _) tyArg) (.bvar 0) =>
          tyArg.getAppFn.isConstOf indName
        | _ => false
      let ctorArgs := ctorBody.getAppArgs
      let branchesOk :=
        ctorBody.getAppFn.isConstOf (.str indName "casesOn") &&
        ctorArgs.size == p + 1 + ix + 1 + k &&
        ctorArgs[p + 1 + ix]!.consumeMData == .bvar 0 &&
        (List.range k).all fun i =>
          stripLamBody ctorArgs[p + 1 + ix + 1 + i]! == .lit (.natVal i)
      !indVal.isUnsafe && k != 1 && isNonProp &&
      ctorInfo.safety == .safe &&
      di.type == ctorInfo.type &&
      lamCnt == expectedArgs && ctorLamCnt == expectedArgs &&
      domOk && bodyOk && branchesOk &&
      Lean.Compiler.getImplementedBy? env (.str indName "ctorIdx") == some name
    | _, _ => false
  | _, _ => false

private def isAutoCtorIdxImplBy (env : Environment) (name impl : Name) : Bool :=
  match name with
  | .str _ "ctorIdx" =>
    if impl == .str name "_impl" then
      match env.find? impl with
      | some ci => isAutoCtorIdxImpl env impl ci
      | none => false
    else false
  | _ => false

#eval show CoreM Unit from do
  let env ← getEnv
  let csimpState := Lean.Compiler.CSimp.ext.getState env
  let allowed : List Name := [`propext, `Classical.choice, `Quot.sound]
  let mut modCount := 0
  let mut declCount := 0
  let mut thmCount := 0
  let mut customAxioms : Array Name := #[]
  let mut opaques : Array Name := #[]
  let mut userUnsafe : Array Name := #[]
  let mut externDecls : Array Name := #[]
  let mut implByDecls : Array (Name × Name) := #[]
  let mut csimpDecls : Array Name := #[]
  let mut badDecls : Array (Name × List Name) := #[]
  let mut usedAxioms : Std.HashSet Name := {}
  for idx in [:env.header.moduleNames.size] do
    let m := env.header.moduleNames[idx]!
    if m == `ChLaw || m.getRoot == `ChLaw then
      modCount := modCount + 1
      -- Per-module env-extension scans catch foreign `attribute [csimp|implemented_by|extern]`
      for entry in Lean.Compiler.CSimp.ext.ext.getModuleEntries env idx do
        let e := match entry with | .global e => e | .scoped _ e => e
        if !csimpDecls.contains e.thmName then
          csimpDecls := csimpDecls.push e.thmName
      for (name, impl) in Lean.Compiler.implementedByAttr.ext.getModuleEntries env idx do
        if !isAutoCtorIdxImplBy env name impl && !implByDecls.contains (name, impl) then
          implByDecls := implByDecls.push (name, impl)
      for (name, _) in Lean.externAttr.ext.getModuleEntries env idx do
        if !externDecls.contains name then
          externDecls := externDecls.push name
      let mdata := env.header.moduleData[idx]!
      for cinfo in mdata.constants do
        let name := cinfo.name
        if cinfo.isUnsafe && !isAutoCtorIdxImpl env name cinfo then
          userUnsafe := userUnsafe.push name
        if Lean.isExtern env name && !externDecls.contains name then
          externDecls := externDecls.push name
        if let some impl := Lean.Compiler.getImplementedBy? env name then
          if !isAutoCtorIdxImplBy env name impl && !implByDecls.contains (name, impl) then
            implByDecls := implByDecls.push (name, impl)
        if csimpState.thmNames.contains name && !csimpDecls.contains name then
          csimpDecls := csimpDecls.push name
        match cinfo with
        | .axiomInfo _ =>
          customAxioms := customAxioms.push name
        | .opaqueInfo _ =>
          opaques := opaques.push name
        | .thmInfo _ =>
          thmCount := thmCount + 1
          declCount := declCount + 1
          let axs ← Lean.collectAxioms name
          let mut bad : List Name := []
          for a in axs do
            usedAxioms := usedAxioms.insert a
            if !allowed.contains a then
              bad := a :: bad
          if !bad.isEmpty then
            badDecls := badDecls.push (name, bad)
        | .defnInfo _ =>
          declCount := declCount + 1
          let axs ← Lean.collectAxioms name
          let mut bad : List Name := []
          for a in axs do
            usedAxioms := usedAxioms.insert a
            if !allowed.contains a then
              bad := a :: bad
          if !bad.isEmpty then
            badDecls := badDecls.push (name, bad)
        | _ => pure ()
  if modCount == 0 then
    throwError "AUDIT_FAIL: No ChLaw modules found in Lean environment"
  if customAxioms.size > 0 then
    throwError s!"AUDIT_FAIL: Custom axioms declared in ChLaw: {customAxioms.toList.take 20}"
  if opaques.size > 0 then
    throwError s!"AUDIT_FAIL: Opaque declarations in ChLaw: {opaques.toList.take 20}"
  if userUnsafe.size > 0 then
    throwError s!"AUDIT_FAIL: User-authored unsafe declarations in ChLaw: {userUnsafe.toList.take 20}"
  if externDecls.size > 0 then
    throwError s!"AUDIT_FAIL: @[extern] declarations in ChLaw: {externDecls.toList.take 20}"
  if implByDecls.size > 0 then
    throwError s!"AUDIT_FAIL: @[implemented_by] declarations in ChLaw: {implByDecls.toList.take 20}"
  if csimpDecls.size > 0 then
    throwError s!"AUDIT_FAIL: @[csimp] theorems in ChLaw: {csimpDecls.toList.take 20}"
  if badDecls.size > 0 then
    throwError s!"AUDIT_FAIL: Disallowed axioms used in ChLaw decls: {badDecls.toList.take 20}"
  IO.println s!"AUDIT_ENV_OK mods={modCount} decls={declCount} thms={thmCount} used={usedAxioms.toList}"
""" + "\n" + "\n".join(f"#print axioms {t}" for t in key_thms) + "\n"

env = os.environ.copy()
lean_lib = str(Path(".lake/build/lib/lean").resolve())
env["LEAN_PATH"] = f"{lean_lib}:{env['LEAN_PATH']}" if env.get("LEAN_PATH") else lean_lib
proc = subprocess.run(
    ["lean", "--stdin"],
    input=lean_script,
    text=True,
    capture_output=True,
    env=env,
)
if proc.returncode != 0:
    print("FAIL: Lean Environment axiom audit failed:")
    print(proc.stderr[:1500] or proc.stdout[:1500])
    sys.exit(1)

m_env = re.search(r"AUDIT_ENV_OK mods=(\d+) decls=(\d+) thms=(\d+) used=\[([^\]]*)\]", proc.stdout)
if not m_env:
    print("FAIL: Missing AUDIT_ENV_OK marker from Lean Environment audit:")
    print(proc.stdout[:1000])
    sys.exit(1)

mod_count = int(m_env.group(1))
decl_count = int(m_env.group(2))
thm_count = int(m_env.group(3))
expected_mods = len(list(Path("ChLaw").rglob("*.lean"))) + 1  # ChLaw.lean + ChLaw/**/*.lean
if mod_count != expected_mods:
    print(f"FAIL: Audited {mod_count} ChLaw modules in Lean env, expected {expected_mods}")
    sys.exit(1)
env_used = sorted({a.strip() for a in m_env.group(4).split(",") if a.strip()})
if not set(env_used) <= ALLOWED_AXIOMS:
    print("FAIL: Disallowed axioms in Environment audit:", sorted(set(env_used) - ALLOWED_AXIOMS))
    sys.exit(1)

found: dict[str, set[str]] = {}
for name, ax_str in re.findall(
    r"'([^']+)' (?:depends on axioms:\s*\[([^\]]*)\]|does not depend on any axioms)",
    proc.stdout,
    re.S,
):
    axs = {a.strip() for a in ax_str.split(",") if a.strip()} if ax_str else set()
    found[name] = axs

missing_thms = [t for t in key_thms if t not in found]
bad_axioms = {t: sorted(axs - ALLOWED_AXIOMS) for t, axs in found.items() if not axs <= ALLOWED_AXIOMS}
if missing_thms or bad_axioms:
    print("FAIL: #print axioms verification error:")
    if missing_thms:
        print("  Missing from #print axioms output:", missing_thms)
    if bad_axioms:
        print("  Disallowed axioms detected:", list(bad_axioms.items())[:10])
    sys.exit(1)

print(
    f"OK: Audited {mod_count} ChLaw modules ({decl_count:,} decls, {thm_count:,} theorems) via "
    f"Lean.collectAxioms + #print axioms; 0 custom axioms, 0 opaques, 0 user-unsafe, 0 extern, "
    f"0 implemented_by, 0 csimp; axioms used: {env_used}"
)
EOF

echo "=== [5/5] Verifying JSON <-> Lean count parity and Upcoming exact-kind consistency ==="
CHECK_EXPORTS="$CHECK_EXPORTS" python3 - <<'EOF'
import json, os, re, sys
from collections import Counter
from pathlib import Path

# results/valid_refs.json and results/faults_raw.json are gitignored pipeline outputs. On a fresh
# checkout (fast CI job) fall back to the committed exports, unless LEAN_CH_LAW_REQUIRE_CORPUS=1.
_raw_ok = Path("results/valid_refs.json").exists() and Path("results/faults_raw.json").exists()
if _raw_ok:
    valid_refs = json.loads(Path("results/valid_refs.json").read_text(encoding="utf-8"))
    faults_raw = json.loads(Path("results/faults_raw.json").read_text(encoding="utf-8"))
elif os.environ.get("LEAN_CH_LAW_REQUIRE_CORPUS") == "1":
    print("FAIL: LEAN_CH_LAW_REQUIRE_CORPUS=1 but results/valid_refs.json / results/faults_raw.json are missing")
    sys.exit(1)
else:
    print("NOTE: pipeline outputs missing; checking parity against committed results/faults.json + summary.json")
    _summary = json.loads(Path("results/summary.json").read_text(encoding="utf-8"))
    valid_refs = [None] * int(_summary["graph_stats"]["valid_refs"])
    faults_raw = json.loads(Path("results/faults.json").read_text(encoding="utf-8"))
proved_raw = [f for f in faults_raw if f.get("basis") == "proved"]
bi_proved_raw = [f for f in proved_raw if f.get("kind") == "brokenIngress"]

def _strip_lean(text: str, keep_strings: bool = False) -> str:
    """Remove `--` line comments and (nested) `/- ... -/` block comments; blank string literals
    (or keep them verbatim with `keep_strings`, for scans that read string values)."""
    out: list[str] = []
    i, n, depth = 0, len(text), 0
    while i < n:
        two = text[i:i + 2]
        if depth:
            if two == "/-":
                depth += 1
                i += 2
            elif two == "-/":
                depth -= 1
                i += 2
                if not depth:
                    out.append(" ")
            else:
                if text[i] == "\n":
                    out.append("\n")
                i += 1
        elif two == "/-":
            depth = 1
            i += 2
        elif two == "--":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text[i] == "'" and re.match(r"'(?:\\.|[^'\\\n])'", text[i:i + 4]):
            # Lean character literal ('"', '\'', 'a'): copy verbatim so a quote inside it is not
            # read as the start of a string literal
            m_ch = re.match(r"'(?:\\.|[^'\\\n])'", text[i:i + 4])
            out.append(m_ch.group(0))
            i += len(m_ch.group(0))
        elif text[i] == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1] if keep_strings else '""')
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def lean_code(path: Path) -> str:
    """Lean source with comments removed and string literals blanked, so record counts only
    see real syntax (a commented-out row or a quote mentioning `kind :=` is not a record)."""
    return _strip_lean(path.read_text(encoding="utf-8"))


def repeal_impact_lean_scan(text: str) -> tuple[set[tuple[str, str, str]], int]:
    """(target SR, citing site, repealed target) keys of the hit lists and the number of `_exact`
    theorems in RepealImpact.lean, read from live code only: a commented-out section counts for
    nothing. Each hit endpoint is paired with every repealed target of its act that it falls under
    (one endpoint can hit a repealed paragraph and a repealed letter of it); the target is written
    as in the JSON ("Art. 5 Abs. 2/a")."""
    code = _strip_lean(text, keep_strings=True)

    def path(raw: str) -> list[str]:
        return re.findall(r'"([^"]*)"', raw)

    repealed: dict[str, list[tuple[str, list[str]]]] = {}
    for m_r in re.finditer(r"def repealed_([0-9A-Za-z_]+) : List Target := \[\n(.*?)\n\]", code, flags=re.S):
        repealed[m_r.group(1)] = [(t.group(1), path(t.group(2)))
                                  for t in re.finditer(r'\{ art := "([^"]+)", sub := \[([^\]]*)\] \}', m_r.group(2))]
    keys = set()
    for m_h in re.finditer(r"def hits_([0-9A-Za-z_]+)_\d+ : List Cite := \[\n(.*?)\n\]", code, flags=re.S):
        sr = m_h.group(1)
        for c in re.finditer(r'\{ src := "([^"]+)", art := "([^"]+)", sub := \[([^\]]*)\] \}', m_h.group(2)):
            src, art, sub = c.group(1), c.group(2), path(c.group(3))
            for t_art, t_sub in repealed.get(sr, []):
                if t_art == art and sub[:len(t_sub)] == t_sub:
                    keys.add((sr, src, f"Art. {art}" + (f" Abs. {'/'.join(t_sub)}" if t_sub else "")))
    n_thm = len(re.findall(r"^theorem repeal_impact_[0-9A-Za-z_]+_exact\b", code, flags=re.M))
    return keys, n_thm


lean_ref_count = sum(
    len(re.findall(r"^\s*\{\s*src\s*:=\s*", lean_code(p), re.M))
    for p in sorted(Path("ChLaw/Refs").glob("*.lean"))
)
lean_fault_count = sum(
    len(re.findall(r"\{\s*kind\s*:=", lean_code(p)))
    for p in sorted(Path("ChLaw/Faults").glob("*.lean"))
)
lean_bi_count = sum(
    len(re.findall(r"kind\s*:=\s*\.brokenIngress\b", lean_code(p)))
    for p in sorted(Path("ChLaw/Faults").glob("*.lean"))
)

errors: list[str] = []
if lean_ref_count != len(valid_refs):
    errors.append(f"Ref parity mismatch: ChLaw/Refs/*.lean has {lean_ref_count} != valid_refs.json {len(valid_refs)}")
if lean_fault_count != len(proved_raw):
    errors.append(f"Proved fault parity mismatch: ChLaw/Faults/*.lean has {lean_fault_count} != faults_raw.json proved {len(proved_raw)}")
if lean_bi_count != len(bi_proved_raw):
    errors.append(f"brokenIngress parity mismatch: ChLaw/Faults/*.lean has {lean_bi_count} != faults_raw.json proved brokenIngress {len(bi_proved_raw)}")

# Verify future_amendments.json <-> ChLaw/BillLint/Upcoming*.lean exact (FaultKind, src_sr, dst_sr) consistency
fa_path = Path("results/future_amendments.json")
up_files = sorted(Path("ChLaw/BillLint").glob("Upcoming*.lean"))
up_proved_count = 0
if not fa_path.exists():
    errors.append("Missing results/future_amendments.json")
elif not up_files:
    errors.append("Missing ChLaw/BillLint/Upcoming*.lean")
else:
    fa = json.loads(fa_path.read_text(encoding="utf-8"))
    up_txt = "\n".join(_strip_lean(p.read_text(encoding="utf-8"), keep_strings=True) for p in up_files)
    intro = fa.get("introduced_faults", [])
    intro_srs = {f.get("sr", "") for f in intro} | {f.get("dst_sr", "") for f in intro}
    intro_srs.discard("")
    breaking_srs: set[str] = set()
    for c in fa.get("lean_verified_cases", []):
        sr = c["sr"]
        safe_sr = re.sub(r"[^0-9A-Za-z]", "_", sr)
        if c["kind"].startswith("clean"):
            if sr in intro_srs:
                errors.append(f"Upcoming clean case SR {sr} appears in introduced_faults!")
            if not re.search(rf"\btheorem\s+clean_{re.escape(safe_sr)}_passes\b", up_txt):
                errors.append(f"Missing theorem clean_{safe_sr}_passes in Upcoming*.lean")
        else:
            breaking_srs.add(sr)
            if not re.search(rf"\btheorem\s+upcoming_{re.escape(safe_sr)}_catches_breakage\b", up_txt):
                errors.append(f"Missing theorem upcoming_{safe_sr}_catches_breakage in Upcoming*.lean")
            if not re.search(rf"\btheorem\s+upcoming_{re.escape(safe_sr)}_exact_findings\b", up_txt):
                errors.append(f"Missing theorem upcoming_{safe_sr}_exact_findings in Upcoming*.lean")

    # Parse every proved tuple inside `theorem upcoming_*_exact_findings` blocks
    exact_block_re = re.compile(
        r"theorem\s+upcoming_[0-9A-Za-z_]+_exact_findings\s*:.*?\[(.*?)\]\s*:=\s*by\s+decide",
        re.S,
    )
    ref_tuple_re = re.compile(
        r'\(\.(danglingRef|refToInactive),\s*'
        r'"SR ([0-9.]+) Art\. [^\s]+(?: \[[^\]]+\])? \([^"]*\) -> (?:repealed|missing) SR ([0-9.]+) Art\. [^\s"]+(?: \[[^\]]+\])?(?: \([^"]*\))?"\)'
    )
    dup_tuple_re = re.compile(
        r'\(\.(duplicateDesignation),\s*'
        r'"SR ([0-9.]+) Art\. [^\s"]+(?: \[[^\]]+\])?(?: \([^"]*\))?"\)'
    )
    lean_exact_counts: Counter[tuple[str, str, str]] = Counter()
    for bm in exact_block_re.finditer(up_txt):
        for tm in ref_tuple_re.finditer(bm.group(1)):
            lean_exact_counts[(tm.group(1), tm.group(2), tm.group(3))] += 1
        for tm in dup_tuple_re.finditer(bm.group(1)):
            lean_exact_counts[(tm.group(1), tm.group(2), tm.group(2))] += 1

    json_proved_counts: Counter[tuple[str, str, str]] = Counter()
    for f in intro:
        if f.get("basis") == "proved":
            up_proved_count += 1
            key = (f["kind"], f["sr"], f.get("dst_sr", ""))
            json_proved_counts[key] += 1
            if f.get("dst_sr") not in breaking_srs:
                errors.append(f"Proved upcoming fault dst_sr not in breaking_srs: {key}")

    if json_proved_counts != lean_exact_counts:
        only_json = dict(json_proved_counts - lean_exact_counts)
        only_lean = dict(lean_exact_counts - json_proved_counts)
        errors.append(
            f"Upcoming exact (FaultKind, src_sr, dst_sr) mismatch: "
            f"only_in_json={only_json}, only_in_lean={only_lean}"
        )

# Repeal impact: citing provisions in future_amendments.json <-> hit lists in RepealImpact.lean
ri_path = Path("ChLaw/BillLint/RepealImpact.lean")
ri_checked = 0
if fa_path.exists() and not ri_path.exists():
    errors.append("Missing ChLaw/BillLint/RepealImpact.lean")
elif fa_path.exists() and ri_path.exists():
    fa_ri = json.loads(fa_path.read_text(encoding="utf-8")).get("repeal_impact")
    ri_txt = ri_path.read_text(encoding="utf-8")
    if fa_ri is None:
        errors.append("future_amendments.json has no repeal_impact section but RepealImpact.lean exists")
    else:
        lean_pairs, n_thm = repeal_impact_lean_scan(ri_txt)
        json_pairs = {
            (re.sub(r"[^0-9A-Za-z]", "_", e["dst_sr"]), e["src_site"], e["target"][len(f"SR {e['dst_sr']} "):])
            for e in fa_ri["entries"] if e["via"] == "citation"
        }
        if lean_pairs != json_pairs:
            errors.append(
                f"Repeal impact mismatch: only_in_json={sorted(json_pairs - lean_pairs)[:5]}, "
                f"only_in_lean={sorted(lean_pairs - json_pairs)[:5]}"
            )
        if n_thm != fa_ri["summary"].get("lean_theorems"):
            errors.append(f"RepealImpact.lean has {n_thm} exact theorems != summary {fa_ri['summary'].get('lean_theorems')}")
        ri_checked = len(json_pairs)

if os.environ.get("CHECK_EXPORTS") == "1":
    faults_exp = json.loads(Path("results/faults.json").read_text(encoding="utf-8"))
    summary_exp = json.loads(Path("results/summary.json").read_text(encoding="utf-8"))
    catalog_exp = json.loads(Path("data/catalog.json").read_text(encoding="utf-8"))
    expected_active_federal = catalog_exp["stats"]["active_federal"]
    proved_exp = (summary_exp.get("by_basis") or {}).get("proved")
    if len(faults_exp) != len(faults_raw):
        errors.append(f"Export fault count mismatch: results/faults.json {len(faults_exp)} != faults_raw.json {len(faults_raw)}")
    if proved_exp != lean_fault_count:
        errors.append(f"summary.json by_basis.proved {proved_exp} != Lean {lean_fault_count}")
    if summary_exp.get("total_faults") != len(faults_raw):
        errors.append(f"summary.json total_faults {summary_exp.get('total_faults')} != faults_raw.json {len(faults_raw)}")
    if summary_exp.get("active_federal_total") != expected_active_federal:
        errors.append(f"summary.json active_federal_total {summary_exp.get('active_federal_total')} != catalog {expected_active_federal}")
    for name in ("faults.csv", "summary.json", "featured.json", "future_amendments.json"):
        rp = Path("results") / name
        dp = Path("docs/data") / name
        if not rp.exists() or not dp.exists():
            errors.append(f"Missing export file: results/{name} (exists={rp.exists()}) or docs/data/{name} (exists={dp.exists()})")
        elif rp.read_bytes() != dp.read_bytes():
            errors.append(f"docs/data/{name} is out of sync with results/{name}")

if errors:
    print("FAIL: Parity / consistency errors:")
    for e in errors:
        print("  -", e)
    sys.exit(1)

print(
    f"OK: JSON <-> Lean parity verified ({lean_ref_count:,} Refs, {lean_fault_count:,} proved Faults "
    f"incl. {lean_bi_count} brokenIngress, {up_proved_count} exact-kind Upcoming proofs consistent, "
    f"{ri_checked} repeal-impact (citing site, repealed target) rows match RepealImpact.lean)."
)
EOF
