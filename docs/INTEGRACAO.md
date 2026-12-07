# Guia de integração da API de NFC-e

Este guia é para sistemas que enviam NFC-e ao serviço e consomem o resultado.
Versão do serviço: `v0.1.53`. Versão do schema JSON: `1.0`.
O contrato completo e interativo está em `/openapi.json`, `/docs` e `/redoc`.

## Visão geral

1. O administrador cria um cliente e entrega seu token de autenticação.
2. O integrador consulta as capacidades da instalação para escolher uma forma
   de entrada aceita para a UF.
3. O integrador envia chave de acesso, QR Code ou ambos.
4. A API responde `202 Accepted` com um `task_id` e um `status_url`.
5. O integrador acompanha o `status_url` até `completed` ou `failed`.
6. Opcionalmente, recebe um webhook de conclusão. O polling continua disponível
   para confirmar e recuperar o resultado.

As consultas são assíncronas. O `202` confirma a aceitação da tarefa, não a
existência nem a validade fiscal da nota consultada. A duração depende do
portal estadual, CAPTCHA, rede e tentativas necessárias; não há prazo fixo
de conclusão.

## Endereço, autenticação e preparação

Substitua `https://api.exemplo.com` pelo endereço fornecido pelo operador.
Em ambiente local, a URL usual é `http://localhost:8000`. A API usa JSON.
O operador cria o cliente com:

```bash
uv run python main.py config client create
```

O comando mostra o ID e o token de autenticação uma única vez. Envie o token
em todas as rotas de consulta e listagem:

```http
Authorization: Bearer <TOKEN_DE_AUTENTICACAO>
```

Guarde o token em um gerenciador de segredos; não o inclua em URLs, logs ou
código versionado. O token identifica um cliente. Cada cliente só consegue
consultar suas próprias tarefas. Sem token ou com token inválido, a API
responde `401`; um `task_id` de outro cliente responde `404`. Se o token for
renovado, o anterior deixa de funcionar imediatamente.

## Descobrir as capacidades

`GET /v1/nfces/capabilities` informa as UFs implementadas, se estão
habilitadas e quais entradas aceitam. Não exige autenticação.

```bash
curl --fail-with-body "$API_BASE_URL/v1/nfces/capabilities"
```

No elemento `modules[].state_support[]`, localize a UF da chave e verifique:

| Campo | Como usar |
| --- | --- |
| `enabled` | Deve ser `true` para aceitar novas consultas. |
| `access_key_only` | Aceita somente a chave. |
| `qr_code_only` | Aceita somente o QR Code. |
| `access_key_and_qr_code` | Aceita os dois no mesmo pedido. |
| `response_type` | Nível esperado: `summary` ou `detailed`. |
| `qr_code_status` | Nível obtido diretamente do QR Code, ou `unsupported`. |
| `fallback_response_type` | Nível possível se o detalhamento falhar. |
| `qr_code_validation_only` | O QR Code valida a chave; a extração segue por chave. |
| `qr_code_fallback` | Permite retornar dados do QR Code se o detalhe falhar. |
| `detailed_access_key_only` | O detalhamento exige o fluxo por chave. |

As capacidades refletem a configuração atual da instalação e podem mudar.
Não deduza suporte apenas por uma lista estática de UFs. O campo global
`modules[].access_key` ou `modules[].qr_code` indica suporte do módulo, mas a
decisão para uma UF deve usar os campos de `state_support`.

## Criar uma consulta

`POST /v1/nfces/consultations` exige `Authorization: Bearer` e
`Content-Type: application/json`. Envie pelo menos um destes campos:

| Campo | Tipo | Regra |
| --- | --- | --- |
| `access_key` | `string` | Chave de acesso de 44 dígitos com dígito verificador válido. |
| `qr_code` | `string` | Payload bruto do QR Code ou URL pública que contenha o parâmetro `p`. |

O payload do QR Code deve conter a chave e os campos separados por `|`.
Se ambos forem enviados, as chaves devem corresponder. O serviço extrai e
normaliza a chave do QR Code; a UF deve estar implementada e habilitada.
Confirme em `/capabilities` qual combinação funciona nessa UF. A validação
inicial não verifica todas as combinações estaduais; uma modalidade não
suportada pode ser enfileirada e terminar como `failed`.

Exemplo por chave:

```bash
curl --fail-with-body --request POST \
  "$API_BASE_URL/v1/nfces/consultations" \
  --header "Authorization: Bearer $API_TOKEN" \
  --header 'Content-Type: application/json' \
  --data "{\"access_key\":\"$ACCESS_KEY\"}"
```

Exemplo por QR Code:

```json
{
  "qr_code": "https://portal.exemplo.gov.br/qrcode?p=<PAYLOAD_DO_QR_CODE>"
}
```

Resposta `202` (valores ilustrativos):

```json
{
  "schema_version": "1.0",
  "task_id": "8ec7ab3e-6fd2-4ed1-a40b-4418a63e5517",
  "status": "PENDING",
  "state": "SP",
  "status_url": "/v1/nfces/consultations/8ec7ab3e-6fd2-4ed1-a40b-4418a63e5517",
  "response_status": "queued",
  "response_type": "detailed",
  "attempts": 0,
  "submitted_at": "2026-12-07T12:00:00+00:00"
}
```

Guarde `task_id` associado ao registro de origem. `status_url` é um caminho
relativo: acrescente-o à URL base do serviço. Não reenvie o POST apenas porque
a consulta ainda está em `queued` ou `processing`; cada POST cria uma nova
tarefa. A API não oferece chave de idempotência para criação.

## Acompanhar e interpretar o resultado

`GET /v1/nfces/consultations/{task_id}` exige o mesmo token do cliente que
criou a tarefa:

```bash
curl --fail-with-body \
  --header "Authorization: Bearer $API_TOKEN" \
  "$API_BASE_URL/v1/nfces/consultations/$TASK_ID"
```

| `response_status` | `status` | Ação recomendada |
| --- | --- | --- |
| `queued` | `PENDING` | Continuar aguardando. |
| `processing` | `STARTED` | Continuar aguardando. |
| `retrying` | `RETRY` | Continuar aguardando. |
| `completed` | `SUCCESS` | Ler `result`. |
| `failed` | `FAILURE` | Ler `error` e tratar a falha. |

Use `response_status` para o fluxo de negócio. `attempts` conta tentativas de
extração. `submitted_at`, `started_at` e `finished_at` são horários em UTC;
os dois últimos podem ser `null` enquanto a etapa não ocorreu. `state` e
`response_type` indicam a UF e o nível da resposta.

Exemplo de resposta concluída, com o conteúdo fiscal abreviado para mostrar a
estrutura (campos omitidos continuam definidos no contrato):

```json
{
  "schema_version": "1.0",
  "task_id": "8ec7ab3e-6fd2-4ed1-a40b-4418a63e5517",
  "status": "SUCCESS",
  "state": "SP",
  "response_status": "completed",
  "response_type": "detailed",
  "attempts": 1,
  "submitted_at": "2026-12-07T12:00:00+00:00",
  "started_at": "2026-12-07T12:00:02+00:00",
  "finished_at": "2026-12-07T12:00:15+00:00",
  "result": {
    "identification": {"access_key": "<CHAVE_DE_44_DIGITOS>"},
    "issuer": {},
    "recipient": null,
    "products": [],
    "totals": {},
    "transport": {},
    "payments": [],
    "additional_info": {},
    "avulsa": null,
    "consulted_at": "2026-12-07T12:00:15+00:00"
  },
  "error": null,
  "detail_error": null
}
```

`result` tem os grupos `identification`, `issuer`, `recipient`, `products`,
`totals`, `transport`, `payments`, `additional_info`, `avulsa` e
`consulted_at`. Campos internos variam conforme a informação disponível no
portal estadual. Valores `Decimal` são serializados como strings em JSON;
trate-os como decimais na aplicação consumidora, sem usar ponto flutuante para
cálculos fiscais. Dados resumidos podem ter vários campos ausentes ou `null`.

Uma consulta pode terminar em `completed` com `response_type: "summary"` e
`detail_error`: o detalhamento falhou, mas o QR Code forneceu um resultado
resumido válido. Nesse caso, processe `result` segundo a necessidade do seu
sistema. Em `failed`, `error` informa `type`, `code` e uma mensagem pública;
os detalhes internos do portal não são expostos. Use `error.code` para decisões:
`invoice_not_found` indica que o portal informou que a nota não existe;
`consultation_failed` cobre falhas técnicas, CAPTCHA, entrada recusada e
respostas inconclusivas. Um HTTP `200` do portal estadual não comprova a
existência da nota; o resultado fiscal só é sucesso após a validação do
conteúdo retornado.

Exemplo de erro no polling quando a SEFAZ informa que a nota não existe
(o endpoint de polling ainda responde HTTP `200`):

```json
{
  "status": "FAILURE",
  "response_status": "failed",
  "result": null,
  "error": {
    "type": "InvoiceNotFoundError",
    "code": "invoice_not_found",
    "message": "A NFC-e não foi encontrada na SEFAZ."
  }
}
```

O exemplo mostra apenas os campos decisivos; a resposta real inclui os
demais campos de acompanhamento e `schema_version`.

Faça polling com intervalo progressivo, por exemplo 2, 4, 8 e depois até 15
segundos, e defina um prazo máximo no seu cliente. Se o prazo local acabar,
guarde o `task_id` e consulte novamente mais tarde; isso não cancela a tarefa.
Ao receber falha transitória de rede ou HTTP `5xx`, repita o GET com espera.

### Exemplo completo em Python

O exemplo usa somente a biblioteca padrão. Configure `API_BASE_URL`,
`API_TOKEN` e `ACCESS_KEY` no ambiente antes de executá-lo. Ele acompanha
uma única consulta por até cinco minutos e imprime apenas o estado final;
em uma integração persistente, grave o `task_id` assim que receber o `202`.

```python
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

base = os.environ["API_BASE_URL"].rstrip("/")
token = os.environ["API_TOKEN"]
access_key = os.environ["ACCESS_KEY"]
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
}


def request_json(path, *, method="GET", body=None):
    payload = json.dumps(body).encode() if body is not None else None
    request = Request(base + path, data=payload, headers=headers, method=method)
    with urlopen(request, timeout=20) as response:
        return response.status, json.load(response)


status, accepted = request_json(
    "/v1/nfces/consultations",
    method="POST",
    body={"access_key": access_key},
)
if status != 202:
    raise RuntimeError(f"Resposta inesperada ao criar consulta: HTTP {status}")

print("Tarefa aceita:", accepted["task_id"])
deadline = time.monotonic() + 300
delay = 2
while time.monotonic() < deadline:
    time.sleep(delay)
    try:
        _, consultation = request_json(accepted["status_url"])
    except HTTPError as exc:
        if exc.code < 500:
            raise
        delay = min(delay * 2, 15)
        continue
    except URLError:
        delay = min(delay * 2, 15)
        continue
    state = consultation["response_status"]
    if state == "completed":
        print("Concluída; nível:", consultation["response_type"])
        # Processe consultation["result"] em armazenamento protegido.
        break
    if state == "failed":
        print("Falhou; código:", consultation["error"]["code"])
        break
    delay = min(delay * 2, 15)
else:
    print("Prazo local esgotado; consulte novamente:", accepted["task_id"])
```

O exemplo repete falhas transitórias no GET. Trate `401` e `422` como erros
que exigem correção; não repita o POST sem avaliar se a tarefa foi aceita.

## Listar consultas do cliente

`GET /v1/nfces/consultations` lista apenas tarefas do token autenticado,
da mais recente para a mais antiga. Os filtros opcionais são:

| Parâmetro | Valores |
| --- | --- |
| `limit` | 1 a 100; padrão 20. |
| `state` | Sigla da UF, por exemplo `SP`. |
| `status` | `PENDING`, `STARTED`, `RETRY`, `SUCCESS` ou `FAILURE`. |
| `response_status` | `queued`, `processing`, `retrying`, `completed` ou `failed`. |
| `created_from`, `created_to` | Datas inclusivas em `YYYY-MM-DD`. |
| `cursor` | Valor opaco de `next_cursor` da página anterior. |

```bash
curl --fail-with-body --get \
  --header "Authorization: Bearer $API_TOKEN" \
  --data-urlencode 'state=SP' \
  --data-urlencode 'status=SUCCESS' \
  --data-urlencode 'limit=20' \
  "$API_BASE_URL/v1/nfces/consultations"
```

A resposta contém `schema_version`, `items`, `next_cursor` e `has_more`.
Cada item segue o schema do polling. Enquanto `has_more` for `true`, envie
`next_cursor` sem alterá-lo com os mesmos filtros. O cursor inválido responde
`400`. A listagem pode incluir o resultado fiscal de tarefas concluídas;
proteja-a como dado sensível. Chave e QR Code de entrada não são retornados
como campos próprios da listagem.

## Webhook opcional

O operador configura a URL de destino para um cliente:

```bash
uv run python main.py config client webhook \
  --client-id <ID_DO_CLIENTE> \
  --url "https://integrador.exemplo.com/webhooks/invoices"
```

São aceitas URLs `http://` e `https://`, sem usuário ou senha embutidos.
O comando gera um token de webhook e o mostra uma única vez. Esse token é
separado do token de autenticação da API. Alterar apenas a URL preserva o
token; `--rotate-token` gera outro. O serviço envia um POST JSON ao término
da tarefa com estes headers:

```http
Content-Type: application/json
X-Invoice-Service-Webhook-Token: <TOKEN_DO_WEBHOOK>
X-Invoice-Service-Event: consultation.completed
```

Eventos possíveis: `consultation.completed` e `consultation.failed`. No corpo,
`status` usa `completed` ou `failed` (diferente de `SUCCESS`/`FAILURE` do
polling). Ambos contêm `schema_version`, `event`, `task_id`, `state`,
`response_type`, `attempts` e timestamps. Sucesso inclui `result` e
`detail_error` (que pode ser `null`); falha inclui `error` com `type`, `code`
e `message`.

Exemplo de falha:

```json
{
  "schema_version": "1.0",
  "event": "consultation.failed",
  "task_id": "8ec7ab3e-6fd2-4ed1-a40b-4418a63e5517",
  "status": "failed",
  "state": "SP",
  "response_type": "detailed",
  "attempts": 2,
  "submitted_at": "2026-12-07T12:00:00+00:00",
  "started_at": "2026-12-07T12:00:02+00:00",
  "finished_at": "2026-12-07T12:00:15+00:00",
  "error": {
    "type": "ExampleConsultationError",
    "code": "consultation_failed",
    "message": "A consulta não pôde ser concluída."
  }
}
```

Compare o token do header com o segredo guardado no seu servidor, confira
`X-Invoice-Service-Event` com `event` no corpo e responda com qualquer HTTP
`2xx` após registrar o evento. Use `task_id` para evitar processamento
duplicado. Não use o token de autenticação da API nesse receptor. A entrega
tem timeout de 15 segundos, não segue redirecionamentos e atualmente não
faz retries automáticos. Uma falha de entrega não altera o resultado da
consulta; use polling ou listagem para reconciliação.

## Erros HTTP e recuperação

| Código | Situação | Ação |
| --- | --- | --- |
| `400` | Cursor inválido ou intervalo de datas invertido. | Corrigir os filtros. |
| `401` | Token ausente, inválido ou desativado. | Corrigir credencial/cliente. |
| `404` | Tarefa inexistente ou de outro cliente. | Conferir `task_id` e token. |
| `422` | Corpo, chave, QR Code ou filtros inválidos; UF sem suporte ou desativada. | Corrigir entrada e consultar capacidades. |
| `503` | POST não conseguiu persistir ou publicar a tarefa; `/health` detectou broker indisponível. | Repetir com espera após verificar disponibilidade. |
| `500` | Falha não tratada, inclusive indisponibilidade do banco em rotas de leitura. | Repetir com espera e acionar o operador se persistir. |

Erros de validação seguem o formato HTTP padrão do FastAPI. Um erro de
extração após o `202` aparece no polling como `failed`, geralmente com HTTP
`200` nessa rota. Não interprete HTTP `200` do polling como sucesso fiscal.
Falhas `5xx` podem ser transitórias; `4xx` normalmente exigem correção da
requisição ou da credencial. Como o POST não é idempotente, uma falha de rede
após seu envio pode deixar a aceitação incerta. Se não recebeu `task_id`,
consulte a listagem e seus registros locais antes de criar outra tarefa;
a listagem não fornece uma busca direta pela chave enviada.

## Saúde, versões e cuidados de produção

`GET /health` retorna métricas dos últimos sete dias e verifica conexão com
o broker. `200` com `status: "ok"` indica broker alcançável; `503` com
`status: "degraded"` indica falha nessa verificação. A rota não verifica
se existe worker ativo. Consulte [Deploy](DEPLOY.md) para operação da API,
worker geral, worker de CAPTCHA, Redis e banco.

O campo `schema_version` versiona o formato das respostas. A versão do
software aparece em `/openapi.json` e em [API v1](API.md). Clientes devem
ignorar campos opcionais desconhecidos e tolerar `null` onde o schema permite.
Não exponha em logs o token, a chave fiscal, o QR Code nem o resultado da
consulta. Para detalhes das diferenças estaduais, veja
[status das integrações](NFCE_STATUS.md) e sempre confirme as capacidades
da instalação antes de enviar uma consulta.
