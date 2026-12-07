"""Visão da cadeia espelhada sobre a cadeia sintética publicada (MESA-01)."""
import asyncio
import copy
from datetime import date, datetime
from decimal import Decimal as D
from typing import Any

import pytest
from pydantic import ValidationError

from backend.derivatives.cli import run_chain
from backend.derivatives.desk import chain_view as module
from backend.derivatives.desk.chain_view import (
    ChainView, ChainViewRefusal, SideView, StrikeView, chain_view,
)

type Data = dict[str, Any]


def _never() -> datetime:
    raise AssertionError("relógio consultado")


RESPONSE = asyncio.run(run_chain("BOVA11", "2026-11-19", "offline_fixture", _never))
DATA: Data = RESPONSE["data"]  # type: ignore[assignment]
NOT_SYNTHETIC = "só a cadeia sintética de demonstração entra na Mesa D0"
OFF_CONTRACT = "cadeia fora do contrato publicado"


def edited(symbol: str | None = None, /, **changes: Any) -> Data:
    """Cópia da cadeia com campos trocados na série indicada, ou no cabeçalho sem série."""
    data = copy.deepcopy(DATA)
    target = data if symbol is None else next(r for r in data["rows"] if r["symbol"] == symbol)
    target.update(changes)
    return data


def without(*symbols: str) -> Data:
    """Cópia da cadeia sem as séries indicadas."""
    data = copy.deepcopy(DATA)
    data["rows"] = [row for row in data["rows"] if row["symbol"] not in symbols]
    return data


def both(row: StrikeView) -> tuple[SideView, SideView]:
    """Os dois lados de uma linha completa."""
    assert row.call is not None and row.put is not None
    return row.call, row.put


def line(view: ChainView, strike: str) -> Any:
    """A linha do strike pedido; falha se não houver exatamente uma."""
    (found,) = [row for row in view.linhas if row.strike == D(strike)]
    return found


def test_cv1_header_comes_from_the_published_chain() -> None:
    """Cabeçalho, total de strikes e ordem crescente, sem nada inventado."""
    view = chain_view(DATA)
    assert (view.formato, view.aviso) == (
        1, "SIMULADO — cadeia sintética, só leitura; nenhuma ordem sai desta tela.")
    assert (view.ativo, view.vencimento, view.dias_uteis) == ("BOVA11", date(2026, 11, 19), 10)
    assert view.preco_ativo == D("150.0")
    assert view.foto == datetime.fromisoformat("2026-11-05T17:00:00-03:00")
    assert view.strikes_total == len(view.linhas) == 50
    strikes = [row.strike for row in view.linhas]
    assert strikes == sorted(strikes) and (strikes[0], strikes[-1]) == (D("137.5"), D("162.0"))
    assert all(row.call is not None and row.put is not None for row in view.linhas)
    assert chain_view({**DATA, "rows": DATA["rows"][::-1]}) == view


def test_cv2_each_side_carries_the_series_of_its_kind_and_strike() -> None:
    """Call à esquerda e put à direita, com os números da própria série, sem arredondar."""
    by_symbol = {row["symbol"]: row for row in DATA["rows"]}
    row = line(chain_view(DATA), "150.0")
    assert row.call.model_dump() == {
        "serie": "BOVAK1500", "modalidade": "EUROPEAN", "bid": D("3.02"), "ask": D("3.09"),
        "ultimo": D("3.05"), "vi_compra": by_symbol["BOVAK1500"]["iv"]["bid"]["sigma"],
        "vi_venda": by_symbol["BOVAK1500"]["iv"]["ask"]["sigma"],
        "delta": by_symbol["BOVAK1500"]["greeks"]["delta"],
        "dentro_do_dinheiro": False, "avisos": ()}
    assert (row.put.serie, row.put.bid, row.put.ask, row.put.ultimo) == (
        "BOVAW1500", D("2.2"), D("2.26"), D("2.23"))
    assert row.put.delta == by_symbol["BOVAW1500"]["greeks"]["delta"] < 0 < row.call.delta
    assert 0.21 < row.call.vi_compra < row.call.vi_venda < 0.23
    for shown in chain_view(DATA).linhas:
        for side, kind in zip(both(shown), ("CALL", "PUT"), strict=True):
            source = by_symbol[side.serie]
            assert (source["kind"], D(source["strike"])) == (kind, shown.strike)
            assert (side.bid, side.ask) == (D(source["bid"]), D(source["ask"]))
            assert side.vi_venda == source["iv"]["ask"]["sigma"]
            assert side.vi_compra == source["iv"]["bid"]["sigma"]


def test_cv3_moneyness_is_strict_and_one_strike_sits_at_the_money() -> None:
    """Call dentro abaixo do preço do ativo, put dentro acima; no preço, nenhuma das duas."""
    view = chain_view(DATA)
    for row in view.linhas:
        call, put = both(row)
        assert call.dentro_do_dinheiro is (row.strike < D("150"))
        assert put.dentro_do_dinheiro is (row.strike > D("150"))
    assert [row.strike for row in view.linhas if row.no_dinheiro] == [D("150.0")]


@pytest.mark.parametrize(("spot", "expected"), [
    ("150.25", "150.0"), ("150.26", "150.5"), ("150.24", "150.0"), ("149.75", "149.5"),
    ("100", "137.5"), ("900", "162.0"),
])
def test_cv4_the_money_strike_is_the_nearest_and_ties_go_down(spot: str, expected: str) -> None:
    """O strike «no dinheiro» é o mais próximo do preço do ativo; no empate, o menor."""
    view = chain_view(edited(spot={"price": spot, "source": "STOCK_ENDPOINT"}))
    assert [row.strike for row in view.linhas if row.no_dinheiro] == [D(expected)]


def test_cv5_around_keeps_that_many_strikes_on_each_side() -> None:
    """``around`` corta em volta do strike no dinheiro e respeita as bordas da cadeia."""
    def strikes(data: Data, around: int | None) -> list[str]:
        return [str(row.strike) for row in chain_view(data, around=around).linhas]

    assert strikes(DATA, 0) == ["150.0"]
    assert strikes(DATA, 2) == ["149.0", "149.5", "150.0", "150.5", "151.0"]
    assert len(strikes(DATA, 8)) == 17 and len(strikes(DATA, 500)) == len(strikes(DATA, None))
    low = edited(spot={"price": "137.6", "source": "STOCK_ENDPOINT"})
    assert strikes(low, 3) == ["137.5", "138.0", "138.5", "139.0"]
    high = edited(spot={"price": "161.4", "source": "STOCK_ENDPOINT"})
    assert strikes(high, 2) == ["160.5", "161.0", "161.5", "162.0"]
    assert chain_view(DATA, around=2).strikes_total == 50


def test_cv6_without_a_spot_nothing_is_in_or_at_the_money() -> None:
    """Sem preço do ativo: nenhum sombreado, nenhum strike marcado, e o corte não se aplica."""
    view = chain_view(edited(spot=None), around=2)
    assert view.preco_ativo is None and len(view.linhas) == 50
    assert not any(row.no_dinheiro or side.dentro_do_dinheiro
                   for row in view.linhas for side in both(row))
    assert chain_view(edited(time_to_expiry=None)).dias_uteis is None


def test_cv7_absence_stays_absence_and_flags_become_notes() -> None:
    """Oferta, VI e delta ausentes ficam ``None``; os avisos saem em ordem fixa."""
    data = edited("BOVAK1500", bid=None, last=None, greeks=None, supported=False,
                  iv={"bid": None, "ask": {"sigma": 0.25, "status": "ok"}, "mid": None},
                  quality_flags=["zero_volume", "stale", "missing_bid", "crossed_market"])
    side = line(chain_view(data), "150.0").call
    assert (side.bid, side.ultimo, side.delta, side.vi_compra, side.vi_venda) == (
        None, None, None, None, 0.25)
    assert side.ask == D("3.09")
    assert side.avisos == ("sem oferta de compra", "livro cruzado", "cotação antiga",
                           "sem preço teórico")
    lone = line(chain_view(edited("BOVAW1500", ask=None, iv=None,
                                  quality_flags=["missing_ask"])), "150.0").put
    assert (lone.ask, lone.vi_compra, lone.vi_venda, lone.avisos) == (
        None, None, None, ("sem oferta de venda",))
    below = line(chain_view(DATA), "137.5").call
    assert below.vi_compra is None and below.vi_venda is not None and below.avisos == ()
    styles = chain_view(edited("BOVAK1500", exercise_style="AMERICAN"))
    assert line(styles, "150.0").call.modalidade == "AMERICAN"
    assert line(chain_view(edited("BOVAK1500", exercise_style="UNKNOWN")),
                "150.0").call.modalidade == "UNKNOWN"


def test_cv8_a_strike_may_have_only_one_side() -> None:
    """Strike só com call ou só com put aparece com o outro lado vazio."""
    view = chain_view(without("BOVAW1500", "BOVAK1505"))
    assert line(view, "150.0").put is None and line(view, "150.0").call.serie == "BOVAK1500"
    assert line(view, "150.5").call is None and line(view, "150.5").put.serie == "BOVAW1505"
    assert view.strikes_total == 50


@pytest.mark.parametrize("change", [
    {"status": "LIVE_NOT_ACTIVATED"}, {"purpose": "production"}, {"provenance": "observed"},
    {"schema_version": "quimera-derivatives-chain-v2"}, {"provenance": None},
    {"status": "demo_test_data"}, {"purpose": "TEST"}, {"provenance": "Synthetic"},
    {"schema_version": "QUIMERA-DERIVATIVES-CHAIN-V1"}, {"purpose": " test"},
])
def test_cv9_only_the_synthetic_demo_chain_is_accepted(change: Data) -> None:
    """Qualquer cadeia que não se declare demonstração sintética é recusada."""
    with pytest.raises(ChainViewRefusal, match=NOT_SYNTHETIC):
        chain_view(edited(**change))


@pytest.mark.parametrize("data", [None, [], "cadeia", RESPONSE, {}])
def test_cv10_only_the_data_mapping_is_accepted(data: object) -> None:
    """A resposta inteira, lista, texto e vazio não são a cadeia."""
    with pytest.raises(ChainViewRefusal, match=NOT_SYNTHETIC):
        chain_view(data)
    with pytest.raises(ChainViewRefusal, match=NOT_SYNTHETIC):
        chain_view({k: v for k, v in DATA.items() if k != "purpose"})


@pytest.mark.parametrize("data", [
    edited(rows="x"), edited(as_of="2026-11-05T17:00:00"), edited(underlying=""),
    edited(expiry="19/11/2026"), edited("BOVAK1500", strike="0"),
    edited("BOVAK1500", strike="-150"), edited("BOVAK1500", strike="NaN"),
    edited("BOVAK1500", kind="FUTURE"), edited("BOVAK1500", symbol=""),
    edited("BOVAK1500", exercise_style="BERMUDAN"), edited("BOVAK1500", supported=None),
    edited("BOVAK1500", bid="caro"), {k: v for k, v in DATA.items() if k != "rows"},
    edited(spot={"source": "STOCK_ENDPOINT"}),
])
def test_cv11_a_chain_off_the_published_contract_is_refused(data: Data) -> None:
    """Campo obrigatório ausente ou malformado recusa a cadeia inteira; nada é adivinhado."""
    with pytest.raises(ChainViewRefusal, match=OFF_CONTRACT):
        chain_view(data)


def test_cv12_duplicates_empty_chains_and_bad_cuts_are_refused() -> None:
    """Duas séries do mesmo tipo no strike, cadeia vazia e corte inválido são recusados."""
    with pytest.raises(ChainViewRefusal, match="série duplicada no strike"):
        chain_view(edited("BOVAW1500", kind="CALL"))
    with pytest.raises(ChainViewRefusal, match="série duplicada no strike"):
        chain_view(edited("BOVAK1505", strike="150.00"))
    with pytest.raises(ChainViewRefusal, match="cadeia sem séries"):
        chain_view(edited(rows=[]))
    for around in (-1, True, 2.0, "2"):
        with pytest.raises(ChainViewRefusal, match="número de strikes inválido"):
            chain_view(DATA, around=around)  # type: ignore[arg-type]


def test_cv13_the_view_is_frozen_closed_and_leaves_the_input_alone() -> None:
    """A visão não aceita campo extra nem mutação, e a entrada sai como entrou."""
    before = copy.deepcopy(DATA)
    view = chain_view(DATA, around=1)
    assert DATA == before and chain_view(DATA, around=1) == view
    with pytest.raises(ValidationError):
        view.ativo = "PETR4"
    with pytest.raises(ValidationError):
        ChainView(**{**view.model_dump(), "extra": 1})
    with pytest.raises(ValidationError):
        ChainView(**{**view.model_dump(), "formato": 2})
    assert module.CHAIN_VIEW_FORMAT == 1
    assert chain_view({**DATA, "campo_novo_do_contrato": 1}) == chain_view(DATA)


def lacking(key: str, *path: str) -> Data:
    """Cópia da cadeia sem a chave pedida: no cabeçalho, ou dentro da série BOVAK1500."""
    data = copy.deepcopy(DATA)
    target = data if path[0] == "header" else next(
        r for r in data["rows"] if r["symbol"] == "BOVAK1500")
    for step in path[1:]:
        target = target[step]
    del target[key]
    return data


@pytest.mark.parametrize("data", [
    *(lacking(key, "row") for key in (
        "symbol", "kind", "exercise_style", "strike", "bid", "ask", "last", "supported",
        "greeks", "iv", "quality_flags")),
    *(lacking(key, "header") for key in (
        "as_of", "underlying", "expiry", "spot", "time_to_expiry", "rows")),
    lacking("bid", "row", "iv"), lacking("ask", "row", "iv"),
    lacking("sigma", "row", "iv", "bid"), lacking("sigma", "row", "iv", "ask"),
    lacking("price", "header", "spot"), lacking("business_days", "header", "time_to_expiry"),
])
def test_cv14_a_missing_key_is_not_an_absent_value(data: Data) -> None:
    """Chave que o contrato publica e não veio recusa a cadeia; só ``null`` é ausência."""
    with pytest.raises(ChainViewRefusal, match=OFF_CONTRACT):
        chain_view(data)


def test_cv15_greeks_without_a_delta_leave_the_delta_absent() -> None:
    """Gregas publicadas sem delta não derrubam a tela: o delta fica ausente."""
    side = line(chain_view(edited("BOVAK1500", greeks={"gamma": 0.07})), "150.0").call
    assert side.delta is None and side.vi_venda is not None
    assert line(chain_view(edited("BOVAK1500", greeks={})), "150.0").call.delta is None
