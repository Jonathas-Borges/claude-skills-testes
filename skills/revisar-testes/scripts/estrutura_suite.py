#!/usr/bin/env python3
"""Estrutura e conformidade de uma suíte Playwright/Cypress (Fases 13–15 do agente).

Uso: python3 estrutura_suite.py <raiz-da-suite> [--json] [--top N] [--janela K]

Três blocos, todos [SUSPEITA ESTÁTICA] até a leitura confirmar:
  duplicacao  — trechos repetidos (exato e paramétrico), funções homônimas,
                literais (rota, rótulo, seletor, endpoint) espalhados por N arquivos
  coesao      — por spec: testes, describes, rotas e grupos de testes que não
                compartilham page object/helper (candidato a separar arquivo)
  regras      — R1..R10 do ai-rules-to-write-tests.md (Playwright; Cypress = N/A)

Reusa SPEC_RE/SKIP_DIRS/TEST_RE/MUTATION_RE/DEF_RE de nivel_assercao.py.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nivel_assercao import DEF_RE, KEYWORDS, MUTATION_RE, SKIP_DIRS, SPEC_RE, TEST_RE, body_from  # noqa: E402

SKIP = set(SKIP_DIRS) | {"reports", "results", "resultados", "evidence", "coverage"}
SRC_EXT = (".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx")
SUPORTE_RE = re.compile(r"(^|/)(support|helpers?|utils?|pages?|page-?objects?|flows?|fixtures?|lib|api)(/|$)|"
                        r"(Page|Workflow|Api|Helper)s?\.[tj]s$", re.I)


# ---------------------------------------------------------------- leitura
def coletar(root):
    """Arquivos de código. Cópia achatada em e2e-ci sai quando o mesmo nome existe fora (Fase 9.4)."""
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP and not d.startswith(".")]
        for f in fn:
            if f.endswith(SRC_EXT) and ".config." not in f:
                out.append(os.path.join(dp, f))
    fora = {os.path.basename(f) for f in out if "e2e-ci" not in f.split(os.sep)}
    return [f for f in out if not ("e2e-ci" in f.split(os.sep) and os.path.basename(f) in fora)]


def ler(p):
    return open(p, encoding="utf-8", errors="replace").read()


def tipo(rel):
    if SPEC_RE.search(rel):
        return "spec"
    return "suporte" if SUPORTE_RE.search(rel) else "outro"


def testes_com_linha(src):
    """(titulo, linha_inicial, bloco) por test()/it() do arquivo."""
    ms = list(TEST_RE.finditer(src))
    for i, m in enumerate(ms):
        fim = ms[i + 1].start() if i + 1 < len(ms) else len(src)
        # o corpo começa no { depois de "=>" / "function(...)": o primeiro { é o de ({ page })
        corpo = re.compile(r"=>\s*\{|function\s*\w*\s*\([^)]*\)\s*\{").search(src, m.start(), fim)
        if corpo:
            chave = corpo.end() - 1
            bloco = src[m.start():chave] + body_from(src, chave)
        else:
            bloco = src[m.start():fim]
        yield m.group(2), src.count("\n", 0, m.start()) + 1, bloco


def sem_comentarios(src):
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    return re.sub(r"(^|[^:'\"`])//.*$", r"\1", src, flags=re.M)


# ---------------------------------------------------------------- 13 duplicação
TRIVIAL = re.compile(r"^[\s{}()\[\];,]*$|^(?:import|const \w+ = require|\} = require|\} from|export)\b|^\w+,?$")
STR_RE = re.compile(r"(['\"`])(?:\\.|(?!\1).)*\1")
NUM_RE = re.compile(r"\b\d+(?:[_.]\d+)*\b")


def normalizar(src):
    """[(linha_original, texto_exato, texto_parametrico)] só com linhas significativas."""
    out = []
    for i, l in enumerate(sem_comentarios(src).splitlines(), 1):
        t = " ".join(l.split())
        if not t or TRIVIAL.search(t):
            continue
        out.append((i, t, NUM_RE.sub("0", STR_RE.sub("S", t))))
    return out


def clones(norm, k, campo):
    """Clones maximais estilo jscpd: janelas de k linhas iguais, estendidas pela diagonal.
    Devolve {texto_do_bloco: {(arquivo, idx_ini, idx_fim)}} com idx sobre linhas significativas."""
    janelas = defaultdict(list)
    for rel, linhas in norm.items():
        for j in range(len(linhas) - k + 1):
            janelas[tuple(w[campo] for w in linhas[j:j + k])].append((rel, j))
    diag = defaultdict(set)
    for occ in janelas.values():
        if len(occ) < 2 or len(occ) > 200:   # >200: boilerplate de 1 linha repetida, não bloco
            continue
        occ.sort()
        for x in range(len(occ)):
            for y in range(x + 1, len(occ)):
                (ra, ja), (rb, jb) = occ[x], occ[y]
                if ra == rb and jb - ja < k:   # sobreposição consigo mesmo
                    continue
                diag[(ra, rb, jb - ja)].add(ja)
    blocos = defaultdict(set)
    for (ra, rb, d), ini in diag.items():
        ordem = sorted(ini)
        a = b = ordem[0]
        for j in ordem[1:] + [None]:
            if j is not None and j == b + 1:
                b = j
                continue
            fim = b + k - 1
            if ra == rb and d <= fim - a:   # bloco repetitivo sobreposto a si mesmo (lista de linhas parecidas)
                if j is not None:
                    a = b = j
                continue
            texto = tuple(w[campo] for w in norm[ra][a:fim + 1])
            blocos[texto] |= {(ra, a, fim), (rb, a + d, fim + d)}
            if j is not None:
                a = b = j
    return blocos


def duplicacao(arquivos, root, k, top):
    norm = {os.path.relpath(p, root): normalizar(ler(p)) for p in arquivos}

    def relatorio(campo):
        res, cobertas = [], defaultdict(set)
        for texto, occ in clones(norm, k, campo).items():
            livres = []
            for o in sorted(occ):   # mesma linha coberta por 2 ocorrências do mesmo bloco conta 1 vez
                if not any(o[0] == x[0] and o[1] <= x[2] for x in livres):
                    livres.append(o)
            occ = livres
            if len(occ) < 2:
                continue
            for rel, a, b in occ:
                cobertas[rel] |= set(range(a, b + 1))
            arqs = {o[0] for o in occ}
            tipos = {tipo(r) for r in arqs}
            if len(arqs) == 1:
                onde = "mesmo_arquivo"
            elif "spec" in tipos and "suporte" in tipos:
                onde = "spec_e_suporte"   # helper já existe e alguém reimplementa (balde C)
            elif tipos == {"spec"}:
                onde = "entre_specs"
            else:
                onde = "entre_suporte"
            locais = sorted((r, norm[r][a][0], norm[r][b][0]) for r, a, b in occ)
            amostra = "\n".join(ler(os.path.join(root, locais[0][0])).splitlines()[locais[0][1] - 1:locais[0][2]])
            res.append({"ocorrencias": len(occ), "arquivos": len(arqs), "linhas": len(texto),
                        "onde": onde, "tem_assercao": bool(re.search(r"\bexpect\s*\(|\.should\s*\(", amostra)),
                        "locais": [f"{r}:{x}-{y}" for r, x, y in locais][:8],
                        "amostra": amostra[:400]})
        res.sort(key=lambda c: (c["ocorrencias"] - 1) * c["linhas"], reverse=True)
        # um bloco de 30 linhas copiado gera também sub-blocos (A∩B ≠ A∩C): fica o maior
        vistos, final = set(), []
        for c in res:
            chave = frozenset(l.split(":")[0] for l in c["locais"])
            if any(chave <= v for v in vistos) and c["linhas"] < 2 * k:
                continue
            vistos.add(chave)
            final.append(c)
        return final, sum(len(v) for v in cobertas.values())

    exato, cob_ex = relatorio(1)
    param, cob_pa = relatorio(2)
    locais_ex = {l for c in exato for l in c["locais"]}
    so_param = [c for c in param if not set(c["locais"]) <= locais_ex]
    total = sum(len(v) for v in norm.values()) or 1
    return {
        "janela_linhas": k,
        "linhas_significativas": total,
        "pct_linhas_em_trecho_repetido_exato": round(100 * cob_ex / total, 1),
        "pct_linhas_em_trecho_repetido_parametrico": round(100 * cob_pa / total, 1),
        "blocos_exatos": len(exato),
        "blocos_so_parametricos": len(so_param),
        "por_onde": {o: sum(c["onde"] == o for c in exato) for o in
                     ("mesmo_arquivo", "entre_specs", "spec_e_suporte", "entre_suporte")},
        "top_exatos": exato[:top],
        "top_parametricos": so_param[:top],
    }


def homonimas(arquivos, root, top):
    """Função/método com o mesmo nome em 2+ arquivos: lógica que pede uma fonte única."""
    defs = defaultdict(list)
    for p in arquivos:
        src = ler(p)
        rel = os.path.relpath(p, root)
        for m in DEF_RE.finditer(src):
            nome = m.group(1) or m.group(2) or m.group(3)
            if not nome or nome in KEYWORDS or len(nome) < 4:
                continue
            corpo = body_from(src, m.start())
            if corpo.count("\n") < 2:
                continue
            assin = hash(tuple(x[2] for x in normalizar(corpo)[1:]))
            defs[nome].append((rel, src.count("\n", 0, m.start()) + 1, assin))
    res = []
    for nome, ds in defs.items():
        arqs = {d[0] for d in ds}
        if len(arqs) < 2:
            continue
        iguais = max(sum(1 for d in ds if d[2] == a) for a in {d[2] for d in ds})
        res.append({"nome": nome, "arquivos": len(arqs), "corpos_identicos": iguais,
                    "locais": [f"{d[0]}:{d[1]}" for d in ds][:8]})
    res.sort(key=lambda r: (r["corpos_identicos"], r["arquivos"]), reverse=True)
    return res[:top], len(res)


LITERAIS = {
    "rota": re.compile(r"(?:goto|visit|waitForURL|toHaveURL)\s*\(\s*(['\"`])([^'\"`]{3,})\1"),
    "endpoint": re.compile(r"(['\"`])((?:https?://[^'\"`]*)?/(?:api|rest|v\d)/[^'\"`\s]{2,})\1"),
    "rotulo": re.compile(r"name\s*:\s*(['\"`])([^'\"`]{3,})\1|getBy(?:Text|Label|Placeholder|Title)\s*\(\s*(['\"`])([^'\"`]{3,})\3"),
    "seletor": re.compile(r"locator\s*\(\s*(['\"`])([^'\"`]{3,})\1"),
}


GENERICOS = {"body", "main", "html", "div", "span", "button", "input", "a", "tr", "td", "li", "/"}


def literais(arquivos, root, top, min_arq=3):
    """Mesmo literal em N arquivos de spec: constante/page object/helper que ainda não existe ou não é usado."""
    uso = defaultdict(lambda: defaultdict(set))
    em_suporte = defaultdict(set)
    for p in arquivos:
        rel = os.path.relpath(p, root)
        t = tipo(rel)
        for kind, rx in LITERAIS.items():
            for m in rx.finditer(sem_comentarios(ler(p))):
                val = next(g for g in reversed(m.groups()) if g and g not in "'\"`")
                if "${" in val or val in GENERICOS:
                    continue
                if t == "spec":
                    uso[kind][val].add(rel)
                else:
                    em_suporte[kind].add(val)
    res = []
    for kind, vals in uso.items():
        for val, arqs in vals.items():
            if len(arqs) >= min_arq:
                res.append({"tipo": kind, "valor": val, "specs": len(arqs),
                            "ja_existe_em_suporte": val in em_suporte[kind], "exemplos": sorted(arqs)[:4]})
    res.sort(key=lambda r: (r["ja_existe_em_suporte"], r["specs"]), reverse=True)
    return res[:top], len(res)


# ---------------------------------------------------------------- 14 coesão
IMPORT_RE = re.compile(r"(?:const|let|var)\s+(\{[^}]*\}|\w+)\s*=\s*require\(\s*['\"]([^'\"]+)['\"]\s*\)|"
                       r"import\s+(\{[^}]*\}|\w+)(?:\s*,\s*\{[^}]*\})?\s+from\s+['\"]([^'\"]+)['\"]")
DESCRIBE_RE = re.compile(r"""^\s*(?:test\.)?describe(?:\.\w+)?\s*\(\s*(['"`])(.*?)\1""", re.M)
GOTO_RE = re.compile(r"(?:goto|visit)\s*\(\s*(['\"`])([^'\"`]+)\1")


def coesao(arquivos, root, top):
    """Testes do mesmo arquivo ligam-se quando compartilham módulo de suporte, chave de massa
    (dados.X), rota ou variável de módulo. Mais de um grupo = contextos diferentes no mesmo arquivo."""
    specs = [p for p in arquivos if tipo(os.path.relpath(p, root)) == "spec"]
    mods, freq, freq_id = {}, defaultdict(int), defaultdict(int)
    for p in specs:
        m_ = {}
        for m in IMPORT_RE.finditer(ler(p)):
            nomes, mod = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            if mod.startswith("@playwright") or mod in ("path", "fs", "cypress"):
                continue
            for i in re.findall(r"\w+", re.sub(r"\w+\s*:", "", nomes)):
                m_[i] = os.path.basename(mod)
        mods[p] = m_
        for mod in set(m_.values()):
            freq[mod] += 1
        for i in m_:
            freq_id[i] += 1
    corte = 0.5 * max(len(specs), 1)
    onipresente = {m for m, n in freq.items() if n > corte}
    id_onipresente = {i for i, n in freq_id.items() if n > corte}
    res = []
    for p in specs:
        src = ler(p)
        rel = os.path.relpath(p, root)
        tests = list(testes_com_linha(src))
        fora = src
        for _, _, b in tests:
            fora = fora.replace(b, "")
        estado = set(re.findall(r"^\s*let\s+(\w+)", fora, re.M))   # variável de módulo/describe
        # constante de módulo (massa, processo base) usada por vários testes também é contexto comum
        contexto = {c for c in re.findall(r"^\s*const\s+(\w+)\s*=(?!\s*require)", fora, re.M)} - set(mods[p])
        feats, escreve, le = [], defaultdict(set), defaultdict(set)
        for k, (_, _, bloco) in enumerate(tests):
            f = set()
            for ident, mod in mods[p].items():
                if not re.search(rf"\b{re.escape(ident)}\b", bloco):
                    continue
                if ident in id_onipresente:   # login/dados de todo spec: vale a chave usada (dados.X)
                    f |= {f"{ident}.{x}" for x in re.findall(rf"\b{re.escape(ident)}\.(\w+)", bloco)}
                elif mod in onipresente:      # módulo genérico (actions): vale a função específica
                    f.add("fn:" + ident)
                else:
                    f.add("mod:" + mod)
            f |= {"ctx:" + c for c in contexto if re.search(rf"\b{re.escape(c)}\b", bloco)}
            f |= {"rota:" + g.group(2).split("?")[0] for g in GOTO_RE.finditer(bloco)}
            for v in estado:
                if re.search(rf"\b{v}\s*=[^=]", bloco):
                    escreve[v].add(k)
                if re.search(rf"\b{v}\b", bloco):
                    le[v].add(k)
                    f.add("estado:" + v)
            feats.append(f)
        pai = list(range(len(tests)))

        def achar(x):
            while pai[x] != x:
                pai[x] = pai[pai[x]]
                x = pai[x]
            return x
        for a in range(len(tests)):
            for b in range(a + 1, len(tests)):
                if feats[a] & feats[b]:
                    pai[achar(a)] = achar(b)
        comps = defaultdict(list)
        for i, t in enumerate(tests):
            comps[achar(i)].append(t[0])
        grupos = list(comps.values()) if len(tests) > 1 else []
        n_lin = src.count("\n") + 1
        describes = sorted({d.group(2) for d in DESCRIBE_RE.finditer(src)})
        sinais = []
        if len(grupos) > 1:
            sinais.append("grupos_disjuntos")
        if len(describes) > 1:
            sinais.append("multi_describe")
        if any(escreve[v] and (le[v] - escreve[v]) for v in estado):
            sinais.append("estado_entre_testes")   # um teste grava, outro lê: não roda sozinho (R9)
        if re.search(r"run-data|writeFileSync|readFileSync", src):
            sinais.append("estado_entre_arquivos")
        if len(tests) > 15 or n_lin > 500:
            sinais.append("grande")
        if tests and n_lin / len(tests) > 150:
            sinais.append("teste_longo")
        res.append({"arquivo": rel, "testes": len(tests), "linhas": n_lin, "describes": describes[:5],
                    "rotas": sorted({g.group(2) for g in GOTO_RE.finditer(src)})[:5],
                    "grupos": [g[:4] for g in grupos] if len(grupos) > 1 else [], "sinais": sinais})
    ordem = {"grupos_disjuntos": 0, "multi_describe": 1, "estado_entre_testes": 2, "estado_entre_arquivos": 3,
             "grande": 4, "teste_longo": 5}
    res.sort(key=lambda r: (min([ordem[s] for s in r["sinais"]] or [9]), -r["testes"]))
    return {"specs": len(res), "sinais": {s: sum(s in r["sinais"] for r in res) for s in ordem},
            "modulos_onipresentes": sorted(onipresente), "ids_onipresentes": sorted(id_onipresente),
            "candidatos": [r for r in res if r["sinais"]][:top]}


# ---------------------------------------------------------------- 15 regras ai-rules
LEITURA_UNICA = r"(?:isVisible|isHidden|isEnabled|isDisabled|isChecked|isEditable|count|inputValue|textContent|innerText|getAttribute|allTextContents)"
REGRAS = {
    # (escopo, regex, descrição)
    "R1_leitura_unica": ("todos", re.compile(rf"expect\s*\(\s*await\s+[^;]*\.{LEITURA_UNICA}\s*\("),
                         "expect(await x.isVisible()/count()/inputValue()...) — sem retry"),
    "R1_toPass_sem_timeout": ("todos", re.compile(r"\.toPass\s*\(\s*(?:\)|\{(?![^}]*timeout)[^}]*\}\s*\))"),
                              "toPass sem timeout explícito"),
    "R2_catch_em_acao": ("todos", re.compile(
        r"(?:click|fill|check|press|type|selectOption|goto|waitFor\w*|to[A-Z]\w*)\s*\([^;]*\)\s*\.catch\s*\("),
        ".catch encadeado em espera/ação/asserção"),
    "R2_try_catch": ("todos", re.compile(r"\}\s*catch\s*(?:\(\s*\w*\s*\))?\s*\{"), "try/catch (ler: ação/asserção dentro?)"),
    "R3_sleep": ("todos", re.compile(r"waitForTimeout\s*\(|new Promise\s*\(\s*\(?\w*\)?\s*=>\s*setTimeout|cy\.wait\(\s*\d"),
                 "sleep fixo"),
    "R4_condicional": ("corpo", re.compile(r"(?<![\w.])(?:if|switch)\s*\(|\s\?\s(?!\.)[^;:]*\s:\s"),
                       "if/switch/ternário no corpo do teste"),
    "R7_url_contains": ("todos", re.compile(r"expect\s*\(\s*(?:await\s+)?page\.url\(\)\s*\)\s*\.(?:toContain|toMatch)|page\.url\(\)\.includes\("),
                        "URL verificada com toContain/includes"),
    "R8_credencial_literal": ("todos", re.compile(
        r"(?i)(?:password|senha|passwd|secret|token)\s*[:=]\s*(['\"`])(?!\s*\1)(?![^'\"`]*\$\{)[^'\"`]{4,}\1"),
        "credencial literal no código"),
    "R9_serial": ("arquivo", re.compile(r"describe\.configure\s*\(\s*\{\s*mode\s*:\s*['\"]serial|describe\.serial\s*\("),
                  "modo serial (exige comentário justificando)"),
    "R10_css_xpath": ("todos", re.compile(r"\.locator\s*\(\s*(['\"`])(?!.*getBy)[^'\"`]*\1|xpath=|['\"]//\w"),
                      "locator CSS/XPath cru"),
    "R10_posicional": ("todos", re.compile(r"\.(?:first|last)\s*\(\s*\)|\.nth\s*\("), ".first()/.last()/.nth()"),
}
SKIP_RE = re.compile(r"\b(?:test|describe|it)\.(skip|fixme)\s*\(\s*", re.S)
SKIP_CONFIG_RE = re.compile(r"^(?:!?\s*)?(?:browserName|isMobile|channel|process\.platform|testInfo\.project|\w+\.project\.name)")


def skips(src):
    """R5: skip só por configuração. Devolve [(linha, classe)]: por_dado | estatico (teste desligado)."""
    out = []
    for m in SKIP_RE.finditer(src):
        resto = src[m.end():m.end() + 300]
        linha = src.count("\n", 0, m.start()) + 1
        if resto[:1] in "'\"`":
            out.append((linha, "estatico"))          # test.skip('titulo', ...) = teste desligado
        elif resto[:1] == ")":
            out.append((linha, "por_dado"))          # test.skip() em runtime, dentro do corpo
        elif not SKIP_CONFIG_RE.search(resto):
            out.append((linha, "por_dado"))          # condição que não é browser/projeto/plataforma
    return out


FILL_RE = re.compile(r"\.fill\s*\(\s*(['\"`])([^'\"`]+)\1")
TOPASS_BLOCO_RE = re.compile(r"expect\s*\(\s*async[^{]*\{(.*?)\}\s*\)\s*\.toPass", re.S)


def comentado(linhas, i):
    """Comentário na própria linha ou nas 2 anteriores."""
    return any("//" in linhas[j] or "/*" in linhas[j] or linhas[j].strip().startswith("*")
               for j in range(max(0, i - 2), i + 1))


def regras(arquivos, root, top):
    viol = defaultdict(list)
    cypress = 0
    testes_total, testes_conformes = 0, 0
    for p in arquivos:
        rel = os.path.relpath(p, root)
        if ".cy." in rel or "cypress" in rel.split(os.sep):
            cypress += 1
            continue
        src = ler(p)
        crua = src.splitlines()
        limpo = sem_comentarios(src).splitlines()
        t = tipo(rel)
        corpos = list(testes_com_linha(src)) if t == "spec" else []
        faixas = [(ini, ini + b.count("\n")) for _, ini, b in corpos]
        teardown = [(m.start(), body_from(src, m.start())) for m in re.finditer(r"\b(?:afterEach|afterAll)\s*\(", src)]
        td_linhas = set()
        for ini, corpo in teardown:
            a = src.count("\n", 0, ini) + 1
            td_linhas |= set(range(a, a + corpo.count("\n") + 1))
        por_teste = defaultdict(set)
        for regra, (escopo, rx, _) in REGRAS.items():
            if escopo != "todos" and t != "spec":
                continue
            for i, l in enumerate(limpo):
                n = i + 1
                if not rx.search(l):
                    continue
                dentro = next((k for k, (a, b) in enumerate(faixas) if a <= n <= b), None)
                if escopo == "corpo" and (dentro is None or n == faixas[dentro][0]):
                    continue
                if regra.startswith("R2") and (n in td_linhas or re.search(r"\b(?:close|unroute|dispose)\s*\(", l)):
                    continue   # exceção da regra 2: limpeza de melhor esforço no teardown
                if regra in ("R10_css_xpath", "R9_serial") and comentado(crua, i):
                    continue   # justificado em comentário, como a regra pede
                viol[regra].append((t, f"{rel}:{n}"))
                if dentro is not None:
                    por_teste[dentro].add(regra)
        for linha, classe in (skips(src) if t == "spec" else []):
            viol[f"R5_skip_{classe}"].append((t, f"{rel}:{linha}"))
            dentro = next((k for k, (a, b) in enumerate(faixas) if a <= linha <= b), None)
            if dentro is not None:
                por_teste[dentro].add("R5")
        for k, (titulo, ini, bloco) in enumerate(corpos):
            for m in FILL_RE.finditer(bloco):   # R6: digitou X, conferiu X
                if re.search(rf"toHaveValue\s*\(\s*(['\"`]){re.escape(m.group(2))}\1", bloco):
                    viol["R6_valor_digitado"].append((t, f"{rel}:{ini + bloco.count(chr(10), 0, m.start())}"))
                    por_teste[k].add("R6_valor_digitado")
            for m in TOPASS_BLOCO_RE.finditer(bloco):   # R1: ação não repetível dentro de toPass
                if MUTATION_RE.search(m.group(1)) and re.search(r"\.click\s*\(", m.group(1)):
                    viol["R1_mutacao_em_toPass"].append((t, f"{rel}:{ini + bloco.count(chr(10), 0, m.start())}"))
                    por_teste[k].add("R1_mutacao_em_toPass")
        testes_total += len(corpos)
        testes_conformes += sum(1 for k in range(len(corpos)) if not por_teste[k])
    desc = {r: d for r, (_, _, d) in REGRAS.items()}
    desc["R5_skip_por_dado"] = "skip condicionado a dado/ambiente/env (não a browser/projeto)"
    desc["R5_skip_estatico"] = "test.skip/fixme fixo: teste desligado"
    desc["R6_valor_digitado"] = "fill('X') seguido de toHaveValue('X')"
    desc["R1_mutacao_em_toPass"] = "clique de mutação (Salvar/Excluir...) dentro de toPass"
    return {
        "arquivos_cypress_na": cypress,
        "testes": testes_total, "testes_sem_violacao_no_corpo": testes_conformes,
        "pct_testes_sem_violacao": round(100 * testes_conformes / (testes_total or 1), 1),
        # suporte = page object/helper/fixture (afeta todo teste que chama); outro = script avulso (inspect, manual)
        "por_regra": {r: {"descricao": desc[r],
                          **{f"acertos_{e}": sum(1 for x in v if x[0] == e) for e in ("spec", "suporte", "outro")},
                          "arquivos": len({x[1].split(":")[0] for x in v if x[0] != "outro"}),
                          "exemplos": [x[1] for x in v if x[0] == "spec"][:top]
                          + [x[1] + " [suporte]" for x in v if x[0] == "suporte"][:max(2, top // 3)]}
                      for r, v in sorted(viol.items())},
        "nao_medido_aqui": ["R6 só-presença → Fase 10 (nivel_assercao.py, N0)",
                            "R8 storageState/.env versionados → git ls-files (Fase 15)",
                            "R9 dependência entre testes → rodar isolado (Fase 15)"],
    }


# ---------------------------------------------------------------- main
def main():
    args = sys.argv[1:]
    if not args or args[0].startswith("-"):
        sys.exit(__doc__)
    root = args[0]
    top = int(args[args.index("--top") + 1]) if "--top" in args else 10
    k = int(args[args.index("--janela") + 1]) if "--janela" in args else 6
    arqs = coletar(root)
    hom, n_hom = homonimas(arqs, root, top)
    lit, n_lit = literais(arqs, root, top)
    r = {
        "suite": os.path.basename(os.path.abspath(root)),
        "arquivos": len(arqs),
        "duplicacao": duplicacao(arqs, root, k, top),
        "funcoes_homonimas": {"total": n_hom, "top": hom},
        "literais_repetidos": {"total": n_lit, "top": lit},
        "coesao": coesao(arqs, root, top),
        "regras": regras(arqs, root, top),
    }
    if "--json" not in args:
        for c in r["duplicacao"]["top_exatos"] + r["duplicacao"]["top_parametricos"]:
            c.pop("amostra")
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
