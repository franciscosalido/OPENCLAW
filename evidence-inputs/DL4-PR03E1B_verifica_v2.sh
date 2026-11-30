#!/usr/bin/env bash
# DL4-PR03E1B, Adendo 1 — conferência do implementador (v2).
# Rode na raiz do repositório, sobre a cabeça 130e7a1, com o patch já
# aplicado (commits vermelho e verde feitos, ou árvore de trabalho com o patch).
# Uso:  bash DL4-PR03E1B_verifica_v2.sh /caminho/para/DL4-PR03E1B_ADENDO_1.patch
# Cada bloco imprime nome=codigo. Zero é passou. Qualquer outro valor: PARE no STOP nomeado.
# RAPIDO=1 pula só o bloco D (suíte completa). O script remove ALL_PROXY e all_proxy.

PATCH="${1:?informe o caminho do patch}"
BASE=18007fcebe93974e31bfc3fcb568caf21bf88ff9
SHA_PATCH=4bd1035849430bd791674e157fdb3cef5e6f1714afa118a7cd00946ed60fc080
CABECA=130e7a1
SESSOES=tests/fixtures/derivatives/synthetic/ticket/sessions
PY="${PY:-uv run python}"
PYABS="$($PY -c 'import sys; print(sys.executable)')"
SAIDA="$(mktemp -d)"
FALHAS=0
unset ALL_PROXY all_proxy

marca() { printf '%s=%s\n' "$1" "$2"; [ "$2" = 0 ] || FALHAS=$((FALHAS + 1)); }

# --- A. O patch é o do cartão -------------------------------------------- STOP-A
obtido="$(shasum -a 256 "$PATCH" 2>/dev/null | cut -c1-64)"
[ -n "$obtido" ] || obtido="$(sha256sum "$PATCH" | cut -c1-64)"
[ "$obtido" = "$SHA_PATCH" ]
marca A_patch_sha "$?"

# --- B. A base é a do cartão; fora do patch só muda documentação --------- STOP-B
git merge-base --is-ancestor "$BASE" HEAD
marca B_base_ancestral "$?"
git merge-base --is-ancestor "$CABECA" HEAD
marca B_cabeca_130e7a1_ancestral "$?"
fora="$(git diff --name-only "$BASE" -- . | grep -v -e '^backend/derivatives/ticket/' \
  -e '^tests/unit/derivatives/ticket/' -e '^docs/' | wc -l | tr -d ' ')"
[ "$fora" = 0 ]
marca B_nada_fora_do_escopo "$?"
producao="$(git diff --name-only "$BASE" -- backend | sort | tr '\n' ' ')"
esperado='backend/derivatives/ticket/sequencing.py '
[ "$producao" = "$esperado" ]
marca B_um_arquivo_de_producao "$?"

# --- C. Testes da boleta: contagem exata --------------------------------- STOP-C
$PY -B -m pytest tests/unit/derivatives/ticket -q --timeout=120 -p no:cacheprovider \
  > "$SAIDA/boleta.log" 2>&1
marca C_boleta_rc "$?"
grep -c '^735 passed' "$SAIDA/boleta.log" > "$SAIDA/boleta.n"
[ "$(cat "$SAIDA/boleta.n")" = 1 ]
marca C_boleta_735 "$?"
novos="$($PY -B -m pytest tests/unit/derivatives/ticket --collect-only -q -p no:cacheprovider \
  2>/dev/null | grep -c -e 'test_sc16_book_refuses_one_series_sold_covered_and_declared' \
  -e 'test_sc11_declared_and_covered_sale_of_one_series_exclude_each_other' \
  -e 'test_sc11_declared_sale_of_another_ticket')"
[ "$novos" = 2 ]
marca C_sc16_novo_sc11_trocado "$?"

# --- D. Suíte completa: contagem exata ----------------------------------- STOP-D
if [ "${RAPIDO:-0}" = 1 ]; then
  printf 'D_suite=PULADO\n'
else
  $PY -B -m pytest tests/ -q --ignore=tests/integration --timeout=120 -p no:cacheprovider \
    > "$SAIDA/suite.log" 2>&1
  marca D_suite_rc "$?"
  grep -c '^11759 passed, 16 skipped' "$SAIDA/suite.log" > "$SAIDA/suite.n"
  [ "$(cat "$SAIDA/suite.n")" = 1 ]
  marca D_suite_11759 "$?"
fi

# --- E. Tipagem e arquitetura -------------------------------------------- STOP-E
$PY -m mypy backend/ --strict > "$SAIDA/mypy.log" 2>&1
marca E_mypy "$?"
$PY -m pyright backend/ > "$SAIDA/pyright.log" 2>&1
marca E_pyright "$?"
$PY -B -m pytest tests/architecture -q -p no:cacheprovider > "$SAIDA/arq.log" 2>&1
marca E_arquitetura "$?"

# --- F. As sete sessões idênticas à base ---------------------------------- STOP-F
git worktree add -q --detach "$SAIDA/arvore_base" "$BASE"
marca F_arvore_da_base "$?"
mkdir "$SAIDA/base" "$SAIDA/cand"
for lado in base cand; do
  raiz="$PWD"; [ "$lado" = base ] && raiz="$SAIDA/arvore_base"
  for s in calmo leilao rapido bova_calmo bova_vencida bova_adverso bova_descoberta; do
    ( cd "$raiz" && "$PYABS" scripts/derivatives_ticket_replay.py \
        --replay "$SESSOES/$s.replay.json" --roteiro "$SESSOES/$s.roteiro.json" \
        --out "$SAIDA/$lado/$s" > /dev/null 2>&1 )
  done
done
arquivos="$(find "$SAIDA/base" -type f | wc -l | tr -d ' ')"
[ "$arquivos" = 15 ]
marca F_quinze_arquivos_na_base "$?"
iguais=0; diferentes=0
for f in $(cd "$SAIDA/base" && find . -type f | sort); do
  if cmp -s "$SAIDA/base/$f" "$SAIDA/cand/$f"; then iguais=$((iguais + 1));
  else diferentes=$((diferentes + 1)); fi
done
a_mais="$(cd "$SAIDA/cand" && find . -type f | wc -l | tr -d ' ')"
[ "$iguais" = 15 ] && [ "$diferentes" = 0 ] && [ "$a_mais" = 15 ]
marca F_quinze_identicos_nenhum_a_mais "$?"
git worktree remove --force "$SAIDA/arvore_base"

ancora="$(grep -c '13894d37d56bbb0068f22db6b7aae402a53d778a7ff13cc5335480df4eeba8cf' \
  "$SAIDA/cand/bova_descoberta/resumo.json")"
[ "$ancora" = 1 ]
marca F_ancora_da_bova_descoberta "$?"

# --- G. Tetos de linhas --------------------------------------------------- STOP-G
teto() { [ "$(wc -l < "$1" | tr -d ' ')" -le "$2" ]; marca "G_teto_$(basename "$1")" "$?"; }
teto backend/derivatives/ticket/sequencing.py 530

# --- H. As três regras estão na árvore ------------------------------------ STOP-H
n="$(grep -c -e 'paired = held < 0 and any(short == sale.symbol' \
  -e 'if declared & self._sold(account, False) or any(' \
  -e 'if (tracked | (sales.keys() - declared)) & self._sold(account, True):' backend/derivatives/ticket/sequencing.py)"
[ "$n" = 3 ]
marca H_tres_regras_presentes "$?"
git apply --reverse --check "$PATCH" 2>/dev/null
marca H_patch_aplicado_por_inteiro "$?"

printf 'FALHAS=%s\nLOGS=%s\n' "$FALHAS" "$SAIDA"
exit "$FALHAS"
