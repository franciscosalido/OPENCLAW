"""Servidor local de leitura da Mesa D0: só `127.0.0.1`, só `GET`, só o que o quadro publicou."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import NamedTuple

from backend.derivatives.desk.board import Board

LOOPBACK = "127.0.0.1"
NAMES = (LOOPBACK, "localhost")
HTML, JSON = "", ""


class Reply(NamedTuple):
    """Resposta decidida: código, tipo do conteúdo e corpo."""

    status: int
    kind: str
    body: bytes


def answer(board: Board, port: int, method: str, path: str, hosts: list[str],
           origins: list[str], sites: list[str]) -> Reply:
    """Decide a resposta de um pedido; nunca altera o quadro."""
    return Reply(500, HTML, b"")


def serve(board: Board, port: int) -> ThreadingHTTPServer:
    """Abre o servidor no laço local; quem chama roda `serve_forever` e depois `shutdown`."""
    return ThreadingHTTPServer((LOOPBACK, port), BaseHTTPRequestHandler)
