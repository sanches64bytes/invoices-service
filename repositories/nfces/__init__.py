"""
Repositórios de consulta de Notas Fiscais de Consumidor Eletrônicas
(NFC-e) nos portais oficiais das Secretarias da Fazenda (SEFAZ)
dos respectivos estados brasileiros.

Na ausência de APIs oficiais públicas de consulta, os repositórios
utilizam técnicas de extração, interpretação e normalização de dados
a partir dos portais estaduais.

Todos os repositórios devem obrigatoriamente respeitar um contrato
de retorno padronizado, independentemente da estrutura, da fonte
de dados ou das particularidades de implementação de cada estado.

Essa padronização tem como objetivo garantir a interoperabilidade
entre os repositórios e a API, abstraindo as diferenças entre os
portais estaduais e facilitando a manutenção, a integração e a
implementação de novos repositórios.
"""

from .proxy import ProxyConfig
from .repository import NFCeRepositoryFactory

__all__ = ("NFCeRepositoryFactory", "ProxyConfig")
