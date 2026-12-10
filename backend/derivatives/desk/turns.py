"""Fila única da Mesa D0: teclado e página pedem linhas; um só executor as entrega a quem decide.

Não conhece sessão, motor nem quadro: recebe texto, devolve texto. Quem consome `lines` é o
único que executa; a página espera a vez dela na mesma fila do teclado.
"""
import queue
import threading
from collections.abc import Callable, Generator, Iterable

WAIT_S = 5.0
ECHO = "[página] "
STALE = "A tela estava desatualizada; revise de novo. Nada foi enviado ao motor."


class _Turn:
    """Uma linha na fila: a marca que a página viu (ou nenhuma, do teclado) e a resposta."""

    def __init__(self, line: str, mark: str | None = None) -> None:
        self.line, self.mark, self.said = line, mark, list[str]()
        self.started = self.dropped = False
        self.done = threading.Event()


class Turns:
    """Uma fila, um consumidor. `lines` é a fonte de linhas de quem decide; `speak`, a voz dele."""

    def __init__(self, typed: Iterable[str], say: Callable[[str], None],
                 mark: Callable[[], str], wait_s: float = WAIT_S) -> None:
        self._typed, self._say, self._mark, self._wait_s = typed, say, mark, wait_s
        self._pending: queue.Queue[_Turn | None] = queue.Queue()
        self._gate, self._closed = threading.Lock(), threading.Event()
        self._running: list[_Turn] = []
        self.broken: list[Exception] = []
        self.lines = self._feed()

    def speak(self, text: str) -> None:
        """Diz no terminal e guarda na resposta do pedido que está sendo atendido."""
        self._say(text)
        for turn in self._running:
            turn.said.append(text)

    def ask(self, line: str, mark: str) -> list[str] | None:
        """Pedido da página: espera a vez; só desiste se ainda não começou a ser atendido."""
        turn = _Turn(line, mark)
        self._pending.put(turn)
        if not turn.done.wait(self._wait_s):
            with self._gate:
                turn.dropped = not turn.started
            if turn.dropped:
                return None
            turn.done.wait()
        return turn.said

    def _type(self) -> None:
        try:
            for line in self._typed:
                turn = _Turn(line)
                self._pending.put(turn)
                turn.done.wait()
                if self._closed.is_set():
                    return
        except Exception as exc:  # defeito de quem digita: guardado para subir por quem abriu
            self.broken.append(exc)
        finally:
            self._pending.put(None)

    def _feed(self) -> Generator[str]:
        threading.Thread(target=self._type, daemon=True).start()
        while (turn := self._pending.get()) is not None:
            with self._gate:
                if turn.dropped:
                    continue
                turn.started = True
            try:
                if turn.mark is not None:
                    self._say(ECHO + turn.line)
                self._running[:] = [turn]
                if turn.mark is not None and turn.mark != self._mark():
                    self.speak(STALE)
                    continue
                yield turn.line
            finally:
                self._running.clear()
                turn.done.set()

    def close(self) -> None:
        """Fim de quem decide: libera quem espera e para de ler o teclado."""
        self._closed.set()
        self.lines.close()
