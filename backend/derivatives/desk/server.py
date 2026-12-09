"""Servidor local de leitura da Mesa D0: só `127.0.0.1`, só `GET`, só o que o quadro publicou."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import NamedTuple

from loguru import logger

from backend.derivatives.desk.board import CSP, Board

LOOPBACK = "127.0.0.1"
NAMES = (LOOPBACK, "localhost")
SAME_SITE = ("same-origin", "none")
HTML, JSON = "text/html; charset=utf-8", "application/json; charset=utf-8"
FIXED_HEADERS = (
    ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Content-Security-Policy", CSP + "; frame-ancestors 'none'"),
)


class Reply(NamedTuple):
    """Resposta decidida: código, tipo do conteúdo e corpo."""

    status: int
    kind: str
    body: bytes


def answer(board: Board, port: int, method: str, path: str, hosts: list[str],
           origins: list[str], sites: list[str]) -> Reply:
    """Decide a resposta de um pedido; nunca altera o quadro."""
    local = [f"{name}:{port}" for name in NAMES]
    if len(hosts) != 1 or hosts[0] not in local:
        return Reply(403, HTML, b"")
    if origins and origins != ["http://" + hosts[0]]:
        return Reply(403, HTML, b"")
    if sites and (len(sites) != 1 or sites[0] not in SAME_SITE):
        return Reply(403, HTML, b"")
    if method != "GET":
        return Reply(405, HTML, b"")
    if path == "/":
        return Reply(200, HTML, board.document())
    if path == "/estado":
        return Reply(200, JSON, board.state())
    return Reply(404, HTML, b"")


class _Handler(BaseHTTPRequestHandler):
    board: Board
    port: int
    timeout = 5
    default_request_version = "HTTP/1.0"
    raw_requestline: bytes

    def _reply(self) -> None:
        reply = answer(self.board, self.port, self.command, self.path,
                       self.headers.get_all("Host", []), self.headers.get_all("Origin", []),
                       self.headers.get_all("Sec-Fetch-Site", []))
        if reply.status == 403:
            logger.warning("Mesa: pedido de fora recusado")
        self.send_response(reply.status)
        for name, value in (("Content-Type", reply.kind), ("Content-Length", str(len(reply.body))),
                            *((("Allow", "GET"),) if reply.status == 405 else ())):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(reply.body)

    def __getattr__(self, name: str) -> object:
        """Todo método, até o que a biblioteca não conhece, passa pelas regras."""
        if name.startswith("do_"):
            return self._reply
        raise AttributeError(name)

    def parse_request(self) -> bool:
        """Guarda o caminho como chegou; recusa HTTP/0.9, que não leva cabeçalho."""
        words = str(self.raw_requestline, "iso-8859-1").split()
        if len(words) == 2 or words[-1:] == ["HTTP/0.9"]:
            self.command, self.requestline, self.request_version = "", "", "HTTP/1.0"
            self.close_connection = True
            self.send_error(400)
            return False
        if not super().parse_request():
            return False
        self.path = words[1]
        return True

    def end_headers(self) -> None:
        """Toda resposta, inclusive erro da biblioteca, sai com as proteções fixas."""
        for name, value in FIXED_HEADERS:
            self.send_header(name, value)
        super().end_headers()

    def version_string(self) -> str:
        return "mesa"

    def log_message(self, format: str, *args: object) -> None:
        return None


def serve(board: Board, port: int) -> ThreadingHTTPServer:
    """Abre o servidor no laço local; quem chama roda `serve_forever` e depois `shutdown`."""
    class Handler(_Handler):
        """Atendente preso a este quadro e a esta porta."""

    Handler.board = board
    server = ThreadingHTTPServer((LOOPBACK, port), Handler)
    Handler.port = server.server_port
    server.daemon_threads = True
    return server
