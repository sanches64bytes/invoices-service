# Instruções para agentes — pt-BR

## Regras gerais

- Toda nova regra ou instrução adicionada a este arquivo deve ser registrada
  tanto na seção pt-BR quanto na seção em inglês, com conteúdo equivalente.
- Leia o código relacionado antes de fazer alterações.
- Preserve o comportamento existente, salvo quando a mudança solicitada exigir o contrário.
- Faça mudanças pequenas, focadas e fáceis de revisar.
- Não altere arquivos ou configurações fora do escopo da tarefa.
- Não remova código, dados ou configurações sem confirmação explícita.

## Qualidade

- Prefira soluções simples, explícitas e consistentes com o código existente.
- Evite duplicação de lógica e abstrações prematuras.
- Mantenha nomes, tipos, mensagens de erro e responsabilidades claros.
- Adicione ou atualize testes para toda mudança de comportamento.
- Execute o lint, a formatação e os testes disponíveis antes de concluir.
- Execute as validações pelo ambiente do projeto usando `uv run` (por exemplo,
  `uv run pytest -q` e `uv run ruff check .`); não use as ferramentas do Python
  global. O `pytest` deve permanecer declarado no grupo `dev` do `pyproject.toml`.
- Não ignore falhas de validação sem explicar o motivo.

## Segurança

- Nunca exponha credenciais, tokens, chaves, dados fiscais ou informações pessoais em logs, código ou documentação.
- Não versione arquivos `.env`, segredos ou dados reais.
- Valide entradas externas e trate erros sem revelar detalhes internos desnecessários.
- Preserve timeouts, limites, retries e controles de segurança existentes.

## Alterações e documentação

- Atualize a documentação quando mudar comportamento, configuração, API ou comandos.
- Não altere contratos públicos sem avaliar compatibilidade.
- Toda alteração na API deve atualizar obrigatoriamente a versão da API. A
  versão atual é `v0.1.53` e deve ser mantida sincronizada com o campo
  `version` do `pyproject.toml`, a documentação da API e o changelog em
  `docs/changes/`.
- Ao alterar endpoints, schemas, campos, status, validações ou formatos de
  resposta, avalie o impacto de compatibilidade e registre a nova versão e a
  justificativa da mudança no changelog.
- Verifique o diff final e remova alterações acidentais, arquivos temporários e artefatos gerados.
- Relate claramente o que foi alterado, quais validações foram executadas e qualquer limitação encontrada.

---

# Agent Instructions — English

## General rules

- Every new rule or instruction added to this file must be recorded in both the
  pt-BR and English sections, with equivalent content.
- Read the relevant code before making changes.
- Preserve existing behavior unless the requested change requires otherwise.
- Keep changes small, focused, and easy to review.
- Do not modify files or configuration outside the task scope.
- Do not remove code, data, or configuration without explicit confirmation.

## Quality

- Prefer simple, explicit solutions consistent with the existing code.
- Avoid duplicated logic and premature abstractions.
- Keep names, types, error messages, and responsibilities clear.
- Add or update tests for every behavior change.
- Run available linting, formatting, and tests before finishing.
- Run validations through the project environment with `uv run` (for example,
  `uv run pytest -q` and `uv run ruff check .`); do not use tools from the
  global Python installation. Keep `pytest` declared in the `dev` group of
  `pyproject.toml`.
- Do not ignore validation failures without explaining why.

## Security

- Never expose credentials, tokens, keys, tax data, or personal information in logs, code, or documentation.
- Do not commit `.env` files, secrets, or real data.
- Validate external input and handle errors without unnecessarily revealing internal details.
- Preserve existing timeouts, limits, retries, and security controls.

## Changes and documentation

- Update documentation when changing behavior, configuration, APIs, or commands.
- Do not change public contracts without considering compatibility.
- Every API change must update the API version. The current version is
  `v0.1.53` and must remain synchronized with the `version` field in
  `pyproject.toml`, the API documentation, and the changelog under
  `docs/changes/`.
- When changing endpoints, schemas, fields, statuses, validations, or response
  formats, assess compatibility and record the new version and rationale in the
  changelog.
- Review the final diff and remove accidental changes, temporary files, and generated artifacts.
- Clearly report what changed, which validations were run, and any limitations found.
