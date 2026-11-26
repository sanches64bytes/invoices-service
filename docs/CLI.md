# CLI

O CLI é construído com Typer e iniciado pelo `main.py`.

## Ajuda

```bash
.venv/bin/python main.py --help
.venv/bin/python main.py nfce --help
.venv/bin/python main.py nfce consult --help
```

## Consulta por chave

```bash
.venv/bin/python main.py nfce consult \
  35261114530805000151650010000883681001090185
```

O resultado é impresso como JSON formatado. O processo termina com código `0`
em caso de sucesso e `1` quando a validação ou consulta falha.

Durante a consulta, o CLI mostra o estado, o início, cada tentativa e a
conclusão no `stderr`. O JSON continua sendo emitido exclusivamente no
`stdout`, permitindo redirecioná-lo sem misturar mensagens de progresso:

```bash
.venv/bin/python main.py nfce consult 3526... > invoice.json
```

## Consulta por QR Code

Aceita payload bruto ou URL pública:

```bash
.venv/bin/python main.py nfce consult \
  --qr-code "https://www.nfce.fazenda.sp.gov.br/qrcode?p=..."
```

Quando a chave também é informada, os dois valores precisam corresponder:

```bash
.venv/bin/python main.py nfce consult \
  35261114530805000151650010000883681001090185 \
  --qr-code "PAYLOAD_OU_URL"
```

## Opções

| Opção | Descrição |
| --- | --- |
| argumento `ACCESS_KEY` | Chave de acesso com 44 dígitos |
| `--qr-code` | Payload ou URL do QR Code |
| `--fallback` | Habilita o modo de fallback definido pelo repositório |
| `--compact` | Imprime o JSON em uma única linha |
| `--proxy URL` | Proxy HTTP/HTTPS; pode ser repetido |

## Proxies

```bash
.venv/bin/python main.py nfce consult \
  --qr-code "PAYLOAD_OU_URL" \
  --proxy http://usuario:senha@proxy-1:8080 \
  --proxy http://proxy-2:8080
```

Os proxies são validados antes da consulta e alternados entre tentativas de
renovação de sessão. Use aspas quando a URL contiver caracteres especiais.

## Saída e erros

Por padrão, a saída usa indentação JSON. Com `--compact`, ela é adequada para
pipes e ferramentas de automação:

```bash
.venv/bin/python main.py nfce consult --compact 35... > invoice.json
```

Falhas são emitidas no stderr no formato `TipoDaExcecao: mensagem`. O CLI não
inicia Redis, API ou Celery automaticamente; ele executa a consulta de forma
síncrona.

## Integrações estaduais

As configurações ficam na tabela `settings` e podem ser alteradas pelo CLI:

```bash
.venv/bin/python main.py config state list
.venv/bin/python main.py config state enable SP
.venv/bin/python main.py config state disable AP
```

Os estados disponíveis são `BA`, `CE`, `AC`, `AL`, `AM`, `AP`, `GO`, `MS`, `PA`, `PE`, `PR`, `RJ` e `SP`. A
alteração é persistida no banco de dados.

## Clientes e webhook

Registre o token que será usado no header `Authorization`:

```bash
.venv/bin/python main.py config client create
```

Configure o webhook do mesmo cliente com um segundo token:

```bash
.venv/bin/python main.py config client webhook \
  --client-id 1 \
  --url "https://cliente.example/webhooks/invoices" \
  --webhook-token "TOKEN_DO_WEBHOOK"
```

O token de autenticação nunca é enviado ao webhook. O serviço usa o token
separado no header `X-Invoice-Service-Webhook-Token`.

Comandos adicionais de gerenciamento:

```bash
.venv/bin/python main.py config client list
.venv/bin/python main.py config client show 1
.venv/bin/python main.py config client update 1 --disabled
.venv/bin/python main.py config client rotate-token 1
.venv/bin/python main.py config client delete 1 --yes
```

`rotate-token` invalida imediatamente o token anterior, gera um novo token
aleatório e exibe o valor bruto somente nessa execução. O token não é
recuperável depois, pois o banco armazena apenas o hash.
