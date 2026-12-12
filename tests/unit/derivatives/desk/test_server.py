"""Servidor local da Mesa: só o laço local; `GET` lê o quadro e só `POST /acao` pede ação."""
import io
import json
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from loguru import logger

from backend.derivatives.desk.board import CSP, Board, shell
from backend.derivatives.desk.door import DOOR
from backend.derivatives.desk import server as module
from backend.derivatives.desk.server import (
    ACTION, BUSY, FIXED_HEADERS, HTML, JSON, LOOPBACK, MAX_BODY, TEXT, VERBS, Reply, answer,
    barrier, command, serve,
)

PORT = 8123
HOST = f"127.0.0.1:{PORT}"
KEY = "segredo-de-teste"
SAID = ["Fita no evento 3.", "T1 · Proposta · versão 1 · «é»"]
ASKED: list[tuple[str, str]] = []
ANSWERS: list[list[str] | None] = []


def asked(line: str, mark: str) -> list[str] | None:
    """Quem decide, de mentira: anota o pedido e responde o que o teste deixou, ou `SAID`."""
    ASKED.append((line, mark))
    return ANSWERS.pop(0) if ANSWERS else list(SAID)


def board() -> Board:
    """Quadro com um miolo publicado."""
    desk = Board(*shell("Mesa", "SIMULADO", "", KEY), "s")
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


class Request(io.BytesIO):
    """O pedido; ao ser fechado pelo atendente, lembra até onde foi lido."""

    at = 0

    def close(self) -> None:
        """Guarda a posição de leitura e fecha."""
        self.at = self.tell()
        super().close()


class Wire:
    """Conexão de mentira: entrega o pedido ao atendente e guarda o que ele escreve."""

    def __init__(self, raw: bytes) -> None:
        self.read, self.sent, self.timeout = Request(raw), io.BytesIO(), 0.0

    def makefile(self, *_: object, **__: object) -> Request:
        """O pedido, para o atendente ler."""
        return self.read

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
    ASKED.clear()
    ANSWERS.clear()
    server = serve(desk, 0, KEY, asked)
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
        "content-security-policy": CSP + "; frame-ancestors 'none'",
        "cross-origin-opener-policy": "same-origin"}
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
            and len(FIXED_HEADERS) == 6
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


def post(server: ThreadingHTTPServer, line: str | bytes, *, mark: str = "s.1",
         headers: dict[str, str] | None = None, drop: tuple[str, ...] = (),
         extra: bytes = b"", path: str = ACTION, length: str | None = None,
         ) -> tuple[int, dict[str, str], bytes, int]:
    """`POST` pelo atendente, certo em tudo salvo no que o teste troca, tira ou repete.

    Devolve código, cabeçalhos, corpo e quantos bytes do corpo do pedido o atendente leu.
    """
    body = line if isinstance(line, bytes) else line.encode("utf-8")
    host = f"127.0.0.1:{server.server_port}"
    sent = {"Host": host, "Origin": f"http://{host}", "Sec-Fetch-Site": "same-origin",
            "X-Mesa-Segredo": KEY, "X-Mesa-Marca": mark,
            "Content-Length": str(len(body)) if length is None else length, **(headers or {})}
    head = f"POST {path} HTTP/1.1\r\n".encode("ascii") + b"".join(
        f"{name}: {value}\r\n".encode("iso-8859-1") for name, value in sent.items()
        if name not in drop) + extra + b"\r\n"
    wire = Wire(head + body)
    server.RequestHandlerClass(wire, (LOOPBACK, 50000), server)
    top, _, got = wire.sent.getvalue().partition(b"\r\n\r\n")
    first, *lines = top.decode("iso-8859-1").split("\r\n")
    assert first.startswith("HTTP/1.0 ")
    return int(first.split()[1]), {name.lower(): value for name, value in (
        text.split(": ", 1) for text in lines)}, got, max(wire.read.at - len(head), 0)


def test_sv13_a_request_with_everything_right_reaches_who_decides_once(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """Segredo, origem, site, marca e corpo certos: a linha chega a quem decide; 200 e as frases."""
    desk, server = running
    before = (desk.document(), desk.state())
    status, headers, body, read = post(server, "alterar BOVAK1500 preco 3,10", mark="s.1")
    assert (status, headers["content-type"]) == (200, TEXT) and closed(headers)
    assert body == "Fita no evento 3.\nT1 · Proposta · versão 1 · «é»\n".encode()
    assert headers["content-length"] == str(len(body)) and read == 28
    assert ASKED == [("alterar BOVAK1500 preco 3,10", "s.1")]
    assert (desk.document(), desk.state()) == before and "allow" not in headers
    assert not any(name.startswith("access-control") for name in headers)
    assert TEXT == "text/plain; charset=utf-8" and ACTION == "/acao" and MAX_BODY == 512
    assert VERBS == ("alterar", "confirmar", "cancelar", "avancar", "montar")
    ANSWERS.append([])
    local = f"localhost:{server.server_port}"
    assert post(server, "avancar", headers={"Host": local, "Origin": f"http://{local}"},
                drop=("Sec-Fetch-Site",))[::2] == (200, b"")
    assert ASKED[1:] == [("avancar", "s.1")]


WRONG = "segredo-de-testf"


@pytest.mark.parametrize(("change", "status"), [
    ({"drop": ("X-Mesa-Segredo",)}, 403),
    ({"headers": {"X-Mesa-Segredo": WRONG}}, 403),
    ({"headers": {"X-Mesa-Segredo": KEY[:-1]}}, 403),
    ({"headers": {"X-Mesa-Segredo": KEY + "x"}}, 403),
    ({"headers": {"X-Mesa-Segredo": ""}}, 403),
    ({"headers": {"X-Mesa-Segredo": "segredo-de-testé"}}, 403),
    ({"headers": {"X-Mesa-Segredo": KEY.upper()}}, 403),
    ({"extra": f"X-Mesa-Segredo: {KEY}\r\n".encode("ascii")}, 403),
    ({"drop": ("Origin",)}, 403),
    ({"headers": {"Origin": "http://evil.example"}}, 403),
    ({"headers": {"Origin": "null"}}, 403),
    ({"headers": {"Origin": ""}}, 403),
    ({"headers": {"Origin": "http://localhost:@"}}, 403),
    ({"headers": {"Origin": "https://127.0.0.1:@"}}, 403),
    ({"extra": b"Origin: http://127.0.0.1:@\r\n"}, 403),
    ({"headers": {"Sec-Fetch-Site": "cross-site"}}, 403),
    ({"headers": {"Sec-Fetch-Site": "same-site"}}, 403),
    ({"headers": {"Sec-Fetch-Site": "none"}}, 403),
    ({"headers": {"Sec-Fetch-Site": ""}}, 403),
    ({"extra": b"Sec-Fetch-Site: same-origin\r\n"}, 403),
    ({"headers": {"Host": "evil.example"}}, 403),
    ({"headers": {"Host": "127.0.0.1:1"}}, 403),
    ({"extra": b"Host: 127.0.0.1:@\r\n"}, 403),
    ({"drop": ("X-Mesa-Marca",)}, 400),
    ({"extra": b"X-Mesa-Marca: s.1\r\n"}, 400),
    ({"drop": ("Content-Length",)}, 400),
    ({"length": "-1"}, 400), ({"length": "7.0"}, 400), ({"length": "0007"}, 400),
    ({"length": "0x7"}, 400), ({"length": ""}, 400), ({"length": "7, 7"}, 400),
    ({"extra": b"Content-Length: 7\r\n"}, 400),
    ({"extra": b"Transfer-Encoding: chunked\r\n"}, 400),
    ({"extra": b"Transfer-Encoding: identity\r\n"}, 400),
    ({"extra": b"Transfer-Encoding: chunked\r\n", "drop": ("Content-Length",)}, 400),
    ({"headers": {"X-Mesa-Segredo": WRONG}, "drop": ("X-Mesa-Marca", "Content-Length")}, 403),
    ({"headers": {"Host": "evil.example"}, "drop": ("X-Mesa-Segredo",)}, 403),
], ids=["sem_segredo", "segredo_errado", "segredo_prefixo", "segredo_com_sobra",
        "segredo_vazio", "segredo_nao_ascii", "segredo_em_maiusculas", "segredo_repetido",
        "sem_origem", "origem_de_fora", "origem_null", "origem_vazia", "origem_outro_nome",
        "origem_https", "origem_repetida", "site_de_fora", "site_vizinho", "site_none",
        "site_vazio", "site_repetido", "host_de_fora", "host_outra_porta", "host_repetido",
        "sem_marca", "marca_repetida", "sem_tamanho", "tamanho_negativo", "tamanho_decimal",
        "tamanho_com_zeros", "tamanho_hexadecimal", "tamanho_vazio", "tamanho_em_lista",
        "tamanho_repetido", "corpo_fatiado", "codificacao_declarada", "fatiado_sem_tamanho",
        "segredo_errado_vence_o_400", "host_de_fora_vence_o_segredo"])
def test_sv14_a_request_that_fails_the_barrier_never_reaches_who_decides(
    running: tuple[Board, ThreadingHTTPServer], change: dict[str, Any], status: int,
) -> None:
    """Cada barreira, pelo atendente: 403 ou 400, sem corpo, sem ler o pedido e sem perguntar."""
    desk, server = running
    before = desk.state()
    port = str(server.server_port)
    fixed: dict[str, Any] = {}
    for name, value in change.items():
        fixed[name] = ({key: text.replace("@", port) for key, text in value.items()}
                       if isinstance(value, dict) else
                       value.replace(b"@", port.encode("ascii")) if isinstance(value, bytes)
                       else value)
    got, headers, body, read = post(server, "avancar", **fixed)
    assert (got, body, read) == (status, b"", 0) and closed(headers)
    assert ASKED == [] and desk.state() == before and "allow" not in headers
    assert not any(name.startswith("access-control") for name in headers)


@pytest.mark.parametrize("body", [
    b"", b"sair", b"SAIR", b"Avancar", b"AVANCAR", b" avancar", b"avancar\n", b"avancar\r\n",
    b"avancar\navancar", b"avancar\rsair", b"avancar\tsair", b"avancar\x00", b"avancar\x0b",
    b"avancar\x85", "avancar sair".encode(), "avancar ".encode(),
    "avançar".encode(), b"avancar\xff", b"\xef\xbb\xbfavancar", b"montagem X Y compra 1",
    b"pausar", b"confirmar1 x", b"alterar\x7f", b"ajuda", b"avancar;sair",
    b"avancar \n", b"alterar limite 1\nsair", b"alterar limite 1\r\nsair", b"alterar limite\t1",
    b"alterar limite 1\x00", "alterar limite\u00a01".encode(), "alterar limite 1\u2028".encode(),
    b"alterar limite 1\x1b[2J", b"alterar limite \xff",
], ids=["vazio", "sair", "sair_maiusculo", "verbo_com_maiuscula", "verbo_maiusculo",
        "espaco_antes", "quebra_no_fim", "quebra_dupla_no_fim", "duas_linhas", "retorno_de_carro",
        "tabulacao", "nulo", "tab_vertical", "nel", "separador_de_linha", "espaco_duro",
        "verbo_com_cedilha", "utf8_invalido", "bom", "prefixo_de_verbo", "verbo_de_fora",
        "verbo_colado", "del", "ajuda", "ponto_e_virgula", "quebra_depois_do_espaco",
        "segunda_linha_depois_do_valor", "segunda_linha_com_retorno", "tabulacao_no_meio",
        "nulo_no_fim", "espaco_duro_no_meio", "separador_no_fim", "escape_de_terminal",
        "utf8_invalido_no_valor"])
def test_sv15_the_body_must_be_one_printable_line_with_an_allowed_verb(
    running: tuple[Board, ThreadingHTTPServer], body: bytes,
) -> None:
    """Corpo com outra linha, caractere de controle, verbo de fora ou «sair»: 400, sem perguntar."""
    _, server = running
    status, headers, got, read = post(server, body)
    assert (status, got, read) == (400, b"", len(body)) and closed(headers) and ASKED == []
    assert command(body, len(body)) is None


def test_sv16_the_body_is_bounded_and_has_to_arrive_whole(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """512 bytes passam; 513 não são nem lidos; corpo menor que o declarado é recusado."""
    _, server = running
    most = "avancar " + "x" * (MAX_BODY - 8)
    assert post(server, most)[::3] == (200, MAX_BODY) and ASKED == [(most, "s.1")]
    assert post(server, most + "x")[::3] == (400, 0)
    assert post(server, "avancar", length="9")[::3] == (400, 7)
    assert post(server, "avancar e mais", length="7")[::3] == (200, 7)
    assert ASKED == [(most, "s.1"), ("avancar", "s.1")]
    assert command(b"avancar", 8) is None and command(b"avancar", 7) == "avancar"
    for verb in VERBS:
        assert command(f"{verb} a b c".encode(), len(verb) + 6) == f"{verb} a b c"
    assert command("alterar limite −1".encode(), 19) == "alterar limite −1"


@pytest.mark.parametrize(("method", "path", "status", "allow"), [
    ("GET", "/acao", 404, None), ("HEAD", "/acao", 405, "GET"), ("PUT", "/acao", 405, "GET"),
    ("OPTIONS", "/acao", 405, "GET"), ("DELETE", "/acao", 405, "GET"),
    ("POST", "/acao/", 405, "GET"), ("POST", "/acao?x=1", 405, "GET"),
    ("POST", "//acao", 405, "GET"), ("POST", "/ACAO", 405, "GET"), ("POST", "/", 405, "GET"),
    ("POST", "/estado", 405, "GET"), ("post", "/acao", 405, "GET"),
])
def test_sv17_only_the_exact_post_on_the_exact_path_can_ask(
    running: tuple[Board, ThreadingHTTPServer], method: str, path: str, status: int,
    allow: str | None,
) -> None:
    """Outro método no caminho, ou `POST` noutro caminho: regras de leitura, e ninguém é chamado."""
    _, server = running
    host = f"127.0.0.1:{server.server_port}"
    got, headers, body = fetch(server, method, path, {
        "Origin": f"http://{host}", "Sec-Fetch-Site": "same-origin", "X-Mesa-Segredo": KEY,
        "X-Mesa-Marca": "s.1", "Content-Length": "0"})
    assert (got, body, headers.get("allow")) == (status, b"", allow) and ASKED == []


def test_sv18_a_preflight_gets_no_permission(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """O pedido prévio de outro site não recebe `Access-Control-*`: o navegador não envia o `POST`."""
    _, server = running
    asking = {"Access-Control-Request-Method": "POST",
              "Access-Control-Request-Headers": "x-mesa-segredo,x-mesa-marca"}
    for origin, status in (("http://evil.example", 403),
                           (f"http://127.0.0.1:{server.server_port}", 405)):
        got, headers, body = fetch(server, "OPTIONS", ACTION, {"Origin": origin, **asking})
        assert (got, body) == (status, b"") and closed(headers) and ASKED == []
        assert not any(name.startswith("access-control") for name in headers)
        assert "vary" not in headers


def test_sv19_a_request_that_was_not_attended_is_told_so(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """Quem decide não chegou a atender: 503, com a frase que diz que nada foi feito."""
    _, server = running
    ANSWERS.append(None)
    status, headers, body, _ = post(server, "confirmar 1 3ea0476d3961")
    assert (status, headers["content-type"]) == (503, TEXT) and closed(headers)
    assert body == BUSY.encode() and ASKED == [("confirmar 1 3ea0476d3961", "s.1")]
    assert BUSY == "O terminal está ocupado; nada foi feito por este pedido.\n"


OK = ([HOST], [f"http://{HOST}"], ["same-origin"], [KEY], ["s.1"], ["7"], list[str]())


@pytest.mark.parametrize(("slot", "value", "status"), [
    (0, [], 403), (0, [HOST, HOST], 403), (0, [f"evil.example:{PORT}"], 403),
    (0, [f"localhost:{PORT}"], 403), (1, [], 403), (1, [f"http://{HOST}/"], 403),
    (1, [f"http://{HOST}", f"http://{HOST}"], 403), (2, ["none"], 403), (2, [""], 403),
    (2, ["same-origin", "same-origin"], 403), (2, [], 0), (3, [], 403), (3, [KEY, KEY], 403),
    (3, [""], 403), (3, [KEY + " "], 403), (4, [], 400), (4, ["a", "b"], 400), (4, [""], 0),
    (5, [], 400), (5, ["513"], 400), (5, ["512"], 0), (5, ["0"], 0), (5, ["1000"], 400),
    (5, ["٧"], 400), (5, [" 7"], 400), (5, ["7", "7"], 400), (6, ["chunked"], 400),
    (6, [""], 400),
])
def test_sv20_the_barrier_alone_item_by_item(slot: int, value: list[str], status: int) -> None:
    """A função da barreira, sem atendente: um item trocado por vez."""
    assert barrier(KEY, PORT, *OK) == 0
    changed = [*OK]
    changed[slot] = value
    assert barrier(KEY, PORT, *changed) == status


def test_sv21_an_empty_secret_never_opens_and_the_comparison_is_the_library_one() -> None:
    """Segredo vazio do lado do servidor não abre para ninguém; a comparação é a de tempo fixo."""
    for keys in ([""], list[str](), ["x"]):
        assert barrier("", PORT, OK[0], OK[1], OK[2], keys, OK[4], OK[5], OK[6]) == 403
    local = [f"localhost:{PORT}"], [f"http://localhost:{PORT}"]
    assert barrier(KEY, PORT, *local, *OK[2:]) == 0
    assert barrier("çé", PORT, OK[0], OK[1], OK[2], ["çé".encode().decode("iso-8859-1")],
                   OK[4], OK[5], OK[6]) == 0
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert source.count("hmac.compare_digest(") == 1 and "== secret" not in source
    assert "secret ==" not in source and "in secret" not in source


OUTSIDE: list[dict[str, list[str]]] = [
    {"sites": ["cross-site"]}, {"sites": ["same-site"]}, {"sites": [""]},
    {"sites": ["same-origin", "cross-site"]}, {"sites": ["none", "none"]},
    {"origins": ["http://evil.example"]}, {"origins": ["null"]},
    {"origins": [f"http://localhost:{PORT}"]},
    {"origins": [f"http://{HOST}"], "sites": ["cross-site"]},
    {"origins": ["http://evil.example"], "sites": ["same-origin"]},
]
OUTSIDE_IDS = ["outro_site", "outra_porta", "site_vazio", "site_duplo", "none_duplo",
               "origem_de_fora", "origem_nula", "origem_de_outro_nome",
               "origem_certa_site_de_fora", "origem_de_fora_site_certo"]


def knock(desk: Board, kind: dict[str, list[str]], method: str = "GET", path: str = "/",
          hosts: list[str] | None = None) -> Reply:
    """Resposta decidida para um pedido com a origem e o site dados."""
    return ask(desk, method, path, hosts, kind.get("origins"), kind.get("sites"))


@pytest.mark.parametrize("outside", OUTSIDE, ids=OUTSIDE_IDS)
def test_sv22_the_document_asked_from_outside_gets_the_door_and_nothing_else_does(
    outside: dict[str, list[str]],
) -> None:
    """De fora: `GET /`, com ou sem consulta, é 403 com a porta; todo o resto é 403 vazio."""
    desk = board()
    before = (desk.document(), desk.state())
    for path in ("/", "/?", "/?utm_source=chatgpt.com", "/?a=/estado", "/??"):
        assert knock(desk, outside, path=path) == Reply(403, HTML, DOOR), path
    for path in ("/estado", "/estado?x=1", "/acao", "/outra", "", "?", "//", "//?x=1", "/.",
                 "/index.html", "/%3F", "/x?/", "/ ", " /", "/#a"):
        assert knock(desk, outside, path=path) == Reply(403, HTML, b""), path
    for method in ("POST", "HEAD", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "get", ""):
        assert knock(desk, outside, method) == Reply(403, HTML, b""), method
    for hosts in ([], ["evil.example"], [f"evil.example:{PORT}"], [HOST, HOST]):
        assert knock(desk, outside, hosts=hosts) == Reply(403, HTML, b""), hosts
    assert (desk.document(), desk.state()) == before


def test_sv23_from_inside_the_door_never_appears() -> None:
    """Pedido direto ou da própria página recebe o documento; consulta de dentro segue 404."""
    desk = board()
    inside: list[dict[str, list[str]]] = [
        {}, {"sites": ["none"]}, {"sites": ["same-origin"]}, {"origins": [f"http://{HOST}"]},
        {"origins": [f"http://{HOST}"], "sites": ["same-origin"]}]
    for kind in inside:
        assert knock(desk, kind) == Reply(200, HTML, desk.document())
        assert knock(desk, kind, path="/estado") == Reply(200, JSON, desk.state())
        assert knock(desk, kind, path="/?utm_source=chatgpt.com") == Reply(404, HTML, b"")
    assert DOOR not in desk.document() and desk.document() != DOOR and len(DOOR) > 900


def test_sv24_the_door_carries_nothing_of_the_board_and_echoes_nothing_of_the_request() -> None:
    """A mesma porta, byte a byte, para qualquer quadro, porta, nome e pedido; nada vaza."""
    desk = Board(*shell("Titulo-Xy", "AVISO-Qz", "estilo-Hc{}", "segredo-Wk"), "partida-Jm")
    desk.publish("<section>miolo-Vb</section>")
    before = (desk.document(), desk.state())
    replies = [
        answer(desk, 9911, "GET", "/?eco-Tn=<b>", ["localhost:9911"],
               ["http://evil.example/eco-Rp"], ["eco-Lf"]),
        answer(desk, PORT, "GET", "/", [HOST], [], ["cross-site"]),
        answer(board(), 1, "GET", "/", ["127.0.0.1:1"], ["null"], []),
    ]
    assert all(reply == Reply(403, HTML, DOOR) and reply.body is DOOR for reply in replies)
    for text in ("Titulo-Xy", "AVISO-Qz", "estilo-Hc", "segredo-Wk", "partida-Jm", "miolo-Vb",
                 "eco-", "9911", str(PORT), "localhost", "127.0.0.1", "evil", KEY, "SIMULADO"):
        assert text.encode("utf-8") not in DOOR, text
    assert (desk.document(), desk.state()) == before


def test_sv25_a_real_request_from_outside_gets_the_door_closed_and_the_refusal_is_logged(
    running: tuple[Board, ThreadingHTTPServer],
) -> None:
    """Pelo atendente: porta com as proteções e o tamanho certo; o resto, vazio; tudo registrado."""
    desk, server = running
    before = desk.state()
    logged: list[str] = []
    sink = logger.add(lambda message: logged.append(message.record["message"]), level="WARNING",
                      filter=module.__name__)
    try:
        status, headers, body = fetch(server, "GET", "/", {"Sec-Fetch-Site": "cross-site"})
        assert (status, headers["content-type"], body) == (403, HTML, DOOR)
        assert headers["content-length"] == str(len(DOOR)) and closed(headers)
        assert "allow" not in headers
        assert not any(name.startswith("access-control") for name in headers)
        status, headers, body = fetch(server, "GET", "/?utm_source=chatgpt.com",
                                      {"Origin": "http://evil.example"})
        assert (status, body) == (403, DOOR) and closed(headers)
        for method, path in (("GET", "/estado"), ("HEAD", "/"), ("POST", "/"), ("GET", "/acao"),
                             ("BREW", "/")):
            status, headers, body = fetch(server, method, path, {"Sec-Fetch-Site": "same-site"})
            assert (status, body, headers["content-length"]) == (403, b"", "0"), (method, path)
            assert closed(headers)
        forged = {"Host": "evil.example", "Sec-Fetch-Site": "cross-site"}
        assert fetch(server, "GET", "/", forged)[::2] == (403, b"")
        assert fetch(server, "GET", "/", {"Sec-Fetch-Site": "same-origin"})[::2] == (
            200, desk.document())
    finally:
        logger.remove(sink)
    assert logged == ["Mesa: pedido de fora recusado"] * 8
    assert ASKED == [] and desk.state() == before
