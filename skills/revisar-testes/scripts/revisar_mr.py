#!/usr/bin/env python3
"""Revisão de MR: roda as verificações estáticas do auditor só sobre o que o MR muda,
usando a suíte inteira (como fica depois do MR) como referência.

Uso:
  python3 revisar_mr.py <repo> [--base origin/main] [--head HEAD] [--mr <numero|url>]
                        [--raiz <subdir-da-suite>] [--saida <dir>]

--mr busca refs/merge-requests/<n>/head do origin (GitLab; precisa de rede/VPN, não de token).
Analisa cópias (git archive) de base e head em <saida>; nunca mexe no working tree.
Saída: JSON no stdout. Tudo é [SUSPEITA ESTÁTICA]: a skill manda ler cada acerto.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import estrutura_suite as es  # noqa: E402
import nivel_assercao as na  # noqa: E402

CI_RE = re.compile(r"(^|/)(\.gitlab-ci\.yml|playwright\.config\.[cm]?[jt]s|cypress\.config\.[cm]?[jt]s|package\.json|"
                   r"\.env\.example|scripts/.*(ci|sync|gera)[^/]*\.[cm]?js)$")
PAGE_RE = re.compile(r"(^|/)(pages?|page-?objects?)/|\.page\.[tj]s$|Page\.[tj]s$", re.I)
COMP_RE = re.compile(r"(^|/)components?/|\.component\.[tj]s$", re.I)


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True).stdout


def extrair(repo, ref, destino):
    os.makedirs(destino, exist_ok=True)
    arq = subprocess.Popen(["git", "-C", repo, "archive", ref], stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", destino], stdin=arq.stdout, check=True)
    arq.wait()


def linhas_adicionadas(repo, base, head):
    """{arquivo_repo: set(linhas no head)} a partir do diff unificado sem contexto."""
    out, atual = defaultdict(set), None
    for l in git(repo, "diff", "--unified=0", "-M", f"{base}...{head}").splitlines():
        if l.startswith("+++ "):
            atual = None if l.endswith("/dev/null") else l[6:]
        elif l.startswith("@@") and atual:
            m = re.search(r"\+(\d+)(?:,(\d+))?", l)
            ini, n = int(m.group(1)), int(m.group(2) or 1)
            out[atual] |= set(range(ini, ini + n))
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith("-"):
        sys.exit(__doc__)
    repo = os.path.abspath(a[0])
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d  # noqa: E731
    base, head, raiz = opt("--base", "origin/main"), opt("--head", "HEAD"), opt("--raiz", "").strip("/")
    if "--mr" in a:
        n = re.search(r"(\d+)\s*$", opt("--mr").rstrip("/").split("merge_requests/")[-1]).group(1)
        git(repo, "fetch", "origin", f"refs/merge-requests/{n}/head:refs/remotes/origin/mr-{n}")
        head = f"origin/mr-{n}"
    saida = opt("--saida") or tempfile.mkdtemp(prefix="revisar-mr-")
    dh, db = os.path.join(saida, "head"), os.path.join(saida, "base")
    base_c = git(repo, "merge-base", base, head).strip()
    extrair(repo, head, dh)
    extrair(repo, base_c, db)

    status = [l.split("\t") for l in git(repo, "diff", "--name-status", "-M", f"{base}...{head}").splitlines()]
    add = linhas_adicionadas(repo, base, head)
    pref = raiz + "/" if raiz else ""
    rel = lambda p: p[len(pref):] if p.startswith(pref) else None  # noqa: E731  repo -> relativo à suíte
    add_s = {rel(p): ls for p, ls in add.items() if rel(p) is not None}
    root_h, root_b = os.path.join(dh, raiz), os.path.join(db, raiz)
    arqs_h = es.coletar(root_h)
    tocados = {f for f in add_s if os.path.exists(os.path.join(root_h, f))}
    em = lambda loc: (lambda f, n: f in add_s and int(n) in add_s[f])(*loc.rsplit(":", 1))  # noqa: E731

    # ---- Fase 15: regras só nas linhas que o MR adiciona (novas) ----
    reg = es.regras(arqs_h, root_h, 10 ** 9)
    regras_novas = {}
    for r, v in reg["por_regra"].items():
        locs = [x.replace(" [suporte]", "") for x in v["exemplos"]]
        novos = [x for x in locs if em(x)]
        if novos:
            regras_novas[r] = {"descricao": v["descricao"], "novos": novos}
    reg_b = es.regras(es.coletar(root_b), root_b, 10 ** 9) if os.path.isdir(root_b) else {"por_regra": {}}
    antes = {r: v["acertos_spec"] + v["acertos_suporte"] for r, v in reg_b["por_regra"].items()}
    depois = {r: v["acertos_spec"] + v["acertos_suporte"] for r, v in reg["por_regra"].items()}
    saldo = {r: depois.get(r, 0) - antes.get(r, 0) for r in set(antes) | set(depois)
             if depois.get(r, 0) != antes.get(r, 0)}

    # ---- Fase 13: o código novo duplica algo que já existe? ----
    norm = {os.path.relpath(p, root_h): es.normalizar(es.ler(p)) for p in arqs_h}
    dups = []
    for campo, modo in ((1, "exato"), (2, "parametrico")):
        for texto, occ in es.clones(norm, 6, campo).items():
            locs = sorted((f, norm[f][i][0], norm[f][j][0]) for f, i, j in occ)
            novo = [l for l in locs if l[0] in add_s and any(n in add_s[l[0]] for n in range(l[1], l[2] + 1))]
            if not novo:
                continue
            outros = [l for l in locs if l not in novo]
            dups.append({"modo": modo, "linhas": len(texto),
                         "no_mr": [f"{f}:{x}-{y}" for f, x, y in novo][:6],
                         "ja_existe_em": [f"{f}:{x}-{y}" + (" [suporte]" if es.tipo(f) == "suporte" else "")
                                          for f, x, y in outros][:6],
                         "tem_assercao": bool(re.search(r"\bexpect\s*\(", "\n".join(texto)))})
    vistos, dup_final = set(), []
    for d in sorted(dups, key=lambda d: (d["modo"] != "exato", -d["linhas"])):
        k = tuple(d["no_mr"])
        if k not in vistos:
            vistos.add(k)
            dup_final.append(d)

    hom, _ = es.homonimas(arqs_h, root_h, 10 ** 9)
    hom_novas = [h for h in hom if any(em(l) for l in h["locais"])]
    lit, _ = es.literais(arqs_h, root_h, 10 ** 9)
    fontes = {f: es.ler(os.path.join(root_h, f)).splitlines() for f in tocados}
    lit_novos = []
    for L in lit:   # literal já espalhado em 3+ specs que o MR escreve de novo
        achou = [f"{f}:{n}" for f in tocados if es.tipo(f) == "spec"
                 for n in sorted(add_s[f]) if n <= len(fontes[f]) and L["valor"] in fontes[f][n - 1]]
        if achou:
            lit_novos.append({**L, "no_mr": achou[:4]})

    # ---- Fase 14: coesão dos specs tocados ----
    coe = es.coesao(arqs_h, root_h, 10 ** 9)
    coe_toc = [c for c in coe["candidatos"] if c["arquivo"] in tocados]

    # ---- Fases 10–11: nível de asserção dos testes tocados ----
    niv = na.audit(root_h)
    testes_toc = []
    for f in sorted(t for t in tocados if es.tipo(t) == "spec"):
        src = es.ler(os.path.join(root_h, f))
        for titulo, ini, bloco in es.testes_com_linha(src):
            if set(range(ini, ini + bloco.count("\n") + 1)) & add_s[f]:
                d = next((t for t in niv["tests_detail"] if t["file"] == f and t["title"] == titulo), None)
                if d:
                    testes_toc.append({"arquivo": f"{f}:{ini}", "titulo": titulo,
                                       "nivel_max": {-1: "sem_assercao"}.get(d["max_level"], f"N{d['max_level']}"),
                                       "acao_sem_resultado": d["action_not_result"], "negativo": d["negative"]})

    # ---- Arquitetura (Confluence "Arquitetura da suíte de teste", checklist de PR) ----
    arq = []
    for f in tocados:
        src = es.ler(os.path.join(root_h, f)).splitlines()
        for n in sorted(add_s[f]):
            if n > len(src):
                continue
            l = src[n - 1]
            if PAGE_RE.search(f) and re.search(r"require\(|from\s+['\"]", l) and PAGE_RE.search(l):
                arq.append({"local": f"{f}:{n}", "regra": "page importa outra page (encadear telas é flow)"})
            if (PAGE_RE.search(f) or COMP_RE.search(f)) and re.search(r"\bexpect\s*\(", l):
                arq.append({"local": f"{f}:{n}", "regra": "expect em page/component: só sincronização, com mensagem"})
            if PAGE_RE.search(f) and re.search(r"return\s+await\s+[^;]*\.is(Visible|Enabled|Checked|Hidden)\(", l):
                arq.append({"local": f"{f}:{n}", "regra": "método de page devolve booleano lido uma vez"})

    # ---- Fase 9: o MR mexe na seleção do CI? ----
    ci = []
    for s in status:
        st, caminhos = s[0], s[1:]
        if any(CI_RE.search(c) for c in caminhos):
            ci.append({"status": st, "arquivos": caminhos, "motivo": "config/pipeline"})
        elif st[0] in "RDA" and any(na.SPEC_RE.search(c) for c in caminhos):
            ci.append({"status": st, "arquivos": caminhos,
                       "motivo": "spec criado/renomeado/removido: conferir SPECS_CI, globs do config e e2e-ci"})
    basenames = defaultdict(list)
    for p in arqs_h:
        r_ = os.path.relpath(p, root_h)
        if es.tipo(r_) == "spec":
            basenames[os.path.basename(r_)].append(r_)
    homonimos_spec = {b: v for b, v in basenames.items() if len(v) > 1 and any(x in tocados for x in v)}

    print(json.dumps({
        "repo": os.path.basename(repo), "base": base, "merge_base": base_c[:10], "head": head,
        "raiz": raiz or ".", "copias": saida,
        "arquivos_alterados": [{"status": s[0], "arquivos": s[1:]} for s in status],
        "linhas_adicionadas": sum(len(v) for v in add_s.values()),
        "regras_novas": regras_novas, "saldo_regras_suite": saldo,
        "duplicacao_nova": dup_final[:15], "funcoes_homonimas_novas": hom_novas,
        "literais_repetidos_novos": lit_novos[:15],
        "coesao_specs_tocados": coe_toc, "specs_mesmo_nome": homonimos_spec,
        "testes_tocados": testes_toc, "arquitetura": arq, "ci": ci,
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
