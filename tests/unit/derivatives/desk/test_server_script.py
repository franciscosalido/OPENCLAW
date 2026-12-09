"""Script da Mesa ao vivo: o terminal decide, o servidor só mostra o que foi publicado (MESA-03)."""
import json
import socket
from collections.abc import Callable, Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from loguru import logger

import scripts.derivatives_desk_server as script
import scripts.derivatives_ticket_terminal as opener
from backend.derivatives.desk.board import Board, shell
from backend.derivatives.desk.chain_view import ChainView
from backend.derivatives.desk.page import DESK_STYLE, desk_body, desk_title
from backend.derivatives.desk.server import serve as real_serve
from backend.derivatives.ticket.gate import Action, HumanDecision, issue
from backend.derivatives.ticket.view import TicketView
from backend.derivatives.ticket.screen import render_ticket
from tests.unit.derivatives.desk.test_page import chain, ticket
from tests.unit.derivatives.desk.test_server import fetch
from tests.unit.derivatives.ticket.test_session import FIXTURES

Typed = Callable[[ThreadingHTTPServer], Iterator[str]]
DIGEST = "3ea0476d3961"


def point(name: str = "mesa_antiga", ticket_name: str = "T1", day: str = "2026-11-05",
          clock: str = "20:00:03") -> list[str]:
    """Argumentos do ponto de abertura de uma sessão."""
    return ["--replay", str(FIXTURES / f"{name}.replay.json"),
            "--roteiro", str(FIXTURES / f"{name}.roteiro.json"), "--passos", "1",
            "--avanca-ate", "2", "--boleta", ticket_name, "--instante", f"{day}T{clock}Z"]


def run(monkeypatch: pytest.MonkeyPatch, tela: Path, typed: Typed | None = None,
        *, args: list[str] | None = None, port: str = "0", strikes: str = "10",
        held: list[ThreadingHTTPServer] | None = None, boot: str | None = "t",
        ) -> tuple[int, list[str], list[str], list[ThreadingHTTPServer]]:
    """Roda o script; devolve código, o que o terminal disse, o que foi registrado e o servidor."""
    held = [] if held is None else held
    said: list[str] = []
    logged: list[str] = []
    def serve(board: Board, number: int) -> ThreadingHTTPServer:
        held.append(real_serve(board, number))
        return held[-1]

    def lines() -> Iterator[str]:
        yield from (typed(held[-1]) if typed else iter(()))

    monkeypatch.setattr(script, "serve", serve)
    sink = logger.add(lambda message: logged.append(message.record["message"]), level="INFO",
                      filter=script.__name__)
    try:
        code = script.main([*(args or point()), "--strikes", strikes, "--tela", str(tela),
                            "--porta", port], lines=lines(), say=said.append, boot=boot)
    finally:
        logger.remove(sink)
    return code, said, logged, held


def state(server: ThreadingHTTPServer) -> dict[str, object]:
    """O estado que a página buscaria agora."""
    status, _, body = fetch(server, "GET", "/estado")
    assert status == 200
    loaded: dict[str, object] = json.loads(body)
    return loaded


def test_ds1_the_page_follows_the_terminal_event_by_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cada «avancar» o estado servido é o miolo da Mesa daquele ponto, e a marca anda."""
    seen: list[dict[str, object]] = []
    pages: list[bytes] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        seen.append(state(server))
        pages.append(fetch(server, "GET", "/")[2])
        for _ in range(3):
            yield "avancar"
            seen.append(state(server))
        yield "sair"

    tela = tmp_path / "tela.html"
    code, said, logged, (server,) = run(monkeypatch, tela, typed)
    assert code == 0
    points = [(2, "20:00:03"), (3, "20:00:10"), (4, "20:00:20"), (5, "20:00:30")]
    views = [ticket(1, upto, clock, "mesa_antiga") for upto, clock in points]
    assert seen == [{"formato": 1, "marca": f"t.{n}", "miolo": desk_body(chain(), view)}
                    for n, view in enumerate(views, 1)]
    head, tail = shell(desk_title(chain()), views[0].aviso, DESK_STYLE)
    assert pages == [(head + desk_body(chain(), views[0]) + tail).encode("utf-8")]
    assert tela.read_text(encoding="utf-8") == render_ticket(views[-1])
    assert "Fita no evento 5." in said and said[1].startswith("T1 · Proposta · versão 1 · ")
    assert logged == [
        f"Mesa em http://127.0.0.1:{server.server_port}/ enquanto este terminal estiver aberto",
        "Mesa encerrada: a página deixa de receber resposta"]
    assert server.socket.fileno() == -1 and server.server_address[0] == "127.0.0.1"


def test_ds2_the_live_page_tells_an_old_quote_while_it_keeps_answering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No evento 4 a venda fica com cotação antiga e a página segue respondendo; no 5, sai."""
    bodies: list[str] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        for _ in range(3):
            yield "avancar"
            bodies.append(str(state(server)["miolo"]))
        yield "sair"

    assert run(monkeypatch, tmp_path / "tela.html", typed)[0] == 0
    old = ('<td data-campo="pernas.1.cotacao.idade_s" class="num cautela">18,0 s</td>',
           "Cautela: cotação antiga", ">Pode confirmar<")
    fresh, stale, renewed = bodies
    assert all(mark in stale for mark in old)
    assert 'data-campo="pernas.0.cotacao.idade_s" class="num">0,0 s<' in stale
    for body in (fresh, renewed):
        assert "cotação antiga" not in body and "class=\"num cautela\"" not in body
        assert ">Pode confirmar<" in body
    assert 'class="num">8,0 s<' in fresh and 'class="num">10,0 s<' in renewed


@pytest.mark.parametrize(("args", "strikes", "reason"), [
    (point("bova_calmo", day="2026-11-25", clock="14:00:02"), "10", "cadeia sem séries"),
    (point(ticket_name="T9"), "10", "boleta não aberta neste ponto do roteiro"),
    (point(), "-1", "número de strikes inválido"),
])
def test_ds3_a_refused_point_opens_no_server_and_no_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], strikes: str,
    reason: str,
) -> None:
    """Outro mundo, boleta ausente ou corte inválido: código 2, sem servidor e sem tela."""
    code, said, logged, held = run(monkeypatch, tmp_path / "tela.html", args=args,
                                   strikes=strikes)
    assert (code, said, logged, held) == (2, [], [f"Mesa não aberta: {reason}"], [])
    assert list(tmp_path.iterdir()) == []


def test_ds4_a_port_that_cannot_be_opened_is_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Porta ocupada ou fora da faixa: código 2, motivo dito, terminal não abre."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        busy = str(taken.getsockname()[1])
        code, said, logged, held = run(monkeypatch, tmp_path / "tela.html", port=busy)
    assert (code, said, held) == (2, [], []) and len(logged) == 1
    assert logged[0].startswith("Mesa não aberta: ")
    for wrong in ("70000", "-1"):
        code, said, logged, held = run(monkeypatch, tmp_path / "tela.html", port=wrong)
        assert (code, said, held) == (2, [], []) and logged[0].startswith("Mesa não aberta: ")
    assert list(tmp_path.iterdir()) == []


def test_ds5_the_server_closes_when_the_terminal_ends_for_any_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Terminal recusado na abertura ou defeito no meio: o servidor fecha de todo jeito."""
    tela = tmp_path / "tela.html"
    tela.write_text("minha", encoding="utf-8")
    code, said, logged, (server,) = run(monkeypatch, tela)
    assert (code, said) == (2, []) and server.socket.fileno() == -1
    assert state(server) == {"formato": 1, "marca": "t.1",
                             "miolo": desk_body(chain(), ticket(name="mesa_antiga"))}
    assert logged[-1] == "Mesa encerrada: a página deixa de receber resposta"
    assert tela.read_text(encoding="utf-8") == "minha"
    calls = 0

    def broken(chain_now: ChainView, view: TicketView) -> str:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise RuntimeError("defeito")
        return desk_body(chain_now, view)

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        yield "avancar"
        raise AssertionError("o terminal seguiu depois do defeito")

    monkeypatch.setattr(script, "desk_body", broken)
    held: list[ThreadingHTTPServer] = []
    with pytest.raises(RuntimeError, match="defeito"):
        run(monkeypatch, tmp_path / "outra.html", typed, held=held)
    assert calls == 3 and [one.socket.fileno() for one in held] == [-1]


def test_ds6_no_request_makes_a_decision_only_the_keyboard_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pedidos de todo tipo não emitem decisão; «confirmar» no teclado emite exatamente uma."""
    issued: list[Action] = []

    def spy(action: Action, **kwargs: Any) -> HumanDecision:
        issued.append(action)
        return issue(action, **kwargs)

    counts: list[int] = []
    labels: list[bool] = []

    def knock(server: ThreadingHTTPServer) -> None:
        for method in ("GET", "POST", "PUT", "DELETE", "PATCH"):
            for path in ("/", "/estado", "/confirmar", "/estado?confirmar=1"):
                fetch(server, method, path)
        counts.append(len(issued))
        labels.append("Boleta T1 · Em execução" in str(state(server)["miolo"]))

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        knock(server)
        yield "avancar"
        knock(server)
        yield f"confirmar 1 {DIGEST}"
        knock(server)
        yield "sair"

    monkeypatch.setattr(opener, "issue", spy)
    code, said, _, _ = run(monkeypatch, tmp_path / "tela.html", typed)
    assert code == 0 and counts == [0, 0, 1] and labels == [False, False, True]
    assert issued == [Action.EXECUTE]
    assert f"Confirmada a versão 1 (resumo {DIGEST})." in said


def test_ds7_each_start_marks_its_states_with_a_fresh_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duas partidas nunca dão a mesma marca: página aberta não confunde uma com a outra."""
    marks: list[str] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        marks.append(str(state(server)["marca"]))
        yield "sair"

    for n in range(3):
        assert run(monkeypatch, tmp_path / f"tela{n}.html", typed, boot=None)[0] == 0
    names = [mark.rsplit(".", 1) for mark in marks]
    assert [serial for _, serial in names] == ["1", "1", "1"]
    assert len({name for name, _ in names}) == 3 and all(len(name) == 8 for name, _ in names)
