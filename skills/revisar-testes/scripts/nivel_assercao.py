#!/usr/bin/env python3
"""Classifica cada teste de uma suíte Playwright/Cypress pelo nível da asserção
mais forte que ele faz, conta cenários negativos e padrões de falso-positivo.

Uso: python3 nivel_assercao.py <raiz-da-suite> [--json]

Heurística ESTÁTICA: o resultado é [SUSPEITA ESTÁTICA] até validado por amostra
manual (Fase 10.5 do agente). Níveis:
  N0 renderização  — visível/existe/habilitado
  N1 feedback      — texto de toast/alerta/mensagem
  N2 resposta      — status/corpo da requisição
  N3 estado final  — valor persistido relido (reload, GET, grid/campo com valor)
"""
import json
import os
import re
import sys

# e2e-ci = cópia achatada da árvore por domínio (Fase 9.4); contar as duas dobra a suíte
SKIP_DIRS = {"node_modules", ".git", "test-results", "playwright-report", "dist", ".probe-ci"}
SPEC_RE = re.compile(r"\.(spec|cy)\.[tj]sx?$")

# início de teste: test('..', / it('..',  (ignora describe/hooks)
TEST_RE = re.compile(r"""^\s*(?:test|it)(?:\.only)?\s*\(\s*(['"`])(.*?)\1""", re.M)
SKIPPED_RE = re.compile(r"""^\s*(?:test\.(?:skip|fixme)|it\.skip|xit)\s*\(""", re.M)

# linhas que são asserção
ASSERT_RE = re.compile(r"expect\s*\(|\.should\s*\(|\.and\s*\(\s*['\"]|\.contains\s*\(|expect\.poll")

N0_RE = re.compile(
    r"toBeVisible|toBeHidden|toBeAttached|toBeEnabled|toBeDisabled|toBeEditable|toBeChecked"
    r"|be\.visible|be\.hidden|['\"]exist['\"]|not\.exist|be\.enabled|be\.disabled|be\.checked"
    r"|toBeTruthy|toBeDefined|to\.exist")
N1_RE = re.compile(r"toast|snack|alert|notif|mensag|message|sucesso|success|erro|error|aviso|swal|dialog",
                   re.I)
N2_RE = re.compile(r"\.status\s*\(\)|\.status\b|response|\.json\s*\(\)|\.body\b|statusCode|interception|"
                   r"\.request\.(get|post|put|delete)|cy\.request")
N3_HINT_RE = re.compile(r"toHaveValue|have\.value|toHaveText|have\.text|toContainText|contain\.text|"
                        r"toHaveCount|have\.length|toEqual|toBe\(|eq\s*\(|deep\.equal|toMatchObject|include")
RELOAD_RE = re.compile(r"page\.reload|cy\.reload|page\.goto|cy\.visit|request\.get|cy\.request\(\s*['\"]GET|"
                       r"cy\.request\(\s*[`'\"]")

NEG_TITLE_RE = re.compile(
    r"inv[aá]lid|obrigat|n[aã]o (deve|permit|pode|aceit)|erro|bloque|sem permiss|duplic|limite|exced|"
    r"vazi|negativ|impedi|recus|rejeit|indevid|incorret|fora d|m[aá]ximo|m[ií]nimo|expirad", re.I)

MUTATION_RE = re.compile(r"(Salvar|Confirmar|Excluir|Enviar|Gravar|Finalizar|Cadastrar|Incluir|Adicionar|"
                         r"Remover|Aprovar|Homologar|Publicar|Concluir)", re.I)
ACTION_RE = re.compile(r"\.click\s*\(|\.fill\s*\(|\.type\s*\(|\.check\s*\(|\.select(Option)?\s*\(")

# falso-positivo: padrões que passam sem verificar nada
FP_PATTERNS = {
    "locator_truthy": re.compile(r"expect\s*\(\s*(?:page\.)?(?:locator|getBy\w+)\s*\(.*\)\s*\)\s*\.toBeTruthy"),
    "expect_sem_matcher": re.compile(r"expect\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*;"),
    "sempre_verdadeiro": re.compile(r"toBeGreaterThanOrEqual\s*\(\s*0\s*\)|have\.length\.(gte|at\.least)\s*['\"]?,\s*0"),
    "catch_engole": re.compile(r"\.catch\s*\(\s*(?:\(\s*\w*\s*\)|\w+)\s*=>\s*(?:\[\]|null|\{\s*\}|undefined|false)\s*\)"),
    "try_catch_vazio": re.compile(r"catch\s*(?:\(\s*\w*\s*\))?\s*\{\s*\}"),
    "failOnStatusCode_false": re.compile(r"failOnStatusCode\s*:\s*false"),
    "uncaught_exception_false": re.compile(r"uncaught:exception"),
    "if_isVisible": re.compile(r"if\s*\(\s*await\s+[^)]*\.isVisible\s*\(|\.find\([^)]*\)\.length\s*\)?\s*[?>]"),
    "force_true": re.compile(r"force\s*:\s*true"),
}
# expect web-first sem await (Playwright): promessa não aguardada = não verifica
UNAWAITED_RE = re.compile(r"^\s*expect\s*\((?!.*\bawait\b).*\)\s*\.(?:not\.)?to(?:Be(?:Visible|Hidden|Enabled|Disabled|"
                          r"Attached|Checked|Editable)|Have(?:Text|Value|Count|URL|Title|Attribute|Class)|ContainText)")


def level(line: str, block_before: str) -> int:
    if N2_RE.search(line):
        return 2
    if N0_RE.search(line) and not N3_HINT_RE.search(line):
        return 0
    if N1_RE.search(line):
        return 1
    if N3_HINT_RE.search(line):
        # N3 só se houve releitura (reload/navegação/GET) depois da última mutação
        m = [x for x in MUTATION_RE.finditer(block_before)]
        tail = block_before[m[-1].end():] if m else block_before
        return 3 if (not m or RELOAD_RE.search(tail)) else 1
    if ".contains(" in line:
        return 1
    return 0


DEF_RE = re.compile(
    r"^[ \t]*(?:export\s+)?(?:async\s+)?(?:function\s*\*?\s*(\w+)\s*\(|(?:public\s+|private\s+|protected\s+|static\s+)*(\w+)\s*\([^)\n]*\)\s*(?::\s*[^{\n]+)?\{|(?:(?:const|let|var)\s+)?(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>\s*\{)",
    re.M)
CY_CMD_RE = re.compile(r"Cypress\.Commands\.(?:add|overwrite)\(\s*['\"](\w+)['\"]")
CALL_RE = re.compile(r"\b(\w+)\s*\(")
KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "test", "it", "describe", "expect"}


def body_from(src: str, start: int) -> str:
    i = src.find("{", start)
    depth = 0
    for j in range(i, len(src)):
        c = src[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start:j + 1]
    return src[start:]


def index_helpers(root: str) -> dict:
    """nome -> [corpos] de funções/métodos em arquivos de suporte (page objects, flows, utils)."""
    idx = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.endswith((".ts", ".js")) or SPEC_RE.search(f) or f.endswith(".config.ts") or f.endswith(".config.js"):
                continue
            src = open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
            for m in CY_CMD_RE.finditer(src):
                idx.setdefault(m.group(1), []).append(body_from(src, m.start()))
            for m in DEF_RE.finditer(src):
                name = m.group(1) or m.group(2) or m.group(3)
                if name and name not in KEYWORDS:
                    idx.setdefault(name, []).append(body_from(src, m.start()))
    return idx


def expand(block: str, idx: dict, depth: int = 4, seen=None) -> str:
    """Inlina corpo de helpers chamados no bloco (recursivo). Colisão de nome: inclui todos."""
    seen = set() if seen is None else seen
    if depth == 0:
        return block
    out = [block]
    for name in dict.fromkeys(CALL_RE.findall(block)):
        if name in idx and name not in seen and name not in KEYWORDS:
            seen.add(name)
            for b in idx[name]:
                out.append(expand(b, idx, depth - 1, seen))
    return "\n".join(out)


def split_tests(src: str):
    starts = [m for m in TEST_RE.finditer(src)]
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(src)
        yield m.group(2), src[m.start():end]


def action_not_result(block: str) -> bool:
    """Após a última ação de mutação, só há asserções N0/N1 (ou nenhuma)."""
    muts = [m for m in MUTATION_RE.finditer(block)]
    if not muts:
        return False
    tail = block[muts[-1].end():]
    lv = [level(l, block[:muts[-1].end()] + tail[:tail.find(l)]) for l in tail.splitlines() if ASSERT_RE.search(l)]
    return max(lv, default=-1) <= 1


PO_PATH_RE = re.compile(r"(^|/)(pages?|page-?objects?|po)(/|$)|Page\.[tj]s$|\.page\.[tj]s$", re.I)


def assert_location(root: str, skip=frozenset()) -> dict:
    """Onde as asserções moram: spec, page object ou outro helper (flows, support, utils)."""
    loc = {"spec": 0, "page_object": 0, "outro_helper": 0}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.endswith((".ts", ".js")) or ".config." in f:
                continue
            path = os.path.join(dp, f)
            if path in skip:
                continue
            n = sum(1 for l in open(path, encoding="utf-8", errors="replace") if ASSERT_RE.search(l))
            rel = os.path.relpath(path, root)
            k = "spec" if SPEC_RE.search(f) else "page_object" if PO_PATH_RE.search(rel) else "outro_helper"
            loc[k] += n
    return loc


def audit(root: str):
    files, tests = [], []
    fp = {k: 0 for k in FP_PATTERNS}
    fp["expect_sem_await"] = 0
    skipped = 0
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if SPEC_RE.search(f):
                files.append(os.path.join(dp, f))
    # e2e-ci (Fase 9.4): cópia achatada sai da contagem só quando o mesmo nome existe
    # em outra árvore; spec que só vive na e2e-ci é a suíte e conta
    fora = {os.path.basename(f) for f in files if "e2e-ci" not in f.split(os.sep)}
    copias = [f for f in files if "e2e-ci" in f.split(os.sep) and os.path.basename(f) in fora]
    files = [f for f in files if f not in copias]
    idx = index_helpers(root)
    # padrões de falso-positivo: specs E helpers (page objects, flows, support)
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.endswith((".ts", ".js")) or ".config." in f:
                continue
            pw = not f.endswith((".cy.ts", ".cy.js")) and "cypress" not in dp
            for line in open(os.path.join(dp, f), encoding="utf-8", errors="replace"):
                for k, rx in FP_PATTERNS.items():
                    if rx.search(line):
                        fp[k] += 1
                if pw and UNAWAITED_RE.search(line):
                    fp["expect_sem_await"] += 1
    for path in sorted(files):
        src = open(path, encoding="utf-8", errors="replace").read()
        skipped += len(SKIPPED_RE.findall(src))
        for title, block in split_tests(src):
            block = expand(block, idx)
            lines = block.splitlines()
            lv = []
            for i, l in enumerate(lines):
                if ASSERT_RE.search(l):
                    lv.append(level(l, "\n".join(lines[:i])))
            tests.append({
                "file": os.path.relpath(path, root), "title": title,
                "asserts": len(lv), "max_level": max(lv, default=-1),
                "negative": bool(NEG_TITLE_RE.search(title)),
                "action_not_result": action_not_result(block),
            })
    n = len(tests) or 1
    dist = {f"N{k}": sum(t["max_level"] == k for t in tests) for k in range(4)}
    dist["sem_assercao"] = sum(t["max_level"] == -1 for t in tests)
    return {
        "suite": os.path.basename(os.path.abspath(root)),
        "spec_files": len(files), "tests": len(tests), "skipped": skipped,
        "max_level_dist": dist,
        "pct_N2_N3": round(100 * (dist["N2"] + dist["N3"]) / n, 1),
        "pct_negative": round(100 * sum(t["negative"] for t in tests) / n, 1),
        "action_not_result": sum(t["action_not_result"] for t in tests),
        "false_positive_patterns": fp,
        "assert_location": assert_location(root, set(copias)),
        "tests_detail": tests,
    }


if __name__ == "__main__":
    r = audit(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        r.pop("tests_detail")
        print(json.dumps(r, ensure_ascii=False))
