"""Quadro da Mesa D0: o último miolo publicado e o documento que se atualiza e pede ações."""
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
UNPICKED = "Escolha antes a perna: botão «Trocar … pela cadeia», na boleta."
EXPIRED = ("PÁGINA VENCIDA · o servidor foi reiniciado e esta página ficou com a autorização "
           "antiga. Recarregue a página para continuar. Os botões desta página estão "
           "desligados.")
DENIED = ("Autorização recusada (código 403): esta página não é da partida atual do "
          "servidor. Recarregue a página. Nada foi feito.")
SCRIPT = (
    '(function(){"use strict";'
    'var doc=document,main=doc.getElementById("mesa"),pulse=doc.getElementById("pulso"),'
    'box=doc.getElementById("valor"),aim=doc.getElementById("alvo"),'
    'out=doc.getElementById("resposta"),'
    "key=doc.querySelector('meta[name=\"mesa-segredo\"]').content,"
    'mark=null,boot=null,last=0,frost=0,tick=0,turn=0,line="",busy=false,done=false,old=false;'
    'function lock(off){doc.querySelectorAll("button").forEach(function(b){b.disabled=off})}'
    'function expire(){old=true;lock(true);pulse.classList.remove("vivo");'
    'pulse.classList.add("vencido")}'
    "function beat(state){if(old)return;"
    f'if(state.formato!=={STATE_FORMAT})throw new Error("formato");'
    'var start=state.marca.slice(0,state.marca.lastIndexOf("."));if(boot===null)boot=start;'
    "if(start!==boot){expire();return}"
    "var spot=null;if(state.marca!==mark){var held=doc.activeElement;"
    'spot=held&&main.contains(held)?held.getAttribute("data-foco"):null;'
    "mark=state.marca;main.innerHTML=state.miolo}"
    'var hour=new Date().toLocaleTimeString("pt-BR");'
    'doc.querySelectorAll(".hora").forEach(function(e){e.textContent=hour});'
    'pulse.classList.remove("vivo");void pulse.offsetWidth;pulse.classList.add("vivo");'
    f"last=Date.now();lock(false);clearTimeout(frost);frost=setTimeout(lock,{DEAD_S * 1000},true);"
    "var back=spot&&doc.getElementById(spot);if(back)back.focus();"
    "if(done){done=false;busy=false}}"
    "function ask(){if(old)return;clearTimeout(tick);var mine=++turn;"
    'fetch("/estado",{cache:"no-store",signal:AbortSignal.timeout(2000)})'
    '.then(function(r){if(!r.ok)throw new Error("estado");return r.json()})'
    ".then(function(state){if(mine===turn)beat(state)})"
    f".catch(function(){{}}).then(function(){{if(mine===turn)tick=setTimeout(ask,{POLL_MS})}})}}"
    f"function send(text){{if(busy||old)return false;if(Date.now()-last>{DEAD_S * 1000})"
    '{lock(true);return false}busy=true;out.textContent="Pedido enviado: "+text;'
    'fetch("/acao",{method:"POST",cache:"no-store",'
    'headers:{"X-Mesa-Segredo":key,"X-Mesa-Marca":mark},body:text,'
    "signal:AbortSignal.timeout(8000)})"
    ".then(function(r){return r.text().then(function(t){if(r.status===403)expire();"
    f'out.textContent=r.status===200||r.status===503?t:r.status===403?"{DENIED}":'
    '"A página recusou o pedido (código "+r.status+"). Nada foi feito."})})'
    '.catch(function(){out.textContent='
    '"Sem resposta para o pedido. Confira no terminal antes de repetir."})'
    ".then(function(){done=true;ask()});return true}"
    'main.addEventListener("click",function(ev){'
    'var pick=ev.target.closest("button[data-junta]");if(pick){if(busy)return;'
    f'if(line.indexOf("montar ")!==0){{out.textContent="{UNPICKED}";return}}'
    'if(send(line+" "+pick.getAttribute("data-junta")))'
    f'{{line="";aim.textContent="{AIM}"}}return}}'
    'var b=ev.target.closest("button[data-acao]");if(!b)return;'
    'if(b.hasAttribute("data-alvo")){line=b.getAttribute("data-acao");'
    'aim.textContent=b.getAttribute("data-alvo");box.value="";'
    'if(line.indexOf("montar ")!==0)box.focus()}'
    'else send(b.getAttribute("data-acao"))});'
    'function apply(){var typed=box.value.trim();'
    'if(line&&typed&&send(line+" "+typed))box.value=""}'
    'doc.getElementById("aplicar").addEventListener("click",apply);'
    'box.addEventListener("keydown",function(ev){if(ev.key==="Enter")apply()});'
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
    "#pulso .vencida{visibility:hidden;background:#8a1c1c;color:#fff}"
    "#pulso.vencido .parada{visibility:hidden}#pulso.vencido .vencida{visibility:visible}"
    "main{opacity:.45}"
    ".congelado{margin:0 0 .8rem;padding:.5rem .9rem;font-weight:700;overflow:hidden}"
    "#entrada{position:sticky;bottom:0;z-index:2;display:flex;flex-wrap:wrap;gap:.5rem .8rem;"
    "align-items:center;margin:1rem 0 0;padding:.6rem .9rem;background:#fff;"
    "border:1px solid #b9c0c6;border-top:3px solid #1a1d21}"
    "#entrada label{font-weight:700}#valor{font:inherit;padding:.3rem .5rem;width:9rem}"
    "#resposta{flex-basis:100%;margin:0;white-space:pre-line;font-size:.87rem}"
    "button{font:inherit;font-weight:700;padding:.35rem .8rem;border:1px solid #1a1d21;"
    "border-radius:3px;background:#1a1d21;color:#fff;cursor:pointer}"
    "button:disabled{background:#dce0e3;color:#5e6670;border-color:#b9c0c6;cursor:not-allowed}"
    "button:focus-visible,summary:focus-visible,#valor:focus-visible"
    "{outline:3px solid #1f6feb;outline-offset:2px}"
    f"#pulso.vivo .viva{{animation:viva {DEAD_S}s steps(1,end) both}}"
    f"#pulso.vivo .parada{{animation:parada {DEAD_S}s steps(1,end) both}}"
    f"#pulso.vivo~main{{animation:velha {DEAD_S}s steps(1,end) both}}"
    f"#pulso.vivo~main .congelado{{animation:gelo {DEAD_S}s steps(1,end) both}}"
    "@keyframes viva{from{visibility:visible}to{visibility:hidden}}"
    "@keyframes parada{from{visibility:hidden}to{visibility:visible}}"
    "@keyframes velha{from{opacity:1}to{opacity:.45}}"
    "@keyframes gelo{from{visibility:hidden;max-height:0;margin:0;padding:0}"
    "to{visibility:visible;max-height:9rem;margin:0 0 .8rem;padding:.5rem .9rem}}"
)


def shell(title: str, notice: str, style: str, secret: str) -> tuple[str, str]:
    """Começo e fim do documento vivo; o miolo publicado entra entre os dois.

    O segredo da partida vai numa `meta`: fora do script, cujo resumo a política fixa.
    """
    hour = f'<span class="hora">{NEVER}</span>'
    head = "".join((
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">',
        f'<meta name="mesa-segredo" content="{escape(secret)}">',
        f"<title>{escape(title)}</title><style>{style}{STYLE}</style></head><body>",
        f'<p data-campo="aviso" class="aviso">{escape(notice)}</p>',
        f'<div id="pulso"><p class="viva">{ALIVE.format(hour)}</p>',
        f'<p class="parada" role="alert">{STOPPED.format(hour)}</p>',
        f'<p class="vencida" role="alert">{EXPIRED}</p></div><main id="mesa">'))
    entry = "".join((
        f'<div id="entrada"><label id="alvo" for="valor">{AIM}</label>',
        '<input id="valor" type="text" inputmode="decimal" autocomplete="off" maxlength="16">',
        '<button id="aplicar" type="button" disabled>Aplicar</button>',
        f'<p id="resposta" role="status">{QUIET}</p></div>'))
    return head, f"</main>{entry}<script>{SCRIPT}</script></body></html>\n"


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
        return f"{self._boot}.{self._frame()[0]}"

    def state(self) -> bytes:
        """O estado que a página busca: formato, marca e miolo."""
        serial, body = self._frame()
        return json.dumps({"formato": STATE_FORMAT, "marca": f"{self._boot}.{serial}",
                           "miolo": body}, ensure_ascii=False).encode("utf-8")
