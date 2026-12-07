# Relatório de diagnóstico — 07/12/2026

## Escopo

Diagnóstico realizado com a API e os workers Celery desligados, usando apenas
configuração local, chaves sintéticas e uma imagem sintética. Nenhuma chave de
acesso fiscal real, token, saldo ou segredo foi incluído neste relatório.

## Resumo

| Componente | Resultado | Classificação |
| --- | --- | --- |
| Código e testes | 67 testes e 9 subtestes passaram | OK |
| Configuração do projeto | Versão `0.1.53`, Python `>=3.14` | OK |
| Redis | `PONG` em `localhost:6379` | OK |
| Banco e migrações | Alembic aplicado sem erro; SP e AL habilitados | OK |
| API | Porta `8000` sem processo ativo | Ambiente parado |
| Worker Celery geral | Nenhum nó respondeu ao `inspect ping` | Ambiente parado |
| Worker da fila `captcha` | Nenhum consumidor ativo | Ambiente parado |
| CaptchaAI | `ERROR_WRONG_USER_KEY` no `getbalance` | Problema crítico |

## Verificações executadas

### Testes do projeto

Com o ambiente do projeto, foram executados:

```text
uv run --offline ruff check .
uv run --offline ruff format --check .
uv run --offline pytest -q
```

Resultado: lint e formatação aprovados; `67 passed, 9 subtests passed`.

### Redis e banco

O Redis respondeu `PONG`. A inicialização das migrações SQLite terminou com
sucesso, e as integrações SP e AL estão habilitadas na tabela `settings`.

### API e Celery

`GET http://127.0.0.1:8000/health` não conectou (`HTTP 000`), confirmando que a
API está desligada. O `celery inspect ping` não encontrou nós, confirmando que
nenhum worker está ativo.

O worker geral precisa consumir a fila padrão `celery`. O CAPTCHA usa uma fila
separada chamada `captcha`, que exige um segundo worker, por exemplo:

```bash
uv run celery -A config.celery.app worker --loglevel=info
uv run celery -A config.celery.app worker \
  -Q captcha --pool=threads --concurrency=5 --loglevel=info
```

O valor de `--concurrency` deve acompanhar `CAPTCHAAI_MAX_CONCURRENT`.

### Configuração do CaptchaAI

A aplicação carregou uma chave presente, sem espaços externos, com 32
caracteres alfanuméricos. O valor não foi impresso.

Uma chamada externa ao endpoint de saldo do CaptchaAI retornou:

```text
HTTP 200
status: 0
request: ERROR_WRONG_USER_KEY
```

Esse retorno indica que o provedor não aceita a chave fornecida. O tamanho de
32 caracteres não é suficiente para provar que a chave é válida. Possíveis
causas:

- chave copiada de outro serviço ou de outro ambiente;
- chave revogada, expirada ou inexistente no painel CaptchaAI;
- conta ou endpoint incorreto;
- valor antigo mantido no `.env` enquanto o processo usa outra configuração;
- chave regenerada no painel sem reiniciar os processos.

O código atual converte a recusa em `CaptchaAIError("CaptchaAI recusou a
tarefa.")`, portanto o erro específico do provedor não aparece nos logs da
aplicação. O diagnóstico externo confirmou o código original sem registrar a
chave.

### Teste sintético anterior do fluxo

Na tentativa anterior, uma imagem sintética chegou à fila `captcha` e foi
processada pelo worker temporário. O CaptchaAI recusou a tarefa com o mesmo
erro de credencial. Isso comprova que o roteamento Celery e a execução da fila
funcionam quando o worker dedicado está ativo; o bloqueio ocorre na
autorização do provedor.

Também foram processadas duas chaves sintéticas:

- AL: terminou corretamente como `failed` com `invoice_not_found`, porque o
  portal informou que a nota não existe;
- SP: terminou como `failed` com `consultation_failed` após três tentativas,
  sem resultado fiscal.

Esses testes não representam disponibilidade ou sucesso de uma nota real.

## Problemas encontrados e prioridade

### 1. Credencial CaptchaAI inválida — crítico

Sem corrigir a chave, CAPTCHA de imagem e desafios de site que dependem do
CaptchaAI serão recusados. Os clientes estaduais ainda podem usar OCR local ou
retornar falha, dependendo do fluxo.

Correção: gerar/copiar uma chave válida no painel CaptchaAI, substituir somente
o valor de `CAPTCHAAI_API_KEY` no `.env`, confirmar que não há aspas ou espaços
extras e reiniciar API, worker geral e worker `captcha`. Repetir o teste de
saldo e uma imagem sintética depois disso.

### 2. Worker dedicado de CAPTCHA ausente — alto

O worker geral não consome a fila `captcha`. Se apenas o worker geral for
iniciado, uma consulta que precise do solver remoto pode ficar pendente até o
timeout de espera do cliente.

Correção: manter um worker separado com `-Q captcha`, pool de threads e
concorrência compatível com `CAPTCHAAI_MAX_CONCURRENT`.

### 3. API e worker geral desligados — esperado no diagnóstico

Não é um defeito de código neste teste, mas nenhum endpoint pode ser usado
enquanto a API estiver parada e nenhuma consulta será executada sem o worker
geral.

## Sequência recomendada após corrigir a chave

1. Executar `getbalance` sem imprimir o valor do saldo, esperando `status: 1`.
2. Iniciar o worker geral da fila `celery`.
3. Iniciar o worker dedicado da fila `captcha`.
4. Iniciar a API e confirmar `GET /health` com `status: "ok"`.
5. Enviar uma imagem sintética para a fila e confirmar que não retorna
   `ERROR_WRONG_USER_KEY`.
6. Criar um cliente de teste e enviar uma chave sintética pelo endpoint HTTP.
7. Acompanhar o `task_id` até `completed` ou `failed`.
8. Repetir com uma nota real autorizada e conferir o resultado fiscal.

## Limitações

Sem uma chave válida do CaptchaAI, não foi possível confirmar a resolução real
de CAPTCHA. Sem API e workers ativos, também não foi possível repetir o POST
autenticado pela interface HTTP nesta rodada. Redis, migrações, testes locais,
roteamento esperado e classificação de nota inexistente foram verificados.
