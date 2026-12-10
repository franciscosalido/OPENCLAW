"""Servidor local de leitura da Mesa: só o laço local, só `GET`, só o quadro (MESA-03)."""
import io
import json
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import pytest

from backend.derivatives.desk.board import CSP, Board, shell
from backend.derivatives.desk.server import (
    FIXED_HEADERS, HTML, JSON, LOOPBACK, Reply, answer, serve,
)

PORT = 8123
HOST = f"127.0.0.1:{PORT}"


def board() -> Board:
    """Quadro com um miolo publicado."""
    desk = Board(*shell("Mesa", "SIMULADO", ""), "s")
    desk.publish("<section>um</section>")
    return desk


def ask(desk: Board, method: str = "GET", path: str = "/", hosts: list[str] | None = None,
        origins: list[str] | None = None, sites: list[str] | None = None) -> Reply:
    """Resposta decidida para um pedido."""
    return answer(desk, PORT, method, path, [HOST] if hosts is None else hosts,
                  origins or [], sites or [])


def test_sv1_the_two_paths_answer_with_what_the_board_holds() -> None:
    """`/` é o documento e `/estado` é o estado; os dois vêm do quadro, byte a byte."""
    desk = board()
    assert ask(desk) == Reply(200, HTML, desk.document())
    assert ask(desk, path="/estado") == Reply(200, JSON, desk.state())
    assert json.loads(ask(desk, path="/estado").body)["marca"] == "s.1"
    assert ask(desk, hosts=[f"localhost:{PORT}"]).status == 200
    assert (HTML, JSON) == ("text/html; charset=utf-8", "application/json; charset=utf-8")


@pytest.mark.parametrize("hosts", [
    [], [HOST, HOST], ["127.0.0.1"], ["127.0.0.1:8124"], [f"evil.example:{PORT}"],
    [f"LOCALHOST:{PORT}"], [f"127.0.0.1.evil.example:{PORT}"], [f"0.0.0.0:{PORT}"],
    [f"[::1]:{PORT}"], [f" {HOST}"], [f"{HOST}."], ["localhost"],
])
def test_sv2_a_host_that_is_not_this_server_is_refused(hosts: list[str]) -> None:
    """Sem `Host`, com dois, com outro nome ou outra porta: 403, sem corpo."""
    for path in ("/", "/estado", "/outra"):
        assert ask(board(), path=path, hosts=hosts) == Reply(403, HTML, b"")


@pytest.mark.parametrize(("origins", "status"), [
    ([f"http://{HOST}"], 200), ([f"http://localhost:{PORT}"], 403), (["null"], 403),
    ([f"https://{HOST}"], 403), (["http://evil.example"], 403), ([f"http://{HOST}/"], 403),
    ([f"http://{HOST}", f"http://{HOST}"], 403), ([""], 403),
])
def test_sv3_an_origin_must_be_exactly_this_server(origins: list[str], status: int) -> None:
    """`Origin` presente tem de ser a origem do próprio `Host`; qualquer outra é 403."""
    assert ask(board(), path="/estado", origins=origins).status == status
    assert ask(board(), path="/estado", hosts=[f"localhost:{PORT}"],
               origins=[f"http://localhost:{PORT}"]).status == 200


@pytest.mark.parametrize(("sites", "status"), [
    (["same-origin"], 200), (["none"], 200), (["cross-site"], 403), (["same-site"], 403),
    (["same-origin", "cross-site"], 403), (["same-origin", "same-origin"], 403), ([""], 403),
])
def test_sv4_a_request_made_from_another_site_is_refused(sites: list[str], status: int) -> None:
    """`Sec-Fetch-Site` presente só passa quando o pedido nasceu na própria página."""
    for path in ("/", "/estado"):
        assert ask(board(), path=path, sites=sites).status == status


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "get"])
def test_sv5_only_get_is_answered_and_nothing_changes_the_board(method: str) -> None:
    """Qualquer outro método é 405; de fora, continua 403; o quadro fica como estava."""
    desk = board()
    before = (desk.document(), desk.state())
    for path in ("/", "/estado", "/outra"):
        assert ask(desk, method, path) == Reply(405, HTML, b"")
        assert ask(desk, method, path, hosts=["evil.example"]).status == 403
        assert ask(desk, method, path, origins=["http://evil.example"]).status == 403
    for path in ("/", "/estado", "/outra"):
        ask(desk, "GET", path)
    assert (desk.document(), desk.state()) == before


@pytest.mark.parametrize("path", [
    "", "/estado/", "/estado?x=1", "/?x=1", "//", "/index.html", "/../estado", "/ESTADO",
    "/estado#a", "estado", "/favicon.ico", "http://127.0.0.1:8123/",
])
def test_sv6_any_other_path_is_not_found(path: str) -> None:
    """Só os dois caminhos exatos existem; consulta, barra a mais ou outro nome: 404."""
    assert ask(board(), path=path) == Reply(404, HTML, b"")


class Wire:
    """Conexão de mentira: entrega o pedido ao atendente e guarda o que ele escreve."""

    def __init__(self, raw: bytes) -> None:
        self._raw, self.sent, self.timeout = raw, io.BytesIO(), 0.0

    def makefile(self, *_: object, **__: object) -> io.BytesIO:
        """O pedido, para o atendente ler."""
        return io.BytesIO(self._raw)

    def sendall(self, data: bytes) -> None:
        """O que o atendente responde."""
        self.sent.write(data)

    def settimeout(self, seconds: float) -> None:
        """Prazo que o atendente impõe à conexão."""
        self.timeout = seconds


@pytest.fixture
def running() -> Iterator[tuple[Board, ThreadingHTTPServer]]:
    """Servidor de verdade, preso a uma porta livre do laço local; nenhum teste se conecta."""
    desk = board()
    server = serve(desk, 0)
    try:
        yield desk, server
    finally:
        server.server_close()


def fetch(server: ThreadingHTTPServer, method: str, path: str,
          headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    """Passa um pedido pelo atendente do servidor: código, cabeçalhos em minúsculas e corpo."""
    sent = {"Host": f"127.0.0.1:{server.server_port}", **(headers or {})}
    raw = f"{method} {path} HTTP/1.1\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in sent.items()) + "\r\n"
    wire = Wire(raw.encode("ascii"))
    server.RequestHandlerClass(wire, (LOOPBACK, 50000), server)
    assert 0 < wire.timeout <= 10
    head, _, body = wire.sent.getvalue().partition(b"\r\n\r\n")
    first, *lines = head.decode("iso-8859-1").split("\r\n")
    return int(first.split()[1]), {
        name.lower(): value for name, value in (line.split(": ", 1) for line in lines)}, body


def test_sv7_the_server_listens_on_loopback_and_sends_closed_headers(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """Escuta só em `127.0.0.1`; cabeçalhos fixos; nenhum CORS; não anuncia o Python."""
    desk, server = running
    assert LOOPBACK == "127.0.0.1" and server.server_address[0] == "127.0.0.1"
    status, headers, body = fetch(server, "GET", "/")
    assert (status, body) == (200, desk.document())
    assert headers == {
        "server": "mesa", "date": headers["date"], "content-type": HTML,
        "content-length": str(len(body)), "cache-control": "no-store",
        "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
        "cross-origin-resource-policy": "same-origin",
        "content-security-policy": CSP + "; frame-ancestors 'none'"}
    status, headers, body = fetch(server, "GET", "/estado")
    assert (status, headers["content-type"], body) == (200, JSON, desk.state())
    assert not any(name.startswith("access-control") for name in headers)


def test_sv8_a_real_request_from_outside_or_that_tries_to_act_gets_nothing(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """Pela rede local: `Host` forjado é 403, `POST` é 405 com `Allow: GET`, e nada muda."""
    desk, server = running
    before = desk.state()
    status, headers, body = fetch(server, "POST", "/estado")
    assert (status, headers["allow"], body) == (405, "GET", b"")
    for forged in ({"Host": "evil.example"}, {"Origin": "http://evil.example"},
                   {"Sec-Fetch-Site": "cross-site"}):
        status, headers, body = fetch(server, "GET", "/estado", forged)
        assert (status, body) == (403, b"") and "allow" not in headers
        assert headers["content-security-policy"].startswith("default-src 'none'")
    assert fetch(server, "GET", "/nada")[0] == 404
    assert fetch(server, "BREW", "/")[0] == 405
    assert desk.state() == before
    desk.publish("<section>dois</section>")
    assert json.loads(fetch(server, "GET", "/estado")[2]) == {
        "formato": 1, "marca": "s.2", "miolo": "<section>dois</section>"}


def exchange(server: ThreadingHTTPServer, raw: bytes) -> tuple[str, dict[str, str], bytes]:
    """Passa bytes crus pelo atendente: linha de estado, cabeçalhos em minúsculas e corpo."""
    wire = Wire(raw)
    server.RequestHandlerClass(wire, (LOOPBACK, 50000), server)
    head, _, body = wire.sent.getvalue().partition(b"\r\n\r\n")
    first, *lines = head.decode("iso-8859-1").split("\r\n")
    return first, {name.lower(): value for name, value in (
        line.split(": ", 1) for line in lines if ": " in line)}, body


def closed(headers: dict[str, str]) -> bool:
    """A resposta traz todas as proteções fixas do servidor, com os valores exatos."""
    return (headers.get("content-security-policy") == CSP + "; frame-ancestors 'none'"
            and len(FIXED_HEADERS) == 5
            and all(headers.get(name.lower()) == value for name, value in FIXED_HEADERS))


@pytest.mark.parametrize("method", ["TRACE", "PROPFIND", "BREW", "get", "CONNECT", "ZQX9W"])
def test_sv9_any_method_goes_through_the_rules(
    running: tuple[Board, ThreadingHTTPServer], method: str,
) -> None:
    """Método sem tratador próprio também passa pelas regras: de fora 403, de dentro 405."""
    desk, server = running
    before = desk.state()
    status, headers, body = fetch(server, method, "/estado", {"Host": "evil.example"})
    assert (status, body) == (403, b"") and "allow" not in headers and closed(headers)
    status, headers, body = fetch(server, method, "/estado")
    assert (status, headers["allow"], body) == (405, "GET", b"") and closed(headers)
    assert desk.state() == before


@pytest.mark.parametrize("path", ["//estado", "//", "///", "//estado?x=1", "///estado"])
def test_sv10_the_path_is_judged_as_it_arrived(
    running: tuple[Board, ThreadingHTTPServer], path: str,
) -> None:
    """Barras iniciais repetidas não viram `/` nem `/estado`: 404, com as proteções."""
    _, server = running
    status, headers, body = fetch(server, "GET", path)
    assert (status, body) == (404, b"") and closed(headers)


@pytest.mark.parametrize(("raw", "status"), [
    (b"GET / x HTTP/1.1\r\nHost: @\r\n\r\n", 400),
    (b"GET / HTTP/x\r\nHost: @\r\n\r\n", 400),
    (b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\nHost: @\r\n\r\n", 414),
    (b"GET / HTTP/1.1\r\n" + b"".join(b"X-%d: 1\r\n" % n for n in range(120)) + b"\r\n", 431),
    (b"GET /\r\nHost: @\r\n\r\n", 400),
    (b"GET /estado\r\n\r\n", 400),
    (b"GET / HTTP/0.9\r\nHost: @\r\n\r\n", 400),
    (b"GET /estado HTTP/0.9\r\nHost: @\r\n\r\n", 400),
    (b"GET / HTTP/0.9\r\nX: " + b"a" * 70000 + b"\r\n\r\n", 400),
    (b"GET /estado x HTTP/0.9\r\nHost: @\r\n\r\n", 400),
], ids=["palavra_a_mais", "versao_invalida", "caminho_longo", "cabecalhos_demais",
        "http09_documento", "http09_estado", "versao_09_documento", "versao_09_estado",
        "versao_09_cabecalho_longo", "versao_09_quatro_palavras"])
def test_sv11_every_answer_the_handler_writes_is_closed(
    running: tuple[Board, ThreadingHTTPServer], raw: bytes, status: int,
) -> None:
    """Pedido malformado, longo demais ou em HTTP/0.9: erro com linha de estado e proteções."""
    desk, server = running
    first, headers, body = exchange(server, raw.replace(b"@", f"127.0.0.1:{server.server_port}".encode()))
    assert first.startswith("HTTP/1.0 ") and int(first.split()[1]) == status
    assert closed(headers) and desk.document() not in body and desk.state() not in body


@pytest.mark.parametrize("extra", [
    b"Host: @\r\nHost: evil.example\r\n",
    b"Host: @\r\nOrigin: http://@\r\nOrigin: http://evil.example\r\n",
    b"Host: @\r\nSec-Fetch-Site: same-origin\r\nSec-Fetch-Site: cross-site\r\n",
], ids=["host_duplicado", "origem_duplicada", "site_duplicado"])
def test_sv12_a_repeated_guard_header_on_the_wire_is_refused(
    running: tuple[Board, ThreadingHTTPServer], extra: bytes,
) -> None:
    """Cabeçalho de guarda repetido no fio, mesmo com o primeiro valor certo: 403, sem corpo."""
    desk, server = running
    raw = (b"GET /estado HTTP/1.1\r\n" + extra + b"\r\n").replace(
        b"@", f"127.0.0.1:{server.server_port}".encode())
    first, headers, body = exchange(server, raw)
    assert first.startswith("HTTP/1.0 403 ") and body == b"" and closed(headers)
