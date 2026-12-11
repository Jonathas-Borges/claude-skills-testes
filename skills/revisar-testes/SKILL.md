---
name: revisar-testes
description: Use when reviewing a merge request, branch or diff that touches E2E test code (Playwright or Cypress specs, page objects, flows, helpers, playwright.config, .gitlab-ci.yml of a test repo), or when auditing a whole test suite ("audita a suíte", "revisa o MR de testes", "esse teste pega bug?", frota de suítes). Covers assertion strength, false positives, duplicated code that should be a helper, spec files mixing contexts, the team's test-writing rules and CI selection.
---

# Revisar testes

Dois modos sobre a mesma régua: **MR** (o que o diff muda, com a suíte inteira como
referência) e **suíte** (auditoria completa). Princípio dos dois: **contagem levanta
suspeita; leitura e medição decidem.** Os scripts apontam linhas; achado só entra no
relatório depois de lido.

## Escolher o modo

| Pedido | Modo |
|---|---|
| link ou número de MR, nome de branch, "revisa meu MR/PR", um diff | **MR** (abaixo) |
| "audita a suíte", repo inteiro, comparação entre suítes, linha do `frota.csv` | **Suíte**: siga `auditor.md` (Fases 0–15) |

## Fonte das regras (os dois modos)

Use a primeira que existir e diga no relatório qual foi:

1. Arquivo de regras do próprio repo: `AGENTS.md`, `CLAUDE.md`, `ai-rules*.md`, `.cursor/rules/`.
2. Confluence, espaço AM: **"Regras e boas práticas de testes E2E"** (pageId 3259793426)
   e **"Arquitetura da suíte de teste"** (pageId 3241836582), lidos pelo MCP do
   Atlassian (`getConfluenceContent`, `content_format: markdown`).
3. Sem acesso ao Confluence: `~/Documentos/ai-rules-to-write-tests.md`.

Quando o repo tem cópia própria, compare com o Confluence. Divergência é achado de drift.

## Modo MR

1. **Alvo.** Identifique o repo e a raiz da suíte (o `testDir` do `playwright.config`
   ou a pasta `cypress/`). Rode `git fetch origin`. Se falhar (sem VPN), siga com os
   refs locais e registre a data do `origin/main` usado.
2. **Medir.** O script analisa cópias (`git archive`), nunca o working tree:
   ```bash
   python3 <pasta-da-skill>/scripts/revisar_mr.py <repo> --raiz <suite> \
     [--mr <numero|url> | --head <branch>] [--base origin/main] --saida <scratchpad>/mr
   ```
   `--mr` busca `refs/merge-requests/<n>/head` do origin (rede/VPN, sem token).
3. **Ler o diff inteiro** (`git diff <base>...<head>`) e confirmar cada campo do JSON:

   | Campo | O que confirmar | Referência em `auditor.md` |
   |---|---|---|
   | `regras_novas` | cada linha viola a regra mesmo? exceções da regra (teardown, comentário) | Fase 15 |
   | `duplicacao_nova` com `ja_existe_em` | o helper existente serve? então o MR deve chamá-lo | 13.1 |
   | `duplicacao_nova` só com `no_mr` | o MR copia o mesmo bloco em 2+ lugares: extrair agora | 13.1, 13.4 |
   | `funcoes_homonimas_novas`, `literais_repetidos_novos` | função ou seletor que já existe com o mesmo papel | 13.2, 13.3 |
   | `specs_mesmo_nome` | duas cópias do mesmo spec: `diff` entre elas; > 50 linhas = fork (dono decide qual vale) | 9.4 |
   | `coesao_specs_tocados` | o arquivo continua tratando de uma funcionalidade só? | Fase 14 |
   | `testes_tocados` | nível N0/N1 ou `acao_sem_resultado` num teste novo ou alterado | 10.1, 11.2 |
   | `arquitetura` | camada certa (spec/flow/page/component) pela página de Arquitetura | 10.4 |
   | `ci` | arquivo criado, renomeado ou removido, ou config de pipeline: a seleção do CI ainda pega o spec? | 9.1–9.4, 14 |
   | `saldo_regras_suite` | o MR aumentou ou reduziu violações na suíte | — |

4. **Julgamento por teste tocado** (o script não faz): escreva em uma frase **"falha
   se…"** (a regra zero). Verifique também:
   - se o resultado é conferido ou só a ação;
   - se o CA tem cenário negativo;
   - se o teste limpa a massa que cria (Fase 7);
   - se roda sozinho.

   Se o MR cita chave do Jira, cruze com os CAs da história (10.4).
5. **Execução (só com pedido ou autorização do usuário):** rode os testes tocados
   isolados (`npx playwright test <arq> -g "<título>" --retries=0`). Para provar
   reprovação, use a injeção da 11.3. Respeite o portão destrutivo da Fase 5.
6. **Relatório `.md`** em `~/Documentos/auditor/revisoes/<repo>-<head>-<AAAA-MM-DD>.md`.
   Nada é postado no MR: o usuário decide o que leva. Estrutura, nesta ordem:
   1. **Veredito** em uma frase: `bloqueia` | `ajustes` | `ok`, com a contagem por severidade.
   2. **Achados** (só os confirmados na leitura): `severidade | arquivo:linha | regra/fase | problema | correção`.
      - **bloqueante**: teste que não consegue falhar (R2/R4 guardando a asserção, R5,
        `acao_sem_resultado`, `expect` sem `await`) ou seleção do CI quebrada.
      - **importante**: reimplementa helper existente, R1, R3, R10, mistura de contextos.
      - **menor**: o resto.
   3. **Testes tocados**: `título | nível | falha se… | ok?`.
   4. **Pré-existente nos arquivos tocados**: não bloqueia o MR.
   5. **Não verificado**: cada item com o comando que o fecharia.

## Modo suíte

Siga `auditor.md` da Fase 0 à 15. Os scripts ficam em `scripts/`
(`nivel_assercao.py` para as Fases 10–11, `estrutura_suite.py` para as 13–15). O
formato do relatório e a linha do `frota.csv` estão no fim do `auditor.md`.

## Erros comuns

| Erro | Correção |
|---|---|
| Copiar a contagem do script para o relatório | ler cada acerto e reportar `apontados × confirmados` |
| Propor helper que leva o `expect` junto | helper faz arranjo e ação; asserção fica no spec (10.4) |
| Propor separar ou renomear spec sem olhar o CI | listar o efeito em `SPECS_CI`, nos globs do config e no `e2e-ci` (Fase 14) |
| Revisar o working tree local | revisar o head do MR ou o `origin/main` (cópias do script) |
| Tratar violação pré-existente como culpa do MR | separar "novo no MR" de "já existia" |
