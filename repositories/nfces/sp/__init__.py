"""NFC-e repository for the official SEFAZ-SP public portal.

Repositório de consulta de Notas Fiscais de Consumidor Eletrônicas
(NFC-e) do estado de São Paulo.

Diante da ausência de uma API oficial pública para consulta de NFC-e,
este repositório utiliza técnicas de extração e processamento de dados
(Web Scraping) a partir do portal oficial da Secretaria da Fazenda.

Fonte de dados:
    https://www.nfce.fazenda.sp.gov.br

Responsabilidades:
    - Consultar os dados da nota fiscal no portal oficial.
    - Extrair, interpretar e normalizar os dados obtidos.
    - Converter os dados extraídos em um objeto padronizado de nota fiscal.
    - Abstrair as particularidades do portal de consulta.

O objetivo é garantir uma interface de retorno uniforme, permitindo
que a API processe e disponibilize os dados das notas fiscais de
maneira consistente, independentemente da fonte de dados ou das
particularidades de implementação de cada estado.
"""

from .client import collect
from .parser import ParsedNFe, parse_nfe_html

__all__ = ("ParsedNFe", "collect", "parse_nfe_html")
