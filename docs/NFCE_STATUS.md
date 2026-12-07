# Status do módulo NFC-e

Status operacional das integrações estaduais nesta versão do serviço.

| UF | Status | Entrada | Observação |
| --- | --- | --- | --- |
| AC | Desativado | — | Portal antigo indisponível; o novo portal usa hCaptcha. Requer solução alternativa. |
| AL | Ativo | Chave | Retorno resumido; o portal pode rejeitar QR Code. |
| AM | Ativo | Chave e QR Code | QR valida a chave; detalhamento usa CAPTCHA. |
| AP | Desativado | — | Integração mantida no código enquanto é estabilizada. |
| BA | Ativo | Chave e QR Code | Chave depende de CAPTCHA/OCR e pode apresentar instabilidade. |
| CE | Ativo | Chave e QR Code | Consulta JSF com CAPTCHA no fluxo detalhado. |
| GO | Ativo | Chave e QR Code | Consulta por chave usa Turnstile quando o CaptchaAI está configurado. |
| MS | Ativo | Chave e QR Code | Consulta por chave usa reCAPTCHA v2 quando o CaptchaAI está configurado. |
| PA | Ativo | Somente QR Code | Endpoint público da consulta por chave removido; rota nova indisponível ao cliente HTTP. |
| PE | Ativo | Chave e QR Code | Consulta por chave usa reCAPTCHA v2 quando o CaptchaAI está configurado. |
| PR | Ativo | Chave e QR Code | Chave usa CAPTCHA de imagem e OCR. |
| RJ | Ativo | Chave e QR Code | QR valida a chave; detalhamento segue por chave. |
| RO | Ativo | Chave e QR Code | CAPTCHA de imagem e consulta detalhada. |
| RR | Ativo | Chave e QR Code | Portal GeneXus; chave usa CAPTCHA de imagem. |
| RS | Ativo | Chave e QR Code | Chave detalhada; QR Code retorna resumo. |
| SP | Ativo | Chave e QR Code | QR Code tem prioridade; chave usa CAPTCHA. |
| TO | Ativo | Somente QR Code | Endpoint JSON retorna XML detalhado. |

## Acre

O Acre está desativado pelo registro persistido `nfce.ac.enabled`. O endpoint
antigo `sefaznet.ac.gov.br` não está respondendo de forma confiável, enquanto
o Portal dos DF-e atual utiliza hCaptcha. A integração atual não automatiza
esse desafio, portanto o estado precisa de uma solução alternativa antes de
ser reativado.

Para verificar as capacidades publicadas:

```bash
curl http://localhost:8000/v1/nfces/capabilities
```

O estado AC continuará listado como implementado, mas aparecerá com
`enabled: false` e novas consultas serão rejeitadas antes do enfileiramento.
