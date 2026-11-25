# Módulos fiscais

## NFC-e

O módulo atual é `nfce`. Ele fornece consulta, extração e normalização de
Nota Fiscal de Consumidor Eletrônica.

### Estados suportados

| UF | Prefixo da chave | Entrada | Resposta | Estratégia |
| --- | --- | --- | --- | --- |
| AM | `13` | chave e QR Code | detalhada | QR valida a chave; consulta detalhada usa chave e captcha |
| RJ | `33` | chave e QR Code | detalhada | QR valida a chave; consulta detalhada usa fluxo normal pela chave |
| SP | `35` | chave e QR Code | detalhada | QR tem prioridade; sem QR usa chave e captcha |

As capacidades publicadas pela API são a fonte operacional para verificar
suporte disponível:

```bash
curl http://localhost:8000/v1/nfces/capabilities
```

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

## Como adicionar uma UF

1. Criar o pacote em `repositories/nfces/<uf>`.
2. Implementar cliente, parser e erros.
3. Registrar o prefixo da UF em `NFCeRepositoryFactory`.
4. Atualizar `GET /v1/nfces/capabilities`.
5. Adicionar exemplos de entrada, resposta e limitações em esta documentação.
6. Validar Ruff, compilação e consulta com proxy quando aplicável.
