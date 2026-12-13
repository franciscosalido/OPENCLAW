"""Prova do M2 na Mesa (MESA-05.2): confirmar, reusar a confirmação velha, parar no meio."""
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal as D
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from backend.derivatives.ticket.view import ticket_view
from tests.unit.derivatives.desk.test_chain_view import DATA
from tests.unit.derivatives.desk.test_mesa_session import at, loaded
from tests.unit.derivatives.desk.test_server_script import point, run, state
from tests.unit.derivatives.ticket.test_view import official

NAME, BUY, SELL = "mesa_parcial", "BOVAK1500", "BOVAK1550"
FIRST, SECOND = "7bee429f3150", "e4006e12cb7e"
PROOF = ["alterar BOVAK1500 preco 3,10", f"confirmar 1 {FIRST}", f"confirmar 2 {SECOND}",
         "avancar", "avancar", "avancar", f"cancelar T1:{SELL}:1", "avancar", "avancar"]
CELL = re.compile(r'<td data-campo="([^"]+)"[^>]*>(.*?)</td>')


def cells(html: str) -> dict[str, str]:
    """Texto de cada célula marcada da página."""
    return dict(CELL.findall(html))


def test_mp1_the_partial_tape_starts_on_the_chain_and_only_then_thins_and_falls() -> None:
    """Fita e roteiro da prova: a mesma trava, 200 por perna; a venda só acha 100 a 1,05."""
    chain = {row["symbol"]: row for row in DATA["rows"]}
    events = loaded("replay", NAME)["events"]
    assert [(e["seq"], e["symbol"]) for e in events] == [
        (1, BUY), (2, SELL), (3, BUY), (4, SELL), (5, SELL), (6, BUY), (7, SELL), (8, BUY)]
    for event in events[:3] + events[5::2]:
        row = chain[event["symbol"]]
        assert (D(event["bid"]), D(event["ask"]), event["bid_size"]) == (
            D(row["bid"]), D(row["ask"]), 500), event
    assert (events[3]["bid"], events[3]["bid_size"]) == ("1.05", 100)
    assert [(e["bid"], e["ask"]) for e in (events[4], events[6])] == [("1.03", "1.06")] * 2
    photo = datetime.fromisoformat(DATA["as_of"]).astimezone(UTC)
    stamps = [datetime.fromisoformat(e["ts"]) for e in events]
    assert stamps == sorted(stamps) and photo < stamps[0]
    assert stamps[-1] < datetime.fromisoformat(loaded("replay", NAME)["session_close"])
    view = ticket_view(official(NAME, 1), "T1", at("20:00:03"))
    assert [(leg.serie, leg.lado, leg.quantidade, leg.preco_limite) for leg in view.pernas] == [
        (BUY, "BUY", 200, D("3.09")), (SELL, "SELL", 200, D("1.05"))]
    assert (view.custo.liquido_assinado, view.custo.bruto_teto) == (D("420.00"), D("840.00"))
    assert view.avanco.situacao == "PODE_CONFIRMAR" and view.resumo[:12] == FIRST


def test_mp2_the_desk_opens_with_the_two_books(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Antes de qualquer comando: nenhuma posição, e o recibo íntegro com a prévia 1."""
    seen: list[str] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        seen.append(str(state(server)["miolo"]))
        yield "sair"

    code, *_ = run(monkeypatch, tmp_path / "tela.html", typed, args=point(NAME))
    (body,) = seen
    assert code == 0 and re.findall(r'<a href="#([a-z]+)">', body) == [
        "cadeia", "boleta", "posicoes", "recibo"]
    assert 'data-campo="posicoes.vazio"' in body and 'data-campo="posicoes.0.' not in body
    got = cells(body)
    assert (got["recibo.0.rotulo"], got["recibo.0.detalhe"]) == (
        "Prévia", f"versão 1 · resumo {FIRST}")
    assert "recibo.1.rotulo" not in got
    assert "Cadeia íntegra: 1 evento conferido elo a elo" in body


def test_mp3_confirm_reuse_the_old_one_and_stop_in_the_middle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A confirmação velha é recusada à vista; compra, venda parcial e saldo cancelado batem."""
    seen: list[str] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        yield from PROOF
        seen.append(str(state(server)["miolo"]))
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "tela.html", typed, args=point(NAME))
    assert code == 0
    assert said[said.index("Recusada pelo motor: resumo divergente.") + 1] == (
        f"Você confirmou a versão 1; a boleta está na versão 2 (resumo {SECOND}).")
    assert f"Confirmada a versão 2 (resumo {SECOND})." in said
    assert f"Cancelamento confirmado: ordem T1:{SELL}:1." in said
    got = cells(seen[0])
    assert [got[f"posicoes.0.{key}"] for key in ("serie", "quantidade", "preco_medio", "saldo",
                                                 "situacao")] == [
        BUY, "200", "3,0900", "200", "Comprada"]
    assert [got[f"posicoes.1.{key}"] for key in ("serie", "quantidade", "preco_medio", "saldo",
                                                 "situacao")] == [
        SELL, "100", "1,0500", "-100", "Vendida"]
    labels = [got[f"recibo.{n}.rotulo"] for n in range(11)]
    assert labels == [
        "Prévia", "Prévia", "Confirmação", "Início da execução", "Ordem aberta",
        "Execução total", "Ordem aberta", "Execução parcial", "Pedido de cancelamento",
        "Ordem cancelada", "Parada"]
    assert [got[f"recibo.{n}.detalhe"] for n in (0, 1)] == [
        f"versão 1 · resumo {FIRST}", f"versão 2 · resumo {SECOND}"]
    fills = {got[f"recibo.{n}.ordem"]: int(got[f"recibo.{n}.quantidade"]) for n in (5, 7)}
    assert fills == {f"T1:{BUY}:1": 200, f"T1:{SELL}:1": 100}
    assert (got["recibo.9.ordem"], got["recibo.9.estado"]) == (f"T1:{SELL}:1", "Ordem cancelada")
    assert got["recibo.7.preco"] == "1,05" and got["recibo.5.preco"] == "3,09"
    sell = {key: got[f"pernas.1.execucao.{key}"] for key in ("assinada", "executada", "aberta",
                                                            "restante")}
    assert sell == {"assinada": "200", "executada": "100", "aberta": "0", "restante": "100"}
    assert int(sell["executada"]) == fills[f"T1:{SELL}:1"] == -int(got["posicoes.1.saldo"])
    assert int(sell["assinada"]) - int(sell["executada"]) == int(sell["restante"]) == 100
    assert int(got["pernas.0.execucao.executada"]) == fills[f"T1:{BUY}:1"] == int(
        got["posicoes.0.saldo"])
    assert "Cadeia íntegra: 11 eventos conferidos elo a elo" in seen[0]
