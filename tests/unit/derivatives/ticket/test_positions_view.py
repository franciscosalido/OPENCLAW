"""Contrato da visão de leitura das posições (MESA-05.1): foto inicial, execução e recusa."""
import ast
import importlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Context, Decimal as D, InvalidOperation, localcontext
from hashlib import sha256
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from backend.derivatives.ticket.engine import LegProgress
from backend.derivatives.ticket.models import Side, TicketDraft
from backend.derivatives.ticket.receipt import dump_rows
from backend.derivatives.ticket.sequencing import Position
from backend.derivatives.ticket.session import ReplaySession, SessionRefusal
from scripts.derivatives_ticket_replay import _read
from tests.unit.derivatives.ticket.test_screen import confirmed
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import Quote, at, custom, official

ROOT = Path(__file__).resolve().parents[4]
MODULE = "backend/derivatives/ticket/positions_view.py"
SCHEMA = ROOT / "docs/specs/derivatives/fase4/schemas/posicoes.schema.json"
NOTICE = "SIMULADO — dados sintéticos em replay; nenhuma ordem real."
Row = tuple[str, int, tuple[str, int, str] | None, int, str]
TAPE: list[Quote] = [
    (1, "14:00:00", "A", "0.95", 50, "1.02", 50, "CONTINUOUS"),
    (2, "14:00:01", "B", "1.45", 50, "1.55", 50, "CONTINUOUS"),
    (3, "14:00:03", "B", "1.45", 50, "1.50", 4, "CONTINUOUS"),
    (4, "14:00:04", "B", "1.45", 50, "1.53", 50, "CONTINUOUS"),
    (5, "14:00:05", "A", "0.98", 50, "1.02", 50, "CONTINUOUS")]
UNWIND = [("B", "BUY", 10, "1.55"), ("A", "SELL", 10, "0.95")]


def pv() -> ModuleType:
    """O módulo sob teste, importado dentro do teste: no vermelho falha o teste, não a coleta."""
    return importlib.import_module("backend.derivatives.ticket.positions_view")


def played(name: str) -> tuple[ReplaySession, datetime]:
    """Sessão oficial com o roteiro inteiro e a fita até o fim; devolve o último instante."""
    steps = _read(FIXTURES / f"{name}.roteiro.json").steps
    session = official(name, len(steps))
    session.finish()
    events = json.loads((FIXTURES / f"{name}.replay.json").read_bytes())["events"]
    return session, datetime.fromisoformat(events[-1]["ts"])


def rows(view: Any) -> list[Row]:
    """Linhas comparáveis: série, saldo inicial, movimento, saldo e situação."""
    return [(row.serie, row.saldo_inicial,
             None if row.movimento is None else (
                 row.movimento.lado.value, row.movimento.quantidade,
                 str(row.movimento.preco_medio)),
             row.saldo, row.situacao.value) for row in view.linhas]


def unwinding(extra: tuple[str, str, int] | None = None, sell: int = 10) -> ReplaySession:
    """Conta comprada em A e vendida em B; a boleta recompra B e vende A (desmontagem)."""
    held = [("A", "10", 10), ("B", "11", -10)] + ([extra] if extra else [])
    return custom(TAPE, [UNWIND[0], ("A", "SELL", sell, "0.95")], net="12.00", gross="25.00",
                  holdings=held)


OFFICIAL: list[tuple[str, list[Row]]] = [
    ("bova_calmo", [("BOVAA1500", 0, ("BUY", 100, "4.2000"), 100, "COMPRADA"),
                    ("BOVAA1550", 0, ("SELL", 100, "2.1000"), -100, "VENDIDA")]),
    ("bova_descoberta", [("BOVAA1600", 0, ("SELL", 100, "0.9500"), -100, "VENDIDA")]),
    ("bova_parcial", [("BOVAA1500", 0, ("BUY", 200, "4.2000"), 200, "COMPRADA"),
                      ("BOVAA1550", 0, ("SELL", 100, "2.1000"), -100, "VENDIDA")]),
    ("bova_vencida", [("BOVAM1450", 0, ("BUY", 200, "1.9000"), 200, "COMPRADA"),
                      ("BOVAM1500", 0, ("SELL", 200, "3.9000"), -200, "VENDIDA")]),
    ("calmo", [("A", 0, ("BUY", 10, "1.0000"), 10, "COMPRADA"),
               ("B", 0, ("SELL", 10, "1.5000"), -10, "VENDIDA")]),
    ("leilao", [("A", 0, ("BUY", 4, "1.0000"), 4, "COMPRADA"),
                ("B", 0, ("SELL", 3, "1.5000"), -3, "VENDIDA")]),
    ("mesa_trava", [("BOVAK1500", 0, ("BUY", 100, "3.0900"), 100, "COMPRADA"),
                    ("BOVAK1550", 0, ("SELL", 100, "1.0500"), -100, "VENDIDA")]),
    ("bova_adverso", []), ("mesa_antiga", []),
]


@pytest.mark.parametrize("name,expected", OFFICIAL)
def test_pv1_official_sessions_literal(name: str, expected: list[Row]) -> None:
    """Fim de cada sessão oficial de uma boleta: as linhas, uma a uma, e o cabeçalho."""
    session, end = played(name)
    view = pv().positions_view(session, "T1", end)
    assert rows(view) == expected
    assert (view.formato, view.aviso, view.boleta, view.conta, view.instante) == (
        1, NOTICE, "T1", "sim", end)
    progress = {leg.symbol: leg for leg in session.engine("T1").legs()}
    for row in view.linhas:
        assert row.movimento.quantidade == progress[row.serie].executed
        assert row.movimento.preco_medio == progress[row.serie].average
        assert row.movimento.lado is progress[row.serie].side


def test_pv2_identity_of_the_series_comes_from_the_position() -> None:
    """Ativo, tipo, strike, vencimento, multiplicador e modalidade são os da foto da conta."""
    session, end = played("bova_vencida")
    first, second = pv().positions_view(session, "T1", end).linhas
    assert (first.serie, first.ativo, first.tipo, first.strike, first.vencimento,
            first.multiplicador, first.modalidade) == (
        "BOVAM1450", "BOVA11", "PUT", D("145.00"), date(2027, 1, 15), 1, "EUROPEAN")
    assert (second.serie, second.tipo, second.strike) == ("BOVAM1500", "PUT", D("150.00"))
    assert (first.movimento.lado_rotulo, second.movimento.lado_rotulo) == ("Compra", "Venda")
    plain = custom(TAPE, UNWIND, net="12.00", gross="2500.00",
                   holdings=[("A", "10", 10), ("B", "11", -10), ("C", "12.5", 5)],
                   multipliers={"C": 100}, kinds={"C": "PUT"}, expiries={"C": "2027-02-19"})
    held = pv().positions_view(plain, "T1", at("14:00:02")).linhas
    assert [(row.serie, row.tipo, row.vencimento, row.multiplicador, row.modalidade, row.strike)
            for row in held] == [("A", "CALL", date(2027, 1, 15), 1, None, D("10")),
                                 ("B", "CALL", date(2027, 1, 15), 1, None, D("11")),
                                 ("C", "PUT", date(2027, 2, 19), 100, None, D("12.5"))]


def test_pv3_absence_is_not_a_zero_balance() -> None:
    """Sem saldo na foto e sem execução, a série não tem linha, nem com ordem aberta."""
    steps = _read(FIXTURES / "bova_parcial.roteiro.json").steps
    opened = official("bova_parcial", 1)
    assert pv().positions_view(opened, "T1", steps[0].at).linhas == ()
    working = official("bova_parcial", 2)
    assert [(leg.executed, leg.live) for leg in working.engine("T1").legs()] == [(0, 200), (0, 0)]
    assert pv().positions_view(working, "T1", steps[1].at).linhas == ()
    partly = official("bova_parcial", 3)
    assert [(leg.executed, leg.live) for leg in partly.engine("T1").legs()] == [
        (200, 0), (100, 100)]
    assert rows(pv().positions_view(partly, "T1", steps[2].at)) == OFFICIAL[2][1]
    idle = unwinding(("C", "12", 0))
    assert [row.serie for row in pv().positions_view(idle, "T1", at("14:00:02")).linhas] == [
        "A", "B"]


def test_pv4_balance_is_the_snapshot_plus_buys_minus_sells_step_by_step() -> None:
    """Desmontagem com execução em parcelas: saldo e média a cada evento, feitos à mão.

    Média da recompra: (4 × 1,50 + 6 × 1,53) / 10 = 1,518. A série C, que a boleta não toca,
    fica na tela com o saldo da foto.
    """
    session = unwinding(("C", "12", -3))
    start: list[Row] = [("A", 10, None, 10, "COMPRADA"), ("B", -10, None, -10, "VENDIDA"),
                        ("C", -3, None, -3, "VENDIDA")]
    assert rows(pv().positions_view(session, "T1", at("14:00:02"))) == start
    confirmed(session, "14:00:02")
    assert rows(pv().positions_view(session, "T1", at("14:00:02"))) == start
    expected: list[tuple[int, str, list[Row]]] = [
        (3, "14:00:03", [start[0], ("B", -10, ("BUY", 4, "1.5000"), -6, "VENDIDA"), start[2]]),
        (4, "14:00:04", [start[0], ("B", -10, ("BUY", 10, "1.5180"), 0, "ZERADA"), start[2]]),
        (5, "14:00:05", [("A", 10, ("SELL", 10, "0.9800"), 0, "ZERADA"),
                         ("B", -10, ("BUY", 10, "1.5180"), 0, "ZERADA"), start[2]])]
    for seq, clock, lines in expected:
        session.advance_to(seq)
        assert rows(pv().positions_view(session, "T1", at(clock))) == lines
    partial = unwinding(sell=4)
    confirmed(partial, "14:00:02")
    partial.finish()
    assert rows(pv().positions_view(partial, "T1", at("14:00:05"))) == [
        ("A", 10, ("SELL", 4, "0.9800"), 6, "COMPRADA"),
        ("B", -10, ("BUY", 10, "1.5180"), 0, "ZERADA")]


def test_pv5_another_ticket_on_the_same_account_is_refused_in_words() -> None:
    """Duas boletas na mesma conta: a visão recusa, com os nomes; em contas diferentes, não."""
    module = pv()
    both = official("rapido", 9)
    for ticket, other in (("T1", "T2"), ("T2", "T1")):
        with pytest.raises(module.PositionsRefusal) as refusal:
            module.positions_view(both, ticket, at("14:00:08"))
        assert str(refusal.value) == f"outra boleta na mesma conta: {other}"
    alone = official("rapido", 1)
    assert rows(module.positions_view(alone, "T1", at("14:00:02"))) == [
        ("A", 10, None, 10, "COMPRADA"), ("B", -10, None, -10, "VENDIDA")]
    apart = unwinding()
    source = json.loads((FIXTURES / "calmo.roteiro.json").read_bytes())
    position = Position.model_validate_json(json.dumps(
        source["positions"][0] | {"account": "outra"}))
    draft = TicketDraft.model_validate_json(json.dumps(source["steps"][0]["draft"]))
    apart.open("T2", position, draft, at("14:00:02"))
    apart.open("T3", position, draft, at("14:00:02"))
    assert rows(module.positions_view(apart, "T1", at("14:00:02"))) == [
        ("A", 10, None, 10, "COMPRADA"), ("B", -10, None, -10, "VENDIDA")]
    with pytest.raises(module.PositionsRefusal) as refusal:
        module.positions_view(apart, "T2", at("14:00:02"))
    assert str(refusal.value) == "outra boleta na mesma conta: T3"


def test_pv6_execution_outside_the_snapshot_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Execução em série que a foto não tem não vira linha inventada: recusa com o nome."""
    module, session = pv(), unwinding()
    engine = session.engine("T1")
    stray = (LegProgress("Z", Side.BUY, 5, 5, 0, D("1.0000")),
             LegProgress("Y", Side.SELL, 5, 2, 0, D("1.0000")),
             LegProgress("A", Side.SELL, 5, 0, 5, None))
    monkeypatch.setattr(engine, "legs", lambda: stray)
    with pytest.raises(module.PositionsRefusal) as refusal:
        module.positions_view(session, "T1", at("14:00:02"))
    assert str(refusal.value) == "execução em série fora da foto: Y, Z"


def test_pv7_view_never_changes_session_engine_or_receipt() -> None:
    """Projetar não muda resumo nem recibo, e duas chamadas dão a mesma visão."""
    for name in ("bova_parcial", "leilao"):
        session, end = played(name)
        before = (session.summary(), list(dump_rows(session.receipt("T1"))))
        first = pv().positions_view(session, "T1", end)
        assert pv().positions_view(session, "T1", end) == first
        assert (session.summary(), list(dump_rows(session.receipt("T1")))) == before
        with pytest.raises(ValueError):
            first.linhas = ()


def test_pv8_clock_is_the_replay_clock() -> None:
    """Instante sem fuso ou fora da janela do cursor é recusado; fuso não muda a visão."""
    module, session = pv(), official("calmo", 1)
    for bad in (datetime(2026, 11, 23, 14, 0, 2), at("14:00:00"), at("14:00:06")):
        with pytest.raises(SessionRefusal):
            module.positions_view(session, "T1", bad)
    with pytest.raises(KeyError):
        module.positions_view(session, "T9", at("14:00:02"))
    local = datetime(2026, 11, 23, 11, 0, 2, tzinfo=timezone(timedelta(hours=-3)))
    view = module.positions_view(session, "T1", local)
    assert view == module.positions_view(session, "T1", at("14:00:02"))
    assert json.loads(view.model_dump_json())["instante"] == "2026-11-23T14:00:02Z"


def test_pv9_json_round_trip_published_schema_and_format() -> None:
    """A saída relê igual, recusa campo a mais, e o esquema gerado é o arquivo publicado."""
    module = pv()
    session, end = played("bova_parcial")
    view = module.positions_view(session, "T1", end)
    text = view.model_dump_json()
    assert module.PositionsView.model_validate_json(text) == view
    data = json.loads(text)
    assert list(data) == ["formato", "aviso", "boleta", "conta", "instante", "linhas"]
    assert list(data["linhas"][0]) == [
        "serie", "ativo", "tipo", "modalidade", "strike", "vencimento", "multiplicador",
        "saldo_inicial", "movimento", "saldo", "situacao"]
    assert data["linhas"][1] == {
        "serie": "BOVAA1550", "ativo": "BOVA11", "tipo": "CALL", "modalidade": "EUROPEAN",
        "strike": "155.00", "vencimento": "2027-01-15", "multiplicador": 1, "saldo_inicial": 0,
        "movimento": {"lado": "SELL", "lado_rotulo": "Venda", "quantidade": 100,
                      "preco_medio": "2.1000"},
        "saldo": -100, "situacao": "VENDIDA"}
    assert text.startswith('{"formato":1,')
    for bad in ("true", "1.0", '"1"', "2", "0", "null"):
        with pytest.raises(ValueError):
            module.PositionsView.model_validate_json(
                text.replace('"formato":1,', f'"formato":{bad},', 1))
    with pytest.raises(ValueError):
        module.PositionsView.model_validate_json(json.dumps(data | {"extra": 1}))
    schema = module.PositionsView.model_json_schema(mode="serialization")
    assert schema["additionalProperties"] is False
    assert all(body["additionalProperties"] is False for body in schema["$defs"].values()
               if body.get("type") == "object")
    generated = (json.dumps(schema, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    assert SCHEMA.read_bytes() == generated
    assert sha256(generated).hexdigest() == (
        "71d6fbee456cb7c6e4da6a5bd380abe31c747734698b430fbc27562545042af4")


def test_pv10_a_row_must_add_up_and_say_the_sign_of_its_balance() -> None:
    """O modelo recusa saldo que não fecha, situação trocada, linha vazia e movimento nulo."""
    module = pv()
    session, end = played("bova_parcial")
    view = module.positions_view(session, "T1", end)
    bad_rows = [{"saldo": 199}, {"saldo": -200}, {"saldo_inicial": 1}, {"situacao": "VENDIDA"},
                {"situacao": "ZERADA"}, {"movimento": None}, {"extra": 1},
                {"movimento": None, "saldo": 0, "situacao": "ZERADA"}]
    for change in bad_rows:
        broken = json.loads(view.model_dump_json())
        broken["linhas"][0] |= change
        with pytest.raises(ValueError):
            module.PositionsView.model_validate_json(json.dumps(broken))
    for change in ({"quantidade": 0}, {"quantidade": -200}, {"preco_medio": None},
                   {"lado": "SELL"}, {"lado": "HOLD"}):
        broken = json.loads(view.model_dump_json())
        broken["linhas"][0]["movimento"] |= change
        with pytest.raises(ValueError):
            module.PositionsView.model_validate_json(json.dumps(broken))
    flat = json.loads(view.model_dump_json())
    flat["linhas"][1] |= {"saldo_inicial": 100, "saldo": 0, "situacao": "ZERADA"}
    assert module.PositionsView.model_validate_json(json.dumps(flat)).linhas[1].saldo == 0
    for sign in ("COMPRADA", "VENDIDA"):
        with pytest.raises(ValueError):
            module.PositionsView.model_validate_json(json.dumps(
                flat | {"linhas": [flat["linhas"][0], flat["linhas"][1] | {"situacao": sign}]}))


def test_pv11_view_is_independent_of_the_callers_decimal_context() -> None:
    """Os bytes da visão não mudam sob precisão reduzida, com e sem armadilha."""
    session = unwinding()
    confirmed(session, "14:00:02")
    session.finish()
    with localcontext(Context()):
        expected = pv().positions_view(session, "T1", at("14:00:05")).model_dump_json()
    assert '"preco_medio":"1.5180"' in expected
    for trap in (True, False):
        with localcontext(Context(prec=2)) as context:
            context.traps[InvalidOperation] = trap
            assert pv().positions_view(session, "T1", at("14:00:05")).model_dump_json() == expected


def test_pv12_module_reads_the_ticket_domain_and_draws_nothing() -> None:
    """Só importa a boleta, pydantic e a biblioteca de tipos: nada de HTML, rede ou Mesa."""
    tree = ast.parse((ROOT / MODULE).read_text(encoding="utf-8"))
    names = sorted({alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
                   | {node.module or "" for node in ast.walk(tree)
                      if isinstance(node, ast.ImportFrom)})
    assert names == ["backend.derivatives.ticket.models", "backend.derivatives.ticket.session",
                     "backend.derivatives.ticket.view", "datetime", "decimal", "enum",
                     "json", "pydantic", "typing"]
    called = {node.func.attr for node in ast.walk(tree)
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    assert called <= {"check_time", "engine", "reading", "summary", "items", "legs", "get",
                      "append", "join", "loads"}
    assert pv().POSITIONS_VIEW_FORMAT == 1


def test_pv13_an_external_fact_on_the_account_makes_the_balance_unknown() -> None:
    """Exercício ou aviso de conformidade na conta: recusa com a série, nunca o saldo de antes."""
    session, end = played("bova_parcial")
    assert [row.saldo for row in pv().positions_view(session, "T1", end).linhas] == [200, -100]
    session.external("outra", "BOVAA1500", "f0", "exercise", -200, end)
    assert len(pv().positions_view(session, "T1", end).linhas) == 2
    session.external("sim", "BOVAA1500", "f1", "exercise", -200, end)
    session.external("sim", "BOVAA1450", "f2", "compliance", 1, end)
    with pytest.raises(pv().PositionsRefusal) as refusal:
        pv().positions_view(session, "T1", end)
    assert str(refusal.value) == "fato externo na conta, saldo desconhecido: BOVAA1450, BOVAA1500"
