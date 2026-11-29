set -eu
export PYTHONDONTWRITEBYTECODE=1
out="$1"
inputs="$2"
mkdir -p "$out"
test "$(git rev-parse HEAD)" = "$(cat "$inputs/head")"
test -z "$(git status --porcelain)"
printf '%s\n' '95cb9b56206d63e99debc17a8e042675c8dada91058f9bf75f2e055b913a5c00  DL4-PR03E1B_verifica.sh' '1677954b833453d3da1917fe42d25e145a7a7c7e9c77d79c12d58c195a6d6963  DL4-PR03E1B_PROTOTIPO.patch' | (cd "$inputs" && shasum -a 256 -c -)
uname -sm > "$out/platform"
"$PY" -c 'import sys,pydantic; print(sys.version,pydantic.__version__); assert pydantic.__version__=="2.14.4"' > "$out/runtime"
rc=0
unset ALL_PROXY all_proxy
bash "$inputs/DL4-PR03E1B_verifica.sh" "$inputs/DL4-PR03E1B_PROTOTIPO.patch" > "$out/verifica.txt" 2>&1 || rc=$?
cat "$out/verifica.txt"
logs=$(sed -n 's/^LOGS=//p' "$out/verifica.txt")
if test -d "$logs"; then cp -R "$logs" "$out/logs"; fi
test "$rc" = 0
