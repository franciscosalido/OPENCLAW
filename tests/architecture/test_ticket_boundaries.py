"""Fronteiras de importação e ambiente da boleta D0."""
import ast
from pathlib import Path

import pytest

from backend.derivatives.oplab import routes
from backend.derivatives.ticket.models import Environment
from tests.architecture.derivatives_imports import local_targets

ROOT = Path(__file__).resolve().parents[2]
TICKET = "backend.derivatives.ticket"
MCP = "backend.derivatives.mcp"
FORBIDDEN = {
    "httpx", "requests", "socket", "urllib.request", "http.client", "aiohttp", "litellm",
    "openai", "anthropic", "mcp", "fastmcp", "backend.gateway", MCP,
    "backend.derivatives.oplab.transport", "backend.derivatives.oplab.client",
}


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    package = ".".join(path.parent.relative_to(ROOT).parts)
    tree = ast.parse(path.read_text())
    loaders = {"__import__", "import_module"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "importlib":
            loaders.update(a.asname or a.name for a in node.names if a.name == "import_module")
    for node in ast.walk(tree):
        names.update(local_targets(node, package))
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call):
            fn = node.func
            if not ((isinstance(fn, ast.Name) and fn.id in loaders)
                    or (isinstance(fn, ast.Attribute) and fn.attr == "import_module")):
                continue
            name = node.args[0] if node.args else next(
                (kw.value for kw in node.keywords if kw.arg == "name"), None)

            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                names.add(name.value)
    return names


def test_ticket_isolation_and_mcp_direction() -> None:
    """Inspeciona todos os módulos nas duas direções, incluindo imports relativos."""
    for package, forbidden in [(TICKET, FORBIDDEN), (MCP, {TICKET})]:
        for path in ROOT.joinpath(*package.split(".")).rglob("*.py"):
            for name in _imports(path):
                blocked = any(name == item or name.startswith(item + ".") for item in forbidden)
                assert not blocked, (path, name)


def test_only_simulated_environment_and_read_only_market_routes() -> None:
    """O contrato mantém D0 simulado e a fronteira de mercado em leitura."""
    assert {item.value for item in Environment} == {"SIMULATED"}
    assert routes.ALLOWED_METHOD == "GET" and routes.ALLOWED_HOST == "api.oplab.com.br"


def test_ticket_determinism_imports() -> None:
    """Impede dependências de tempo, sorteio e concorrência adicionais."""
    for path in ROOT.joinpath(*TICKET.split(".")).rglob("*.py"):
        banned = {"random", "secrets", "time", "asyncio", "threading"}
        if path.name == "sequencing.py":
            banned.remove("threading")
        assert not {n.split(".")[0] for n in _imports(path)} & banned, path


def test_ticket_has_no_wall_clock() -> None:
    """Identifica chamadas ao relógio por datetime, date ou aliases importados."""
    for path in ROOT.joinpath(*TICKET.split(".")).rglob("*.py"):
        tree = ast.parse(path.read_text())
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "datetime":
                aliases.update({a.asname or a.name: a.name for a in node.names})
            elif isinstance(node, ast.Import):
                aliases.update({a.asname or a.name: a.name for a in node.names})
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
            parts = ast.unparse(call.func).split(".")
            parts[0] = aliases.get(parts[0], parts[0])
            assert ".".join(parts).removeprefix("datetime.datetime.") not in (
                "now", "today", "utcnow") or len(parts) == 1, path
            assert ".".join(parts) not in {"datetime.now", "datetime.utcnow", "datetime.today",
                                           "date.today", "datetime.date.today"}, path


def test_only_gate_issues_or_constructs_decisions() -> None:
    """Impede importação da emissão e construção externa, inclusive por alias."""
    gate = TICKET + ".gate"
    for path in (ROOT / "backend").rglob("*.py"):
        if path == ROOT / "backend/derivatives/ticket/gate.py":
            continue
        tree = ast.parse(path.read_text())
        aliases = {}
        package = ".".join(path.parent.relative_to(ROOT).parts)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    aliases[a.asname or a.name] = a.name
            elif isinstance(node, ast.ImportFrom):
                from importlib.util import resolve_name
                module = resolve_name("." * node.level + (node.module or ""), package)
                for a in node.names:
                    aliases[a.asname or a.name] = module + "." + a.name
                    assert aliases[a.asname or a.name] not in {gate+".issue",gate+".*"}, path
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func)
                first, dot, rest = name.partition(".")
                target = aliases.get(first,first) + dot + rest
                assert target not in {gate+".issue",gate+".HumanDecision","HumanDecision"}, path


def test_trigger_only_notifies() -> None:
    """O gatilho não depende dos módulos operacionais e não chama execução ou reserva."""
    path=ROOT / "backend/derivatives/ticket/trigger.py"
    assert not _imports(path) & {TICKET+"."+n for n in
                                 ("gate","venue","paper_venue","sequencing","receipt")}
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
            assert node.func.attr not in {"submit","request_cancel","reserve"}


def test_engine_uses_protocol_and_never_drives_replay() -> None:
    """Restringe importações e impede o motor de avançar o replay ou a venue."""
    path = ROOT / "backend/derivatives/ticket/engine.py"
    allowed = {"gate": {"Action", "DecisionLedger", "DecisionRefusal", "HumanDecision"},
               "replay": {"ReplayEvent"}, "paper_venue": set()}
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        for name in allowed:
            module = TICKET + "." + name
            if module not in set(local_targets(node, TICKET)):
                continue
            assert isinstance(node, ast.ImportFrom) and node.module in (module, name), path
            assert {a.name for a in node.names} <= allowed[name], path
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr != "advance", path


def test_engine_only_accesses_its_own_private_attributes() -> None:
    """Estado privado de colaboradores só pode ser consultado pela interface pública."""
    tree = ast.parse((ROOT / "backend/derivatives/ticket/engine.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                continue
            assert isinstance(node.value, ast.Name) and node.value.id == "self", ast.unparse(node)


HUMAN_SCRIPTS = ("scripts/derivatives_ticket_replay.py", "scripts/derivatives_ticket_terminal.py")


@pytest.mark.parametrize("script", HUMAN_SCRIPTS)
def test_ticket_replay_script_imports_and_clock(script: str) -> None:
    """O humano, roteirizado ou ao teclado, usa só o domínio da boleta e o horário da fita."""
    path = ROOT / script
    tree = ast.parse(path.read_text())
    imports = _imports(path)
    for name in imports:
        assert not any(name == banned or name.startswith(banned + ".") for banned in FORBIDDEN)
        if name.startswith("backend."):
            assert name == "backend.derivatives" or name == TICKET or name.startswith(TICKET + ".")
    bindings = _script_bindings(tree)
    for target in bindings.values():
        if target.split(".")[0] == "backend":
            assert target == TICKET or target.startswith(TICKET + "."), target
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = _resolved(node.func, bindings)
            assert target not in {"datetime.datetime.now", "datetime.datetime.utcnow",
                                  "datetime.datetime.today", "datetime.date.today", "time.time"}


def _script_bindings(tree: ast.AST) -> dict[str, str]:
    bindings = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            bindings.update({a.asname or a.name: f"{node.module}.{a.name}" for a in node.names})
        elif isinstance(node, ast.Import):
            bindings.update({a.asname or a.name: a.name for a in node.names})
    return bindings


def _resolved(node: ast.AST, bindings: dict[str, str]) -> str:
    first, dot, rest = ast.unparse(node).partition(".")
    return bindings.get(first, first) + dot + rest


def test_script_gate_authority_is_exclusive() -> None:
    """Só o roteiro e o terminal importam o emissor de decisões no diretório scripts."""
    for path in (ROOT / "scripts").rglob("*.py"):
        if path in {ROOT / script for script in HUMAN_SCRIPTS}:
            continue
        names = _imports(path)
        assert TICKET + ".gate.issue" not in names and TICKET + ".gate.*" not in names, path
        tree = ast.parse(path.read_text())
        bindings = _script_bindings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "issue":
                assert _resolved(node, bindings) != TICKET + ".gate.issue", path


def test_terminal_script_only_issues_execute_and_cancel_decisions() -> None:
    """O que é digitado no terminal só vira decisão em dois pontos: confirmar a execução e
    cancelar uma ordem (L8, decisão de Francisco de 05/12/2026). Nenhuma outra ação.

    Antes de abrir, o processo reproduz os passos pedidos do roteiro com o emissor do
    roteiro (`_play`); essas decisões são do roteiro, não do teclado.
    """
    source = (ROOT / HUMAN_SCRIPTS[1]).read_text()
    tree = ast.parse(source)
    bindings = _script_bindings(tree)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and _resolved(node.func, bindings) == TICKET + ".gate.issue"]
    assert [ast.unparse(call.args[0]) for call in calls] == [
        "Action.EXECUTE", "Action.CANCEL_ORDER"]
    keywords = [sorted(keyword.arg or "" for keyword in call.keywords) for call in calls]
    shared = ["expires_at", "issued_at", "nonce", "ticket"]
    assert keywords == [sorted([*shared, "preview"]), sorted([*shared, "order_id"])]
    assert not any(isinstance(node, ast.Attribute) and node.attr in (
        "ARM", "DISARM", "DISCARD", "RESUME") for node in ast.walk(tree))
    names = [node.id for node in ast.walk(tree) if isinstance(node, ast.Name)]
    assert names.count("issue") == 2 and all(isinstance(call.func, ast.Name) for call in calls)
    assert "getattr" not in names and "gate" not in names and "__import__" not in names
    uses = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "Action"]
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    assert len(uses) == 2 and all(isinstance(parents[id(use)], ast.Attribute) for use in uses)
    assert not any(isinstance(node, ast.Name) and node.id == "Action"
                   and isinstance(node.ctx, ast.Store) for node in ast.walk(tree))
    defined = [node.name for node in ast.walk(tree)
               if isinstance(node, (ast.ClassDef, ast.FunctionDef))]
    imported = [alias.asname or alias.name for node in ast.walk(tree)
                if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names]
    assert "Action" not in defined and "issue" not in defined
    assert imported.count("Action") == 1 and imported.count("issue") == 1
    assert "_act" not in imported and "_act" not in source
    module = ast.parse((ROOT / "backend/derivatives/ticket/terminal.py").read_text())
    assert not any(isinstance(node, ast.Attribute) and node.attr in (
        "arm", "disarm", "discard", "resume", "pause", "reconcile", "open", "external")
        for node in ast.walk(module))
    cancels = [node for node in ast.walk(module) if isinstance(node, ast.Attribute)
               and node.attr == "cancel"]
    assert len(cancels) == 1
    assert not any(isinstance(node, ast.Name) and node.id in ("getattr", "__import__")
                   for node in ast.walk(module))


TERMINAL_FILES = (HUMAN_SCRIPTS[1], "backend/derivatives/ticket/terminal.py")
DYNAMIC_NAMES = frozenset({
    "importlib", "globals", "locals", "vars", "exec", "eval", "compile", "getattr", "setattr",
    "delattr", "__import__", "__builtins__", "builtins"})
DYNAMIC_ATTRS = frozenset({
    "modules", "__dict__", "__globals__", "__class__", "__builtins__", "model_copy",
    "model_validate", "model_validate_json", "model_validate_strings", "model_construct",
    "model_fields", "__fields__", "import_module"})
ENGINE_DECISIONS = frozenset({
    "confirm", "discard", "arm", "disarm", "cancel", "resume", "pause", "reconcile", "edit",
    "propose", "external"})


@pytest.mark.parametrize("path", TERMINAL_FILES)
def test_terminal_has_no_side_door_to_a_decision(path: str) -> None:
    """O terminal não monta decisão à mão nem alcança o emissor ou o motor por via dinâmica.

    `HumanDecision` só aparece como tipo; o módulo do emissor só entra pelo `import` direto,
    sem apelido; nada de `importlib`, `sys.modules`, `globals`, `vars`, `exec` e parecidos.
    No script, nenhum método de decisão do motor é chamado: tudo passa por `Terminal`.
    """
    tree = ast.parse((ROOT / path).read_text())
    nodes = list(ast.walk(tree))
    names = {node.id for node in nodes if isinstance(node, ast.Name)}
    attrs = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    assert not names & DYNAMIC_NAMES and not attrs & DYNAMIC_ATTRS
    modules = [alias.name for node in nodes if isinstance(node, ast.Import)
               for alias in node.names]
    modules += [node.module or "" for node in nodes if isinstance(node, ast.ImportFrom)]
    assert not any(name.split(".")[0] in ("importlib", "builtins") for name in modules)
    assert not any(isinstance(node, ast.Constant) and isinstance(node.value, str) and any(
        word in node.value for word in ("HumanDecision", "gate", "issue", "DISCARD"))
        and not isinstance(parent, ast.Expr)
        for parent in nodes for node in ast.iter_child_nodes(parent))
    script = path == HUMAN_SCRIPTS[1]
    gate = [node for node in nodes if isinstance(node, ast.ImportFrom)
            and node.module == TICKET + ".gate"]
    assert [[(alias.name, alias.asname) for alias in node.names] for node in gate] == [
        [("Action", None), ("HumanDecision", None), ("issue", None)] if script
        else [("DecisionRefusal", None), ("HumanDecision", None)]]
    assert not any(alias.name == "gate" or alias.name.endswith(".gate")
                   for node in nodes if isinstance(node, (ast.Import, ast.ImportFrom))
                   for alias in node.names)
    typed = [node.returns for node in nodes if isinstance(node, ast.FunctionDef)]
    typed += [node.value for node in nodes if isinstance(node, ast.TypeAlias)]
    as_type = {id(name) for root in typed if root is not None for name in ast.walk(root)}
    uses = [node for node in nodes if isinstance(node, ast.Name) and node.id == "HumanDecision"]
    assert len(uses) == 2 and all(id(use) in as_type for use in uses)
    if script:
        assert not attrs & ENGINE_DECISIONS
    else:
        assert attrs & ENGINE_DECISIONS == {"confirm", "edit", "cancel"}


def test_backend_never_imports_scripts() -> None:
    """Regra de camada: nenhum módulo de `backend/` importa de `scripts/`."""
    offenders = []
    for path in sorted((ROOT / "backend").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            if any(name == "scripts" or name.startswith("scripts.") for name in names):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_terminal_script_replays_only_the_script_it_read() -> None:
    """No terminal, `_play` é chamado uma vez, com o roteiro que `_read` devolveu do arquivo."""
    tree = ast.parse((ROOT / HUMAN_SCRIPTS[1]).read_text())
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    plays = [call for call in calls if isinstance(call.func, ast.Name) and call.func.id == "_play"]
    reads = [call for call in calls if isinstance(call.func, ast.Name) and call.func.id == "_read"]
    names = [node.id for node in ast.walk(tree) if isinstance(node, ast.Name)]
    assert len(plays) == 1 and len(reads) == 1 and names.count("_play") == 1
    assert names.count("_read") == 1
    assert [ast.unparse(arg) for arg in plays[0].args] == ["session", "script", "args.passos"]
    assert ast.unparse(reads[0].args[0]) == "args.roteiro" and len(reads[0].args) == 1
    stores = [node for node in ast.walk(tree) if isinstance(node, (ast.Assign, ast.AnnAssign))
              for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
              if any(isinstance(name, ast.Name) and name.id == "script"
                     for name in ast.walk(target))]
    assert len(stores) == 1 and stores[0].value is reads[0]
    assert not any(isinstance(node, (ast.NamedExpr, ast.For, ast.With, ast.arg))
                   and "script" in {name.id for name in ast.walk(node)
                                    if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)}
                   for node in ast.walk(tree))
    assert not any(isinstance(node, ast.arg) and node.arg == "script" for node in ast.walk(tree))
