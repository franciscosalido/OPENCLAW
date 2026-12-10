"""Quadro da Mesa D0: o último miolo publicado e o documento que se atualiza sozinho."""
import base64
import hashlib
import json
import threading
from html import escape

STATE_FORMAT = 1
POLL_MS, DEAD_S = 1000, 3
ALIVE = "Ao vivo · última resposta do servidor às {} (hora deste computador)."
STOPPED = ("TELA PARADA · sem resposta do servidor. Última resposta: {} (hora deste "
           "computador). O que aparece abaixo é o último estado recebido e pode estar velho.")
NEVER = "nenhuma"
FROZEN = ('<p class="congelado alerta" role="alert">TELA PARADA · congelada às '
          f'<span class="hora">{NEVER}</span> (hora deste computador): isto não vale para '
          "confirmar. Os botões desta página estão desligados.</p>")
AIM, QUIET = "Escolha na boleta o que alterar.", "Nenhum pedido feito por esta página."
SCRIPT = (
    '(function(){"use strict";'
    'var main=document.getElementById("mesa"),pulse=document.getElementById("pulso"),mark=null;'
    f'function beat(state){{if(state.formato!=={STATE_FORMAT})throw new Error("formato");'
    "if(state.marca!==mark){mark=state.marca;main.innerHTML=state.miolo}"
    'var hour=new Date().toLocaleTimeString("pt-BR");'
    'document.querySelectorAll(".hora").forEach(function(e){e.textContent=hour});'
    'pulse.classList.remove("vivo");void pulse.offsetWidth;pulse.classList.add("vivo")}'
    'function ask(){fetch("/estado",{cache:"no-store",signal:AbortSignal.timeout(2000)})'
    '.then(function(r){if(!r.ok)throw new Error("estado");return r.json()}).then(beat)'
    f".catch(function(){{}}).then(function(){{setTimeout(ask,{POLL_MS})}})}}"
    "ask()})();"
)
_HASH = base64.b64encode(hashlib.sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
CSP = ("default-src 'none'; style-src 'unsafe-inline'; "
       f"script-src 'sha256-{_HASH}'; connect-src 'self'; base-uri 'none'; form-action 'none'")
STYLE = (
    "#pulso{display:grid;margin:0 0 1rem;position:sticky;top:0;z-index:2}"
    "#pulso>p{grid-area:1/1;margin:0;padding:.5rem .9rem;font-weight:700}"
    "#pulso .viva{visibility:hidden;background:#dff0e4;color:#14532d}"
    "#pulso .parada{background:#8a1c1c;color:#fff}"
    "main{opacity:.45}"
    f"#pulso.vivo .viva{{animation:viva {DEAD_S}s steps(1,end) both}}"
    f"#pulso.vivo .parada{{animation:parada {DEAD_S}s steps(1,end) both}}"
    f"#pulso.vivo~main{{animation:velha {DEAD_S}s steps(1,end) both}}"
    "@keyframes viva{from{visibility:visible}to{visibility:hidden}}"
    "@keyframes parada{from{visibility:hidden}to{visibility:visible}}"
    "@keyframes velha{from{opacity:1}to{opacity:.45}}"
)


def shell(title: str, notice: str, style: str, secret: str = "") -> tuple[str, str]:
    """Começo e fim do documento vivo; o miolo publicado entra entre os dois.

    Esqueleto do passo vermelho: o segredo ainda não é usado.
    """
    hour = f'<span class="hora">{NEVER}</span>'
    head = "".join((
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">',
        f"<title>{escape(title)}</title><style>{style}{STYLE}</style></head><body>",
        f'<p data-campo="aviso" class="aviso">{escape(notice)}</p>',
        f'<div id="pulso"><p class="viva">{ALIVE.format(hour)}</p>',
        f'<p class="parada" role="alert">{STOPPED.format(hour)}</p></div><main id="mesa">'))
    return head, f"</main><script>{SCRIPT}</script></body></html>\n"


class Board:
    """Guarda o último miolo publicado; quem serve só lê daqui, nunca da sessão."""

    def __init__(self, head: str, tail: str, boot: str) -> None:
        self._head, self._tail, self._boot = head, tail, boot
        self._lock = threading.Lock()
        self._serial, self._body = 0, ""

    def publish(self, body: str) -> None:
        """Troca o miolo; a marca só muda quando o miolo muda."""
        with self._lock:
            if body != self._body or self._serial == 0:
                self._serial, self._body = self._serial + 1, body

    def _frame(self) -> tuple[int, str]:
        with self._lock:
            return self._serial, self._body

    def document(self) -> bytes:
        """O documento inteiro, com o miolo corrente."""
        return (self._head + self._frame()[1] + self._tail).encode("utf-8")

    def mark(self) -> str:
        """A marca do miolo corrente; é com ela que um pedido da página tem de chegar."""
        raise NotImplementedError

    def state(self) -> bytes:
        """O estado que a página busca: formato, marca e miolo."""
        serial, body = self._frame()
        return json.dumps({"formato": STATE_FORMAT, "marca": f"{self._boot}.{serial}",
                           "miolo": body}, ensure_ascii=False).encode("utf-8")
