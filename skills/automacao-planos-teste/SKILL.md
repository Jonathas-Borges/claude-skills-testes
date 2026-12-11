---
name: automacao-planos-teste
description: Use when asked to automate test plans or test cards from Jira (status like "Pronto para Automação", "[TEST]" or "Plano de Teste" cards, cases CA/CT in PDF, description or QA Test Runner link) into Playwright E2E or API tests, in any Jira project, repository or team; also when continuing such a batch, opening bugs found while automating, or moving plan cards through automation statuses.
---

# Automação de planos de teste do Jira em Playwright

## Visão geral

Cada plano de teste do Jira vira uma branch com um teste por caso (CA/CT). O teste tem que conseguir
falhar. O plano e a história são a fonte da verdade: o agente **não inventa regra de negócio**. Quando o
sistema diverge do plano, a divergência vira fato mostrado ao usuário ou bug, nunca asserção afrouxada.

Vale para qualquer projeto. O que muda por projeto (status, ids de transição, convenção de bug, base da
branch, helpers do repo) fica num **perfil de projeto** em `projetos/<CHAVE>.md` nesta pasta. Se o
projeto não tem perfil, crie um a partir de `projetos/MODELO.md` antes do primeiro plano. Exemplo
completo: `projetos/COM.md`.

## Antes do primeiro plano (uma vez por lote)

| Item | Como resolver |
|---|---|
| Regras do repo | Leia `AGENTS.md`/`CLAUDE.md`/README do repo de testes. Se não houver, use as regras da seção "Regras do teste" abaixo. |
| Perfil do projeto | Leia `projetos/<CHAVE>.md`. Sem perfil: pergunte status de entrada/saída, base da branch, push/MR e convenção de bug, e grave o perfil. |
| Fila | JQL `project = <CHAVE> AND status = "<status de entrada>" ORDER BY created ASC`. Do mais antigo ao mais novo, salvo pedido contrário. |
| Transições | Descubra pelos ids de transição do card (não chute nomes). Grave no perfil. |
| Credenciais | Arquivo gitignored ou variáveis de ambiente. Confira que o arquivo **existe** antes de rodar: checkout/merge pode apagá-lo. |
| E-mail do git | Siga a regra global de autor por forja (GitHub x GitLab/Azure da empresa). |

## Por plano: receita

1. **Mova o card para o status "em automação"** do perfil, ao começar.
2. **Leia o plano inteiro e a história**: casos do plano (anexo PDF, descrição ou link do QA Test
   Runner, ver abaixo), critérios de aceite da história, subtarefas e bugs ligados. Anote onde plano e
   história divergem.
3. **Crie a branch** `test/<CHAVE-N>-<assunto-curto>` a partir da base do perfil. Se branches anteriores
   já foram mescladas, parta da base atualizada para não duplicar helpers.
4. **Explore o sistema antes de escrever** (scripts descartáveis no scratchpad):
   - endpoints e payloads: pela aba de rede da UI ou pelo JS público do front (bundle e chunks);
   - permissões que escondem botões: `verificarPermissao` no JS do front (ver skill `setup-hal-acessos`);
   - confirme cada comportamento clicando até o fim (modais de confirmação, "Sim", "Salvar").
5. **Massa por API, com cara de real**: textos que um usuário escreveria ("Serviços de coffee break para
   o auditório"), nunca "teste 123" ou "teste ct03". Fixture cria e remove o que criou.
6. **Escreva um teste por CT**, nomeado com o id (`CA01-CT02 - ...`), com asserções do resultado
   esperado do plano.
7. **Prove que falha**: mutação (tire um dado da massa, troque o valor esperado) e veja ficar vermelho.
   Desfaça a mutação.
8. **Divergência ou defeito** → seção "Quando o sistema não bate com o plano".
9. **Registre desafios e contornos** no arquivo de aprendizados que o usuário definiu (perfil).
10. **Commit, push sem MR** (salvo outra instrução do perfil) e mova o card para o status final.
11. **Relate**: para cada teste, que defeito o faria falhar; testes vermelhos e o bug de cada um;
    resíduos que ficaram no ambiente; achados de segurança.

## Regras do teste (quando o repo não tiver as suas)

- Asserções web-first (`await expect(locator)...`); `expect.poll`/`toPass` com timeout para valores.
- Sem `waitForTimeout`, sem `.catch` ou `try/catch` em espera, ação ou asserção.
- Sem `if`/`switch`/ternário no corpo do teste; lógica fica em fixture ou helper.
- Sem `test.skip` por dado: falta pré-condição → o setup cria ou o teste falha com mensagem clara.
- Localizadores por papel e rótulo (`getByRole`, `getByLabel`); CSS só com comentário dizendo por quê.
- `toHaveURL` com padrão que distingue páginas. Nunca commitar storageState, `.env` com valor ou senha.
- Testes independentes; serial só com justificativa escrita.

## Quando o sistema não bate com o plano

| Situação | O que fazer |
|---|---|
| Plano e história concordam, sistema diverge | Abra bug (convenção do perfil), ligue à história e ao plano, mantenha o teste com o esperado do plano: **fica vermelho até a correção**. |
| Plano diverge da história | Mostre os dois trechos ao usuário e pergunte qual vale. Não escolha sozinho. |
| Plano ou história não definem o valor | **Não afirme** o valor. Comente no teste por que a coluna/campo não é verificado. |
| Caso impossível como escrito (dado, usuário, permissão faltando) | Diga o que falta e peça (ex.: usuário sem permissão → skill `setup-hal-acessos`). Não pule o teste. |
| Falha de segurança (rota sem autenticação, regra só no front, IDOR) | Abra como falha de segurança seguindo o precedente do projeto e faça a aula (skill `aula-seguranca`). Teste só com dados criados pela automação; não enumere ids de terceiros. |
| Decisão de regra de negócio | Fatos ao usuário e palpite dele primeiro (skill `pensa-primeiro`). |

Antes de afirmar "o sistema não faz X", repita o fluxo na UI até o fim. Modal de confirmação não clicado
já foi lido como "não salva".

## Plano no QA Test Runner

Link `https://<qa-test-runner>/share/<id>` → JSON com o markdown dos cenários, sem login:

```bash
curl -s "https://<projeto>.supabase.co/functions/v1/get-public-plan?id=<id>" \
  | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["markdown"])'
```

## Erros comuns

| Erro | Correção |
|---|---|
| Afirmar valor que o plano não define | Não verificar; comentar o motivo. |
| Afrouxar asserção para o teste passar | Teste fica vermelho + bug. |
| Concluir "não funciona" sem ir até o fim do fluxo | Repetir clicando em toda confirmação; comparar a chamada da UI com a da API. |
| Editor ou tela montando conteúdo depois de abrir | Esperar a resposta de rede que marca "pronto" antes de digitar. |
| Helper copiado em várias branches (conflito no merge) | Partir da base atualizada; avisar o usuário do conflito previsto. |
| Credencial em card, aula, commit ou log | Variável de ambiente ou arquivo gitignored; aula usa `$USER`/`$PASS`. |
| Dado que a automação não consegue apagar | Reaproveitar como massa fixa documentada; listar como resíduo. |
