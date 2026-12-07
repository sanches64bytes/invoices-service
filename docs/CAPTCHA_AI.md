# CaptchaAI

## Integração NFC-e

CAPTCHA de imagem conectado em AC, AP, AM, BA, CE, PR, RO, RR e SP.
Com chave configurada, tenta o CaptchaAI primeiro; sem chave, em erro do
provedor ou resposta de comprimento inválido, mantém OCR local.
AC e AP continuam sujeitos às flags de ativação persistidas.

GO, MS, PE, RJ e TO agora conectam o solver geral aos campos de token dos
portais quando há `CAPTCHAAI_API_KEY` e uma `sitekey` disponível na página. PA
continua exigindo QR Code porque o endpoint público anterior foi removido e a
rota nova não está acessível para o cliente HTTP atual. AL e RS não receberam
alterações. hCaptcha não é suportado.
As referências abaixo a módulo isolado descrevem sua interface reutilizável;
os clientes de imagem listados acima agora a utilizam.

Módulo opcional `services.captchaai.solve_image(image_bytes)` para CAPTCHA
de imagem, conforme https://docs.captchaai.com/guides/normal-captcha/.

Configure `CAPTCHAAI_API_KEY` no ambiente ou `.env` e reinicie os processos.
Sem chave, retorna `None` sem abrir conexão. Com chave, envia a imagem ao
provedor e consulta o resultado a cada cinco segundos, até 24 consultas,
com timeout HTTP de 15 segundos por requisição. Erros são sanitizados.

`CAPTCHAAI_MAX_CONCURRENT` limita as soluções simultâneas no worker dedicado.
As consultas Celery encaminham CAPTCHA de imagem e desafios de site para a fila
`captcha` e aguardam no máximo 600 segundos pela tarefa. Se a espera expirar ou
a fila ficar indisponível, o CAPTCHA de imagem volta ao OCR local; desafios de
site seguem o tratamento já previsto pelo cliente estadual. O worker dessa fila
deve ser iniciado com pool de threads e a mesma concorrência configurada.

O módulo é reutilizável. Os clientes estaduais usam `solve_site_challenge`
para obter tokens de reCAPTCHA v2 ou Turnstile quando o portal publica a
`sitekey`. A ausência da chave do provedor ou da `sitekey` mantém o fluxo
anterior. Não reativa estados.

## Solver geral

`solve(kind, parameters, image=None, images=())` retorna o dicionário completo
do provedor, preservando `request`, `result`, `user_agent` e os campos Geetest.
Sem chave retorna `None`, sem acessar a rede. Não executa callbacks no navegador.

Tipos disponíveis em `KINDS`: `normal`, `grid`, `bls`, `recaptcha_v2`,
`recaptcha_v2_callback`, `recaptcha_v2_invisible`, `recaptcha_v2_enterprise`,
`recaptcha_v3`, `recaptcha_v3_enterprise`, `geetest_v3`, `turnstile`,
`cloudflare_challenge`, `captchafox`, `friendly_captcha`, `lemin`.

```python
from services.captchaai import solve

result = solve(
    "turnstile",
    {
        "sitekey": "CHAVE_PUBLICA_DO_SITE",
        "pageurl": "https://example.com/form",
    },
)
```

Os parâmetros usam os nomes da documentação do provedor. reCAPTCHA recebe
`googlekey` e `pageurl`; v3 aceita `action` e `min_score`. Geetest recebe `gt`,
`challenge`, `pageurl`. Lemin recebe `captcha_id`, `pageurl` e opcional `div_id`.
Friendly Captcha e Turnstile recebem `sitekey`, `pageurl`. CaptchaFox também
exige `proxy` e `proxytype`; Cloudflare Challenge exige estes e `pageurl`.
Quando a consulta estadual usa um proxy, os campos `proxy` e `proxytype` são
enviados ao solver junto com o desafio de site ou a imagem. Isso mantém a
afinidade de IP entre o portal e o CaptchaAI; o transporte HTTP do módulo usa
`trust_env=False`.

Normal e grid recebem bytes em `image`; grid exige `grid_size`, `instructions`.
BLS recebe nove data URIs base64 em `images` e `instructions` nos parâmetros.
Respostas de grid/BLS contêm a lista serializada em `request`.

Polling: espera inicial de 5–20 segundos conforme o tipo, depois intervalos de
5 segundos, no máximo 24 consultas. Timeout HTTP de 15 segundos por operação.
Tokens e respostas são sensíveis e não devem ser registrados em logs.
Nenhum token é persistido entre a tarefa de solução e a consulta. hCaptcha não consta no
catálogo consultado e não é anunciado como suportado.

Referência: https://docs.captchaai.com/ (guias individuais por tipo).
