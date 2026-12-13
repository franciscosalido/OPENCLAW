"""Script da Mesa ao vivo: teclado e página pedem; o terminal, numa fila só, decide."""
import importlib
import json
import re
import socket
import threading
from collections.abc import Callable, Iterator
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from loguru import logger

import scripts.derivatives_desk_page as page_script
import scripts.derivatives_desk_server as script
import scripts.derivatives_ticket_terminal as opener
from backend.derivatives.desk import actions as desk_actions
from backend.derivatives.desk import page as desk_page
from backend.derivatives.desk.actions import ACTIONS_STYLE, actions
from backend.derivatives.desk.board import FROZEN, Board, shell
from backend.derivatives.desk.chain_view import ChainView
from backend.derivatives.desk.door import DOOR
from backend.derivatives.desk.page import DESK_STYLE, desk_body, desk_title
from backend.derivatives.desk.server import Ask
from backend.derivatives.desk.server import serve as real_serve
from backend.derivatives.desk.turns import ECHO, STALE
from backend.derivatives.ticket.gate import Action, HumanDecision, issue
from backend.derivatives.ticket.receipt import ReceiptEvent
from backend.derivatives.ticket.screen import render_ticket
from backend.derivatives.ticket.session import ReplaySession
from backend.derivatives.ticket.state import Event
from backend.derivatives.ticket.terminal import HELP
from backend.derivatives.ticket.view import TicketView
from tests.unit.derivatives.desk.test_page import chain, ticket
from tests.unit.derivatives.desk.test_server import fetch, post
from tests.unit.derivatives.ticket.test_screen import read
from tests.unit.derivatives.ticket.test_session import FIXTURES
from tests.unit.derivatives.ticket.test_view import official

Typed = Callable[[ThreadingHTTPServer], Iterator[str]]
DIGEST = "3ea0476d3961"
KEYS, PAGE = "teclado", "página"


def live(view: TicketView, session: ReplaySession) -> str:
    """Miolo da Mesa viva: o da página estática, o aviso de congelada, as ações e os livros."""
    return desk_body(chain(), view, FROZEN, actions(view), desk_actions.drafting(view),
                     ledger=page_script.readings(session, view))


def at_point(upto: int, clock: str, name: str = "mesa_antiga") -> tuple[TicketView, str]:
    """A boleta T1 da sessão no ponto pedido e o miolo vivo dela, da mesma sessão."""
    session = official(name, 1)
    session.advance_to(upto)
    view = ticket(1, upto, clock, name)
    return view, live(view, session)


def point(name: str = "mesa_antiga", ticket_name: str = "T1", day: str = "2026-11-05",
          clock: str = "20:00:03") -> list[str]:
    """Argumentos do ponto de abertura de uma sessão."""
    return ["--replay", str(FIXTURES / f"{name}.replay.json"),
            "--roteiro", str(FIXTURES / f"{name}.roteiro.json"), "--passos", "1",
            "--avanca-ate", "2", "--boleta", ticket_name, "--instante", f"{day}T{clock}Z"]


def run(monkeypatch: pytest.MonkeyPatch, tela: Path, typed: Typed | None = None,
        *, args: list[str] | None = None, port: str = "0", strikes: str = "10",
        held: list[ThreadingHTTPServer] | None = None, boot: str | None = "t",
        said: list[str] | None = None,
        ) -> tuple[int, list[str], list[str], list[ThreadingHTTPServer]]:
    """Roda o script; devolve código, o que o terminal disse, o que foi registrado e o servidor."""
    held = [] if held is None else held
    said = [] if said is None else said
    logged: list[str] = []

    def serve(board: Board, number: int, secret: str, ask: Ask) -> ThreadingHTTPServer:
        held.append(quick(real_serve(board, number, secret, ask)))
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


def quick(server: ThreadingHTTPServer) -> ThreadingHTTPServer:
    """O mesmo servidor, que percebe o fechamento em 10 ms em vez de meio segundo (só no teste)."""
    setattr(server, "serve_forever", partial(server.serve_forever, 0.01))
    return server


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
    views, bodies = zip(*(at_point(upto, clock) for upto, clock in points), strict=True)
    assert seen == [{"formato": 1, "marca": f"t.{n}", "miolo": body}
                    for n, body in enumerate(bodies, 1)]
    (secret,) = re.findall(r'<meta name="mesa-segredo" content="([^"]*)">',
                           pages[0].decode("utf-8"))
    ledger_style = importlib.import_module("backend.derivatives.desk.ledger").LEDGER_STYLE
    style = DESK_STYLE + desk_page.OFFER_STYLE + ACTIONS_STYLE + ledger_style
    head, tail = shell(desk_title(chain()), views[0].aviso, style, secret)
    assert pages == [(head + bodies[0] + tail).encode("utf-8")]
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
    assert state(server) == {"formato": 1, "marca": "t.1", "miolo": at_point(2, "20:00:03")[1]}
    assert logged[-1] == "Mesa encerrada: a página deixa de receber resposta"
    assert tela.read_text(encoding="utf-8") == "minha"
    calls = 0

    def broken(chain_now: ChainView, view: TicketView, before: str, after: str,
               pick: bool, ledger: Any = None) -> str:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise RuntimeError("defeito")
        return desk_body(chain_now, view, before, after, pick, ledger=ledger)

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        yield "avancar"
        raise AssertionError("o terminal seguiu depois do defeito")

    monkeypatch.setattr(script, "desk_body", broken)
    held: list[ThreadingHTTPServer] = []
    with pytest.raises(RuntimeError, match="defeito"):
        run(monkeypatch, tmp_path / "outra.html", typed, held=held)
    assert calls == 3 and [one.socket.fileno() for one in held] == [-1]


def test_ds6_no_request_without_the_whole_barrier_makes_a_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem passar a barreira inteira, nenhum pedido emite decisão; o teclado emite exatamente uma."""
    issued: list[Action] = []

    def spy(action: Action, **kwargs: Any) -> HumanDecision:
        issued.append(action)
        return issue(action, **kwargs)

    counts: list[int] = []
    labels: list[bool] = []

    def knock(server: ThreadingHTTPServer) -> None:
        for method in ("GET", "POST", "PUT", "DELETE", "PATCH"):
            for path in ("/", "/estado", "/confirmar", "/estado?confirmar=1", "/acao"):
                fetch(server, method, path)
        line, mark = f"confirmar 1 {DIGEST}", str(state(server)["marca"])
        secret = {"X-Mesa-Segredo": key(server)}
        assert post(server, line, mark=mark)[0] == 403
        for lacking in ("Origin", "X-Mesa-Marca", "Content-Length"):
            assert post(server, line, mark=mark, headers=secret, drop=(lacking,))[0] in (400, 403)
        assert post(server, line, mark=mark, headers={**secret, "Sec-Fetch-Site": "cross-site"}
                    )[0] == 403
        assert post(server, line, mark=mark, headers={**secret, "Origin": "http://evil.example"}
                    )[0] == 403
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


def key(server: ThreadingHTTPServer) -> str:
    """O segredo da partida, lido de onde a página o lê: a `meta` do documento."""
    page = fetch(server, "GET", "/")[2].decode("utf-8")
    (found,) = re.findall(r'<meta name="mesa-segredo" content="([^"]*)">', page)
    return str(found)


def page(server: ThreadingHTTPServer, line: str, mark: str | None = None,
         secret: str | None = None) -> tuple[int, list[str]]:
    """Pedido como o da página: segredo do documento e a marca dada (ou a do estado de agora)."""
    seen = str(state(server)["marca"]) if mark is None else mark
    status, _, body, _ = post(server, line, mark=seen, headers={
        "X-Mesa-Segredo": key(server) if secret is None else secret})
    return status, body.decode("utf-8").splitlines()


class Talk:
    """Resultado de uma conversa: o que foi dito, o estado final e os recibos inteiros."""

    def __init__(self) -> None:
        self.answers: list[list[str]] = []
        self.final: dict[str, object] = {}
        self.kinds: list[Event] = []
        self.receipt: list[ReceiptEvent] = []
        self.facts: list[ReceiptEvent] = []
        self.said: list[str] = []


def talk(monkeypatch: pytest.MonkeyPatch, tela: Path, steps: list[tuple[str, str]],
         name: str = "mesa_trava") -> Talk:
    """Roda os passos, cada um pelo teclado ou pela página, e guarda o que o terminal disse."""
    result = Talk()
    sessions: list[ReplaySession] = []

    class Spy(ReplaySession):
        """Sessão de verdade que se deixa achar depois, para o teste ler o recibo."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            sessions.append(self)

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        for origin, line in steps:
            start = len(result.said)
            if origin == KEYS:
                yield line
                result.answers.append(result.said[start:])
            else:
                status, lines = page(server, line)
                assert status == 200 and result.said[start] == ECHO + line
                assert result.said[start + 1:] == lines
                result.answers.append(lines)
        result.final = state(server)
        yield "sair"

    monkeypatch.setattr(opener, "ReplaySession", Spy)
    assert run(monkeypatch, tela, typed, args=point(name), said=result.said)[0] == 0
    result.receipt = list(sessions[-1].receipt("T1").events)
    result.facts = list(sessions[-1].facts.events)
    result.kinds = [event.kind for event in result.receipt]
    return result


GOOD = "fd1fa10e0dd4"
ORDER = "T1:BOVAK1500:1"
CASES: list[tuple[list[str], str, str]] = [
    ([], "confirmar 9 " + GOOD, "Versão desconhecida nesta boleta. Nada foi enviado ao motor."),
    ([], "confirmar x " + GOOD, "Versão desconhecida nesta boleta. Nada foi enviado ao motor."),
    ([], "confirmar 1 " + GOOD[:11], "O resumo digitado não é o da versão 1: confira os 12 "
     "caracteres da tela. Nada foi enviado ao motor."),
    ([], "confirmar 1 000000000000", "O resumo digitado não é o da versão 1: confira os 12 "
     "caracteres da tela. Nada foi enviado ao motor."),
    ([], "confirmar", HELP), ([], "confirmar 1", HELP), ([], "alterar", HELP),
    ([], "alterar limite", HELP), ([], "cancelar", HELP), ([], "avancar 2", HELP),
    ([], "alterar BOVAK9999 preco 3,10", "Alteração recusada: série ou valor inválido."),
    ([], "alterar BOVAK1500 preco abc", "Alteração recusada: série ou valor inválido."),
    ([], "alterar BOVAK1500 quantidade 1,5", "Alteração recusada: série ou valor inválido."),
    ([], "alterar BOVAK1500 quantidade 0", "Alteração recusada: valor fora do permitido."),
    ([], "alterar BOVAK1500 preco 3,10",
     "Alteração aceita: versão nova; a confirmação anterior não vale."),
    ([], "alterar limite 205", "Alteração aceita: versão nova; a confirmação anterior não vale."),
    ([], "cancelar " + ORDER, "Ordem desconhecida nesta boleta. Nada foi enviado ao motor."),
    ([], "confirmar 1 " + GOOD, f"Confirmada a versão 1 (resumo {GOOD})."),
    (["confirmar 1 " + GOOD], "confirmar 1 " + GOOD, "Recusada pelo motor: estado incompatível."),
    (["confirmar 1 " + GOOD], "cancelar " + ORDER,
     f"Cancelamento pedido para a ordem {ORDER}; vale quando o simulador confirmar."),
    (["confirmar 1 " + GOOD, "cancelar " + ORDER], "cancelar " + ORDER,
     "Recusada pelo motor: ordem não cancelável."),
    (["confirmar 1 " + GOOD], "alterar BOVAK1500 preco 3,10",
     "Alteração recusada: estado incompatível."),
    (["alterar BOVAK1500 preco 3,10"], "confirmar 1 " + GOOD,
     "Recusada pelo motor: limites assinados."),
    (["avancar", "avancar"], "avancar", "A fita acabou."),
    ([], "avancar", "Fita no evento 3."),
]


@pytest.mark.parametrize(("before", "line", "first"), CASES,
                         ids=[f"{len(case[0])}_{case[1].replace(' ', '_')}" for case in CASES])
def test_ds8_the_page_gets_the_same_sentences_the_keyboard_gets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, before: list[str], line: str, first: str,
) -> None:
    """Paridade: a mesma linha, pelo teclado ou pela página, dá as mesmas frases e o mesmo recibo."""
    typed = talk(monkeypatch, tmp_path / "a.html", [*((KEYS, text) for text in before),
                                                    (KEYS, line)])
    asked = talk(monkeypatch, tmp_path / "b.html", [*((KEYS, text) for text in before),
                                                    (PAGE, line)])
    only = talk(monkeypatch, tmp_path / "c.html", [*((PAGE, text) for text in before),
                                                   (PAGE, line)])
    assert typed.answers[-1][0] == first
    assert typed.answers == asked.answers == only.answers
    assert typed.final == asked.final == only.final
    assert typed.kinds == asked.kinds == only.kinds
    assert typed.receipt == asked.receipt == only.receipt and typed.receipt
    assert typed.facts == asked.facts == only.facts
    assert [text for text in asked.said if text.startswith(ECHO)] == [ECHO + line]
    assert not any(text.startswith(ECHO) for text in typed.said)


def test_ds9_a_request_made_from_a_screen_that_is_no_longer_current_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Marca velha, mesmo com versão e resumo ainda válidos: recusa do executor, nada no motor."""
    got: list[tuple[int, list[str]]] = []
    marks: list[str] = []
    result = Talk()

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        marks.append(str(state(server)["marca"]))
        yield "avancar"
        marks.append(str(state(server)["marca"]))
        for mark in (marks[0], "x.2", "t.3", "", "T.2"):
            got.append(page(server, "confirmar 1 " + GOOD, mark=mark))
        marks.append(str(state(server)["marca"]))
        got.append(page(server, "confirmar 1 " + GOOD, mark=marks[1]))
        marks.append(str(state(server)["marca"]))
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "t.html", typed, args=point("mesa_trava"),
                           said=result.said)
    assert code == 0 and marks == ["t.1", "t.2", "t.2", "t.3"]
    assert got[:5] == [(200, [STALE])] * 5
    assert got[5][0] == 200 and got[5][1][0] == f"Confirmada a versão 1 (resumo {GOOD})."
    assert said.count(STALE) == 5 and said.count(ECHO + "confirmar 1 " + GOOD) == 6
    assert sum(text.startswith("Confirmada") for text in said) == 1


def confirms(monkeypatch: pytest.MonkeyPatch, tela: Path, typed: Typed) -> tuple[list[str], int]:
    """Roda a sessão `mesa_trava`; devolve o que o terminal disse e quantas confirmações o recibo tem."""
    sessions: list[ReplaySession] = []

    class Spy(ReplaySession):
        """Sessão de verdade que se deixa achar depois, para o teste ler o recibo."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            sessions.append(self)

    monkeypatch.setattr(opener, "ReplaySession", Spy)
    code, said, _, _ = run(monkeypatch, tela, typed, args=point("mesa_trava"))
    assert code == 0
    kinds = [event.kind for event in sessions[-1].receipt("T1").events]
    return said, kinds.count(Event.CONFIRM)


def test_ds10_the_same_confirmation_twice_is_accepted_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duplicidade pelo fio: o mesmo pedido repetido, com a marca de antes ou com a nova."""
    got: list[tuple[int, list[str]]] = []
    line = "confirmar 1 " + GOOD

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        old = str(state(server)["marca"])
        got.append(page(server, line, mark=old))
        got.append(page(server, line, mark=old))
        got.append(page(server, line))
        yield line
        yield "sair"

    said, confirmed = confirms(monkeypatch, tmp_path / "t.html", typed)
    assert confirmed == 1 and got[0][1][0] == f"Confirmada a versão 1 (resumo {GOOD})."
    assert got[1] == (200, [STALE])
    assert got[2][0] == 200 and got[2][1][0] == "Recusada pelo motor: estado incompatível."
    assert said.count("Recusada pelo motor: estado incompatível.") == 2
    assert sum(text.startswith("Confirmada") for text in said) == 1


def test_ds11_many_confirmations_at_once_from_the_page_are_accepted_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oito pedidos iguais ao mesmo tempo, todos com a marca certa: um aceito, sete recusados."""
    got: list[tuple[int, list[str]]] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        mark, secret, ready = str(state(server)["marca"]), key(server), threading.Barrier(8)

        def click() -> None:
            ready.wait(10)
            got.append(page(server, "confirmar 1 " + GOOD, mark=mark, secret=secret))

        threads = [threading.Thread(target=click, daemon=True) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        yield "sair"

    said, confirmed = confirms(monkeypatch, tmp_path / "t.html", typed)
    assert confirmed == 1 and len(got) == 8 and all(status == 200 for status, _ in got)
    accepted = [lines for _, lines in got if lines[0].startswith("Confirmada")]
    assert len(accepted) == 1 and [lines for _, lines in got if lines == [STALE]] == [[STALE]] * 7
    assert said.count(ECHO + "confirmar 1 " + GOOD) == 8 and said.count(STALE) == 7


def test_ds12_keyboard_and_page_confirming_together_fifty_times_one_is_accepted_each_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Teclado e página ao mesmo tempo, 50 rodadas: sempre uma confirmação no recibo, uma recusa."""
    line = "confirmar 1 " + GOOD
    losers: set[str] = set()
    for turn in range(50):
        got: list[tuple[int, list[str]]] = []

        def typed(server: ThreadingHTTPServer) -> Iterator[str]:
            mark, secret, ready = str(state(server)["marca"]), key(server), threading.Barrier(2)

            def click() -> None:
                ready.wait(10)
                got.append(page(server, line, mark=mark, secret=secret))

            thread = threading.Thread(target=click, daemon=True)
            thread.start()
            ready.wait(10)
            yield line
            thread.join(10)
            yield "sair"

        said, confirmed = confirms(monkeypatch, tmp_path / f"t{turn}.html", typed)
        assert confirmed == 1 and len(got) == 1 and got[0][0] == 200, turn
        assert sum(text.startswith("Confirmada") for text in said) == 1, turn
        refused = [text for text in said if text in (STALE, "Recusada pelo motor: estado "
                                                     "incompatível.")]
        assert len(refused) == 1, turn
        losers.add(refused[0])
    assert losers <= {STALE, "Recusada pelo motor: estado incompatível."}


def test_ds13_the_page_cannot_end_the_terminal_or_use_a_verb_outside_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """«sair» e verbo de fora pela página: 400 na barreira; o terminal segue, sem eco."""
    got: list[int] = []
    after: list[tuple[int, list[str]]] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        for line in ("sair", "SAIR", "sair agora", "pausar T1", "ajuda", ""):
            got.append(page(server, line)[0])
        after.append(page(server, "avancar"))
        yield "avancar"
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "t.html", typed, args=point("mesa_trava"))
    assert code == 0 and got == [400] * 6
    assert after[0][0] == 200 and after[0][1][0] == "Fita no evento 3."
    assert [text for text in said if text.startswith(ECHO)] == [ECHO + "avancar"]
    assert "Fita no evento 4." in said


def test_ds14_the_secret_is_per_start_and_only_the_document_carries_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Segredo sorteado a cada partida, só no documento; sem ele ou com outro, 403 e nenhum eco."""
    keys: list[str] = []
    got: list[int] = []
    leaks: list[bool] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        keys.append(key(server))
        leaks.append(keys[-1] in fetch(server, "GET", "/estado")[2].decode("utf-8"))
        wrong = keys[-1][:-1] + ("A" if keys[-1][-1] != "A" else "B")
        got.extend(page(server, "avancar", secret=other)[0] for other in (
            wrong, "", keys[0] if len(keys) > 1 else "x" * 43))
        got.append(post(server, "avancar", mark=str(state(server)["marca"]),
                        drop=("X-Mesa-Segredo",))[0])
        yield "sair"

    said: list[str] = []
    logged: list[str] = []
    for n in range(3):
        code, _, log, _ = run(monkeypatch, tmp_path / f"t{n}.html", typed, said=said, boot=None)
        assert code == 0
        logged += log
    assert len(set(keys)) == 3 and all(re.fullmatch(r"[A-Za-z0-9_-]{43}", one) for one in keys)
    assert got == [403] * 12 and leaks == [False] * 3
    assert not any(text.startswith(ECHO) for text in said)
    assert not any(one in text for one in keys for text in (*said, *logged))


def test_ds18_a_page_kept_open_across_a_restart_is_refused_and_can_tell_by_the_mark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aba da partida anterior: o nome antes do último ponto da marca mudou e o pedido leva 403."""
    kept: list[tuple[str, str]] = []
    got: list[tuple[int, list[str]]] = []
    names: list[str] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        now = str(state(server)["marca"])
        names.append(now.rsplit(".", 1)[0])
        if kept:
            got.append(page(server, "avancar", mark=kept[0][1], secret=kept[0][0]))
            got.append(page(server, "avancar", mark=now, secret=kept[0][0]))
            assert str(state(server)["marca"]) == now
            got.append(page(server, "avancar"))
        kept.append((key(server), now))
        yield "sair"

    said: list[str] = []
    for n in range(2):
        assert run(monkeypatch, tmp_path / f"t{n}.html", typed, said=said, boot=None)[0] == 0
    assert names[0] != names[1] and kept[0][0] != kept[1][0]
    assert [status for status, _ in got] == [403, 403, 200] and got[:2] == [(403, [])] * 2
    assert got[2][1][0] == "Fita no evento 3."
    assert [text for text in said if text.startswith(ECHO)] == [ECHO + "avancar"]


def test_ds19_who_arrives_from_outside_gets_the_door_and_only_the_own_origin_gets_the_desk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Script de verdade: de fora, a porta, sem nada da partida; da própria origem, o documento."""
    got: list[tuple[int, bytes]] = []
    leaks: list[str] = []
    same: list[bool] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        secret, now = key(server), state(server)
        for headers in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
                        {"Origin": "http://evil.example"}):
            got.append(fetch(server, "GET", "/", headers)[::2])
            got.append(fetch(server, "GET", "/estado", headers)[::2])
        door = DOOR.decode("utf-8")
        leaks.extend(text for text in (
            secret, str(now["marca"]).rsplit(".", 1)[0], "BOVA", "SIMULADO", "T1", "Boleta",
            str(server.server_port)) if text in door)
        same.append(state(server) == now)
        clicked = fetch(server, "GET", "/", {"Sec-Fetch-Site": "same-origin"})
        got.append((clicked[0], b"" if secret.encode("utf-8") in clicked[2] else clicked[2]))
        yield "sair"

    code, said, _, _ = run(monkeypatch, tmp_path / "tela.html", typed, boot=None)
    assert code == 0 and got == [(403, DOOR), (403, b"")] * 3 + [(200, b"")]
    assert leaks == [] and same == [True]
    assert not any(text.startswith(ECHO) for text in said)


def test_ds15_every_warning_and_limit_is_kept_on_the_way_to_the_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cotação antiga na revisão e na resposta, sem bloquear; limite estourado tira o botão."""
    bodies: list[str] = []
    got: list[tuple[int, list[str]]] = []

    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        yield "avancar"
        yield "avancar"
        bodies.append(str(state(server)["miolo"]))
        got.append(page(server, f"confirmar 1 {DIGEST}"))
        yield "sair"

    assert run(monkeypatch, tmp_path / "a.html", typed)[0] == 0
    old = read(bodies[0][bodies[0].index('<details id="revisao">'):])
    assert old.text["revisao.pernas.1"] == (
        "Venda 100 BOVAK1550 a 1,05 · guarda da perna: Cautela: cotação antiga")
    assert old.text["revisao.mercado"] == "Cautela: cotação antiga"
    assert old.classes["revisao.mercado"] == {"cautela"}
    assert old.text["revisao.avanco"] == "Pode confirmar"
    assert f'data-acao="confirmar 1 {DIGEST}"' in bodies[0]
    assert got[0][1][:3] == [
        f"Confirmada a versão 1 (resumo {DIGEST}).",
        f"T1 · Em execução · versão 1 · resumo {DIGEST} · 05/11/2026 20:00:20 UTC · "
        "Não se aplica: Em execução",
        "Mercado para esta boleta: Cautela: cotação antiga"]

    def over(server: ThreadingHTTPServer) -> Iterator[str]:
        got.append(page(server, "alterar BOVAK1500 preco 3,10"))
        bodies.append(str(state(server)["miolo"]))
        yield "sair"

    assert run(monkeypatch, tmp_path / "b.html", over, args=point("mesa_trava"))[0] == 0
    assert got[1][1][1].endswith("· Não avança: limites assinados")
    blocked = read(bodies[1][bodies[1].index('<details id="revisao">'):])
    assert blocked.text["revisao.sem_botao"] == (
        "Não há o que confirmar agora: Não avança: limites assinados.")
    assert 'data-acao="confirmar' not in bodies[1] and "Revisar a versão 2 antes" in bodies[1]


def test_ds16_a_defect_in_what_is_typed_rises_and_the_server_still_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Defeito na fonte das linhas: sobe por `main`, com o servidor fechado antes."""
    def typed(server: ThreadingHTTPServer) -> Iterator[str]:
        yield "avancar"
        raise LookupError("fonte quebrada")

    held: list[ThreadingHTTPServer] = []
    with pytest.raises(LookupError, match="fonte quebrada"):
        run(monkeypatch, tmp_path / "t.html", typed, held=held)
    assert [server.socket.fileno() for server in held] == [-1]


def test_ds17_without_a_given_voice_the_terminal_speaks_on_standard_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Sem `say`, as frases e o eco da página saem na saída padrão, uma por linha."""
    held: list[ThreadingHTTPServer] = []

    def serve(board: Board, number: int, secret: str, ask: Ask) -> ThreadingHTTPServer:
        held.append(quick(real_serve(board, number, secret, ask)))
        return held[-1]

    def lines() -> Iterator[str]:
        assert page(held[-1], "avancar")[0] == 200
        yield "sair"

    monkeypatch.setattr(script, "serve", serve)
    assert script.main([*point("mesa_trava"), "--strikes", "10", "--tela",
                        str(tmp_path / "t.html"), "--porta", "0"], lines=lines(), boot="t") == 0
    shown = capsys.readouterr().out.splitlines()
    assert shown[0] == HELP and shown[2:4] == [ECHO + "avancar", "Fita no evento 3."]
    assert len(shown) == 5 and shown[4].startswith("T1 · Proposta · versão 1 · ")
