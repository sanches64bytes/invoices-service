# Módulos fiscais

## NFC-e

O módulo atual é `nfce`. Ele fornece consulta, extração e normalização de
Nota Fiscal de Consumidor Eletrônica.

### Goiás

O portal de Goiás (`nfeweb.sefaz.go.gov.br`) permite obter o conteúdo
detalhado diretamente pelo QR Code. A consulta manual pela chave em
`consulta-completa` é protegida por Cloudflare Turnstile e não é usada pelo
módulo. Portanto, Goiás aceita somente QR Code. O QR Code abre o DANFE e o
render detalhado do portal, retornando uma resposta detalhada sem fallback
resumido.

### Estados suportados

| UF | Prefixo da chave | Entrada | Resposta | Estratégia |
| --- | --- | --- | --- | --- |
| BA | `29` | chave e QR Code | detalhada | Portal WebForms legado; QR Code evita captcha; chave usa anti-robô |
| CE | `23` | chave e QR Code | detalhada | Portal JSF; QR valida a chave; consulta completa usa captcha |
| AC | `12` | — | — | Desativado; o portal atual usa hCaptcha e requer solução alternativa |
| AL | `27` | chave | resumida | Consulta HTML direta por chave; o portal pode rejeitar o fluxo por QR Code |
| AM | `13` | chave e QR Code | detalhada | QR valida a chave; consulta detalhada usa chave e captcha |
| AP | `16` | chave | detalhada | Portal SATE, com captcha de imagem e certificado TLS incompleto |
| RJ | `33` | chave e QR Code | detalhada | QR valida a chave; consulta detalhada usa fluxo normal pela chave |
| SP | `35` | chave e QR Code | detalhada | QR tem prioridade; sem QR usa chave e captcha |
| GO | `52` | somente QR Code | detalhada | QR abre o DANFE e o render detalhado; chave manual usa Turnstile |
| MS | `50` | somente QR Code | resumida | QR retorna a DANFE resumida; chave manual usa reCAPTCHA |
| PA | `15` | somente QR Code | resumida | QR retorna a DANFE resumida; chave manual usa Turnstile |
| PE | `26` | somente QR Code | detalhada | QR retorna XML nfeProc completo; chave manual usa reCAPTCHA |
| PR | `41` | chave e QR Code | resumida | QR retorna DANFE resumida; chave usa CAPTCHA de imagem |
| RO | `11` | chave e QR Code | detalhada | Portal público SEFIN-RO; CAPTCHA de imagem, OCR e consulta detalhada |
| RR | `14` | chave e QR Code | detalhada | Portal GeneXus; QR direto e chave com CAPTCHA de imagem |
| RS | `43` | chave e QR Code | detalhada | Chave usa portal legado detalhado; QR usa endpoint SVRS resumido |
| TO | `17` | somente QR Code | detalhada | Endpoint JSON da SEFAZ-TO; retorna XML completo; chave isolada exige reCAPTCHA |

As capacidades publicadas pela API são a fonte operacional para verificar
suporte disponível:

```bash
curl http://localhost:8000/v1/nfces/capabilities
```

O Acre permanece implementado, mas fica desativado enquanto o portal atual
exige uma solução alternativa para o hCaptcha. O AP permanece implementado,
mas fica desativado por padrão enquanto a
integração é estabilizada. O status fica em `settings` no registro
`nfce.ac.enabled` ou `nfce.ap.enabled`; quando `false`, ele aparece nas
capacidades com `enabled: false` e chaves correspondentes são rejeitadas antes
da fila. Consulte [NFCE_STATUS.md](NFCE_STATUS.md) para o status operacional
de cada UF.

## Contrato do repositório

Todo novo estado deve implementar o contrato equivalente a:

```python
repository.collect(
    access_key,
    qr_code=None,
    fallback=False,
    proxies=(),
    on_attempt=None,
)
```

O método deve retornar `ParsedNFe` ou lançar um erro de domínio do próprio
estado. A camada de serviço não deve conhecer seletores HTML, endpoints ou
detalhes de captcha.

## Organização de um módulo estadual

```text
repositories/nfces/<uf>/
├── __init__.py   exportação pública do módulo
├── client.py     HTTP, sessão, captcha e fluxo do portal
├── parser.py     HTML para ParsedNFe
└── errors.py     erros específicos e códigos de falha
```

O parser pode reutilizar estruturas comuns quando o HTML estadual for
compatível, mas a integração deve manter isoladas as particularidades do
portal.

## Resultado normalizado

`ParsedNFe` contém identificação, emitente, destinatário, produtos, totais,
transporte, pagamentos, informações adicionais, dados avulsos e momento da
consulta. A serialização para API e Celery é feita por `serialize_invoice`.

Campos opcionais podem variar conforme a SEFAZ e o conteúdo publicado pela
nota. A API preserva essas variações dentro de `result`, sem alterar o
envelope versionado da resposta.

## Campos comuns e específicos por UF

AM, RJ e SP não são obrigados a publicar exatamente os mesmos campos. Cada
portal estadual possui HTML, nomenclatura e nível de detalhamento próprios.

O tratamento segue três níveis:

1. **Campo compartilhado:** quando o dado existe em mais de uma UF, ele é
   convertido para o campo correspondente do `ParsedNFe`, como chave, número,
   emitente, produtos, totais ou pagamentos.
2. **Campo equivalente com apresentação diferente:** o parser estadual adapta
   o nome, formato ou valor para o campo comum, preservando a estrutura
   consumida pela API.
3. **Campo exclusivo:** quando não existe equivalente comum, o campo é
   mantido como opcional na estrutura específica ou na seção de informações
   adicionais do resultado daquela UF. Ele não é artificialmente preenchido
   para os demais estados.

Assim, um detalhe fornecido somente pelo portal do RJ pode aparecer em uma
consulta do RJ, enquanto fica ausente ou `null` em AM e SP. A ausência desse
campo não representa erro: significa que o portal estadual não o publicou ou
que a nota não contém aquele dado.

### Regras para novos campos

- Não alterar o significado de um campo comum para acomodar uma única UF.
- Usar `null` ou campo opcional quando o portal não fornecer o dado.
- Manter o campo específico próximo da área funcional correspondente, como
  identificação, pagamento, evento ou informação adicional.
- Atualizar o parser, o schema/documentação e os exemplos do estado afetado.
- Preservar `schema_version` quando a mudança for apenas a inclusão de um
  campo opcional compatível.
- Criar uma nova versão do schema quando houver alteração incompatível de
  tipo, significado, obrigatoriedade ou formato de um campo existente.

## Como adicionar uma UF

1. Criar o pacote em `repositories/nfces/<uf>`.
2. Implementar cliente, parser e erros.
3. Registrar o prefixo da UF em `NFCeRepositoryFactory`.
4. Atualizar `GET /v1/nfces/capabilities`.
5. Adicionar exemplos de entrada, resposta e limitações em esta documentação.
6. Validar Ruff, compilação e consulta com proxy quando aplicável.

### Bahia

O módulo da Bahia usa o portal legado `nfe.sefaz.ba.gov.br`. A consulta por
QR Code segue o redirecionamento do próprio portal e evita o captcha. Quando
somente a chave é fornecida, o cliente mantém a sessão WebForms, envia a chave
formatada e resolve o captcha anti-robô por OCR, tentando novamente em caso de
rejeição.
Esse fluxo somente com a chave está sujeito a instabilidade do CAPTCHA e pode
exigir novas tentativas.
Depois da consulta, as abas de emitente, destinatário, produtos, totais,
transporte, cobrança e informações adicionais são combinadas em uma resposta
detalhada comum (`ParsedNFe`).

O prefixo `29` identifica a Bahia e a integração pode ser habilitada ou
desabilitada globalmente pelo registro `nfce.ba.enabled` na tabela `settings`.

### Ceará

O módulo do Ceará usa o portal JSF `nfce.sefaz.ce.gov.br`. O QR Code é
validado primeiro pelo endpoint JSON `nfce/api/notasFiscal/qrcodev2`, mas o
resultado final é obtido pela consulta completa da chave. Sem QR Code, o
cliente acessa diretamente o formulário JSF, preserva cookies, `JSESSIONID` e
`javax.faces.ViewState`, resolve o captcha BotDetect e envia o botão
`Consulta Completa`.

O prefixo `23` identifica o Ceará e a integração é controlada pelo registro
`nfce.ce.enabled` na tabela `settings`.

### Goiás

O módulo de Goiás usa `nfeweb.sefaz.go.gov.br`. O QR Code é enviado ao
endpoint `danfeNFCe`, que retorna a página com o iframe da nota; em seguida,
`render/NFCe` fornece o HTML detalhado embutido em JavaScript. O parser extrai
esse HTML e reutiliza o contrato normalizado `ParsedNFe`.

O prefixo `52` identifica Goiás e a integração é controlada pelo registro
`nfce.go.enabled`. A consulta somente pela chave não é aceita porque o portal
manual exige Cloudflare Turnstile.

### Mato Grosso do Sul

O módulo do Mato Grosso do Sul usa `www.dfe.ms.gov.br/nfce/qrcode/`. O QR Code
retorna diretamente uma DANFE NFC-e em HTML, com emitente, item, totais,
pagamento, consumidor, chave, protocolo e informações da SEFAZ.

O prefixo `50` identifica o MS e a integração é controlada pelo registro
`nfce.ms.enabled`. A consulta pela chave usa a sessão JSF e o Google reCAPTCHA
v2 quando o CaptchaAI está configurado.

### Pará

O módulo do Pará usa o endpoint público
`app.sefa.pa.gov.br/consulta-nfce-api/api/extranet/qrcode`. O QR Code retorna
diretamente a DANFE NFC-e resumida em HTML, sem captcha para o payload de
versão 2 observado na captura.

O prefixo `15` identifica o Pará e a integração é controlada pelo registro
`nfce.pa.enabled`. A consulta somente pela chave permanece indisponível porque
o endpoint público anterior foi removido e a rota nova não está acessível ao
cliente HTTP atual.

### Pernambuco

O módulo de Pernambuco usa `nfce.sefaz.pe.gov.br/nfce/consulta`. O QR Code
retorna diretamente um XML `nfeProc` completo, com assinatura, protocolo,
produtos, tributos, pagamentos e informações específicas de combustíveis.

O prefixo `26` identifica Pernambuco e a integração é controlada pelo registro
`nfce.pe.enabled`. A consulta manual pela chave usa o formulário público com
Google reCAPTCHA v2 quando o CaptchaAI está configurado.

### Paraná

O módulo do Paraná usa o QR Code em `www.fazenda.pr.gov.br/nfce/qrcode`, que
retorna a DANFE NFC-e resumida. A consulta pela chave usa o formulário
`sped.fazenda.pr.gov.br/NFCe/webservices/sped/nfce/completa` e CAPTCHA de
imagem; o cliente mantém a sessão e tenta candidatos obtidos por OCR.

O prefixo `41` identifica o Paraná e a integração é controlada pelo registro
`nfce.pr.enabled`. Quando QR Code e chave são enviados, o QR Code é consultado
primeiro.
