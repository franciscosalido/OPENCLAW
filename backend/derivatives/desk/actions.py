"""Ações da Mesa D0 pela página: cada botão pede uma linha da gramática do terminal.

Só lê a visão. Não decide nem valida: quem faz isso é o terminal, na fila de quem o abriu.
"""
from html import escape

from backend.derivatives.format_pt import ABSENT, num
from backend.derivatives.ticket.screen import (
    brl, clock, guard_text, status_text, verification_text,
)
from backend.derivatives.ticket.view import Advance, Nature, TicketView

SHORT = 12
OPEN = ("LIVE", "PARTIAL")
NET = {Nature.DEBIT: "Paga no máximo ", Nature.CREDIT: "Recebe no mínimo ",
       Nature.ZERO: "Líquido zero: "}
PICK = "clique num bid (vende) ou num ask (compra) da cadeia."
NOTE = ("Cada botão pede uma linha ao terminal, que decide. O que o terminal responder "
        "aparece em «Resposta», no pé da página.")
ACTIONS_STYLE = (
    ".acoes{margin:1.2rem 0 0;padding:.8rem 1rem;background:#fff;border:1px solid #b9c0c6}"
    ".acoes p{margin:.3rem 0 .7rem}.botoes{display:flex;flex-wrap:wrap;gap:.5rem}"
    "#revisao{margin:.9rem 0 0;padding:.6rem .8rem;border:2px solid #1a1d21}"
    "#revisao summary{font-weight:700;cursor:pointer}"
    "#revisao ul{margin:.6rem 0;padding:0 0 0 1.1rem}"
    "#revisao dl{display:grid;grid-template-columns:auto 1fr;gap:.2rem 1rem;margin:0 0 .8rem}"
    "#revisao dt{color:#5e6670}#revisao dd{margin:0;font-weight:600}"
)


def _button(ident: str, line: str, text: str, target: str = "", focus: str = "") -> str:
    aim = f' data-alvo="{escape(target)}"' if target else ""
    return (f'<button type="button" id="{escape(ident)}" data-foco="{escape(focus or ident)}" '
            f'data-acao="{escape(line)}"{aim} disabled>{escape(text)}</button>')


def _item(field: str, label: str, text: str, classes: str = "") -> str:
    mark = f' class="{classes}"' if classes else ""
    return f'<dt>{escape(label)}</dt><dd data-campo="revisao.{field}"{mark}>{escape(text)}</dd>'


def _risk(view: TicketView) -> str:
    risk, bought = view.risco, any(leg.lado == "BUY" for leg in view.pernas)
    first = _item("risco.exposicao_montagem", "Desembolso se só a compra executar",
                  brl(risk.exposicao_montagem) if bought else "não há compra nesta boleta")
    if risk.vencimento is None:
        return first + _item("risco.vencimento", "Resultado no vencimento",
                             f"indisponível: {risk.vencimento_indisponivel}", "cautela")
    worst = risk.vencimento.pior_resultado
    text = brl(worst) if worst is not None else (
        "perda ilimitada" if risk.vencimento.perda_ilimitada else ABSENT)
    return first + _item("risco.vencimento.pior_resultado", "Pior resultado no vencimento",
                         text, "cautela" if text == "perda ilimitada" else "")


def review(view: TicketView) -> str:
    """Painel de revisão em dois passos: só ele tem o botão de confirmar, e só se o motor deixa."""
    short, (status, tone) = view.resumo[:SHORT], status_text(view)
    legs = "".join(
        f'<li data-campo="revisao.pernas.{n}">'
        + escape(f"{leg.lado_rotulo} {leg.quantidade} {leg.serie} a {num(leg.preco_limite)} · "
                 f"guarda da perna: {guard_text(leg.guarda)}"
                 + (" · sem cobertura rastreada" if leg.sem_cobertura_rastreada else ""))
        + "</li>" for n, leg in enumerate(view.pernas))
    warning = verification_text(view)
    can = view.avanco.situacao is Advance.CAN_CONFIRM
    last = (_button("confirmar", f"confirmar {view.versao} {short}",
                    f"Confirmar versão {view.versao} (resumo {short})", focus="revisar")
            if can else '<p data-campo="revisao.sem_botao" class="alerta">Não há o que confirmar '
            f"agora: {escape(status)}.</p>")
    return "".join((
        f'<details id="revisao"><summary id="revisar" data-foco="revisar">Revisar a versão '
        f"{view.versao} antes de confirmar</summary><ul>{legs}</ul><dl>",
        _item("versao", "Versão", str(view.versao)), _item("resumo", "Resumo da versão", short),
        _item("custo.liquido_assinado", "Líquido",
              NET[view.custo.natureza] + brl(view.custo.liquido_assinado.copy_abs())),
        _item("custo.bruto_teto", "Teto bruto", brl(view.custo.bruto_teto)),
        _item("prazo_envio", "Prazo de envio", clock(view.prazo_envio)),
        _item("validade_ordens", "Validade das ordens", clock(view.validade_ordens)),
        _risk(view),
        _item("mercado", "Mercado para esta boleta", guard_text(view.mercado),
              {"OK": "", "CAUTION": "cautela", "BLOCKED": "alerta"}[view.mercado.nivel]),
        _item("verificacao", "Verificação", warning, "cautela") if warning else "",
        _item("avanco", "Pode confirmar agora?", status, tone.removeprefix("avanco").strip()),
        "</dl>", last, "</details>"))


def drafting(view: TicketView) -> bool:
    """A boleta ainda é proposta: dá para alterar, montar e revisar."""
    return view.avanco.situacao is not Advance.NOT_APPLICABLE


def actions(view: TicketView) -> str:
    """Painel de ações da boleta: alterar, montar, cancelar ordem, avançar a fita e revisar."""
    edits = "".join(
        _button(f"montar-{n}", f"montar {leg.serie}", f"Trocar {leg.serie} pela cadeia",
                f"Perna {leg.serie}: {PICK}") for n, leg in enumerate(view.pernas)
    ) + "".join(
        _button(f"{word}-{n}", f"alterar {leg.serie} {word}", f"Alterar {label} de {leg.serie}",
                f"Novo valor: {label} de {leg.serie}")
        for n, leg in enumerate(view.pernas)
        for word, label in (("preco", "preço-limite"), ("quantidade", "quantidade"))
    ) + _button("limite", "alterar limite", "Alterar limite líquido",
                "Novo valor: limite líquido da boleta")
    cancels = "".join(
        _button(f"cancelar-{n}", f"cancelar {order.ordem}", f"Cancelar a ordem {order.ordem}")
        for n, order in enumerate(view.ordens) if order.estado in OPEN)
    return "".join((
        '<div class="acoes"><h2>Ações desta página</h2>',
        f'<p class="nota">{escape(NOTE)}</p><div class="botoes">',
        edits if drafting(view) else "", cancels,
        _button("avancar", "avancar", "Avançar a fita um evento"), "</div>",
        review(view) if drafting(view) else "", "</div>"))
