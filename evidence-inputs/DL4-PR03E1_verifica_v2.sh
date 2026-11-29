#!/usr/bin/env bash
# DL4-PR03E1, versão 2 (Adendo 1) — conferência do implementador. Rode na raiz do
# repositório, na cabeça que já tem o commit do Adendo 1.
# Uso:  bash DL4-PR03E1_verifica_v2.sh /caminho/para/DL4-PR03E1_ADENDO_1.patch
# Mudou da versão 1: SHA do patch do adendo; bloco H novo; variáveis de proxy removidas do
# ambiente dos testes (ALL_PROXY e all_proxy), por decisão registrada no Adendo 1, §4.
# Cada bloco imprime nome=codigo. Zero é passou. Qualquer outro valor: PARE no STOP nomeado.
# Variável RAPIDO=1 pula só o bloco D (suíte completa, cerca de 5 a 10 minutos).

PATCH="${1:?informe o caminho do patch}"
BASE=fb95fb07664c38ec2663f00ee69af7cdbaa3b898
SHA_PATCH=2bca70bfa2414ebacccf5cf6b5e54ed66b39df27b6be11c23d6fb03bacab0139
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
fora="$(git diff --name-only "$BASE" -- . | grep -v -e '^backend/derivatives/ticket/' \
  -e '^tests/unit/derivatives/ticket/' -e "^$SESSOES/bova_descoberta\." \
  -e '^docs/' | wc -l | tr -d ' ')"
[ "$fora" = 0 ]
marca B_nada_fora_do_escopo "$?"
producao="$(git diff --name-only "$BASE" -- backend | sort | tr '\n' ' ')"
esperado='backend/derivatives/ticket/digest.py backend/derivatives/ticket/engine.py backend/derivatives/ticket/models.py backend/derivatives/ticket/sequencing.py '
[ "$producao" = "$esperado" ]
marca B_quatro_arquivos_de_producao "$?"

# --- C. Testes da boleta: contagem exata --------------------------------- STOP-C
$PY -B -m pytest tests/unit/derivatives/ticket -q --timeout=120 -p no:cacheprovider \
  > "$SAIDA/boleta.log" 2>&1
marca C_boleta_rc "$?"
grep -c '^732 passed' "$SAIDA/boleta.log" > "$SAIDA/boleta.n"
[ "$(cat "$SAIDA/boleta.n")" = 1 ]
marca C_boleta_732 "$?"
novos="$($PY -B -m pytest tests/unit/derivatives/ticket --collect-only -q -p no:cacheprovider \
  2>/dev/null | grep -c -e 'test_sc[0-9]' -e 'G21' -e 'G22' -e 'test_b9_' -e 'bova_descoberta')"
[ "$novos" = 18 ]
marca C_dezoito_testes_novos "$?"

# --- D. Suíte completa: contagem exata ----------------------------------- STOP-D
if [ "${RAPIDO:-0}" = 1 ]; then
  printf 'D_suite=PULADO\n'
else
  $PY -B -m pytest tests/ -q --ignore=tests/integration --timeout=120 -p no:cacheprovider \
    > "$SAIDA/suite.log" 2>&1
  marca D_suite_rc "$?"
  grep -c '^11756 passed, 16 skipped' "$SAIDA/suite.log" > "$SAIDA/suite.n"
  [ "$(cat "$SAIDA/suite.n")" = 1 ]
  marca D_suite_11756 "$?"
fi

# --- E. Tipagem e arquitetura -------------------------------------------- STOP-E
$PY -m mypy backend/ --strict > "$SAIDA/mypy.log" 2>&1
marca E_mypy "$?"
$PY -m pyright backend/ > "$SAIDA/pyright.log" 2>&1
marca E_pyright "$?"
$PY -B -m pytest tests/architecture -q -p no:cacheprovider > "$SAIDA/arq.log" 2>&1
marca E_arquitetura "$?"

# --- F. Seis sessões antigas idênticas à base; a nova com os bytes do cartão  STOP-F
git worktree add -q --detach "$SAIDA/arvore_base" "$BASE"
marca F_arvore_da_base "$?"
mkdir "$SAIDA/base" "$SAIDA/cand"
for lado in base cand; do
  raiz="$PWD"; [ "$lado" = base ] && raiz="$SAIDA/arvore_base"
  for s in calmo leilao rapido bova_calmo bova_vencida bova_adverso; do
    ( cd "$raiz" && "$PYABS" scripts/derivatives_ticket_replay.py \
        --replay "$SESSOES/$s.replay.json" --roteiro "$SESSOES/$s.roteiro.json" \
        --out "$SAIDA/$lado/$s" > /dev/null 2>&1 )
  done
done
arquivos="$(find "$SAIDA/base" -type f | wc -l | tr -d ' ')"
[ "$arquivos" = 13 ]
marca F_treze_arquivos_na_base "$?"
iguais=0; diferentes=0
for f in $(cd "$SAIDA/base" && find . -type f | sort); do
  if cmp -s "$SAIDA/base/$f" "$SAIDA/cand/$f"; then iguais=$((iguais + 1));
  else diferentes=$((diferentes + 1)); fi
done
a_mais="$(cd "$SAIDA/cand" && find . -type f | wc -l | tr -d ' ')"
[ "$iguais" = 13 ] && [ "$diferentes" = 0 ] && [ "$a_mais" = 13 ]
marca F_treze_identicos_nenhum_a_mais "$?"
git worktree remove --force "$SAIDA/arvore_base"

$PY scripts/derivatives_ticket_replay.py --replay "$SESSOES/bova_descoberta.replay.json" \
  --roteiro "$SESSOES/bova_descoberta.roteiro.json" --out "$SAIDA/nova" > /dev/null 2>&1
marca F_sessao_nova_rc "$?"
ancora="$(grep -c '13894d37d56bbb0068f22db6b7aae402a53d778a7ff13cc5335480df4eeba8cf' \
  "$SAIDA/nova/resumo.json")"
[ "$ancora" = 1 ]
marca F_ancora_da_sessao_nova "$?"
declarada="$(grep -c 'untracked_sales' "$SAIDA/nova/recibo_T1.jsonl")"
[ "$declarada" = 1 ]
marca F_recibo_registra_a_declaracao "$?"
vazou="$(cat "$SAIDA"/cand/*/recibo_*.jsonl | grep -c 'untracked_sales')"
[ "$vazou" = 0 ]
marca F_recibos_antigos_sem_o_campo "$?"

# --- G. Tetos de linhas --------------------------------------------------- STOP-G
teto() { [ "$(wc -l < "$1" | tr -d ' ')" -le "$2" ]; marca "G_teto_$(basename "$1")" "$?"; }
teto backend/derivatives/ticket/models.py 245
teto backend/derivatives/ticket/digest.py 50
teto backend/derivatives/ticket/sequencing.py 505
teto backend/derivatives/ticket/engine.py 580

# --- H. Adendo 1: a correção do B-1 está na árvore e o patch não tem mais o que aplicar  STOP-H
linha="$(grep -c 'balance > 0 or sale.symbol in remaining:' backend/derivatives/ticket/sequencing.py)"
[ "$linha" = 1 ]
marca H_correcao_b1_presente "$?"
casos="$(grep -c -e 'holding("B", 1)' -e '("A", "T1", 10)' -e '("A", "T1", 4)), position())' \
  tests/unit/derivatives/ticket/test_sequencing.py)"
[ "$casos" -ge 3 ]
marca H_casos_novos_do_sc4 "$?"
git apply --reverse --check "$PATCH" 2>/dev/null
marca H_adendo_aplicado_por_inteiro "$?"

printf 'FALHAS=%s\nLOGS=%s\n' "$FALHAS" "$SAIDA"
exit "$FALHAS"
