"""Abre a Mesa D0 no navegador: o terminal decide, a página local só lê e se atualiza."""
from collections.abc import Callable, Iterator

from backend.derivatives.desk.page import desk_body
from backend.derivatives.desk.server import serve

__all__ = ["desk_body", "main", "serve"]


def main(argv: list[str] | None = None, *, lines: Iterator[str] | None = None,
         say: Callable[[str], None] | None = None, boot: str = "mesa") -> int:
    """Publica a Mesa do ponto pedido em `127.0.0.1` e entrega o teclado ao terminal."""
    return 1
