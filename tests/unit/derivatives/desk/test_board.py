"""Quadro da Mesa: o documento que se atualiza, o estado que ele busca e o que ele pede."""
import base64
import hashlib
import json
import re
import threading

from backend.derivatives.desk import board as board_module
from backend.derivatives.desk.board import (
    AIM, ALIVE, CSP, DEAD_S, DENIED, EXPIRED, FROZEN, NEVER, POLL_MS, QUIET, SCRIPT, STATE_FORMAT,
    STOPPED, STYLE, Board, shell,
)

BODY = '<section id="cadeia">cadeia</section>'
KEY = "segredo-de-teste"
ENTRY = (f'<div id="entrada"><label id="alvo" for="valor">{AIM}</label>'
         '<input id="valor" type="text" inputmode="decimal" autocomplete="off" maxlength="16">'
         '<button id="aplicar" type="button" disabled>Aplicar</button>'
         f'<p id="resposta" role="status">{QUIET}</p></div>')


def board(boot: str = "b") -> Board:
    """Quadro com casca mínima."""
    return Board(*shell("Mesa", "SIMULADO", "p{margin:0}", KEY), boot)


def test_bd1_the_document_is_one_closed_page_around_the_published_body() -> None:
    """Aviso, pulso, miolo dentro de `main`, a entrada fora dele e um único script, nessa ordem."""
    desk = board()
    desk.publish(BODY)
    page = desk.document().decode("utf-8")
    head, tail = shell("Mesa", "SIMULADO", "p{margin:0}", KEY)
    assert page == head + BODY + tail
    assert page.startswith('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">')
    assert page.endswith(f"</main>{ENTRY}<script>{SCRIPT}</script></body></html>\n")
    order = [page.index(mark) for mark in (
        '<p data-campo="aviso" class="aviso">SIMULADO</p>', '<div id="pulso">',
        '<p class="viva">', '<p class="parada" role="alert">',
        '<p class="vencida" role="alert">', '</div><main id="mesa">', BODY,
        "</main>", '<div id="entrada">', "<script>")]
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
                   "<link", "<img", "<iframe", "<form", "<textarea", "<select", "javascript:",
                   "onsubmit", "onkeydown", "action="):
        assert banned not in lowered, banned
    assert lowered.count("<button") == lowered.count("<input") == 1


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
    assert rules["#pulso.vivo~main .congelado"] == f"animation:gelo {step}"
    assert [name for name in rules if "vivo" in name] == [
        "#pulso.vivo .viva", "#pulso.vivo .parada", "#pulso.vivo~main",
        "#pulso.vivo~main .congelado"]
    frames = dict(re.findall(r"@keyframes (\w+)\{(.*?\})\}", STYLE))
    assert frames == {"viva": "from{visibility:visible}to{visibility:hidden}",
                      "parada": "from{visibility:hidden}to{visibility:visible}",
                      "velha": "from{opacity:1}to{opacity:.45}",
                      "gelo": "from{visibility:hidden;max-height:0;margin:0;padding:0}"
                              "to{visibility:visible;max-height:9rem;margin:0 0 .8rem;"
                              "padding:.5rem .9rem}"}
    assert "position:sticky;top:0" in rules["#pulso"]


def test_bd4_the_script_reads_the_state_and_asks_only_through_the_action_path() -> None:
    """Duas buscas: `/estado` para ler e `POST /acao` para pedir; um ponto de escrita no miolo."""
    assert SCRIPT.count("fetch(") == 2 and 'fetch("/estado",{cache:"no-store"' in SCRIPT
    assert SCRIPT.count("innerHTML") == 1 and "main.innerHTML=state.miolo" in SCRIPT
    assert f"state.formato!=={STATE_FORMAT})throw" in SCRIPT
    assert f"setTimeout(ask,{POLL_MS})" in SCRIPT and SCRIPT.count("setTimeout(") == 2
    assert 'pulse.classList.remove("vivo");void pulse.offsetWidth;pulse.classList.add("vivo")' \
        in SCRIPT
    assert SCRIPT.index("throw new Error(\"formato\")") < SCRIPT.index("main.innerHTML")
    for banned in ("eval(", "Function(", "document.write", "XMLHttpRequest", "WebSocket",
                   "localStorage", "cookie", "import(", "http", "</", "PUT", "DELETE",
                   "credentials", "mode:", "location", "window.open", "submit"):
        assert banned not in SCRIPT, banned
    assert "AbortSignal.timeout(2000)" in SCRIPT
    assert 2 * POLL_MS < DEAD_S * 1000 <= 5000
    assert SCRIPT.count("POST") == SCRIPT.count("method:") == SCRIPT.count('"/acao"') == 1
    assert ('fetch("/acao",{method:"POST",cache:"no-store",'
            'headers:{"X-Mesa-Segredo":key,"X-Mesa-Marca":mark},body:text,'
            "signal:AbortSignal.timeout(8000)})") in SCRIPT
    assert SCRIPT.count("X-Mesa-") == 2 and SCRIPT.count("textContent=") == 7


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
    head, _ = shell("<u>&", "<em>&", "", KEY)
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


def test_bd8_the_secret_goes_in_a_meta_and_never_in_the_script_or_the_state() -> None:
    """O segredo da partida fica numa `meta` do documento; script, política e estado não mudam."""
    desk = board()
    desk.publish(BODY)
    page = desk.document().decode("utf-8")
    assert page.count(KEY) == 1 and f'<meta name="mesa-segredo" content="{KEY}">' in page
    assert page.index('name="mesa-segredo"') < page.index("<title>")
    assert KEY not in desk.state().decode("utf-8") and KEY not in SCRIPT and KEY not in CSP
    other = shell("Mesa", "SIMULADO", "p{margin:0}", "outro")
    mine = shell("Mesa", "SIMULADO", "p{margin:0}", KEY)
    assert mine[1] == other[1] and mine[0].replace(KEY, "outro") == other[0]
    assert "key=doc.querySelector('meta[name=\"mesa-segredo\"]').content," in SCRIPT
    hostile, _ = shell("Mesa", "SIMULADO", "", '"><b>&')
    assert 'content="&quot;&gt;&lt;b&gt;&amp;">' in hostile and "<b>" not in hostile


def test_bd9_the_only_typing_field_lives_outside_the_part_that_is_replaced() -> None:
    """Campo de digitação e resposta ficam depois de `main`: trocar o miolo não os toca."""
    _, tail = shell("Mesa", "SIMULADO", "", KEY)
    assert tail == f"</main>{ENTRY}<script>{SCRIPT}</script></body></html>\n"
    desk = board()
    desk.publish(FROZEN + BODY)
    page = desk.document().decode("utf-8")
    inside = page[page.index('<main id="mesa">'):page.index("</main>")]
    assert "<input" not in inside and "<textarea" not in inside and "<select" not in inside
    assert 'contenteditable' not in page
    assert AIM == "Escolha na boleta o que alterar."
    assert QUIET == "Nenhum pedido feito por esta página."


def test_bd10_a_stopped_page_says_so_inside_the_ticket_and_turns_the_buttons_off() -> None:
    """Parada de nascença: aviso dentro da boleta, botões desligados e pedido que não sai."""
    assert FROZEN == (
        '<p class="congelado alerta" role="alert">TELA PARADA · congelada às '
        '<span class="hora">nenhuma</span> (hora deste computador): isto não vale para '
        "confirmar. Os botões desta página estão desligados.</p>")
    rules = dict(re.findall(r"([^{}@]+)\{([^{}]*)\}", STYLE.split("@keyframes")[0]))
    assert "visibility" not in rules[".congelado"] and "display" not in rules[".congelado"]
    assert "animation" not in rules[".congelado"]
    assert 'function lock(off){doc.querySelectorAll("button").forEach(' \
        "function(b){b.disabled=off})}" in SCRIPT
    limit = DEAD_S * 1000
    assert f"last=Date.now();lock(false);clearTimeout(frost);frost=setTimeout(lock,{limit},true);" \
        in SCRIPT
    assert SCRIPT.count("lock(false)") == 1 and SCRIPT.index("lock(false)") > SCRIPT.index(
        "throw new Error(\"formato\")")
    assert (f"function send(text){{if(busy||old)return false;if(Date.now()-last>{limit})"
            "{lock(true);return false}busy=true;") in SCRIPT
    assert SCRIPT.index("{lock(true);return false}") < SCRIPT.index('fetch("/acao"')
    assert ('mark=null,boot=null,last=0,frost=0,tick=0,turn=0,line="",busy=false,done=false,'
            'old=false;') in SCRIPT


def test_bd11_the_focus_returns_to_the_same_control_after_the_body_is_replaced() -> None:
    """O script guarda o `data-foco` de quem tinha o foco, troca o miolo, liga e devolve o foco."""
    order = [SCRIPT.index(piece) for piece in (
        "var spot=null;if(state.marca!==mark){var held=doc.activeElement;",
        'spot=held&&main.contains(held)?held.getAttribute("data-foco"):null;',
        "mark=state.marca;main.innerHTML=state.miolo}", "lock(false)",
        "var back=spot&&doc.getElementById(spot);if(back)back.focus();")]
    assert order == sorted(order)
    assert SCRIPT.count(".focus()") == 2 and "box.focus()" in SCRIPT
    assert "autofocus" not in board().document().decode("utf-8")


def test_bd12_a_click_only_sends_what_the_button_carries() -> None:
    """Botão com alvo só escolhe o que alterar; o resto envia a linha que o botão traz.

    Oferta da cadeia: só junta série, lado e preço à perna já escolhida, e desfaz a escolha.
    """
    UNPICKED = board_module.UNPICKED
    assert ('main.addEventListener("click",function(ev){'
            'var pick=ev.target.closest("button[data-junta]");if(pick){if(busy)return;'
            f'if(line.indexOf("montar ")!==0){{out.textContent="{UNPICKED}";return}}'
            'if(send(line+" "+pick.getAttribute("data-junta")))'
            f'{{line="";aim.textContent="{AIM}"}}return}}'
            'var b=ev.target.closest("button[data-acao]");if(!b)return;'
            'if(b.hasAttribute("data-alvo")){line=b.getAttribute("data-acao");'
            'aim.textContent=b.getAttribute("data-alvo");box.value="";'
            'if(line.indexOf("montar ")!==0)box.focus()}'
            'else send(b.getAttribute("data-acao"))});') in SCRIPT
    assert UNPICKED == "Escolha antes a perna: botão «Trocar … pela cadeia», na boleta."
    assert SCRIPT.count("data-junta") == 2 and SCRIPT.count('indexOf("montar ")') == 2
    assert ('function apply(){var typed=box.value.trim();'
            'if(line&&typed&&send(line+" "+typed))box.value=""}') in SCRIPT
    assert SCRIPT.count("addEventListener(") == 3 and SCRIPT.count("send(") == 4
    assert (f'out.textContent=r.status===200||r.status===503?t:r.status===403?"{DENIED}":'
            '"A página recusou o pedido (código "+r.status+"). Nada foi feito."') in SCRIPT
    assert '"Sem resposta para o pedido. Confira no terminal antes de repetir."' in SCRIPT
    assert ".then(function(){done=true;ask()});return true}" in SCRIPT


def test_bd14_after_an_answer_the_page_reads_the_state_again_before_the_next_request() -> None:
    """Depois da resposta a um pedido, o estado é buscado na hora, numa cadeia de busca só."""
    assert ("function ask(){if(old)return;clearTimeout(tick);var mine=++turn;"
            'fetch("/estado",{cache:"no-store",signal:AbortSignal.timeout(2000)})'
            '.then(function(r){if(!r.ok)throw new Error("estado");return r.json()})'
            ".then(function(state){if(mine===turn)beat(state)})"
            f".catch(function(){{}}).then(function(){{if(mine===turn)tick=setTimeout(ask,{POLL_MS})}})}}"
            ) in SCRIPT
    assert "if(back)back.focus();if(done){done=false;busy=false}}function ask()" in SCRIPT
    assert SCRIPT.count("busy=false") == 2 and SCRIPT.count("busy=true") == 1
    assert SCRIPT.count("ask()") == 3 and SCRIPT.endswith("ask()})();")


def test_bd13_the_mark_the_board_tells_is_the_mark_of_the_state() -> None:
    """`mark()` é a marca do estado, antes e depois de cada publicação."""
    desk = board("m")
    for body in ("", BODY, BODY, "outro"):
        assert desk.mark() == json.loads(desk.state())["marca"]
        desk.publish(body)
    assert desk.mark() == "m.3" == json.loads(desk.state())["marca"]


def test_bd15_a_page_from_an_earlier_start_says_so_and_stays_off() -> None:
    """Página vencida: aviso próprio no pulso, escondido de nascença; vencer desliga e não volta."""
    page = board().document().decode("utf-8")
    last = f'<p class="vencida" role="alert">{EXPIRED}</p></div><main id="mesa">'
    assert page.count(last) == 1 and 'class="vencido"' not in page
    assert EXPIRED.startswith("PÁGINA VENCIDA · o servidor foi reiniciado")
    assert "Recarregue a página para continuar." in EXPIRED
    assert EXPIRED.endswith("Os botões desta página estão desligados.")
    assert not set('<>&"') & set(EXPIRED)
    rules = dict(re.findall(r"([^{}@]+)\{([^{}]*)\}", STYLE.split("@keyframes")[0]))
    assert rules["#pulso .vencida"] == "visibility:hidden;" + rules["#pulso .parada"]
    assert rules["#pulso.vencido .parada"] == "visibility:hidden"
    assert rules["#pulso.vencido .vencida"] == "visibility:visible"
    assert [name for name in rules if "vencid" in name] == [
        "#pulso .vencida", "#pulso.vencido .parada", "#pulso.vencido .vencida"]
    assert ('function expire(){old=true;lock(true);pulse.classList.remove("vivo");'
            'pulse.classList.add("vencido")}') in SCRIPT
    assert SCRIPT.count("old=true") == SCRIPT.count("old=false") == 1
    assert SCRIPT.index("old=false") < SCRIPT.index("old=true")
    assert SCRIPT.count('"vencido"') == 1 and SCRIPT.count("expire()") == 3


def test_bd16_the_page_reads_the_start_name_from_the_mark_before_it_shows_anything() -> None:
    """O nome da partida é o que vem antes do último ponto da marca; mudou, a página vence."""
    for boot in ("a", "a.b", "Zx-_09aB"):
        desk = board(boot)
        desk.publish(BODY)
        assert desk.mark() == f"{boot}.1" and desk.mark().rsplit(".", 1)[0] == boot
    order = [SCRIPT.index(piece) for piece in (
        "function beat(state){if(old)return;", 'throw new Error("formato");',
        'var start=state.marca.slice(0,state.marca.lastIndexOf("."));if(boot===null)boot=start;'
        "if(start!==boot){expire();return}", "main.innerHTML=state.miolo", "lock(false)")]
    assert order == sorted(order)
    assert SCRIPT.count("boot=start") == 1 and SCRIPT.count("lastIndexOf(") == 1
    assert "function ask(){if(old)return;" in SCRIPT


def test_bd17_a_refused_authorization_expires_the_page_and_other_refusals_do_not() -> None:
    """Só o 403 vence a página: pede recarga, diz que nada foi feito e não deixa pedir de novo."""
    assert DENIED == ("Autorização recusada (código 403): esta página não é da partida atual do "
                      "servidor. Recarregue a página. Nada foi feito.")
    assert not set('"\\<>&') & set(DENIED)
    assert "return r.text().then(function(t){if(r.status===403)expire();" in SCRIPT
    assert SCRIPT.count("r.status===403") == 2 and SCRIPT.count("403") == 3
    assert SCRIPT.index("if(busy||old)return false;") < SCRIPT.index('fetch("/acao"')
    assert SCRIPT.count("||old") == 1 and SCRIPT.count("if(old)return;") == 2
