# DL4-PR03E2 — Adendo 1: o aviso decidido pelas marcas (B-1) e o reforço do S18 (L-5)

**Data:** 03/12/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `073899a` (DL4-PR03E2 integrado, PR #210), ou a `main` seguinte se a
diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. Entra antes do DL4-PR04.

> **Liberado para o implementador.** Cabe na pré-autorização de Francisco de 25/11/2026:
> restaura uma regra já declarada (§3.2, item 2, do cartão) e fortalece teste.

**Origem:** `RELATORIO_REVISOR_DL4-PR03E2_9c59ccd.md`: B-1 e L-5. As notas N-7, N-8 e N-9
ficam decididas no §6, sem código neste PR.

## Anexos (conferidos pelo planejador no local, antes de liberar)

No Mac: `~/projetos/OPENCLAW/reports/fase04/DL4-PR03E2/planejador/adendo1/`.

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E2_ADENDO_1.patch` | `4906d6017eb984a18a547047c1ab9743a7781da2133dd9b87d29797b3be43cfc` |
| `DL4-PR03E2_AD1_verifica.sh` | `51bbae02b0e79785809c172b5a206256e295b74a17c70e673a5fcd8a6a18f310` |
| `DL4_PR03E2_AD1_mutantes.py` | `3d4ba11446780724c3574552775a2539a0f95d5f32a51a44239f8e749517ab23` |

O `.py` não entra no Git.

## 1. O defeito (B-1)

A tela decide se mostra o aviso de verificação pelo **texto** das séries declaradas
juntadas. Numa visão válida feita à mão, com a série da perna declarada vazia, o texto fica
vazio: a perna sai marcada e o aviso some. O motor não produz essa visão (a série exige ao
menos um caractere), mas o cartão diz «se alguma perna é declarada, um parágrafo», e a
tela não cumpre.

O erro é do protótipo do planejador; o implementador o seguiu.

## 2. O que muda

**Produção:** uma linha em `backend/derivatives/ticket/screen.py` (+1 −1; segue com 275
linhas, teto 280). O aviso passa a ser decidido pelas marcas:

```python
check = "" if not any(leg.sem_cobertura_rastreada for leg in view.pernas) else _tag(
```

**Teste:** só o S18 (`test_s18_declared_sale_is_said_on_the_leg_and_in_the_verdict`, em
`test_screen.py`). Nenhum outro teste, auxiliar ou constante muda. Nenhum teste novo.

| Acréscimo no S18 | Origem |
|---|---|
| visão da `bova_descoberta` com a série da perna vazia: a marca **e** o aviso aparecem; o aviso começa por «Cuidado: venda sem cobertura rastreada de . O QUIMERA» | B-1 (REV-E1) |
| o aviso vem depois de `veredito.pernas`, que vem depois do avanço, dentro do bloco | L-5 |
| a boleta mista passa a declarar D e C, com D antes de C nas pernas: o aviso diz «de D, C» | L-5 |
| o rótulo «Desembolso se só a compra executar» está na página | L-5 (M106) |
| as regras de estilo `.sem` (com a largura máxima) e `.verificacao` estão na página | L-5 (M104) |

**Não muda:** a visão, o esquema, o gabarito, as quatro telas (mesmos bytes do cartão), o
motor, `current_state.md`.

## 3. Evidência do planejador

`073899a`, Linux x86_64 nativo, Python 3.12.3.

- **`verifica.sh` rodado inteiro**, suíte completa incluída, com `ALL_PROXY` definido: 22
  blocos em zero.
- **Portão:** **11.761 aprovados, 16 pulados**, código 0 (igual à base). Boleta: 737.
- `mypy --strict` limpo em 185 arquivos; `pyright` 0 erros; arquitetura limpa.
- **Sete sessões:** os 15 arquivos idênticos à base.
- **Quatro telas:** os mesmos SHA-256 do §5 do cartão.
- **Vermelho** (S18 novo e a produção de `073899a`): **1 falha, 736 passam**, sem erro de
  coleta. Falha na asserção do aviso com a série vazia.
- **Mutantes:** 7 novos, 7 derrubados, todos pelo S18. Os 42 do cartão, reaplicados nesta
  árvore: 42 derrubados.

| # | Mutante |
|---|---|
| 70 | B-1: aviso decidido pelo texto das séries |
| 71 | aviso só quando todas as pernas são declaradas |
| 72 | séries do aviso em ordem alfabética, não na das pernas |
| 73 | aviso antes das guardas das pernas |
| 74 | marca da perna sem largura máxima (M104 do revisor) |
| 75 | rótulo do desembolso trocado (M106 do revisor) |
| 76 | aviso sem o estilo próprio |

**Não conferido:** Mac arm64; `tests/integration`; a REV-E1 do revisor (não tenho o
arquivo; a entrada veio do relatório).

## 4. Critérios de parada

Pare e relate se:

- a `main` diferir de `073899a` fora de `docs/04_MEM/current_state.md`;
- algum anexo não estiver no local combinado ou o SHA-256 não bater;
- algum bloco do `verifica.sh` sair diferente de zero;
- mudar teste fora do S18, ou outro arquivo de produção;
- `tests/integration` falhar em algum teste que não falha na base, medida no mesmo
  ambiente e comparada pelos IDs.

**Ambiente:** portão sem `ALL_PROXY` e `all_proxy`. Portão Linux em Linux nativo ou imagem
`arm64`. **Este adendo não tem critério de navegador:** nenhum pixel muda.

## 5. Entrega

1. PR em rascunho aberto antes do primeiro commit.
2. **Commit vermelho:** `test_screen.py`. Confira 1 e 736.
3. **Commit verde:** `screen.py`.
4. `bash DL4-PR03E2_AD1_verifica.sh <patch>` no Mac arm64 em clone limpo e em Linux
   nativo. Saída inteira na descrição do PR.
5. `python -B DL4_PR03E2_AD1_mutantes.py` em cópia: 7 de 7.
6. Copie este adendo para `docs/specs/derivatives/fase4/DL4-PR03E2_ADENDO_1.md`.

## 6. Decisões do planejador sobre as notas (Francisco pode vetar)

| Nota | Decisão | Por quê |
|---|---|---|
| **N-8** (rótulos se cobrem no strangle; rótulo sai do desenho com strikes muito afastados) | **Não corrigir agora.** A regra do T3 será refeita no primeiro cartão que puser na tela uma estrutura além da trava e da venda declarada. A regra nova: deslocar só quando o rótulo cruzaria a linha, nunca na direção de outro rótulo, e nunca para fora do desenho | o blueprint limita a tela da Fase 4 à trava de duas pernas. O strangle não está em nenhuma sessão nem no gabarito. Os dois rótulos que se cobrem têm o mesmo valor, e o pior resultado está por extenso no Risco |
| **N-7**, fonte | O critério de largura passa a ser **propriedade**: «em 1.280 px a coluna "Guarda da perna" aparece sem rolar, nas quatro fotos do gabarito». Número exato só com o ambiente dito (Chromium com a pilha `system-ui` resolvida para Inter) | foi o número exato que parou o implementador, sem defeito no código |
| **N-7**, boleta grande | **Aceito como está.** Com 1.000 contratos a prêmio de dois dígitos, ou 10.000 a cerca de 1,00, a guarda fica cortada em 1.280 px e a tabela rola dentro da própria caixa | não é regressão (a base pedia 1.422 px) e nada some; as boletas do Lab nesta fase são as do gabarito |
| **N-9** (a visão aceita marca numa perna de compra) | **Sem validador agora.** Entra junto com o validador da curva de `ExpiryView`, que já é pendência | o motor impede; um validador só para isso seria meia medida |

**Regra de redação, daqui em diante:** critério que depende do ambiente (navegador, fonte,
serviços) é escrito como propriedade, com o ambiente de referência dito. Número exato só
para o que o código determina sozinho (bytes, contagens, SHA).

## 7. Depois deste adendo

**DL4-PR04.** Antes dele, Francisco responde a L2: a confirmação é por terminal ou por
página.

Entram nas pendências: a regra do T3 para estruturas além da trava (N-8); a largura com
boletas grandes (N-7); validador de perna declarada na visão (N-9), junto com o da curva.
