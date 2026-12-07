"""Tela estática da cadeia espelhada: só formata a visão; não calcula, não decide."""
from decimal import Decimal

from backend.derivatives.desk.chain_view import ChainView, SideView

READ_ONLY = ("Simulador local", "D0 · só leitura · nenhuma ordem sai desta máquina")
UNKNOWN_STYLE = ("?", "Modalidade desconhecida")
CALL_COLUMNS = ("serie", "vi", "delta", "ultimo", "bid", "ask")
PUT_COLUMNS = ("bid", "ask", "ultimo", "delta", "vi", "serie")
HEADERS_PT = {"serie": "Série", "vi": "VI compra – venda", "delta": "Delta",
              "ultimo": "Último", "bid": "Bid", "ask": "Ask"}


def fixed(value: float | None, places: int, scale: int = 1) -> str:
    """Número de ponto flutuante em pt-BR, com casas fixas; ausente ou não finito vira traço."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")


def price(value: Decimal | None) -> str:
    """Preço por unidade em pt-BR; ausência vira traço, nunca zero."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")


def iv_range(side: SideView) -> str:
    """Faixa de VI entre a oferta de compra e a de venda, em porcentagem."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")


def render_chain(view: ChainView) -> str:
    """Página completa da cadeia: uma linha por strike, calls à esquerda e puts à direita."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")
