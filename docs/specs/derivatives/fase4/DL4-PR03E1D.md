# DL4-PR03E1D — Supercartão: série de par não pode ser declarada (D-4) e L-2

**Data:** 03/12/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `531b57e` (DL4-PR03E1C integrado, PR #208), ou a `main` seguinte se a
diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. Entra antes do DL4-PR03E2.

> **D-4 decidida por Francisco em 03/12/2026: opção (a).** Cartão liberado para o
> implementador.

**Origem:** `RELATORIO_REVISOR_DL4-PR03E1C_caa4dc0.md`: D-4, L-2, N-1, N-3 e a cobrança do §6.
**Autoridade:** ADR-0024, Adendo 2, A2.3 («uma perna é de um tipo só»).

## Anexos (conferidos pelo planejador antes de liberar)

Local combinado, no Mac: `~/projetos/OPENCLAW/reports/fase04/DL4-PR03E1D/planejador/`.

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1D_PROTOTIPO.patch` | `1b00b4a4da0076bbdbc5f6e94e59640e89cc4af501c56f94baf0f54dd8c43467` |
| `DL4-PR03E1D_verifica.sh` | `292f18f628c6d89d37d50b8094c1d00bd52d31c2a4aab6b202c05588c86d0be3` |
| `DL4_PR03E1D_probe_d4.py` | `20e822b3f2ee823f2cc8b53687ce6377c03c01e4bb58c21509ea474fa6f11cc9` |
| `DL4_PR03E1D_probe_equiv.py` | `81162310415868c5a3235705c76723791f3885f0b26211dc8f5eb5a48cc4cf39` |
| `DL4_PR03E1D_probe_next.py` | `c4da85590ab4ba1af0eaa3b788efb7d81d81b8f545411242d8227c6464fb91e1` |

As três sondas são leitura: rodam da raiz do repositório, com `python -B <arquivo>`, e não
entram no Git.

## 0. Especificação

### 0.1 Objetivo, em uma frase verificável

A venda declarada de uma série que aparece em **qualquer par da foto**, em qualquer das
pontas, é recusada no plano; e nenhuma venda declarada aceita e executada invalida a foto
seguinte.

### 0.2 Critérios de sucesso (todos medidos; ver §5)

1. Sonda `probe_d4`: de 390 vendas declaradas que travam a foto seguinte para **zero**.
2. Portão: **11.758 aprovados, 16 pulados** (11.759 da base menos 1).
3. Boleta: **734** (735 menos o SC16).
4. As sete sessões: os 15 arquivos de saída idênticos à base.
5. Vermelho: **2 falham (SC4 e SC11), 732 passam**.
6. Mutantes: 52 derrubados, 1 equivalente com argumento completo, 13 extintos com o código
   que saiu (§6).
7. Produção: um arquivo, `sequencing.py`, +11 −14, de 522 para **519 linhas** (teto 530).

### 0.3 O que acontece hoje (reproduzido em `531b57e`)

Foto A 0, B 0, par (A, B). Declarar a venda de 10 B é aceito (o SC3 exige). Depois da
execução, a foto seguinte (B −10, par (A, B)) recusa qualquer plano da conta com «proteção
inicial insuficiente».

A sonda enumera 8.000 fotos de três séries (saldos −10, −4, 0, 4, 10; todos os conjuntos de
pares). São 716 fotos válidas e 2.520 vendas declaradas aceitas e executadas, no todo ou em
parte. **390 travam a foto seguinte, todas pela ponta vendida de par com saldo zero.**

### 0.4 O que este cartão entrega

1. **A regra (D-4):** série que aparece em par da foto não pode ser declarada.
2. **Retirada do código que a regra torna inalcançável** (§3.2), com prova de equivalência.
3. **L-2:** as três configurações do revisor (REV-C1 a REV-C3) e as dimensões espelhadas
   para a ponta vendida, no SC4.
4. A L-1 (filtro de conta) muda de teste: do SC16, que sai, para o SC14.

### 0.5 Diferença para o que o revisor mediu

O relatório diz que os 7 testes «mudam para a foto nua». Cinco mudam assim (SC3, SC6, SC8,
SC12, SC13). **O SC11 e o SC16 não podem:** eles provam a convivência entre venda coberta e
venda declarada da mesma série, e a venda coberta só existe em série de par. Com a regra
nova, as duas nunca são planejáveis na mesma foto, e o livro só aceita uma foto por conta.
A regra do Adendo 1 do E1B no livro vira código morto. Este cartão a retira (§3.2).

### 0.6 Não-objetivos

| Fora | Onde fica |
|---|---|
| Representar a dívida declarada na foto (opção (c) do revisor) | não recomendado: mexe em `Position`, no validador e no esquema |
| Foto com vendida de **duas proteções** que fica inválida depois de qualquer execução (§5, nota N-4) | anterior a tudo isto, é da borboleta; pendências |
| `reserve` e `confirm_buy` sem `admit` | pendências |
| Visão, tela, aviso de verificação | DL4-PR03E2 |

Não muda: `models.py`, `digest.py`, `engine.py`, `guards.py`, `view.py`, `screen.py`,
`receipt.py`, esquemas, fixtures, gabarito, `current_state.md`. Nenhuma dependência nova.

## 2. Arquivos e tetos

| Arquivo | O que muda | Linhas (teto) |
|---|---|---|
| `backend/derivatives/ticket/sequencing.py` | regra no plano; livro volta à forma do E1B | 519 (530) |
| `tests/unit/derivatives/ticket/test_sequencing.py` | auxiliar `bare`; SC3, SC4, SC6, SC14; sai o SC16 | — |
| `tests/unit/derivatives/ticket/test_engine.py` | auxiliar `untracked`; SC9; SC11 trocado | — |
| `docs/specs/derivatives/fase4/DL4-PR03E1D.md` | cópia deste cartão | — |

## 3. Regra

### 3.1 No plano

A venda declarada da série S é recusada, com «venda declarada tem cobertura rastreada»,
quando:

1. o saldo de S na foto é positivo; ou
2. S foi comprada nesta boleta ou veio por autorização de cobertura; ou
3. S é ponta comprada de algum par da foto; ou
4. S é ponta vendida de algum par da foto (novo).

Os casos 3 e 4 valem com qualquer saldo, qualquer número de pares e com ou sem autorização
na boleta.

**Consequência para o uso:** venda declarada só existe para série que não participa de
nenhum par da foto. Série de par é série de estrutura.

### 3.2 O que sai, por ficar inalcançável

| Sai | Por quê |
|---|---|
| a condição «o plano tem proteção para ela» (`candidates`) | proteção só nasce de par; a série já é recusada pelos casos 3 e 4 |
| a guarda `paired` (D-2 do E1B) | é um caso particular do caso 4 |
| no livro, venda coberta × venda declarada (Adendo 1 do E1B) | venda coberta exige série de par ou saldo positivo; declarada exige o contrário; uma foto por conta |

O livro volta à forma do cartão E1B: `_declared(account)` e as duas recusas entre **compra**
e venda declarada da mesma série, que continuam alcançáveis (a compra não precisa de par).

**Prova de equivalência** (`probe_equiv`): com a regra nova aplicada, o código com e sem
essas três partes dá a mesma assinatura em 716 fotos, 5.712 planos aceitos e 210.864
admissões no livro (dois planos por vez, em quatro estados da primeira boleta), textos de
recusa incluídos: `da730f166bd8349b` nas duas variantes.

## 4. Cenários

Lista extraída por comparação função a função entre `531b57e` e o protótipo.

| Item | O que acontece |
|---|---|
| auxiliar `bare` (`test_sequencing`) | novo: foto com A e B zeradas, sem par |
| auxiliar `untracked` (`test_engine`) | a foto padrão passa a ser `bare()` |
| SC3, SC4, SC6, SC14 (`test_sequencing`) | mudam |
| SC9 (`test_engine`) | muda uma chamada |
| SC11 (`test_engine`) | sai `…_declared_and_covered_sale_of_one_series_exclude_each_other`; entra `…_declared_sale_of_a_paired_series_never_reaches_the_preview` |
| SC16 (`test_sequencing`) | sai |

O SC8, o SC12 e o SC13 não mudam de texto: passam a rodar na foto nua pelo auxiliar.
Nenhum outro teste, auxiliar ou constante muda.

### 4.1 SC4 (`test_sequencing`): D-4 e L-2

Ganha, no fim, com a recusa «venda declarada tem cobertura rastreada»:

| Caso | Foto | Declara | Esperado |
|---|---|---|---|
| D-4 | A 0, B 0, par (A, B) | B | recusa |
| asa parcial | A 4, B 0, par (A, B) | B | recusa |
| duas asas | A, B, C zeradas; pares (A, C) e (B, C) | C | recusa |
| controle | A, B, C zeradas; par (A, B) | C | aceita; `(("C","C",False),)` |
| REV-C1 | A, B, C zeradas; pares (A, B) e (A, C) | A | recusa |
| REV-C3 | A 0, B +10, par (A, B) | A | recusa |
| REV-C2 | A, B, C, D zeradas; pares (A, B) e (C, D); boleta declara A e vende 4 D cobertas por C autorizada | A | recusa |
| controle | o mesmo, só com o par (C, D) | A | aceita; `(("A","A",False), ("D","C",False))` |

### 4.2 SC3 e SC6 (`test_sequencing`)

- SC3: o plano declarado passa a usar `bare()`. O resto fica.
- SC6: o plano declarado usa `bare()`. O bloco que tentava admitir a trava troca por uma
  **compra de 10 B**, recusada com «série com venda declarada em outra boleta». O
  disponível da declarada segue 6.

### 4.3 SC14 (`test_sequencing`): recebe a L-1

Ganha o bloco que estava no SC16, agora com compra no lugar da trava:

| Sequência | Esperado |
|---|---|
| conta «sim»: T1 declara B e é encerrada sem ordem | — |
| conta «outra»: outra T1 declara B e reserva 10 | — |
| compra de B (T2) na conta «sim» | admissível |
| compra de B (T2) na conta «outra» | recusada («série com venda declarada em outra boleta») |

### 4.4 SC9 e SC11 (`test_engine`)

- SC9: a última chamada passa a dizer a foto com par de forma explícita. Esperado igual.
- SC11 novo: na foto com o par (A, B), propor a venda declarada de B e depois a de A levanta
  a recusa nas duas; nenhuma tem prévia nem evento no recibo, e nada é enviado. A trava
  proposta em seguida confirma normalmente e envia só a compra de A.

### 4.5 Vermelho

Com os testes novos e a produção de `531b57e`: **2 falham, 732 passam**. Falham o SC4 (caso
D-4) e o SC11 novo. Os demais passam nas duas produções; a prova deles são os mutantes.

## 5. Evidência do planejador

`531b57e`, Linux x86_64 nativo, Python 3.12.3.

- **`verifica.sh` rodado inteiro**, suíte completa incluída, com `ALL_PROXY` definido: 20
  blocos em zero.
- **Portão:** **11.758 aprovados, 16 pulados**, código 0. Boleta: 734.
- `mypy --strict` limpo em 185 arquivos; `pyright` 0 erros; arquitetura limpa.
- **Sete sessões:** os 15 arquivos idênticos à base; âncora da `bova_descoberta` inalterada.
- **Vermelho medido:** 2 e 732.
- **Sondas, antes e depois:**

| Sonda | `531b57e` | protótipo |
|---|---|---|
| `probe_d4`: vendas declaradas executadas que travam a foto seguinte | 390 de 2.520 | **0 de 1.764** |
| `probe_next`: qualquer boleta do conjunto (declarada, compra, venda própria, trava, mista), execução total, parcial ou nula | 1.494 de 38.322 | 282 de 34.758 |
| `probe_equiv`: assinatura com e sem o código retirado | — | idêntica |

**N-4, nota nova.** As 282 que sobram em `probe_next` são todas de fotos com **vendida de
duas proteções** (a forma da borboleta): 54 compras e 228 travas, nenhuma com venda
declarada. A foto exige que a soma das asas bata exatamente com a dívida, então qualquer
execução que mexa numa asa ou na vendida pede que os pares sejam redeclarados. É anterior a
todos estes cartões e iguala nas duas colunas. A borboleta está fora da tela da Fase 4.
Fica nas pendências, para decisão quando ela entrar.

**Não conferido:** Mac arm64; contêiner; `tests/integration`; as provas REV do revisor (não
tenho os arquivos; o SC4 cobre REV-C1 a REV-C3 pelas entradas descritas no relatório).

## 6. Mutantes

Um por vez, sem bytecode, cópia com linha de base de 734. Conta só teste que falha.

**Derrubados: 52.**

- Do E1, reaplicados: 24 sem mudança de texto; os de número 10, 11, 28 e 30 com o texto
  novo da linha.
- Do livro (E1B): 31 a 40, com o texto do cartão E1B.
- 52 (D-3: ponta comprada pode ser declarada) e 54 (L-1: ordem de outra conta conta; agora
  derrubado pelo SC14).
- **Novos, 12:**

| # | Mutante | Quem derruba |
|---|---|---|
| 55 | D-4: ponta vendida de par pode ser declarada | SC4, SC9, SC11 |
| 56 | D-4 só com a ponta vendida zerada | SC4 |
| 57 | D-4 só com a ponta vendida já negativa | SC4, SC9, SC11 |
| 58 | D-4 só quando a asa está zerada | SC4 |
| 59 | D-4 só quando a série tem uma asa | SC4 |
| 60 | D-4 só quando a série tem mais de uma asa | SC4, SC9, SC11 |
| 61 | D-3 só quando a foto tem um par (R1 do revisor) | SC4 |
| 62 | D-3 pulada quando a boleta tem autorização (R3) | SC4 |
| 63 | D-3 só quando a ponta vendida está zerada (R4) | SC4 |
| 64 | D-4 pulada quando a boleta tem autorização | SC4 |
| 65 | D-4 só quando a foto tem um par | SC4 |
| 66 | qualquer declarada é recusada quando a foto tem par | SC4, SC5, SC10 |

**Equivalente: o 44** (fonte autorizada conferida pela quantidade restante). Ele só difere
do código quando a série declarada está entre as fontes com quantidade restante zero. A
quantidade de uma fonte só cai quando outra venda da boleta a consome, e isso acontece em
duas direções: na **montagem**, a fonte consumida é a ponta comprada de um par (caso 3); na
**desmontagem**, é a ponta vendida (caso 4). Nas duas a série é de par e já foi recusada.
Fora de par, a quantidade nunca cai. `probe_equiv` inclui boletas declaradas com
autorização de cada série e não acha diferença.

**Sobre o 28** (nota N-3 do revisor): tirar o caso 2 não muda nenhuma aceitação, só o texto
da recusa. O SC4 o prende pelo texto. Não reordenar as recusas sem refazer esse teste.

**Extintos, 13**, porque o código que mutavam sai: 9 e 29 (`candidates`); 41, 42, 43 e 45
(`paired`); 46 a 51 (venda coberta × declarada no livro); 53.

## 7. Critérios de parada

Pare e relate se:

- a `main` diferir de `531b57e` fora de `docs/04_MEM/current_state.md`;
- algum anexo não estiver no local combinado ou o SHA-256 não bater;
- algum bloco do `verifica.sh` sair diferente de zero;
- algum esperado do §4 ou alguma sonda do §5 não reproduzir;
- mudar qualquer arquivo de saída das sete sessões;
- mudar teste ou auxiliar fora da lista do §4, ou for preciso tocar outro arquivo de produção;
- `tests/integration` der resultado diferente da linha de base (as mesmas 4 falhas, pelos IDs).

**Ambiente:** portão sem `ALL_PROXY` e `all_proxy`; o script remove as duas. Não instalar
`socksio`. **O portão Linux roda em Linux nativo ou em imagem `arm64`**, nunca em `amd64`
emulado no Mac (nota N-2 do revisor: o emulado morre por `SIGTRAP`).

**Trava de sequência:** o DL4-PR04 não começa antes do DL4-PR03E2.

**Reversão:** reverter o commit verde devolve o comportamento de `531b57e`.

## 8. Entrega

1. PR em rascunho aberto antes do primeiro commit de código.
2. **Commit vermelho:** os dois arquivos de teste. Confira 2 e 732.
3. **Commit verde:** `sequencing.py`.
4. `bash DL4-PR03E1D_verifica.sh <patch>` no Mac arm64 em clone limpo e em Linux nativo.
   Saída inteira na descrição do PR. Todos os blocos em zero.
5. As três sondas na cabeça: `probe_d4` com `travam=0`; `probe_next` com 282, todas «duas
   asas»; `probe_equiv` com a assinatura `da730f166bd8349b`.
6. Os mutantes do §6, com quem derrubou cada um; o 44 deve sobreviver.
7. Copie este cartão para o caminho do §2. Não edite `current_state.md`.

**Revisor:** suíte, tipagem e mutantes em ambiente próprio, mais o revisor de contexto
zerado. Dois ataques pedidos, além dos que já rodei:

1. achar par de boletas da mesma conta, planejáveis na mesma foto, em que o livro com o
   código retirado decide diferente do livro de `531b57e` **sem** que a regra nova do plano
   já tenha recusado uma delas;
2. achar venda declarada aceita cuja execução invalide a foto seguinte, com quatro séries
   ou com saldos fora da grade da sonda.

## 9. Decisões

### 9.1 De Francisco

- 03/12/2026, **D-4: opção (a).** A venda declarada de série que aparece em par da foto é
  recusada, nas duas pontas. **Este cartão a executa.**
- Francisco perguntou antes de decidir se continua possível ficar com uma perna só e
  rolar a vendida. Medido no motor, em `531b57e` e no protótipo: recomprar a vendida e
  ficar com a comprada, vender a comprada depois e desmontar tudo seguem aceitos; vender a
  proteção e ficar só com a vendida já era recusado; vender uma série nova coberta por uma
  comprada que já está na foto (rolagem coberta) **não existe no motor**, antes ou depois.
  A única mudança: rolar por declaração deixa de valer quando a foto traz a série nova em
  par.

### 9.2 Do planejador, que Francisco pode vetar

| # | Decisão | Por quê |
|---|---|---|
| D1 | Retirar o código que a regra torna inalcançável, em vez de deixá-lo como segunda barreira | código que nenhuma entrada alcança não tem teste que o prenda; seis mutantes ficariam vivos. A equivalência está medida |
| D2 | O SC16 sai e o SC11 troca de assunto; a boleta fica com 734 testes | os dois provavam uma convivência que deixou de ser planejável |
| D3 | A L-1 vai para o SC14, com compra no lugar da trava | é o único cruzamento com declarada que continua alcançável no livro |
| D4 | A borboleta (N-4) não entra aqui | anterior, sem venda declarada, fora da tela da Fase 4 |

## 10. Depois deste cartão

**DL4-PR03E2 — visão e tela**, como previsto. Depois dele, DL4-PR04.

Pendências sem cartão: **rolagem coberta** (vender série nova coberta por comprada que já
está na foto; função nova, depois do M2); foto com vendida de duas proteções depois de
execução (N-4);
`reserve` e `confirm_buy` sem `admit`; recompra da série declarada na mesma foto; o recibo
não registra confirmação sob cautela; o motor ignora o multiplicador em valores em reais;
validador da curva em `ExpiryView`; as 4 falhas de `tests/integration`; a docstring de
`series_code`; a fonte do spread do DL4-PR07; nome da sessão `bova_vencida`; política de
limpeza de ramos.
