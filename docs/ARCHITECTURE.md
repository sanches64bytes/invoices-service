# Arquitetura

## Objetivo

O serviço consulta NFC-e nos portais estaduais, normaliza os dados e oferece
duas interfaces independentes: uma API HTTP assíncrona e um CLI local. As
interfaces reutilizam o mesmo caso de uso em `services/nfce.py`.

## Camadas

```text
main.py
├── api/                  HTTP/FastAPI
│   └── v1/nfce/          rotas, schemas e dependências
├── cli/                  Typer, comandos e TUI local
├── services/             casos de uso e tarefas Celery
├── repositories/         integrações externas por UF
│   └── nfces/
│       └── <UF>/        cliente, parser e erros de cada estado
├── persistence/          SQLAlchemy, modelos e repositório de consultas
└── config/               Settings e configuração da fila
```

### `main.py`

É o ponto de entrada único do projeto:

- `main:app`: aplicação FastAPI para o Uvicorn;
- `main.celery_app`: alias compatível para iniciar o worker;
- `python main.py`: inicializa o CLI Typer.

### `api/`

A camada HTTP não consulta a SEFAZ diretamente. Ela valida a entrada,
enfileira a tarefa e disponibiliza polling. A versão atual é montada em
`api/v1`, com schemas Pydantic separados das rotas.

### `cli/`

O CLI chama os mesmos serviços usados pela API, sem duplicar regras de
normalização ou seleção de estado. Isso permite trocar a interface sem
alterar os repositórios.

O comando `tui` usa Textual para navegação em tela cheia. A consulta roda em
uma worker thread e usa os mesmos serviços e a mesma persistência dos comandos
Typer. O gerenciador de clientes reutiliza as funções de `persistence.clients`
e mostra novos tokens de autenticação ou webhook somente na criação ou
renovação.

### `services/`

`services/nfce.py` contém o caso de uso síncrono:

1. normaliza chave e QR Code;
2. valida correspondência entre chave e QR Code;
3. seleciona o repositório pela UF da chave;
4. retorna o documento normalizado.

`services/tasks.py` adapta esse caso de uso para o Celery e registra
tentativas, estado e timestamps.

### `repositories/`

Cada UF implementa o mesmo contrato `NFCeRepository.collect`. A fábrica
`NFCeRepositoryFactory` usa os dois primeiros dígitos da chave:

| Prefixo | UF | Repositório |
| --- | --- | --- |
| `29` | BA | `repositories/nfces/ba` |
| `23` | CE | `repositories/nfces/ce` |
| `12` | AC | `repositories/nfces/ac` |
| `27` | AL | `repositories/nfces/al` |
| `16` | AP | `repositories/nfces/ap` |
| `13` | AM | `repositories/nfces/am` |
| `52` | GO | `repositories/nfces/go` |
| `50` | MS | `repositories/nfces/ms` |
| `15` | PA | `repositories/nfces/pa` |
| `26` | PE | `repositories/nfces/pe` |
| `41` | PR | `repositories/nfces/pr` |
| `11` | RO | `repositories/nfces/ro` |
| `14` | RR | `repositories/nfces/rr` |
| `43` | RS | `repositories/nfces/rs` |
| `17` | TO | `repositories/nfces/to` |
| `33` | RJ | `repositories/nfces/rj` |
| `35` | SP | `repositories/nfces/sp` |

Cada integração separa cliente HTTP, parser e erros próprios. O resultado é
convertido para `ParsedNFe`, mantendo um contrato comum para os consumidores.

### Dependências e direção

As dependências devem apontar para dentro:

```text
api ─┐
cli ─┼──> services ───> repositories
     └──> config
```

Os repositórios não conhecem FastAPI, Typer ou Celery. Essa regra permite
reutilizá-los em outras interfaces e facilita testes isolados.

## Fluxo assíncrono

```text
Cliente
  │ POST /consultations
  ▼
API valida e publica tarefa no Redis
  ▼
Celery worker executa services.tasks.consult_nfce
  ▼
NFCeQuery → fábrica → repositório da UF → parser → ParsedNFe
  ▼
Redis guarda resultado
  ▲
Cliente consulta GET /consultations/{task_id}
```

O Redis é usado como broker e backend de resultados. O SQLAlchemy persiste o
controle das consultas e permite trocar SQLite por PostgreSQL usando apenas
`DATABASE_URL`. O polling usa o registro persistido como fonte de verdade e
não consulta tarefas sem vínculo com o cliente autenticado.

Se a publicação no broker falhar, o registro já criado é marcado como falha e
a API retorna HTTP `503`. O worker registra falhas de validação ocorridas
depois do enfileiramento, inclusive se a UF for desativada nesse intervalo.

As flags de estado são persistidas na tabela `settings`. Por exemplo, o
registro `nfce.ap.enabled` marca o Amapá como `enabled: false` nas capacidades
e rejeita chaves com prefixo `16` antes do enfileiramento, sem remover o
módulo do código.

As alterações do schema são controladas por Alembic em `migrations/`. A camada
`persistence` aplica `upgrade head` na inicialização e não usa mais
`Base.metadata.create_all()` como mecanismo de evolução do banco.

## Regras de integração

- QR Code é validado antes da consulta detalhada quando o estado suporta esse
  fluxo;
- em SP, o QR Code tem prioridade e evita o fluxo de captcha por chave;
- em AM e RJ, o QR Code valida a chave e a extração detalhada segue o fluxo
  específico do estado;
- na BA, o QR Code consulta diretamente o portal legado sem captcha; sem QR
  Code, a chave usa o formulário WebForms com anti-robô e as abas detalhadas;
- no CE, o QR Code valida a chave pelo endpoint `qrcodev2`; a resposta final
  detalhada usa a consulta completa JSF com captcha e `ViewState`;
- em GO, somente o QR Code é aceito; ele abre o DANFE e o render detalhado,
  enquanto a consulta manual pela chave usa Turnstile e não é automatizada;
- em MS, somente o QR Code é aceito; ele retorna a DANFE resumida, enquanto a
  consulta manual pela chave usa reCAPTCHA v2 e não é automatizada;
- em PA, somente o QR Code é aceito; ele retorna a DANFE resumida, enquanto a
  consulta manual pela chave usa Turnstile e não é automatizada;
- em PE, somente o QR Code é aceito; ele retorna XML `nfeProc` detalhado,
  enquanto a consulta manual pela chave usa reCAPTCHA e não é automatizada;
- em RJ, os formulários de QR Code e de chave preenchem o token de reCAPTCHA
  v2 quando o CaptchaAI está configurado e a página publica uma `sitekey`;
- em TO, a consulta por QR Code preenche o token de reCAPTCHA disponível na
  página antes de chamar a API JSON, quando o CaptchaAI está configurado;
- em PR, o QR Code retorna a DANFE resumida e tem prioridade; a consulta pela
  chave usa sessão, CAPTCHA de imagem e OCR;
- proxies são configurados por consulta e não são lidos implicitamente do
  ambiente pelo cliente HTTP;
- chaves, QR Codes, captchas e corpos HTML não são registrados nos logs.
