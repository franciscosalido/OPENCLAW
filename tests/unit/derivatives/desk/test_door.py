"""Porta de entrada da Mesa: página fixa, sem nada de ninguém, com um só caminho, `/`."""
import ast
from html.parser import HTMLParser
from pathlib import Path

from backend.derivatives.desk import door as module
from backend.derivatives.desk.door import DOOR, ENTER, LEAVE, REASON, RELOAD, STYLE, TITLE

PAGE = (
    '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
    "<title>Mesa · porta de entrada</title><style>@</style></head><body>"
    '<h1>Mesa · porta de entrada</h1><p data-campo="motivo">Este pedido chegou por um link de '
    "outra página ou por um programa que dirige o navegador. A Mesa não abre para pedido que "
    'vem de fora: nada foi mostrado e nada foi feito.</p><p><a id="entrar" href="/">Abrir a '
    'Mesa</a></p><p data-campo="saida">Se não foi você quem pediu para abrir a Mesa, feche '
    'esta aba.</p><p data-campo="recarga" class="nota">Recarregar esta aba repete o pedido de '
    "fora e volta para cá. Use o botão acima ou digite o endereço na barra do navegador.</p>"
    "</body></html>\n"
)


class Seen(HTMLParser):
    """Guarda as marcações de abertura e os atributos, na ordem em que aparecem."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.pairs: list[tuple[str, str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Anota a marcação e cada atributo dela."""
        self.tags.append(tag)
        self.pairs.extend((tag, name, value) for name, value in attrs)


def test_dr1_the_door_is_one_fixed_page_with_these_exact_words() -> None:
    """O documento inteiro, palavra por palavra; cada frase aparece uma vez só."""
    text = DOOR.decode("utf-8")
    assert isinstance(DOOR, bytes) and text == PAGE.replace("@", STYLE)
    assert [text.count(part) for part in (REASON, ENTER, LEAVE, RELOAD, STYLE)] == [1] * 5
    assert text.count(TITLE) == 2 and len(DOOR) < 1500
    assert all(part and part == part.strip() for part in (TITLE, REASON, ENTER, LEAVE, RELOAD))


def test_dr2_the_only_way_out_of_the_door_is_the_root_of_this_same_server() -> None:
    """Um só link, para `/`; nenhum script, formulário, botão, moldura, imagem ou endereço."""
    seen = Seen()
    seen.feed(DOOR.decode("utf-8"))
    assert seen.tags == ["html", "head", "meta", "title", "style", "body", "h1", "p", "p", "a",
                         "p", "p"]
    assert seen.pairs == [
        ("html", "lang", "pt-BR"), ("meta", "charset", "utf-8"), ("p", "data-campo", "motivo"),
        ("a", "id", "entrar"), ("a", "href", "/"), ("p", "data-campo", "saida"),
        ("p", "data-campo", "recarga"), ("p", "class", "nota")]
    low = DOOR.decode("utf-8").lower()
    for word in ("<script", "<form", "<button", "<iframe", "<img", "<link", "<base", "<object",
                 "<embed", "<input", "http", "//", "url(", "@import", "javascript:", " on",
                 "mesa-segredo", "refresh", "{", "<!--"):
        assert word not in low.replace(STYLE.lower(), ""), word
    assert "url(" not in STYLE and "@" not in STYLE and "//" not in STYLE and "<" not in STYLE


def test_dr3_the_door_is_made_of_constants_and_takes_nothing_from_anywhere() -> None:
    """O módulo não importa, não define função nem classe e só chama `encode`."""
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    nodes = list(ast.walk(tree))
    assert not [node for node in nodes if isinstance(node, (
        ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
        ast.Lambda, ast.Subscript, ast.Global, ast.For, ast.While, ast.If, ast.With))]
    calls = [node.func for node in nodes if isinstance(node, ast.Call)]
    assert [func.attr for func in calls if isinstance(func, ast.Attribute)] == ["encode"]
    assert len(calls) == 1
    names = [target.id for node in tree.body if isinstance(node, ast.Assign)
             for target in node.targets if isinstance(target, ast.Name)]
    assert names == ["TITLE", "REASON", "ENTER", "LEAVE", "RELOAD", "STYLE", "DOOR"]
    assert len(tree.body) == 8 and isinstance(tree.body[0], ast.Expr)
