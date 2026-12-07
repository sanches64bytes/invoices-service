# Consulta de Notas Fiscais

Serviço de consulta, extração e padronização de dados de documentos fiscais eletrônicos, desenvolvido para atender às necessidades da Dectus.

O objetivo deste serviço é centralizar toda a lógica de consulta de documentos fiscais, abstraindo as particularidades de cada fonte de dados e disponibilizando uma interface unificada, consistente e independente para integração com outros sistemas.

Atualmente, o desenvolvimento está concentrado no módulo de consulta de NFC-e (Nota Fiscal de Consumidor Eletrônica). A arquitetura do projeto foi idealizada para permitir a implementação de novos módulos e tipos de documentos fiscais futuramente.

## Módulo de NFC-e

Há repositórios para AC, AL, AM, AP, BA, CE, GO, MS, PA, PE, PR, RJ, RO, RR,
RS, SP e TO, cada um em `repositories/nfces/<uf>`.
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

O pool global pode ser administrado com `main.py config proxy` ou na aba
**Proxies** do TUI. As consultas começam por proxies ativos diferentes, em
ordem circular, incluindo as consultas feitas pelos workers. `--proxy`
substitui o pool global para uma consulta. Sem proxies ativos, usa-se conexão
direta.

## Documentação

- [Guia de integração da API](docs/INTEGRACAO.md)
- [API v1, endpoints e schemas](docs/API.md)
- [Arquitetura](docs/ARCHITECTURE.md)
- [Módulos fiscais](docs/MODULES.md)
- [CLI](docs/CLI.md)
- [Deploy e infraestrutura](docs/DEPLOY.md)

Para abrir a interface interativa no terminal, execute
`.venv/bin/python main.py tui`.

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
- Disponibilizar os resultados por meio de polling.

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
6. Os dados extraídos são interpretados, normalizados e publicados no backend de resultados.
7. O resultado é disponibilizado para consulta.

## Disponibilização dos resultados

O serviço disponibiliza polling para acompanhamento e obtenção dos resultados.

### Polling

O cliente poderá consultar periodicamente um endpoint utilizando o identificador da tarefa para acompanhar seu estado de processamento e obter o resultado quando estiver disponível.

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
