"""Fila única da Mesa: teclado e página na mesma fila, um só executor (MESA-04A)."""
import queue
import threading
import time
from collections.abc import Callable, Iterator
from functools import partial

from backend.derivatives.desk.turns import ECHO, STALE, WAIT_S, Turns

MARK = "m.1"
LONG = 5.0


class Desk:
    """Quem decide, de mentira: consome `lines` numa linha de execução e diz algo por linha."""

    def __init__(self, typed: Iterator[str] | None = None, wait_s: float = LONG,
                 hold: Callable[[str], None] | None = None) -> None:
        self.keys: queue.Queue[str | None] = queue.Queue()
        self.said: list[str] = []
        self.seen: list[str] = []
        self.finished: list[str] = []
        self.mark = MARK
        self._hold = hold
        self.turns = Turns(typed if typed is not None else self._typed(), self.said.append,
                           lambda: self.mark, wait_s)
        self.thread = threading.Thread(target=self._decide, daemon=True)

    def _typed(self) -> Iterator[str]:
        while (line := self.keys.get()) is not None:
            yield line

    def _decide(self) -> None:
        for line in self.turns.lines:
            self.seen.append(line)
            if line == "sair":
                break
            self.turns.speak(f"feito {line}")
            if self._hold is not None:
                self._hold(line)
            self.turns.speak(f"estado depois de {line}")
            self.finished.append(line)
        self.turns.close()

    def start(self) -> "Desk":
        """Põe quem decide para consumir a fila."""
        self.thread.start()
        return self

    def stop(self) -> None:
        """Fecha o teclado e espera quem decide terminar."""
        self.keys.put(None)
        self.thread.join(LONG)
        assert not self.thread.is_alive()


def aside(work: Callable[[], object]) -> threading.Thread:
    """Roda ao lado, numa linha de execução que não segura o processo se o teste falhar."""
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread


def until(done: Callable[[], bool]) -> None:
    """Espera, com prazo, uma condição que outra linha de execução vai cumprir."""
    limit = time.monotonic() + LONG
    while not done():
        assert time.monotonic() < limit
        time.sleep(0.001)


def answer(line: str) -> list[str]:
    """O que quem decide diz para uma linha."""
    return [f"feito {line}", f"estado depois de {line}"]


def test_tn1_typed_lines_run_one_at_a_time_and_in_order() -> None:
    """Teclado: cada linha só é lida depois de a anterior ter sido atendida por inteiro."""
    pulled: list[int] = []
    desk: Desk

    def typed() -> Iterator[str]:
        for line in ("um", "dois", "três"):
            pulled.append(len(desk.finished))
            yield line
        pulled.append(len(desk.finished))

    desk = Desk(typed())
    desk.start().thread.join(LONG)
    assert not desk.thread.is_alive() and desk.seen == ["um", "dois", "três"]
    assert pulled == [0, 1, 2, 3] and desk.turns.broken == []
    assert desk.said == [*answer("um"), *answer("dois"), *answer("três")]
    assert (ECHO, WAIT_S) == ("[página] ", 5.0)
    assert STALE == "A tela estava desatualizada; revise de novo. Nada foi enviado ao motor."


def test_tn2_a_page_request_gets_exactly_what_was_said_for_its_line() -> None:
    """Página: a linha passa pelo mesmo executor; o eco vai ao terminal, não à resposta."""
    desk = Desk().start()
    assert desk.turns.ask("avancar", MARK) == answer("avancar")
    desk.keys.put("alterar limite 2")
    until(lambda: desk.finished == ["avancar", "alterar limite 2"])
    assert desk.turns.ask("confirmar 1 abc", MARK) == answer("confirmar 1 abc")
    desk.stop()
    assert desk.seen == ["avancar", "alterar limite 2", "confirmar 1 abc"]
    assert desk.said == [ECHO + "avancar", *answer("avancar"), *answer("alterar limite 2"),
                         ECHO + "confirmar 1 abc", *answer("confirmar 1 abc")]


def test_tn3_a_request_with_a_mark_that_is_not_the_current_one_never_runs() -> None:
    """Marca velha, de outra partida ou vazia: o executor recusa com a frase, sem entregar a linha."""
    desk = Desk().start()
    for mark in ("m.0", "x.1", "", "m.10", "M.1", " m.1"):
        assert desk.turns.ask("confirmar 1 abc", mark) == [STALE]
    desk.mark = "m.2"
    assert desk.turns.ask("confirmar 1 abc", MARK) == [STALE]
    assert desk.turns.ask("confirmar 1 abc", "m.2") == answer("confirmar 1 abc")
    desk.stop()
    assert desk.seen == ["confirmar 1 abc"]
    assert desk.said == [*[ECHO + "confirmar 1 abc", STALE] * 7, ECHO + "confirmar 1 abc",
                         *answer("confirmar 1 abc")]


def test_tn4_the_mark_is_read_when_the_line_is_about_to_run_not_when_it_arrives() -> None:
    """A marca vale na vez do pedido: se o quadro mudou enquanto ele esperava, é recusado."""
    release = threading.Event()

    def hold(line: str) -> None:
        if line == "avancar":
            desk.mark = "m.2"
            release.wait(LONG)

    desk = Desk(hold=hold).start()
    desk.keys.put("avancar")
    until(lambda: desk.seen == ["avancar"])
    got: list[list[str] | None] = []
    asker = aside(lambda: got.append(desk.turns.ask("confirmar 1 abc", MARK)))
    release.set()
    asker.join(LONG)
    desk.stop()
    assert got == [[STALE]] and desk.seen == ["avancar"]


def test_tn5_a_request_that_did_not_start_in_time_is_dropped_and_never_runs() -> None:
    """Prazo na fila: quem decide está ocupado; a página recebe `None` e a linha é descartada."""
    release = threading.Event()

    def hold(line: str) -> None:
        release.wait(LONG)

    desk = Desk(wait_s=0.05, hold=hold).start()
    desk.keys.put("avancar")
    until(lambda: desk.seen == ["avancar"])
    assert desk.turns.ask("confirmar 1 abc", MARK) is None
    assert desk.turns.ask("cancelar x", MARK) is None
    release.set()
    desk.keys.put("alterar limite 2")
    desk.stop()
    assert desk.seen == ["avancar", "alterar limite 2"]
    assert not any(text.startswith(ECHO) for text in desk.said)


def test_tn6_a_request_that_already_started_is_waited_to_the_end() -> None:
    """Prazo só vale na fila: linha que já começou a rodar é esperada até o fim, e responde."""
    started, release = threading.Event(), threading.Event()

    def hold(line: str) -> None:
        started.set()
        release.wait(LONG)

    desk = Desk(wait_s=0.05, hold=hold).start()
    got: list[list[str] | None] = []
    asker = aside(lambda: got.append(desk.turns.ask("confirmar 1 abc", MARK)))
    assert started.wait(LONG)
    asker.join(0.3)
    assert asker.is_alive() and got == []
    release.set()
    asker.join(LONG)
    desk.stop()
    assert got == [answer("confirmar 1 abc")] and desk.seen == ["confirmar 1 abc"]


def test_tn7_the_answer_closes_only_when_who_decides_asks_for_the_next_line() -> None:
    """A caixa de resposta fecha quando o terminal pede a próxima linha, com tudo o que ele disse."""
    spoke, release = threading.Event(), threading.Event()
    desk = Desk()
    source = desk.turns.lines
    got: list[list[str] | None] = []
    asker = aside(lambda: got.append(desk.turns.ask("avancar", MARK)))

    def decide() -> None:
        assert next(source) == "avancar"
        desk.turns.speak("Fita no evento 3.")
        desk.turns.speak("T1 · Proposta")
        spoke.set()
        release.wait(LONG)
        desk.keys.put(None)
        assert list(source) == []

    thread = aside(decide)
    assert spoke.wait(LONG)
    asker.join(0.2)
    assert asker.is_alive() and got == []
    release.set()
    asker.join(LONG)
    thread.join(LONG)
    assert got == [["Fita no evento 3.", "T1 · Proposta"]]
    assert desk.said == [ECHO + "avancar", "Fita no evento 3.", "T1 · Proposta"]


def test_tn8_many_requests_at_once_run_one_by_one_and_do_not_mix_answers() -> None:
    """Dezesseis pedidos e o teclado ao mesmo tempo: um executor, cada resposta só com o seu."""
    desk = Desk().start()
    ready = threading.Barrier(17)
    got: dict[str, list[str] | None] = {}

    def page(line: str) -> None:
        ready.wait(LONG)
        got[line] = desk.turns.ask(line, MARK)

    threads = [aside(partial(page, f"alterar limite {n}")) for n in range(16)]
    ready.wait(LONG)
    for n in range(8):
        desk.keys.put(f"avancar {n}")
    for thread in threads:
        thread.join(LONG)
    desk.stop()
    assert got == {f"alterar limite {n}": answer(f"alterar limite {n}") for n in range(16)}
    assert sorted(desk.seen) == sorted([*got, *(f"avancar {n}" for n in range(8))])
    assert [line for line in desk.seen if line.startswith("avancar")] == [
        f"avancar {n}" for n in range(8)]
    spoken = [text for text in desk.said if not text.startswith(ECHO)]
    assert spoken == [text for line in desk.seen for text in answer(line)]
    assert sorted(text for text in desk.said if text.startswith(ECHO)) == sorted(
        ECHO + line for line in got)


def test_tn9_when_who_decides_ends_the_keyboard_is_not_read_again() -> None:
    """Depois de «sair» ninguém lê outra linha do teclado, e quem esperava não fica preso."""
    pulls: list[str] = []

    def typed() -> Iterator[str]:
        for line in ("avancar", "sair", "nunca"):
            pulls.append(line)
            yield line

    desk = Desk(typed(), wait_s=0.05).start()
    desk.thread.join(LONG)
    assert not desk.thread.is_alive() and desk.seen == ["avancar", "sair"]
    assert desk.turns.ask("avancar", MARK) is None
    assert pulls == ["avancar", "sair"] and desk.turns.broken == []
    desk.turns.close()


def test_tn10_a_defect_of_who_types_ends_the_queue_and_is_kept_to_be_raised() -> None:
    """Defeito na fonte do teclado: a fila termina e o defeito fica guardado para quem abriu."""
    def typed() -> Iterator[str]:
        yield "avancar"
        raise RuntimeError("teclado")

    desk = Desk(typed()).start()
    desk.thread.join(LONG)
    assert not desk.thread.is_alive() and desk.seen == ["avancar"]
    assert [str(exc) for exc in desk.turns.broken] == ["teclado"]
    assert isinstance(desk.turns.broken[0], RuntimeError)


def test_tn11_nothing_is_read_from_the_keyboard_before_who_decides_asks() -> None:
    """Sem ninguém consumindo, o teclado nem é lido; fechar sem ter começado não faz nada."""
    pulls: list[str] = []

    def typed() -> Iterator[str]:
        pulls.append("lido")
        yield "avancar"

    turns = Turns(typed(), pulls.append, lambda: MARK, 0.05)
    assert turns.ask("avancar", MARK) is None
    turns.close()
    assert pulls == [] and threading.active_count() >= 1


def test_tn12_closing_releases_the_request_that_was_being_attended() -> None:
    """Quem decide termina no meio de um pedido: quem esperava recebe o que já foi dito."""
    desk = Desk()
    source = desk.turns.lines
    got: list[list[str] | None] = []
    asker = aside(lambda: got.append(desk.turns.ask("avancar", MARK)))
    assert next(source) == "avancar"
    desk.turns.speak("Fita no evento 3.")
    asker.join(0.2)
    assert asker.is_alive()
    desk.turns.close()
    asker.join(LONG)
    assert got == [["Fita no evento 3."]] and not asker.is_alive()
