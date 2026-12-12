"""Servidor local da Mesa D0: só `127.0.0.1`; `GET` lê o quadro e só `POST /acao` pede ação.

Quem pede o documento de fora (link de outra página, programa que dirige o navegador)
recebe a porta de entrada: uma página fixa, sem nada do quadro. O documento não sai.
"""
import hmac
import re
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import NamedTuple

from loguru import logger

from backend.derivatives.desk.board import CSP, Board
from backend.derivatives.desk.door import DOOR

LOOPBACK = "127.0.0.1"
NAMES = (LOOPBACK, "localhost")
SAME_SITE = ("same-origin", "none")
HTML, JSON = "text/html; charset=utf-8", "application/json; charset=utf-8"
TEXT, ACTION, MAX_BODY = "text/plain; charset=utf-8", "/acao", 512
VERBS = ("alterar", "confirmar", "cancelar", "avancar", "montar")
BUSY = "O terminal está ocupado; nada foi feito por este pedido.\n"
_LENGTH = re.compile(r"[0-9]{1,3}")
FIXED_HEADERS = (
    ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Content-Security-Policy", CSP + "; frame-ancestors 'none'"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
)
type Ask = Callable[[str, str], list[str] | None]


class Reply(NamedTuple):
    """Resposta decidida: código, tipo do conteúdo e corpo."""

    status: int
    kind: str
    body: bytes


def answer(board: Board, port: int, method: str, path: str, hosts: list[str],
           origins: list[str], sites: list[str]) -> Reply:
    """Decide a resposta de um pedido; nunca altera o quadro.

    De fora, o `GET` do documento (com ou sem consulta) leva 403 com a porta; o resto, 403 vazio.
    """
    local = [f"{name}:{port}" for name in NAMES]
    if len(hosts) != 1 or hosts[0] not in local:
        return Reply(403, HTML, b"")
    door = DOOR if method == "GET" and path.partition("?")[0] == "/" else b""
    if origins and origins != ["http://" + hosts[0]]:
        return Reply(403, HTML, door)
    if sites and (len(sites) != 1 or sites[0] not in SAME_SITE):
        return Reply(403, HTML, door)
    if method != "GET":
        return Reply(405, HTML, b"")
    if path == "/":
        return Reply(200, HTML, board.document())
    if path == "/estado":
        return Reply(200, JSON, board.state())
    return Reply(404, HTML, b"")


def barrier(secret: str, port: int, hosts: list[str], origins: list[str], sites: list[str],
            keys: list[str], marks: list[str], lengths: list[str], codings: list[str]) -> int:
    """Barreira do `POST /acao`: zero deixa ler o corpo; senão, é o código da recusa."""
    local = [f"{name}:{port}" for name in NAMES]
    if len(hosts) != 1 or hosts[0] not in local or origins != ["http://" + hosts[0]]:
        return 403
    if sites not in ([], ["same-origin"]) or len(keys) != 1 or not secret:
        return 403
    if not hmac.compare_digest(keys[0].encode("iso-8859-1"), secret.encode("utf-8")):
        return 403
    if codings or len(marks) != 1 or len(lengths) != 1 or not _LENGTH.fullmatch(lengths[0]):
        return 400
    return 0 if int(lengths[0]) <= MAX_BODY else 400


def command(body: bytes, size: int) -> str | None:
    """A linha pedida, se o corpo veio inteiro, numa linha imprimível e com verbo permitido."""
    try:
        line = body.decode("utf-8")
    except UnicodeDecodeError:
        return None
    whole = len(body) == size and line.isprintable()
    return line if whole and line.split(" ")[0] in VERBS else None


class _Handler(BaseHTTPRequestHandler):
    board: Board
    port: int
    secret: str
    ask: Ask
    timeout = 5
    default_request_version = "HTTP/1.0"
    raw_requestline: bytes

    def _act(self) -> Reply:
        """Passa o pedido pela barreira e entrega a linha a quem decide; não toca o quadro."""
        head = self.headers.get_all
        status = barrier(self.secret, self.port, head("Host", []), head("Origin", []),
                         head("Sec-Fetch-Site", []), head("X-Mesa-Segredo", []),
                         head("X-Mesa-Marca", []), head("Content-Length", []),
                         head("Transfer-Encoding", []))
        size = 0 if status else int(self.headers["Content-Length"])
        line = None if status else command(self.rfile.read(size), size)
        if line is None:
            return Reply(status or 400, TEXT, b"")
        said = self.ask(line, self.headers["X-Mesa-Marca"])
        if said is None:
            return Reply(503, TEXT, BUSY.encode("utf-8"))
        return Reply(200, TEXT, "".join(text + "\n" for text in said).encode("utf-8"))

    def _reply(self) -> None:
        reply = self._act() if (self.command, self.path) == ("POST", ACTION) else answer(
            self.board, self.port, self.command, self.path, self.headers.get_all("Host", []),
            self.headers.get_all("Origin", []), self.headers.get_all("Sec-Fetch-Site", []))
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


def serve(board: Board, port: int, secret: str, ask: Ask) -> ThreadingHTTPServer:
    """Abre no laço local; quem chama roda `serve_forever`; `ask` leva o pedido a quem decide."""
    class Handler(_Handler):
        """Atendente preso a este quadro, a esta porta e ao segredo desta partida."""

    Handler.board, Handler.secret, Handler.ask = board, secret, staticmethod(ask)
    server = ThreadingHTTPServer((LOOPBACK, port), Handler)
    Handler.port = server.server_port
    server.daemon_threads = True
    return server
