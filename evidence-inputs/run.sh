set -eu
export PYTHONDONTWRITEBYTECODE=1
out="$1"
inputs="$2"
mkdir -p "$out"
target=$(cat "$inputs/head")
git diff --exit-code HEAD "$target" -- Dockerfile.openclaw-sandbox pyproject.toml uv.lock
test -z "$(git status --porcelain)"
git checkout --quiet --detach "$target"
test "$(git rev-parse HEAD)" = "$(cat "$inputs/head")"
test -z "$(git status --porcelain)"
printf '%s\n' 'bea5020a13b4ee221c183d0a713ad6bbba92d8f4a9d28ca19c3f3f7f007d2884  DL4-PR03E1B_verifica_v2.sh' '4bd1035849430bd791674e157fdb3cef5e6f1714afa118a7cd00946ed60fc080  DL4-PR03E1B_ADENDO_1.patch' | (cd "$inputs" && shasum -a 256 -c -)
uname -sm > "$out/platform"
"$PY" -c 'import sys,pydantic; print(sys.version,pydantic.__version__); assert pydantic.__version__=="2.14.4"' > "$out/runtime"
rc=0
unset ALL_PROXY all_proxy
bash "$inputs/DL4-PR03E1B_verifica_v2.sh" "$inputs/DL4-PR03E1B_ADENDO_1.patch" > "$out/verifica.txt" 2>&1 || rc=$?
cat "$out/verifica.txt"
logs=$(sed -n 's/^LOGS=//p' "$out/verifica.txt")
if test -d "$logs"; then cp -R "$logs" "$out/logs"; fi
test "$rc" = 0
