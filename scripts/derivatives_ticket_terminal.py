"""Abre o terminal de uma boleta num ponto de um replay D0, com a tela ao lado."""
from collections.abc import Callable, Iterator

from backend.derivatives.ticket.gate import issue

__all__ = ["issue", "main"]


def main(argv: list[str] | None = None, *, lines: Iterator[str] | None = None,
         say: Callable[[str], None] | None = None) -> int:
    """Esqueleto do commit vermelho: ainda não abre nada."""
    raise NotImplementedError
