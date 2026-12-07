"""Quadro da Mesa: o documento que se atualiza sozinho e o estado que ele busca (MESA-03)."""
import base64
import hashlib
import json
import re
import threading

from backend.derivatives.desk.board import (
    ALIVE, CSP, DEAD_S, NEVER, POLL_MS, SCRIPT, STATE_FORMAT, STOPPED, STYLE, Board, shell,
)

BODY = '<section id="cadeia">cadeia</section>'


def board(boot: str = "b") -> Board:
    """Quadro com casca mínima."""
    return Board(*shell("Mesa", "SIMULADO", "p{margin:0}"), boot)


def test_bd1_the_document_is_one_closed_page_around_the_published_body() -> None:
    """Aviso, pulso, miolo dentro de `main` e um único script, nessa ordem."""
    desk = board()
    desk.publish(BODY)
    page = desk.document().decode("utf-8")
    head, tail = shell("Mesa", "SIMULADO", "p{margin:0}")
    assert page == head + BODY + tail
    assert page.startswith('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">')
    assert page.endswith(f"</main><script>{SCRIPT}</script></body></html>\n")
    order = [page.index(mark) for mark in (
        '<p data-campo="aviso" class="aviso">SIMULADO</p>', '<div id="pulso">',
        '<p class="viva">', '<p class="parada" role="alert">', '<main id="mesa">', BODY,
        "</main>", "<script>")]
    assert order == sorted(order)
    assert page.count("<script") == page.count("</script>") == 1
    assert page.count("<main") == 1 and page.count('id="pulso"') == 1
    assert f"<style>p{{margin:0}}{STYLE}</style>" in page


def test_bd2_the_policy_allows_only_this_script_and_only_this_server() -> None:
    """A política nomeia o script pelo resumo dele e só deixa buscar na própria origem."""
    digest = base64.b64encode(hashlib.sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
    assert CSP == ("default-src 'none'; style-src 'unsafe-inline'; "
                   f"script-src 'sha256-{digest}'; connect-src 'self'; base-uri 'none'; "
                   "form-action 'none'")
    page = board().document().decode("utf-8")
    assert page.count(f'<meta http-equiv="Content-Security-Policy" content="{CSP}">') == 1
    (inline,) = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert base64.b64encode(hashlib.sha256(inline.encode("utf-8")).digest()).decode(
        "ascii") == digest
    assert "script-src 'unsafe" not in CSP and "unsafe-eval" not in CSP and "*" not in CSP
    lowered = page.replace(CSP, "").lower()
    for banned in ("http:", "https:", "//", "src=", "url(", "@import", "onclick", "onload",
                   "<link", "<img", "<iframe", "<form", "<button", "<input", "javascript:"):
        assert banned not in lowered, banned


def test_bd3_without_an_answer_the_page_says_it_is_stopped() -> None:
    """O estado de nascença é «parada»; «ao vivo» só existe enquanto o pulso é renovado."""
    page = board().document().decode("utf-8")
    hour = f'<span class="hora">{NEVER}</span>'
    assert f'<p class="viva">{ALIVE.format(hour)}</p>' in page
    assert f'<p class="parada" role="alert">{STOPPED.format(hour)}</p>' in page
    assert STOPPED.startswith("TELA PARADA · sem resposta do servidor.") and NEVER == "nenhuma"
    assert "pode estar velho" in STOPPED and ALIVE.startswith("Ao vivo · ")
    assert 'class="vivo"' not in page and '<div id="pulso">' in page
    rules = dict(re.findall(r"([^{}@]+)\{([^{}]*)\}", STYLE.split("@keyframes")[0]))
    assert rules["#pulso .viva"].startswith("visibility:hidden")
    assert "visibility" not in rules["#pulso .parada"] and rules["main"] == "opacity:.45"
    step = f"{DEAD_S}s steps(1,end) both"
    assert rules["#pulso.vivo .viva"] == f"animation:viva {step}"
    assert rules["#pulso.vivo .parada"] == f"animation:parada {step}"
    assert rules["#pulso.vivo~main"] == f"animation:velha {step}"
    assert [name for name in rules if "vivo" in name] == [
        "#pulso.vivo .viva", "#pulso.vivo .parada", "#pulso.vivo~main"]
    frames = dict(re.findall(r"@keyframes (\w+)\{(.*?\})\}", STYLE))
    assert frames == {"viva": "from{visibility:visible}to{visibility:hidden}",
                      "parada": "from{visibility:hidden}to{visibility:visible}",
                      "velha": "from{opacity:1}to{opacity:.45}"}
    assert "position:sticky;top:0" in rules["#pulso"]


def test_bd4_the_script_only_reads_the_state_and_renews_the_pulse() -> None:
    """Uma busca, só de `/estado`; um ponto de escrita no miolo; nada que avalie texto."""
    assert SCRIPT.count("fetch(") == 1 and 'fetch("/estado",{cache:"no-store"' in SCRIPT
    assert SCRIPT.count("innerHTML") == 1 and "main.innerHTML=state.miolo" in SCRIPT
    assert f"state.formato!=={STATE_FORMAT})throw" in SCRIPT
    assert f"setTimeout(ask,{POLL_MS})" in SCRIPT and SCRIPT.count("setTimeout(") == 1
    assert 'pulse.classList.remove("vivo");void pulse.offsetWidth;pulse.classList.add("vivo")' \
        in SCRIPT
    assert SCRIPT.index("throw new Error(\"formato\")") < SCRIPT.index("main.innerHTML")
    for banned in ("eval(", "Function(", "document.write", "XMLHttpRequest", "WebSocket",
                   "POST", "method:", "localStorage", "cookie", "import(", "http", "</"):
        assert banned not in SCRIPT, banned
    assert "AbortSignal.timeout(2000)" in SCRIPT
    assert 2 * POLL_MS < DEAD_S * 1000 <= 5000


def test_bd5_the_mark_changes_only_when_the_body_changes() -> None:
    """Estado: formato, marca e miolo; publicar o mesmo miolo não troca a marca."""
    desk = board("x7")
    assert json.loads(desk.state()) == {"formato": 1, "marca": "x7.0", "miolo": ""}
    desk.publish("")
    assert json.loads(desk.state())["marca"] == "x7.1"
    desk.publish(BODY)
    assert json.loads(desk.state()) == {"formato": 1, "marca": "x7.2", "miolo": BODY}
    desk.publish(BODY)
    assert json.loads(desk.state())["marca"] == "x7.2"
    desk.publish(BODY + "ção «é»")
    raw = desk.state()
    assert json.loads(raw) == {"formato": 1, "marca": "x7.3", "miolo": BODY + "ção «é»"}
    assert "ção «é»".encode() in raw and BODY.encode() in desk.document()
    assert json.loads(board("outro").state())["marca"] == "outro.0"


def test_bd6_title_and_notice_are_escaped_in_the_shell() -> None:
    """Texto hostil no título e no aviso sai como texto."""
    head, _ = shell("<u>&", "<em>&", "")
    assert "<title>&lt;u&gt;&amp;</title>" in head
    assert '<p data-campo="aviso" class="aviso">&lt;em&gt;&amp;</p>' in head
    assert "<u>" not in head and "<em>" not in head


def test_bd7_readers_always_see_a_mark_with_its_own_body() -> None:
    """Com leitura e publicação ao mesmo tempo, marca e miolo vêm sempre do mesmo quadro."""
    desk = board("t")
    torn: list[object] = []
    done = threading.Event()

    def read() -> None:
        while not done.is_set():
            state = json.loads(desk.state())
            if state["miolo"] != state["marca"].removeprefix("t.").replace("0", "", 1) \
                    and state["marca"] != "t.0":
                torn.append(state)

    readers = [threading.Thread(target=read) for _ in range(4)]
    for reader in readers:
        reader.start()
    for serial in range(1, 400):
        desk.publish(str(serial))
    done.set()
    for reader in readers:
        reader.join()
    assert torn == [] and json.loads(desk.state()) == {
        "formato": 1, "marca": "t.399", "miolo": "399"}
