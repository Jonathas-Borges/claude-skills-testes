# Skills de teste para Claude Code

Skills pessoais para automação e revisão de testes E2E (Playwright/Cypress).

| Skill | Para quê |
|---|---|
| `revisar-testes` | Revisão de MR que mexe em teste E2E e auditoria de suíte inteira: força das asserções, falso-positivo, código repetido que pede helper, arquivo de spec com contextos misturados, regras de escrita do time e seleção do CI. |
| `automacao-planos-teste` | Transforma planos/cards de teste do Jira em testes Playwright E2E ou de API. |

## Instalar

```bash
git clone <este-repo> ~/claude-skills-testes
ln -s ~/claude-skills-testes/skills/revisar-testes ~/.claude/skills/revisar-testes
ln -s ~/claude-skills-testes/skills/automacao-planos-teste ~/.claude/skills/automacao-planos-teste
```

Os scripts de `revisar-testes/scripts/` precisam só de `python3` e `git`.

## Placeholders

Hosts internos foram trocados por marcadores (`<host-dos-sistemas>`, `<site>.atlassian.net`,
`<qa-test-runner>`, `<projeto>.supabase.co`). Substitua pelos do seu ambiente.
