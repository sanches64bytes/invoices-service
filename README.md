# Consulta de Notas Fiscais

Serviço de consulta, extração e padronização de dados de documentos fiscais eletrônicos, desenvolvido para atender às necessidades da Dectus.

O objetivo deste serviço é centralizar toda a lógica de consulta de documentos fiscais, abstraindo as particularidades de cada fonte de dados e disponibilizando uma interface unificada, consistente e independente para integração com outros sistemas.

Atualmente, o desenvolvimento está concentrado no módulo de consulta de NFC-e (Nota Fiscal de Consumidor Eletrônica). A arquitetura do projeto foi idealizada para permitir a implementação de novos módulos e tipos de documentos fiscais futuramente.

## Módulo de NFC-e

Os repositórios implementados são os da SEFAZ do Amazonas, em
`repositories/nfces/am`, de São Paulo, em `repositories/nfces/sp`, e do Rio
de Janeiro, em `repositories/nfces/rj`.
A entrada pública é `NFCeRepositoryFactory`, que valida a chave de acesso,
seleciona a UF e retorna o documento normalizado como `ParsedNFe`.

O RJ suporta consulta por chave de acesso e por payload/URL de QR Code. No
caso do QR Code, o payload é usado somente para extrair a chave de acesso; a
consulta segue pelo fluxo normal da chave e abre a página
`resultadoDfeDetalhado.faces`, que contém os dados completos da NFC-e. O
cliente também trata o redirecionamento HTTP para HTTPS utilizado pelo portal
fluminense.

O Amazonas usa o QR Code somente para validar a chave de acesso. A extração
completa é feita em uma nova sessão, pelo fluxo de consulta da chave e pela
página detalhada do portal.

```python
from repositories.nfces import NFCeRepositoryFactory

repository = NFCeRepositoryFactory.for_access_key(access_key)
invoice = repository.collect(access_key, qr_code=qr_code)
```

O cliente renova a sessão em falhas transitórias e não registra chave de
acesso, payload do QR Code, captcha ou corpo das respostas nos logs.

### Proxies

O repositório aceita um ou mais proxies HTTP/HTTPS por consulta. Quando há
mais de um, eles são alternados entre as tentativas de renovação da sessão:

```bash
.venv/bin/python main.py nfce consult --qr-code "URL_OU_PAYLOAD" \
  --proxy http://usuario:senha@proxy-1:8080 \
  --proxy http://proxy-2:8080
```

O cliente usa `trust_env=False`, portanto variáveis `HTTP_PROXY` e
`HTTPS_PROXY` não são aplicadas sem configuração explícita.

## API v1

Inicie a API com:

```bash
uvicorn main:app --reload
```

Rotas disponíveis:

```text
GET  /health
GET  /v1/nfces/capabilities
POST /v1/nfces/consultations
GET  /v1/nfces/consultations/{task_id}
```

Para enfileirar uma consulta:

```bash
curl -X POST http://localhost:8000/v1/nfces/consultations \
  -H 'Content-Type: application/json' \
  -d '{"access_key":"35261114530805000151650010000883681001090185"}'
```

Também é possível enviar somente o QR Code; a chave será extraída antes do
enfileiramento:

```bash
curl -X POST http://localhost:8000/v1/nfces/consultations \
  -H 'Content-Type: application/json' \
  -d '{"qr_code":"PAYLOAD_OU_URL_DO_QR_CODE"}'
```

O POST retorna o `task_id` e o momento de envio. Consulte a rota de polling
até o status ser `SUCCESS` ou `FAILURE`. A resposta de polling inclui o status
da operação, o nível da resposta (`detailed` ou `summary`), quantidade de
tentativas e os horários de envio, início e finalização:

```json
{
  "task_id": "...",
  "status": "SUCCESS",
  "response_status": "completed",
  "response_type": "detailed",
  "attempts": 1,
  "submitted_at": "2026-11-25T20:00:00+00:00",
  "started_at": "2026-11-25T20:00:01+00:00",
  "finished_at": "2026-11-25T20:00:05+00:00",
  "result": {}
}
```

`GET /v1/nfces/capabilities` também informa, por estado, a versão do
documento e o nível de resposta suportado:

```json
{
  "state": "RJ",
  "document_version": "4.00",
  "response_type": "detailed"
}
```

### Schemas e versionamento das respostas

Todas as respostas JSON possuem o campo fixo `schema_version`. A versão atual
é `"1.0"`. Esse valor versiona o contrato da resposta HTTP e é independente da
versão do documento fiscal (`document_version`, atualmente `4.00` para NFC-e).

#### `CapabilitiesResponse`

Retorno de `GET /v1/nfces/capabilities`:

- `schema_version`: versão do contrato da API;
- `modules`: módulos fiscais disponíveis;
- `modules[].states`: UFs suportadas;
- `modules[].state_support`: versão do documento e nível (`summary` ou
  `detailed`) por UF;
- `modules[].access_key` e `modules[].qr_code`: formas de entrada aceitas.

Os itens internos usam estes schemas:

- `ModuleSupport`: identifica o módulo, o documento, as UFs e as formas de
  consulta disponíveis;
- `StateSupport`: identifica a UF, a versão do documento (`document_version`)
  e o nível de retorno (`summary` ou `detailed`);
- `ConsultationError`: contém `type` e `message` para uma falha de consulta.

#### `ConsultationRequest`

Corpo de `POST /v1/nfces/consultations`. Deve conter `access_key`, `qr_code` ou
ambos. O QR Code pode ser o payload bruto ou uma URL pública. Quando ambos são
enviados, a chave precisa corresponder à chave presente no QR Code.

#### `ConsultationQueuedResponse`

Retornada com HTTP `202` quando a tarefa é aceita:

```json
{
  "schema_version": "1.0",
  "task_id": "...",
  "status": "PENDING",
  "state": "SP",
  "status_url": "/v1/nfces/consultations/...",
  "response_status": "queued",
  "response_type": "detailed",
  "attempts": 0,
  "submitted_at": "2026-11-25T20:00:00+00:00"
}
```

#### `ConsultationStatusResponse`

Resposta da rota de polling. O campo bruto `status` pode ser `PENDING`,
`STARTED`, `RETRY`, `SUCCESS` ou `FAILURE`. O campo `response_status` normaliza
esses valores para `queued`, `processing`, `retrying`, `completed` ou `failed`.

Em `SUCCESS`, `result` contém o documento NFC-e normalizado no contrato
`ParsedNFe`. Esse resultado possui campos comuns e pode conter campos
opcionais específicos da SEFAZ estadual. Em `FAILURE`, `error` contém:

```json
{
  "type": "AMCaptchaError",
  "message": "O captcha informado foi rejeitado pela SEFAZ-AM."
}
```

Os campos `result` e `error` são condicionais: `result` aparece em sucesso e
`error` em falha. Durante `PENDING`, `STARTED` ou `RETRY`, ambos podem estar
ausentes. Os campos de horário podem ser `null` antes da respectiva etapa.

#### `HealthResponse`

Retorno de `GET /health`:

```json
{
  "schema_version": "1.0",
  "status": "ok",
  "service": "invoice-service"
}
```

#### Campos da resposta de polling

| Campo | Tipo | Descrição |
| --- | --- | --- |
| `schema_version` | `string` | Versão do schema da resposta |
| `task_id` | `string` | Identificador da tarefa Celery |
| `state` | `string` ou `null` | UF da chave (`AM`, `RJ` ou `SP`) |
| `response_type` | `summary`, `detailed` ou `null` | Nível dos dados fiscais |
| `attempts` | `integer` | Tentativas de extração executadas |
| `submitted_at` | `string` ou `null` | Entrada na fila, em UTC |
| `started_at` | `string` ou `null` | Início da extração, em UTC |
| `finished_at` | `string` ou `null` | Final da extração, em UTC |
| `result` | objeto ou `null` | NFC-e normalizada, somente em sucesso |
| `error` | objeto ou `null` | Tipo e mensagem, somente em falha |

Os schemas completos também ficam disponíveis no OpenAPI em `/docs` e no
JSON em `/openapi.json`.

#### Códigos HTTP

| Rota | Sucesso | Outras respostas |
| --- | --- | --- |
| `GET /health` | `200` | `500` se houver erro não tratado na aplicação |
| `GET /v1/nfces/capabilities` | `200` | `500` se houver erro não tratado na aplicação |
| `POST /v1/nfces/consultations` | `202` | `422` para entrada inválida; `503` se a fila estiver indisponível |
| `GET /v1/nfces/consultations/{task_id}` | `200` | `503` se o backend da fila estiver indisponível |

Uma consulta aceita sempre retorna a tarefa imediatamente. O resultado fiscal
ou a falha da extração não são respostas HTTP diferentes: aparecem no polling
como `response_status=completed` ou `response_status=failed`.

O worker deve ser iniciado separadamente:

```bash
celery -A config.celery.app worker --loglevel=info
```

Cada unidade federativa possui sua própria infraestrutura de disponibilização e consulta de NFC-e, apresentando particularidades na estrutura, apresentação e acesso aos dados fiscais.

Embora existam portais oficiais de consulta pública, não há uma API pública unificada que permita consultar e obter os dados completos das NFC-e de maneira padronizada.

Diante dessa limitação, o módulo utiliza técnicas de extração, interpretação e normalização de dados (Web Scraping) a partir dos portais oficiais das Secretarias da Fazenda (SEFAZ).

### Responsabilidades

- Consultar NFC-e por meio de sua chave de acesso.
- Identificar a unidade federativa responsável pelo documento fiscal.
- Selecionar o repositório correspondente à unidade federativa.
- Extrair e interpretar os dados disponibilizados pelo portal oficial.
- Normalizar os dados de acordo com um modelo padronizado.
- Gerenciar o processamento assíncrono das consultas.
- Disponibilizar os resultados por meio de polling e webhooks.

### Padronização dos dados

Todos os repositórios de consulta devem obrigatoriamente respeitar um contrato de retorno padronizado, independentemente das particularidades dos portais estaduais.

Essa abordagem permite que os sistemas consumidores da API trabalhem com uma estrutura de dados consistente, sem a necessidade de conhecer os detalhes de implementação de cada repositório.

## Fluxo de processamento

As consultas são realizadas de maneira assíncrona, utilizando uma fila de tarefas para desacoplar o recebimento das solicitações do processo de extração dos dados.

1. O cliente envia a chave de acesso do documento fiscal.
2. A API valida a solicitação e identifica a unidade federativa responsável.
3. A consulta é adicionada à fila de processamento.
4. A API retorna imediatamente o identificador único da tarefa.
5. Um worker executa a consulta utilizando o repositório correspondente.
6. Os dados extraídos são interpretados, normalizados e armazenados.
7. O resultado é disponibilizado para consulta.
8. Caso um webhook tenha sido configurado, uma notificação é enviada ao sistema consumidor.

## Disponibilização dos resultados

O serviço disponibilizará dois mecanismos para acompanhamento e obtenção dos resultados das consultas.

### Polling

O cliente poderá consultar periodicamente um endpoint utilizando o identificador da tarefa para acompanhar seu estado de processamento e obter o resultado quando estiver disponível.

### Webhooks

O cliente poderá configurar um endpoint para receber notificações automáticas sobre a conclusão das tarefas, eliminando a necessidade de consultas periódicas à API.

O envio das notificações deverá ser realizado de maneira independente do processamento da consulta, permitindo novas tentativas de entrega em caso de falha.

## Objetivos do projeto

- Centralizar a lógica de consulta de documentos fiscais.
- Reduzir o acoplamento entre os sistemas da Dectus e os portais estaduais.
- Garantir a consistência e a padronização dos dados.
- Permitir o processamento assíncrono e escalável das consultas.
- Facilitar a manutenção e a expansão dos repositórios estaduais.
- Possibilitar a implementação de novos módulos de documentos fiscais.

## Status do projeto

**Em desenvolvimento.**

Atualmente, o projeto está concentrado na implementação do módulo de NFC-e e na construção da infraestrutura de consulta, extração, padronização e processamento assíncrono dos documentos fiscais.
