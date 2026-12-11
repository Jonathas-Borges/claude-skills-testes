# Perfil de projeto: COM (Compras Preparação)

## Jira
- cloudId: `efd9edb9-3991-43e5-b15a-a4bb6f8e2a3e`
- Status de entrada (fila): `Pronto para Automação` (cards "[TEST]: ..." / "Plano de Testes", ~140 em 2026-12)
- JQL da fila: `project = COM AND status = "Pronto para Automação" ORDER BY created ASC`
- Ao começar: transição id `4` → "Em Automação"
- Ao terminar: de "Em Automação", transição id `6` ("Finalizar") → "Finalizado"
- Casos: anexo PDF do card **ou** link do QA Test Runner na descrição (usar `get-public-plan`)
- História: link "Relates" do card do plano; tem os CAs e as subtarefas de backend

## Repositório
- `~/Workspace/qas-gits/compras-preparacao-testes-end-to-end` (GitLab da empresa → e-mail corporativo)
- Branch base: `main` (até 2026-12-10 era `fix/regras-ia-testes`, já mesclada)
- Branch: `test/COM-<N>-<assunto>`; push com `-u`, **sem MR** (usuário revisa e decide)
- Regras: `~/Downloads/AGENTS.md` (regras zero a 10, inclusive localizadores por papel/rótulo)
- Rodar: projeto `autenticacao`, depois `npx playwright test --project=paralelo --no-deps <arquivo> -g "<nome>"`,
  com `BASE_URL=https://<host-dos-sistemas>/compras-preparacao/`
- Credenciais: `playwright.env.json` (gitignored): admin em `user`/`password`; usuário sem permissão em
  `usuarioSemPermissao` (`jonathas`, id Setup 1040, perfil 158 Analista de Processo no órgão 69:
  cria/edita demanda e itens, **sem** `ItemDemanda.AplicarPeriodicidade`, que vem do Administrador 159). Some no checkout/merge: conferir antes de rodar.
- Editor de texto (abrir documento, inserir tabela externa, salvar): `tests/support/editorTexto.js`.
- Relatórios baixados (PDF/XLSX) lidos sem dependência: `tests/support/relatorioArquivo.js` (branch COM-12407).
- Massa por API: `tests/support/processoApi.js` (processo, item de catálogo, período, pesquisa de preço,
  benefício, documento do editor) e fixtures `api` / `processosParaExcluir`.
- Usuários e permissões: skill `setup-hal-acessos` (produto 8).

## Bugs
- Funcional: tipo **Bug Regressão**, título `[BUG REGRESSÃO]: ...`, backlog, prioridade **Baixa** (o time
  ajusta), links Relates com história e plano.
- Segurança: precedente COM-15026/15027: Bug Regressão, prioridade **Crítica**, título
  `[BACKEND] [SEGURANÇA] ...`; depois aula em `~/Documentos/aulas-sec/`.
- Caso que falha hoje: o teste fica com o esperado do plano e **vermelho até a correção**.
- O usuário só apoia a automação do time: o que história e plano não definem não é afirmado.
- Marcador de vazio: tabela externa mostra `--` onde plano/história escrevem "-"; **atende** (decisão do usuário 2026-12-11), sem bug.

## Aprendizados
- `docs/desafios-automacao-planos.md` no repo, **fora do git** (não commitar).

- Card de plano pode ter descrição/link copiados de outro plano (COM-12407 = COM-13972): conferir a história ligada antes de seguir o plano.

## Planos concluídos
| Plano | Branch | Bugs | Data |
|---|---|---|---|
| COM-12385 | test/COM-12385-excluir-periodo-processo | COM-15794 | 2026-12-09 |
| COM-12387 | test/COM-12387-tabela-externa-itens-periodo | COM-15800 (segurança), COM-15801 | 2026-12-10 |
| COM-12396 | test/COM-12396-envio-demanda-processo-periodo | nenhum | 2026-12-10 |
| COM-12399 | test/COM-12399-economicidade-periodo | nenhum (processos reservados 13799 e 13800) | 2026-12-10 |
| COM-12401 | — (card vazio, sem casos; finalizado sem automação a pedido do usuário) | — | 2026-12-10 |
| COM-12402 | test/COM-12402-valor-total-global-demanda | nenhum (quantidade x pesquisa: regra COM-13588, sem bug por decisão do usuário) | 2026-12-10 |
| COM-12406 | test/COM-12406-tabela-externa-demanda-periodo | nenhum (COM-15800 comentado: demanda também exposta, inclusive cancelada) | 2026-12-11 |
| COM-12407 | test/COM-12407-relatorios-demanda-periodo | nenhum (plano copiado da COM-13972; escopo = história COM-12247, só relatório de valor estimativo da demanda) | 2026-12-11 |
