set -eu
export PYTHONDONTWRITEBYTECODE=1
out="$1"
inputs="$2"
mkdir -p "$out"
test "$(git rev-parse HEAD)" = 32c284bfc23567664b0ba8b30af61a305f972e74
test -z "$(git status --porcelain --untracked-files=normal)"
uname -sm > "$out/platform"
"$PY" -c 'import sys, pydantic; print(sys.version, pydantic.__version__); assert pydantic.__version__=="2.14.4"' > "$out/runtime"
rc=0
bash "$inputs/DL4-PR03E1_verifica_v2.sh" "$inputs/DL4-PR03E1_ADENDO_1.patch" > "$out/verifica.txt" 2>&1 || rc=$?
cat "$out/verifica.txt"
logs=$(sed -n 's/^LOGS=//p' "$out/verifica.txt")
if [ -d "$logs" ]; then cp -R "$logs" "$out/logs"; fi
test "$rc" = 0
"$PY" - "$out/logs" <<'PY'
from pathlib import Path
import json, sys, hashlib
logs=Path(sys.argv[1])
def anchors(side):
    return {(p.parent.name, key): ticket["recibo_hash"] for p in (logs/side).glob("*/resumo.json") for key, ticket in json.loads(p.read_bytes())["boletas"].items()}
base,cand=anchors("base"),anchors("cand")
assert base==cand and len(base)==7
summary=json.loads((logs/"nova/resumo.json").read_bytes())
ticket=summary["boletas"]["T1"]
assert summary["recusas"]==[] and ticket["recibo_eventos"]==6
files=lambda side:{str(p.relative_to(logs/side)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (logs/side).rglob("*") if p.is_file()}
before,after=files("base"),files("cand")
assert before==after and len(before)==13
(logs/"replays.json").write_text(json.dumps(dict(base=before,candidato=after,ancoras={"/".join(k):v for k,v in sorted(base.items())},nova=ticket),indent=2,ensure_ascii=False))
PY
