"""Porta de entrada da Mesa D0: a página fixa que recebe quem pede o documento de fora.

Só constantes: não importa nada, não conhece o quadro, o segredo nem o pedido. O único
caminho que ela oferece é `/`, pedido pela própria pessoa, da própria origem.
"""
TITLE = "Mesa · porta de entrada"
REASON = ("Este pedido chegou por um link de outra página ou por um programa que dirige o "
          "navegador. A Mesa não abre para pedido que vem de fora: nada foi mostrado e nada "
          "foi feito.")
ENTER = "Abrir a Mesa"
LEAVE = "Se não foi você quem pediu para abrir a Mesa, feche esta aba."
RELOAD = ("Recarregar esta aba repete o pedido de fora e volta para cá. Use o botão acima "
          "ou digite o endereço na barra do navegador.")
STYLE = ("body{font-family:system-ui,sans-serif;max-width:38rem;margin:3rem auto;"
         "padding:0 1rem;color:#1a1d21;line-height:1.45}h1{font-size:1.3rem}"
         "a{display:inline-block;font-weight:700;padding:.5rem 1.1rem;border-radius:3px;"
         "background:#1a1d21;color:#fff;text-decoration:none}"
         "a:focus-visible{outline:3px solid #1f6feb;outline-offset:2px}"
         ".nota{font-size:.87rem;color:#5e6670}")
DOOR = (
    '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
    f"<title>{TITLE}</title><style>{STYLE}</style></head><body>"
    f'<h1>{TITLE}</h1><p data-campo="motivo">{REASON}</p>'
    f'<p><a id="entrar" href="/">{ENTER}</a></p><p data-campo="saida">{LEAVE}</p>'
    f'<p data-campo="recarga" class="nota">{RELOAD}</p></body></html>\n'
).encode("utf-8")
