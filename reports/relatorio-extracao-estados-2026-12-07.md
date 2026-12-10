# Relatório de extração de NFC-e por estado

## Escopo e limitação

Este relatório foi extraído do HTML fornecido na solicitação. O documento é um atlas de **cupons de teste** (revisão de 24/11/2026, Build 141), com chaves de acesso, links QR Code, leitores e resultado do roteiro de teste.

O HTML **não contém o conteúdo completo das notas** (emitente, itens, quantidades, valores, pagamentos e totais). Portanto, os resultados abaixo representam a capacidade/resultado declarada no roteiro, e não uma nova consulta aos portais da SEFAZ.

## Resumo

| Resultado no documento | Estados | Interpretação |
|---|---:|---|
| Extração automática confirmada | 14 | O celular e/ou servidor conseguem buscar a página sem intervenção da pessoa. |
| Extração com intervenção | 10 | A pessoa precisa abrir o site e resolver a verificação; o servidor faz a leitura dos dados. |
| Sem extração no momento | 3 | Portal indisponível, versão de QR não aceita ou leitor ainda ausente. |
| **Total** | **27** | **24 estados têm caminho de extração descrito; 3 estão bloqueados hoje.** |

## Estados com extração automática

| UF | Estado | Leitor | Chave de teste |
|---|---|---|---|
| AM | Amazonas | `LerPaginaNacional` | `13240507153962000200650070000007291000106295` |
| BA | Bahia | `LerPaginaNacional` | `29260204027102000402650000001759671151429278` |
| CE | Ceará | `LerPaginaNacional` | `23261173676140000310650220000048629484668033` |
| GO | Goiás | `LerPaginaGO` | `52260907396323000195650010006568341269008775` |
| MS | Mato Grosso do Sul | `LerPaginaNacional` | `50261102531736000111650020000301491000000010` |
| PA | Pará | `LerPaginaNacional` | `15260821346202000160650020001076261614534000` |
| PE | Pernambuco | `LerPaginaPE` (XML) | `26260618080586000107650020000600291001957066` |
| PR | Paraná | `LerPaginaNacional` | `41261185039618000118650050000543771001701062` |
| RJ | Rio de Janeiro | `LerPaginaNacional` | `33260353926678000166650100000113371537581004` |
| RR | Roraima | `LerPaginaRR` | `14260684057447000278651010003125721508534990` |
| RS | Rio Grande do Sul | `LerPaginaNacional` | `43261093489243009768650020005248101491930198` |
| SE | Sergipe | `LerPaginaNacional` | `28260805617005000181650040000417581000700520` |
| SP | São Paulo | `LerPaginaSP` | `35261114530805000151650010000883681001090185` |
| TO | Tocantins | `LerPaginaTO` | `17251002772168000140650020003901921019987721` |

Observações relevantes: Pará é concluído pelo celular; Pernambuco é obtido por XML; Goiás e Tocantins exigem etapas adicionais no navegador do servidor; o cupom alternativo de Tocantins, do ano de 2026, é `17260726252769000190650010002834391341314203`.

## Estados com extração após intervenção da pessoa

| UF | Estado | Leitor | Motivo da intervenção | Chave de teste |
|---|---|---|---|---|
| AC | Acre | `LerPaginaAC` | Verificação; itens podem aparecer abreviados | `12260203492648000544650010006123501006374193` |
| DF | Distrito Federal | `LerPaginaDF` | Verificação na página | `53260700695015000111650010002840181229841916` |
| ES | Espírito Santo | `LerPaginaNacional` | Desafio pode exigir toque | `32260451126943000104650010001575891473081387` |
| MA | Maranhão | `LerPaginaMA` | Desafio de imagem | `21260108723425000130650010003532631352149907` |
| MG | Minas Gerais | `LerPaginaMG` | Verificação; segundo cupom ainda não medido | `31261117611876000177650050000116631000347803` |
| PB | Paraíba | `LerPaginaPB` | Verificação na página | `25240507917488000165650060003731001715400000` |
| PI | Piauí | `LerPaginaNacional` | Captcha introduzido em 24/11; requer novo build do app | `22251258512720000116650010000200281202015412` |
| RN | Rio Grande do Norte | `LerPaginaRN` | Verificação; há troca de host legado | `24260235298330000190650030001545621004962563` |
| RO | Rondônia | `LerPaginaNacional` | Verificação | `11250601249146000138650030007679271576769070` |
| SC | Santa Catarina | `LerPaginaNacional` | Verificação, embora às vezes libere sozinha | `42260605397404000184650010000325071004300030` |

## Estados sem extração no momento do documento

| UF | Estado | Leitor/situação | Chave de teste |
|---|---|---|---|
| AL | Alagoas | QR Code versão 3 recusado pelo portal; fica aguardando | `27260916920293000165650030020770901475618910` |
| AP | Amapá | Portal indisponível (503); leitor ainda falta | `16240547541680000114650010001322641410590080` |
| MT | Mato Grosso | Site fora do ar (503) | `51260404746029000178650340000051081001681595` |

## Conclusão

Com base exclusivamente no HTML, o sistema declara sucesso de leitura em **24 de 27 estados**: 14 de forma automática e 10 após uma ação humana. **Alagoas, Amapá e Mato Grosso** não tiveram extração disponível no roteiro apresentado.

Para produzir um relatório fiscal de fato (loja, CNPJ, data, produtos, totais e pagamentos), ainda é necessário fornecer as páginas HTML/XML retornadas pelos portais ou executar os links QR Code; as chaves acima identificam os cupons de teste a consultar.
