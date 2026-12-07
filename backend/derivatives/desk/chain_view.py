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


def _side(row: _Row, spot: Decimal | None) -> SideView:
    notes = [FLAG_LABELS_PT[flag] for flag in FLAG_LABELS_PT if flag in row.quality_flags]
    return SideView(
        serie=row.symbol, modalidade=row.exercise_style,
        bid=row.bid, ask=row.ask, ultimo=row.last,
        vi_compra=None if row.iv is None or row.iv.bid is None else row.iv.bid.sigma,
        vi_venda=None if row.iv is None or row.iv.ask is None else row.iv.ask.sigma,
        delta=None if row.greeks is None else row.greeks.get("delta"),
        dentro_do_dinheiro=spot is not None and (
            row.strike < spot if row.kind == "CALL" else row.strike > spot),
        avisos=(*notes, *(() if row.supported else (NO_MODEL,))))


def chain_view(data: object, *, around: int | None = None) -> ChainView:
    """Espelha a cadeia por strike; ``around`` mantém esse número de strikes de cada lado."""
    if not isinstance(data, Mapping) or any(data.get(k) != v for k, v in _SYNTHETIC.items()):
        raise ChainViewRefusal("só a cadeia sintética de demonstração entra na Mesa D0")
    if around is not None and (type(around) is not int or around < 0):
        raise ChainViewRefusal("número de strikes inválido")
    try:
        chain = _Chain.model_validate(dict(data))
    except ValidationError as exc:
        raise ChainViewRefusal("cadeia fora do contrato publicado") from exc
    spot = None if chain.spot is None else chain.spot.price
    sides: dict[Decimal, dict[Kind, SideView]] = {}
    for row in chain.rows:
        slot = sides.setdefault(row.strike, {})
        if row.kind in slot:
            raise ChainViewRefusal("série duplicada no strike")
        slot[row.kind] = _side(row, spot)
    if not sides:
        raise ChainViewRefusal("cadeia sem séries")
    strikes = sorted(sides)
    money = None if spot is None else min(
        strikes, key=lambda strike: (abs(strike - spot), strike))
    shown = strikes
    if around is not None and money is not None:
        at = strikes.index(money)
        shown = strikes[max(0, at - around):at + around + 1]
    return ChainView(
        formato=CHAIN_VIEW_FORMAT, aviso=NOTICE, ativo=chain.underlying,
        vencimento=chain.expiry,
        dias_uteis=None if chain.time_to_expiry is None else chain.time_to_expiry.business_days,
        preco_ativo=spot, foto=chain.as_of, strikes_total=len(strikes),
        linhas=tuple(StrikeView(strike=strike, no_dinheiro=strike == money,
                                call=sides[strike].get("CALL"), put=sides[strike].get("PUT"))
                     for strike in shown))
