"""Visão da cadeia espelhada: reorganiza por strike a cadeia sintética publicada pelo Lab.

Entrada: o campo ``data`` da resposta ``quimera-derivatives-chain-v1`` com
``status == "DEMO_TEST_DATA"``. Não calcula preço, VI nem grega; só escolhe e ordena.
"""
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

CHAIN_VIEW_FORMAT: Literal[1] = 1
NOTICE = "SIMULADO — cadeia sintética, só leitura; nenhuma ordem sai desta tela."
NO_MODEL = "sem preço teórico"
FLAG_LABELS_PT = {"missing_bid": "sem oferta de compra", "missing_ask": "sem oferta de venda",
                  "crossed_market": "livro cruzado", "stale": "cotação antiga"}
_SYNTHETIC = {"schema_version": "quimera-derivatives-chain-v1", "status": "DEMO_TEST_DATA",
              "purpose": "test", "provenance": "synthetic"}
_IN = ConfigDict(extra="ignore", frozen=True)
_OUT = ConfigDict(extra="forbid", frozen=True)
type Kind = Literal["CALL", "PUT"]
type Style = Literal["AMERICAN", "EUROPEAN", "UNKNOWN"]


class ChainViewRefusal(ValueError):
    """A cadeia recebida não pode virar tela da Mesa D0."""


class _Sigma(BaseModel):
    model_config = _IN
    sigma: float | None


class _Iv(BaseModel):
    model_config = _IN
    bid: _Sigma | None
    ask: _Sigma | None


class _Row(BaseModel):
    model_config = _IN
    symbol: str = Field(min_length=1)
    kind: Kind
    exercise_style: Style
    strike: Decimal = Field(gt=0)
    bid: Decimal | None
    ask: Decimal | None
    last: Decimal | None
    supported: bool
    greeks: dict[str, float] | None
    iv: _Iv | None
    quality_flags: tuple[str, ...]


class _Spot(BaseModel):
    model_config = _IN
    price: Decimal


class _Days(BaseModel):
    model_config = _IN
    business_days: int


class _Chain(BaseModel):
    model_config = _IN
    as_of: AwareDatetime
    underlying: str = Field(min_length=1)
    expiry: date
    spot: _Spot | None
    time_to_expiry: _Days | None
    rows: tuple[_Row, ...]


class SideView(BaseModel):
    """Uma série (call ou put) num strike. ``None`` é ausência, nunca zero."""
    model_config = _OUT
    serie: str
    modalidade: Style
    bid: Decimal | None
    ask: Decimal | None
    ultimo: Decimal | None
    vi_compra: float | None
    vi_venda: float | None
    delta: float | None
    dentro_do_dinheiro: bool
    avisos: tuple[str, ...]


class StrikeView(BaseModel):
    """Linha da cadeia: a call à esquerda, a put à direita, o strike no centro."""
    model_config = _OUT
    strike: Decimal
    no_dinheiro: bool
    call: SideView | None
    put: SideView | None


class ChainView(BaseModel):
    """Cadeia de um ativo e um vencimento, pronta para a tela."""
    model_config = _OUT
    formato: Literal[1]
    aviso: str
    ativo: str
    vencimento: date
    dias_uteis: int | None
    preco_ativo: Decimal | None
    foto: AwareDatetime
    strikes_total: int
    linhas: tuple[StrikeView, ...]


def chain_view(data: object, *, around: int | None = None) -> ChainView:
    """Espelha a cadeia por strike; ``around`` mantém esse número de strikes de cada lado."""
    raise NotImplementedError("MESA-01: esqueleto do passo vermelho")
