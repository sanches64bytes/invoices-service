# CLI

O CLI é construído com Typer e iniciado pelo `main.py`.

## Ajuda

```bash
.venv/bin/python main.py --help
.venv/bin/python main.py version
.venv/bin/python main.py nfce --help
.venv/bin/python main.py nfce consult --help
.venv/bin/python main.py tui --help
```

O comando `version` exibe a versão do serviço definida no `pyproject.toml`.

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

Na Bahia, consultas feitas somente com a chave exibem um aviso porque o
CAPTCHA do portal pode causar instabilidade e exigir novas tentativas. Quando
disponível, prefira informar também o QR Code.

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
| `--proxy URL` | Proxy HTTP/HTTPS para esta consulta; pode ser repetido e substitui o pool global |
| `--output ARQUIVO` | Salva o JSON em arquivo novo com permissão `0600`, sem escrevê-lo no stdout |

Para salvar o resultado diretamente, sem substituir um arquivo existente:

```bash
.venv/bin/python main.py nfce consult 3526... --output invoice.json
```

Se o arquivo já existir ou não puder ser criado, o comando termina com código
`1` e preserva o arquivo existente.

## Proxies

```bash
.venv/bin/python main.py nfce consult \
  --qr-code "PAYLOAD_OU_URL" \
  --proxy http://usuario:senha@proxy-1:8080 \
  --proxy http://proxy-2:8080
```

Os proxies são validados antes da consulta e alternados entre tentativas de
renovação de sessão. Use aspas quando a URL contiver caracteres especiais.
Sem `--proxy`, as consultas do CLI, TUI e worker usam o pool global: cada nova
consulta começa pelo próximo proxy ativo. Se a lista estiver vazia ou todos
estiverem desativados, a consulta usa conexão direta.

Gerencie o pool persistido pelo CLI ou pela aba **Proxies** do TUI:

```bash
.venv/bin/python main.py config proxy add http://proxy-1:8080
.venv/bin/python main.py config proxy add http://proxy-2:8080
.venv/bin/python main.py config proxy list
.venv/bin/python main.py config proxy edit 1 http://proxy-novo:8080
.venv/bin/python main.py config proxy disable 2
.venv/bin/python main.py config proxy enable 2
.venv/bin/python main.py config proxy delete 2
```

`delete` pede confirmação; `--yes` a dispensa. A listagem oculta credenciais
embutidas na URL. No TUI, a URL é digitada em campo oculto e a edição exige
informar uma URL nova. Evite passar credenciais como argumento de shell em
ambientes que armazenam histórico; restrinja o acesso ao banco, que guarda as
URLs dos proxies para uso pelos workers.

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

Os estados disponíveis são `AC`, `AL`, `AM`, `AP`, `BA`, `CE`, `GO`, `MS`, `PA`,
`PE`, `PR`, `RJ`, `RO`, `RR`, `RS`, `SP` e `TO`. A alteração é persistida no banco
de dados.

## Interface interativa

```bash
.venv/bin/python main.py tui
```

O TUI usa Textual e exige um terminal interativo. Navegue pelas abas com o
mouse ou teclado, use `Tab` para avançar entre campos e botões, `F5` para
atualizar a tabela visível e `Ctrl+Q` para sair. Ele permite consultar NFC-e
por chave ou QR Code, acompanhar tentativas e percorrer o JSON de resultado.
Também permite ver e ativar/desativar integrações estaduais, gerenciar a lista
de proxies e gerenciar clientes: criar, ativar/desativar, configurar ou remover
webhook, renovar token e excluir. Ações que invalidam credenciais ou removem
dados pedem confirmação.
Novos tokens de autenticação ou webhook são exibidos somente após a criação ou
renovação; tokens já configurados nunca são mostrados. Ao editar apenas a URL
do webhook, o token é mantido. A consulta roda em segundo
plano para manter a interface responsiva. Para saída em arquivo, use o comando
`nfce consult`.

## Clientes e webhook

Registre o token que será usado no header `Authorization`:

```bash
.venv/bin/python main.py config client create
```

Configure o webhook do mesmo cliente; o serviço gera o token automaticamente e
o exibe uma única vez:

```bash
.venv/bin/python main.py config client webhook \
  --client-id 1 \
  --url "https://cliente.example/webhooks/invoices"
```

O token de autenticação nunca é enviado ao webhook. O serviço usa o token
separado no header `X-Invoice-Service-Webhook-Token`.

Para editar somente a URL, repita o comando com a nova URL: o token existente
será preservado. Para gerar um novo token de webhook, inclua `--rotate-token`.
A opção legada `--webhook-token` continua disponível para integrações que
precisam fornecer um token próprio.

Comandos adicionais de gerenciamento:

```bash
.venv/bin/python main.py config client list
.venv/bin/python main.py config client show 1
.venv/bin/python main.py config client update 1 --disabled
.venv/bin/python main.py config client rotate-token 1
.venv/bin/python main.py config client clear-webhook 1
.venv/bin/python main.py config client delete 1 --yes
```

`rotate-token` invalida imediatamente o token anterior, gera um novo token
aleatório e exibe o valor bruto somente nessa execução. O token não é
recuperável depois, pois o banco armazena apenas o hash.

No CLI e no TUI, o webhook aceita URL HTTP ou HTTPS sem credenciais embutidas.
Um token é gerado automaticamente ao criar o webhook. Para renovar o token,
marque "Gerar novo token do webhook" na edição. A remoção apaga URL e token
sem alterar o estado ativo/inativo do cliente.
Configurar ou editar o webhook também não altera esse estado.
