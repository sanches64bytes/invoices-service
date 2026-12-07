# API v1

Documentação da API HTTP para consulta assíncrona de NFC-e. A versão do
serviço é `v0.1.53`.

Os workers usam o pool global de proxies configurado em `config proxy` ou no
TUI. Cada consulta começa pelo próximo proxy ativo; sem proxies ativos, usa
conexão direta. Isso não altera o contrato HTTP.

## Execução

```bash
uvicorn main:app --reload
```

Documentação interativa:

- `/docs`: Swagger UI;
- `/redoc`: ReDoc;
- `/openapi.json`: contrato OpenAPI.

## Endpoints

| Método | Rota | Finalidade |
| --- | --- | --- |
| `GET` | `/health` | Verificar a saúde da API |
| `GET` | `/v1/nfces/capabilities` | Consultar módulos, UFs e versões suportadas |
| `POST` | `/v1/nfces/consultations` | Enfileirar uma consulta |
| `GET` | `/v1/nfces/consultations` | Listar tarefas do cliente com filtros e cursor |
| `GET` | `/v1/nfces/consultations/{task_id}` | Consultar o status por polling |

### `GET /v1/nfces/consultations`

Lista somente as tarefas pertencentes ao cliente autenticado, ordenadas por
data de criação decrescente. O cursor retornado em `next_cursor` é opaco e
deve ser enviado sem alteração na próxima requisição.

Parâmetros opcionais:

- `limit`: quantidade por página, de 1 a 100; padrão `20`;
- `cursor`: cursor da próxima página;
- `state`: UF, como `SP`, `RJ` ou `TO`;
- `status`: `PENDING`, `STARTED`, `RETRY`, `SUCCESS` ou `FAILURE`;
- `response_status`: `queued`, `processing`, `retrying`, `completed` ou
  `failed`;
- `created_from` e `created_to`: intervalo inclusivo no formato `YYYY-MM-DD`.

Exemplo:

```text
GET /v1/nfces/consultations?limit=20&state=SP&status=SUCCESS
```

Resposta:

```json
{
  "schema_version": "1.0",
  "items": [],
  "next_cursor": "eyJjcmVhdGVkX2F0Ijoi...",
  "has_more": true
}
```

Os itens possuem os mesmos campos da resposta de polling. O resultado fiscal
pode estar presente em tarefas concluídas com sucesso; dados de chave e QR
Code não são expostos na listagem.

### `GET /health`

Além do status de disponibilidade, retorna métricas das consultas finalizadas
nos últimos sete dias. Consultas pendentes ou em processamento não entram na
taxa de sucesso.

A rota verifica a conexão com o broker da fila com timeout de um segundo.
Retorna HTTP `503` e `status: "degraded"` se essa conexão falhar; com o broker
acessível, retorna HTTP `200` e `status: "ok"`. Essa verificação não confirma
que um worker está ativo. Se o banco estiver indisponível, a rota pode retornar
HTTP `500`.

O worker repete a tarefa após falhas transitórias de persistência e pode
receber novamente uma tarefa se o processo for perdido. Se a extração terminou
e falhou apenas a gravação, o retry reutiliza o resultado já extraído. Uma
consulta já concluída também é reutilizada sem nova extração. O polling
continua lendo o estado persistido; enquanto o banco estiver indisponível,
pode retornar erro.

- `success_rate`: percentual geral de consultas concluídas com sucesso;
- `failing_states`: UFs que tiveram ao menos uma falha no período;
- `states`: totais e taxa por UF;
- `last_7_days`: série diária pronta para gráficos, incluindo dias sem
  consultas.

## Autenticação e propriedade

As rotas de envio e polling exigem:

```http
Authorization: Bearer SEU_TOKEN_DE_AUTENTICACAO
```

O token identifica o cliente. O polling só retorna uma tarefa quando o token
pertence ao mesmo cliente que a criou. Tarefas de outro cliente respondem como
não encontradas, assim como tarefas sem registro persistido. Tokens inválidos
ou ausentes retornam `401`.

Tokens são gerados pelo CLI com entropia criptograficamente segura e o valor
bruto é exibido apenas uma vez. O banco armazena somente o hash do token.

## Versionamento dos schemas

Todas as respostas JSON possuem o campo fixo `schema_version`. A versão atual
é `"1.0"`. Essa versão é do contrato da resposta HTTP e não deve ser
confundida com `document_version`, que representa a versão do documento fiscal
estadual, atualmente `4.00` para NFC-e.

## Schemas

### `CapabilitiesResponse`

Resposta de `GET /v1/nfces/capabilities`.

- `schema_version`: versão do contrato da API;
- `modules`: módulos fiscais disponíveis;
- `modules[].states`: UFs suportadas;
- `modules[].state_support`: versão do documento e nível de resposta por UF;
- `modules[].access_key` e `modules[].qr_code`: formas de entrada aceitas.

As UFs listadas refletem a tabela persistida `settings`. Quando uma UF está
desabilitada, ela aparece com `enabled: false` e suas chaves são rejeitadas
antes de serem enfileiradas.

Schemas internos:

- `ModuleSupport`: módulo, documento, UFs e formas de consulta;
- `StateSupport`: UF, status, versão do documento, nível de resposta, formas
  de entrada, uso do QR Code e tipo de fallback disponível;
- `ConsultationError`: `type`, `code` e `message` de uma falha. O código
  estável é `invoice_not_found` quando a SEFAZ informa que a nota não existe,
  ou `consultation_failed` para outras falhas.

Exemplo:

```json
{
  "schema_version": "1.0",
  "modules": [
    {
      "module": "nfce",
      "document": "NFC-e",
      "states": ["AC", "AL", "AM", "AP", "BA", "CE", "GO", "MS", "PA", "PE", "PR", "RJ", "RO", "RR", "RS", "SP", "TO"],
      "state_support": [
        {
          "state": "RJ",
          "enabled": true,
          "document_version": "4.00",
          "response_type": "detailed",
          "access_key_only": true,
          "qr_code_only": true,
          "access_key_and_qr_code": true,
          "qr_code_status": "summary",
          "fallback_response_type": "summary",
          "qr_code_validation_only": true,
          "qr_code_fallback": true,
          "detailed_access_key_only": true
        }
      ],
      "access_key": true,
      "qr_code": true
    }
  ]
}
```

### `ConsultationRequest`

Corpo de `POST /v1/nfces/consultations`. Deve conter `access_key`, `qr_code` ou
ambos.

- `access_key`: chave de acesso com 44 dígitos;
- `qr_code`: payload bruto ou URL pública do QR Code.

Quando ambos são enviados, a chave deve corresponder à chave extraída do QR
Code. Quando apenas o QR Code é enviado, a chave é extraída automaticamente.
A chave também precisa pertencer a uma UF atualmente suportada e habilitada.

Exemplos:

```json
{
  "access_key": "35261114530805000151650010000883681001090185"
}
```

```json
{
  "qr_code": "PAYLOAD_OU_URL_DO_QR_CODE"
}
```

### `ConsultationQueuedResponse`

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

### `ConsultationStatusResponse`

Resposta da rota de polling. O campo bruto `status` pode ser:

| `status` | `response_status` | Significado |
| --- | --- | --- |
| `PENDING` | `queued` | Tarefa aguardando worker |
| `STARTED` | `processing` | Extração em andamento |
| `RETRY` | `retrying` | Tentativa adicional em andamento |
| `SUCCESS` | `completed` | Consulta concluída |
| `FAILURE` | `failed` | Consulta encerrada com erro |

Em `SUCCESS`, `result` contém o documento NFC-e normalizado no contrato
`ParsedNFe`. Ele possui campos comuns e pode conter campos opcionais da UF.
Quando `response_type` for `summary`, a consulta detalhada falhou depois que
o QR Code retornou dados resumidos; nesse caso, `detail_error` informa o tipo
da falha da etapa detalhada com mensagem genérica, e `error` permanece ausente.

### Variações entre estados

Os portais de AM, RJ e SP não fornecem necessariamente os mesmos campos. O
resultado segue um modelo comum para os dados compartilhados, mas pode conter
campos opcionais ou específicos do estado consultado.

- Campos compartilhados, como chave, emitente, produtos, totais e pagamentos,
  são normalizados para a mesma estrutura.
- Campos que possuem o mesmo significado, mas aparecem com nomes ou formatos
  diferentes, são adaptados pelo parser estadual.
- Campos exclusivos de uma UF aparecem somente quando aquela fonte os
  disponibiliza, dentro da área correspondente do `result`.
- A ausência de um campo específico em outra UF é esperada e não representa
  falha da API; o valor pode ser `null` ou o campo pode não ser retornado.

Por exemplo, um detalhe fiscal ou evento exposto apenas pelo portal do RJ pode
estar presente em `result` para uma NFC-e do RJ e ausente em uma NFC-e de AM ou
SP. O envelope da resposta, incluindo `schema_version`, `state`, status e
timestamps, permanece estável.

Novos campos opcionais e compatíveis não exigem mudança do envelope. Alterações
incompatíveis em tipo, significado ou obrigatoriedade devem gerar uma nova
versão de `schema_version`.

## Webhook

O webhook é opcional e configurado por cliente no CLI. Eventos são enviados
somente quando a consulta termina: `consultation.completed` ou
`consultation.failed`.
O destino pode usar HTTP ou HTTPS e não pode conter credenciais na URL.

Headers enviados:

```http
Content-Type: application/json
X-Invoice-Service-Webhook-Token: TOKEN_DO_WEBHOOK
X-Invoice-Service-Event: consultation.completed
```

O payload possui `schema_version`, `event`, `task_id`, `status`, `state`,
`response_type`, `attempts`, timestamps e `result` em caso de sucesso. Em caso
de falha, `result` é substituído por `error`, contendo `type` e `message`.

O serviço considera o webhook entregue com resposta HTTP `2xx`. Falhas de
entrega são registradas sem alterar o resultado da tarefa.

Em `FAILURE`, `error` contém tipo, código estável e mensagem da falha. A
consulta pode ter sido aceita com HTTP `202` e respondido no portal sem erro
de transporte, mas terminar em `FAILURE` porque a nota não existe. O GET de
polling continua retornando HTTP `200` nesse caso:

```json
{
  "schema_version": "1.0",
  "task_id": "...",
  "status": "FAILURE",
  "state": "AM",
  "response_status": "failed",
  "response_type": "detailed",
  "attempts": 3,
  "error": {
    "type": "AMCaptchaError",
    "code": "consultation_failed",
    "message": "A consulta não pôde ser concluída."
  }
}
```

`result` aparece em sucesso e `error` aparece em falha. Durante `PENDING`,
`STARTED` ou `RETRY`, ambos podem estar ausentes. Os horários podem ser `null`
antes da respectiva etapa.

Campos de acompanhamento:

| Campo | Tipo | Descrição |
| --- | --- | --- |
| `schema_version` | `string` | Versão do schema da resposta |
| `task_id` | `string` | Identificador da tarefa Celery |
| `state` | `string` ou `null` | UF da chave consultada |
| `response_type` | `summary`, `detailed` ou `null` | Nível dos dados fiscais |
| `attempts` | `integer` | Tentativas de extração executadas |
| `submitted_at` | `string` ou `null` | Entrada na fila, em UTC |
| `started_at` | `string` ou `null` | Início da extração, em UTC |
| `finished_at` | `string` ou `null` | Final da extração, em UTC |
| `result` | objeto ou `null` | NFC-e normalizada, somente em sucesso |
| `error` | objeto ou `null` | Tipo e mensagem, somente em falha |

### `HealthResponse`

Resposta de `GET /health`:

```json
{
  "schema_version": "1.0",
  "status": "ok",
  "service": "invoice-service",
  "generated_at": "2026-11-27T18:28:24+00:00",
  "period_days": 7,
  "total_consultations": 28,
  "successful_consultations": 10,
  "failed_consultations": 18,
  "success_rate": 35.71,
  "failing_states": ["AL", "BA"],
  "states": [
    {
      "state": "AL",
      "total": 5,
      "successful": 0,
      "failed": 5,
      "success_rate": 0.0
    }
  ],
  "last_7_days": [
    {
      "date": "2026-11-27",
      "total": 7,
      "successful": 4,
      "failed": 3,
      "success_rate": 57.14
    }
  ]
}
```

Quando não houver consultas em um estado ou dia, a taxa correspondente será
`null`. Consultas pendentes e em processamento não são contabilizadas.

## Códigos HTTP

| Rota | Sucesso | Outras respostas |
| --- | --- | --- |
| `GET /health` | `200` | `503` se o broker estiver indisponível; `500` se houver erro no banco ou outra falha não tratada |
| `GET /v1/nfces/capabilities` | `200` | `500` se houver erro não tratado |
| `POST /v1/nfces/consultations` | `202` | `422` para entrada inválida; `503` se o registro ou a fila estiver indisponível |
| `GET /v1/nfces/consultations/{task_id}` | `200` | `503` se o backend da fila estiver indisponível |

Uma consulta aceita sempre retorna a tarefa imediatamente. O resultado fiscal
ou a falha da extração aparecem no polling como `completed` ou `failed`; não
criam uma resposta HTTP adicional.
