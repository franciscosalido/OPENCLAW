"""Sessões oficiais da Mesa sobre as séries da cadeia sintética (MESA-02A e MESA-03)."""
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from typing import Any

from backend.derivatives.desk.chain_view import chain_view
from backend.derivatives.ticket.view import ticket_view
from tests.unit.derivatives.desk.test_chain_view import DATA, line
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_terminal import play
from tests.unit.derivatives.ticket.test_view import official

NAME = "mesa_trava"
FILES_SHA = {
    "mesa_trava.replay.json": "a955af85c97c3fcf7617c81b38330e50f762666eb45e05b3251a505e20ef5d60",
    "mesa_trava.roteiro.json": "c5383960e290b4445a3ad88d69a7b5741e18141a74605854d361068102f65492",
    "mesa_antiga.replay.json": "63ebd0329c02cedff25f20a688c105de05c536f6bae1f20e4d9e3eca03e71c11",
    "mesa_antiga.roteiro.json": "94ff26dbce8e672d9d22f82eae0a85b73ab3898598d0627a56c773f178bbdbb5",
    "mesa_montagem.replay.json":
        "a128d4bf604ae43bcbb9eba6ea452eebf78e2a2efc729a549bae9d6242cb7a5c",
    "mesa_montagem.roteiro.json":
        "4385e95da0d5852e93e19bddaac896849ce2ab50b018ff5542ba950f9fdbe74c",
    "mesa_parcial.replay.json": "55076c67d1024ecf4b979f10b6af771569adefce26f39b4891443de54a415b18",
    "mesa_parcial.roteiro.json": "7c595b804c7645230e06150bf1a9d5e3828ed7f1daa493a36eb14cb5c7b33d59",
}
OLD = "mesa_antiga"
DIGEST = "fd1fa10e0dd41478b2a52e17d237a06c4e41f59042e6ae0ff9afd3aadee62d84"
BUY, SELL = "BOVAK1500", "BOVAK1550"


def loaded(kind: str, name: str = NAME) -> Any:
    """A fita ou o roteiro de uma sessão da Mesa, como JSON."""
    return json.loads((FIXTURES / f"{name}.{kind}.json").read_text(encoding="utf-8"))


def at(clock: str) -> datetime:
    """Instante UTC do pregão sintético da cadeia."""
    return datetime.fromisoformat(f"2026-11-05T{clock}+00:00")


def test_ms1_the_session_files_are_fixed() -> None:
    """Fitas e roteiros da Mesa têm bytes fixados, como as outras sessões oficiais."""
    for name, expected in FILES_SHA.items():
        assert hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest() == expected, name
    assert sorted(p.name for p in FIXTURES.glob("mesa_*")) == sorted(FILES_SHA)


def test_ms2_every_quote_on_the_tape_is_the_quote_on_the_chain() -> None:
    """A fita e a cadeia contam a mesma história: mesma série, mesmo bid, mesmo ask."""
    chain = {row["symbol"]: row for row in DATA["rows"]}
    events = loaded("replay")["events"]
    assert [(e["seq"], e["symbol"]) for e in events] == [
        (1, BUY), (2, SELL), (3, BUY), (4, SELL)]
    for event in events:
        row = chain[event["symbol"]]
        assert event["type"] == "quote" and event["phase"] == "CONTINUOUS"
        assert (D(event["bid"]), D(event["ask"])) == (D(row["bid"]), D(row["ask"])), event
    photo = datetime.fromisoformat(DATA["as_of"]).astimezone(UTC)
    stamps = [datetime.fromisoformat(e["ts"]) for e in events]
    assert stamps == sorted(stamps) and photo < stamps[0]
    assert {stamp.date() for stamp in stamps} == {photo.date()}
    assert stamps[-1] < datetime.fromisoformat(loaded("replay")["session_close"])


def test_ms3_the_series_terms_are_the_terms_on_the_chain() -> None:
    """Strike, tipo, modalidade, ativo e vencimento do roteiro são os da cadeia publicada."""
    chain = {row["symbol"]: row for row in DATA["rows"]}
    (position,) = loaded("roteiro")["positions"]
    assert [h["symbol"] for h in position["holdings"]] == [BUY, SELL]
    assert position["pairs"] == [[BUY, SELL]]
    for holding in position["holdings"]:
        row = chain[holding["symbol"]]
        assert (D(holding["strike"]), holding["kind"], holding["style"]) == (
            D(row["strike"]), row["kind"], row["exercise_style"])
        assert (holding["underlying"], holding["expiry"]) == (
            DATA["underlying"], DATA["expiry"])
        assert (holding["balance"], holding["multiplier"]) == (0, 1)
    view = chain_view(DATA, around=10)
    assert line(view, "150.0").call.serie == BUY and line(view, "155.0").call.serie == SELL


def test_ms4_the_ticket_is_a_call_debit_spread_at_the_chain_prices() -> None:
    """Proposta: compra a 150 ao ask da cadeia, vende a 155 ao bid; pode confirmar."""
    session = official(NAME, 1)
    view = ticket_view(session, "T1", at("20:00:03"))
    assert (view.estado, view.rotulo, view.versao, view.resumo) == (
        "DRAFT", "Proposta", 1, DIGEST)
    assert (view.avanco.situacao, view.avanco.motivo, view.foto_cotacao) == (
        "PODE_CONFIRMAR", None, "mesa-trava-2")
    assert [(leg.serie, leg.lado, leg.quantidade, leg.preco_limite, leg.modalidade,
             leg.strike, leg.vencimento.isoformat()) for leg in view.pernas] == [
        (BUY, "BUY", 100, D("3.09"), "EUROPEAN", D("150.00"), "2026-11-19"),
        (SELL, "SELL", 100, D("1.05"), "EUROPEAN", D("155.00"), "2026-11-19")]
    assert view.custo is not None and view.risco is not None
    assert (view.custo.liquido_assinado, view.custo.natureza, view.custo.bruto_teto) == (
        D("204.00"), "DEBITO", D("414.00"))
    expiry = view.risco.vencimento
    assert expiry is not None and view.risco.exposicao_montagem == D("309.00")
    assert (expiry.pior_resultado, expiry.melhor_resultado, expiry.equilibrios) == (
        D("-204.00"), D("296.00"), (D("152.04"),))
    assert view.mercado.nivel == "OK" and view.ordens == ()


def test_ms5_the_script_confirms_and_the_tape_fills_both_legs() -> None:
    """Roteiro inteiro: confirma, a compra executa, a venda executa, boleta concluída."""
    session = official(NAME, 2)
    session.advance_to(4)
    view = ticket_view(session, "T1", at("20:00:06"))
    assert (view.estado, view.rotulo, view.resumo) == ("COMPLETED", "Concluída", DIGEST)
    assert [(order.ordem, order.rotulo) for order in view.ordens] == [
        (f"T1:{BUY}:1", "Ordem totalmente executada"),
        (f"T1:{SELL}:1", "Ordem totalmente executada")]
    done = [leg.execucao for leg in view.pernas]
    assert all(row is not None for row in done)
    assert [(row.assinada, row.executada, row.aberta, row.restante, row.preco_medio)
            for row in done if row is not None] == [
        (100, 100, 0, 0, D("3.0900")), (100, 100, 0, 0, D("1.0500"))]


def test_ms6_the_terminal_runs_the_session_from_the_keyboard(tmp_path: Path) -> None:
    """Pelo teclado: confirma a versão 1, avança duas vezes, e a boleta conclui."""
    code, said, tela = play(tmp_path, NAME, 2, "20:00:03", f"confirmar 1 {DIGEST[:12]}",
                            "avancar", "avancar", "sair", day="2026-11-05")
    assert code == 0
    assert said[1] == ("T1 · Proposta · versão 1 · resumo fd1fa10e0dd4 · "
                       "05/11/2026 20:00:03 UTC · Pode confirmar")
    states = [text for text in said if text.startswith("T1 · ")]
    assert [text.split(" · ")[1] for text in states] == [
        "Proposta", "Em execução", "Em execução", "Concluída"]
    assert "Fita no evento 3." in said and "Fita no evento 4." in said
    assert f"Ordens: T1:{BUY}:1, Ordem totalmente executada; T1:{SELL}:1, " \
           "Ordem totalmente executada." == said[-1]
    assert tela.read_text(encoding="utf-8").count(BUY) >= 1


def test_ms7_the_old_quote_session_lives_in_the_same_world_as_the_chain() -> None:
    """`mesa_antiga`: mesmas séries, mesmos preços e mesma proposta; só a fita é outra."""
    chain = {row["symbol"]: row for row in DATA["rows"]}
    events = loaded("replay", OLD)["events"]
    assert [(e["seq"], e["ts"][-9:-1], e["symbol"]) for e in events] == [
        (1, "20:00:01", BUY), (2, "20:00:02", SELL), (3, "20:00:10", BUY),
        (4, "20:00:20", BUY), (5, "20:00:30", SELL), (6, "20:00:31", BUY)]
    for event in events:
        row = chain[event["symbol"]]
        assert event["type"] == "quote" and event["phase"] == "CONTINUOUS"
        assert (D(event["bid"]), D(event["ask"])) == (D(row["bid"]), D(row["ask"])), event
    assert loaded("replay", OLD)["session_close"] == loaded("replay")["session_close"]
    script, base = loaded("roteiro", OLD), loaded("roteiro")
    assert script["positions"] == base["positions"]
    assert script["decision_ttl_s"] == base["decision_ttl_s"] and len(script["steps"]) == 1
    draft = dict(base["steps"][0]["draft"], quote_snapshot_id="mesa-antiga-2")
    assert script["steps"] == [dict(base["steps"][0], draft=draft)]


def test_ms8_one_leg_grows_old_warns_without_blocking_and_is_renewed() -> None:
    """A venda passa do limite de idade no evento 4: avisa, não bloqueia; no 5, renova."""
    session = official(OLD, 1)
    story = []
    for seq, clock in ((2, "20:00:03"), (3, "20:00:10"), (4, "20:00:20"), (5, "20:00:30"),
                       (6, "20:00:31")):
        session.advance_to(seq)
        view = ticket_view(session, "T1", at(clock))
        assert (view.rotulo, view.avanco.situacao, view.limite_idade_s) == (
            "Proposta", "PODE_CONFIRMAR", 15.0)
        story.append((view.mercado.nivel, *((leg.cotacao.idade_s, leg.guarda.motivos)
                                            for leg in view.pernas if leg.cotacao)))
    old = ("cotação antiga",)
    assert story == [
        ("OK", (2.0, ()), (1.0, ())), ("OK", (0.0, ()), (8.0, ())),
        ("CAUTION", (0.0, ()), (18.0, old)), ("OK", (10.0, ()), (0.0, ())),
        ("OK", (0.0, ()), (1.0, ()))]


MOUNT = "mesa_montagem"
LONGS = {"BOVAK1475", "BOVAK1500", "BOVAW1500"}
NO_QUOTE = "BOVAK1545"


def test_ms9_the_assembly_session_tells_the_story_of_the_chain() -> None:
    """Sessão de montagem (MESA-04B): cada cotação e cada série são as da cadeia publicada."""
    chain = {row["symbol"]: row for row in DATA["rows"]}
    events = loaded("replay", MOUNT)["events"]
    script = loaded("roteiro", MOUNT)
    (position,) = script["positions"]
    held = [h["symbol"] for h in position["holdings"]]
    assert held == sorted(held) and len(held) == len(set(held)) == 9
    assert [e["seq"] for e in events] == list(range(1, 11))
    assert [e["ts"][-9:-1] for e in events] == [f"20:00:{n:02d}" for n in (*range(1, 9), 11, 12)]
    assert [e["symbol"] for e in events[6:]] == [BUY, SELL, BUY, SELL]
    assert {e["symbol"] for e in events} == set(held) - {NO_QUOTE}
    for event in events:
        row = chain[event["symbol"]]
        assert event["type"] == "quote" and event["phase"] == "CONTINUOUS"
        assert (D(event["bid"]), D(event["ask"])) == (D(row["bid"]), D(row["ask"])), event
    for holding in position["holdings"]:
        row = chain[holding["symbol"]]
        assert (D(holding["strike"]), holding["kind"], holding["style"]) == (
            D(row["strike"]), row["kind"], row["exercise_style"])
        assert (holding["underlying"], holding["expiry"]) == (DATA["underlying"], DATA["expiry"])
        assert (holding["balance"], holding["multiplier"]) == (0, 1)
    pairs = [tuple(pair) for pair in position["pairs"]]
    longs, shorts = {long for long, _ in pairs}, {short for _, short in pairs}
    assert longs == LONGS and not longs & shorts and longs | shorts == set(held)
    assert len(pairs) == len(set(pairs)) == 10
    for long, short in pairs:
        assert chain[long]["kind"] == chain[short]["kind"]
        assert D(chain[long]["strike"]) != D(chain[short]["strike"])
    shown = {side.serie for row in chain_view(DATA, around=10).linhas
             for side in (row.call, row.put) if side}
    assert set(held) <= shown
    opening, confirming = script["steps"]
    assert (opening["after_seq"], opening["do"], confirming["do"]) == (8, "open", "confirm")
    assert D(opening["draft"]["gross_cap"]) == D("600.00")


def test_ms10_the_assembly_ticket_opens_as_the_call_spread_with_room_under_the_cap() -> None:
    """Abertura: a mesma trava da `mesa_trava`, com teto bruto de 600,00 para haver o que montar."""
    view = ticket_view(official(MOUNT, 1), "T1", at("20:00:10"))
    assert [(leg.serie, leg.lado, leg.quantidade, leg.preco_limite) for leg in view.pernas] == [
        (BUY, "BUY", 100, D("3.09")), (SELL, "SELL", 100, D("1.05"))]
    assert (view.custo.liquido_assinado, view.custo.bruto_teto) == (D("204.00"), D("600.00"))
    assert view.avanco.situacao == "PODE_CONFIRMAR" and view.versao == 1
    assert view.risco.exposicao_montagem == D("309.00")
