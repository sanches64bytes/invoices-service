# Deploy e operação

## Requisitos

- Python `3.14` ou superior;
- Redis acessível pelo processo da API e pelos workers;
- dependências do sistema do Tesseract OCR para os fluxos que usam captcha;
- conectividade HTTPS com os portais das SEFAZ;
- proxy explícito, caso a rede de execução exija um.

## Instalação local

```bash
uv sync
cp .env.example .env
```

Edite `.env` para apontar o Redis correto. As configurações usam o prefixo
`CELERY__` por causa de `env_nested_delimiter="__"`.

## Processos necessários

A API e o worker são processos separados.

### API

```bash
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

### Worker Celery

```bash
.venv/bin/celery -A main.celery_app worker --loglevel=info
```

Também é possível usar diretamente:

```bash
.venv/bin/celery -A config.celery.app worker --loglevel=info
```

### Worker de CAPTCHA

As soluções do CaptchaAI usam uma fila separada para limitar a concorrência.
Inicie um worker dedicado com pool de threads e o mesmo limite configurado em
`CAPTCHAAI_MAX_CONCURRENT`:

```bash
CAPTCHAAI_MAX_CONCURRENT=2 .venv/bin/celery -A config.celery.app worker \
  -Q captcha --pool=threads --concurrency=2 --loglevel=info
```

O valor de `--concurrency` deve ser igual ao de `CAPTCHAAI_MAX_CONCURRENT`.
Não misture a fila `captcha` com a fila geral do worker de consultas.

As consultas usam confirmação tardia na fila. Se um processo worker se perder,
o broker pode reenviar a tarefa. Falhas transitórias do banco são repetidas com
espera progressiva; mantenha o worker de consultas ativo durante a recuperação
do banco. Quando o banco falha ao gravar uma consulta já extraída, o resultado
normalizado é transportado na mensagem de retry para evitar nova consulta ao
portal. Proteja o Redis, que também armazena os argumentos e resultados das
tarefas.

Após alterar código de `services`, `config` ou `repositories`, reinicie os
workers. Workers antigos mantêm o código carregado em memória.

## Redis

O Redis atua como broker e backend:

```dotenv
CELERY__BROKER_URL=redis://localhost:6379/0
CELERY__RESULT_BACKEND=redis://localhost:6379/0
```

Teste a disponibilidade antes de iniciar a API:

```bash
redis-cli ping
```

O resultado esperado é `PONG`.

## Configuração de ambiente

Variáveis suportadas:

| Variável | Padrão | Uso |
| --- | --- | --- |
| `CELERY__BROKER_URL` | `redis://localhost:6379/0` | Fila de tarefas |
| `CELERY__RESULT_BACKEND` | `redis://localhost:6379/0` | Resultados das tarefas |
| `CAPTCHAAI_API_KEY` | vazio | Chave do provedor de CAPTCHA |
| `CAPTCHAAI_MAX_CONCURRENT` | `2` | Soluções simultâneas do CaptchaAI |
| `DEBUG` | `true` | Configuração de debug da aplicação |
| `TIMEZONE` | `America/Sao_Paulo` | Fuso da configuração do Celery |
| `ENV_FILE` | `.env` | Arquivo alternativo de configuração |
| `DATABASE_URL` | `sqlite:///./data/invoice-service.db` | URL do banco SQLAlchemy |
As integrações estaduais não são controladas por variáveis de ambiente. O
estado ativo fica persistido na tabela `settings` e pode ser alterado pelo
CLI:

```bash
python main.py config state list
python main.py config state enable BA
python main.py config state disable AP
```

Não versione `.env`. Use `.env.example` como referência.

O banco padrão é SQLite e as migrations são aplicadas automaticamente na
inicialização da API ou do worker. Para PostgreSQL, configure:

```dotenv
DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/invoice_service
```

O Alembic carrega `sqlalchemy.url` diretamente de `DATABASE_URL`, que é lido
do `.env`; não é necessário editar a URL no `alembic.ini`.

Os registros persistem o controle da consulta, status, tentativas, timestamps,
resultado e erro. Proteja o banco e suas credenciais.
O banco também guarda as URLs dos proxies cadastrados pelo CLI ou TUI,
inclusive eventuais credenciais de autenticação. A rotação é compartilhada
entre os workers por um contador persistido na tabela `settings`.

## Migrations

O schema é controlado pelo Alembic. Para aplicar migrations pendentes:

```bash
.venv/bin/alembic upgrade head
```

Para criar uma nova migration após alterar os modelos:

```bash
.venv/bin/alembic revision --autogenerate -m "descricao da alteracao"
```

Revise o arquivo gerado antes de aplicá-lo. A API executa `upgrade head` na
inicialização e o worker garante o mesmo antes de processar uma tarefa.

O portal legado da SEFAZ-AP atualmente apresenta uma cadeia de certificado TLS
incompleta para clientes HTTP. Por isso, o cliente AP possui uma exceção local
de verificação TLS (`verify=False`). Essa exceção não é aplicada aos demais
estados; o ideal é removê-la quando o certificado do portal for corrigido.

## Verificação após deploy

```bash
curl http://localhost:8000/health
curl http://localhost:8000/v1/nfces/capabilities
```

Depois, envie uma consulta de teste e acompanhe o `task_id` pelo endpoint de
polling descrito em [API](API.md).

`GET /health` retorna HTTP `503` com `status: "degraded"` quando não consegue
se conectar ao broker. A rota não verifica se há workers ativos; monitore os
workers separadamente.

## Produção

Esta base ainda não contém Dockerfile, compose, manifests Kubernetes,
supervisor ou unidade systemd. Em produção, mantenha API e workers como
processos independentes, configure Redis com autenticação/TLS quando
necessário, limite logs sensíveis e use um supervisor para reinício e
monitoramento.
