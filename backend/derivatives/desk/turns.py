"""Fila única da Mesa D0: teclado e página pedem linhas; um só executor as entrega a quem decide.

Esqueleto do passo vermelho: nomes e tipos; a fila ainda não existe.
"""
from collections.abc import Callable, Generator, Iterable

WAIT_S = 5.0
ECHO = "[página] "
STALE = "A tela estava desatualizada; revise de novo. Nada foi enviado ao motor."


class Turns:
    """Uma fila, um consumidor. `lines` é a fonte de linhas de quem decide; `speak`, a voz dele."""

    def __init__(self, typed: Iterable[str], say: Callable[[str], None],
                 mark: Callable[[], str], wait_s: float = WAIT_S) -> None:
        self.broken: list[Exception] = []
        self.lines: Generator[str] = (line for line in list[str]())

    def speak(self, text: str) -> None:
        """Diz no terminal e guarda na resposta do pedido que está sendo atendido."""
        raise NotImplementedError

    def ask(self, line: str, mark: str) -> list[str] | None:
        """Pedido da página: espera a vez; só desiste se ainda não começou a ser atendido."""
        raise NotImplementedError

    def close(self) -> None:
        """Fim de quem decide: libera quem espera e para de ler o teclado."""
        raise NotImplementedError
