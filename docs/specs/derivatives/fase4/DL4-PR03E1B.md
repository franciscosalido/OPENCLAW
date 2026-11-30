# DL4-PR03E1B — Supercartão: a série declarada e a cobertura rastreada não convivem

**Data:** 29/11/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `18007fc` (DL4-PR03E1 e Adendo 1 integrados, PR #206), ou a `main`
seguinte se a diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. Entra antes do DL4-PR03E2.

**Origem:** `RELATORIO_REVISOR_DL4-PR03E1_32c284b.md` (D-1, D-2 e L-3) e a decisão de
Francisco de 29/11/2026: «cobertura rastreada» **inclui** o que o livro de reservas
rastreia das boletas abertas da conta.

**Autoridade:** ADR-0024, Adendo 2, A2.3 («uma perna é de um tipo só») e A2.6 (duas
boletas concorrentes).

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1B_PROTOTIPO.patch` | `1677954b833453d3da1917fe42d25e145a7a7c7e9c77d79c12d58c195a6d6963` |
| `DL4-PR03E1B_verifica.sh` | `95cb9b56206d…` |

## 0. Especificação

### 0.1 Objetivo, em uma frase verificável

Numa conta, uma série não pode estar ao mesmo tempo **declarada sem cobertura rastreada**
numa boleta e **comprada ou coberta de forma rastreada** em outra, em qualquer ordem de
confirmação; e a venda declarada de uma série que a foto já mostra vendida com par é
recusada.

### 0.2 Critérios de sucesso (todos medidos; ver §5)

1. Portão: **11.758 aprovados, 16 pulados** (11.756 da base mais 2).
2. As sete sessões: os 15 arquivos de saída idênticos à base.
3. Vermelho: **3 falham, 731 passam** nos testes da boleta.
4. 45 mutantes derrubados: os 30 anteriores, reaplicados nesta cabeça, mais 15 novos (§6).
5. Produção: um arquivo, `sequencing.py`, de 501 para 520 linhas.

### 0.3 O que acontece hoje (reproduzido em `18007fc`)

- **D-1, ordem 1.** T1 confirma uma trava (compra A, vende B). T2 declara a venda de A e é
  confirmada. A zera na conta e a venda de B fica sem a proteção que o livro registra.
- **D-1, ordem 2.** T2 declara e confirma a venda de A. Depois T1 confirma a trava e compra
  A como proteção de B. Mesmo efeito.
- **D-2.** Foto com X +10 e A −10, par (X, A). Uma boleta declara a venda de 10 A e é
  aceita. A foto seguinte (A −20, X +10) é inválida, e toda boleta da conta passa a ser
  recusada com «proteção inicial insuficiente».
- **L-3.** O teste do B-1 só cobre uma ordem das pernas.

### 0.4 O que este cartão entrega

Três regras de recusa em `sequencing.py`, um teste reforçado e dois novos.

### 0.5 Não-objetivos

| Fora | Por quê | Onde fica |
|---|---|---|
| **Recomprar, na mesma foto, a série vendida por declaração** | exigiria o livro abater a compra da posição vendida declarada. É função nova | decisão D2 (§9); cartão próprio se Francisco quiser |
| Série parte coberta e parte declarada | Adendo 2, A2.3 | M2 |
| Visão, tela, aviso de verificação | — | DL4-PR03E2 |

Não muda: `models.py`, `digest.py`, `engine.py`, `guards.py`, `view.py`, `screen.py`,
`receipt.py`, os esquemas, as fixtures, o gabarito, `current_state.md`. Nenhuma dependência
nova.

### 0.6 Riscos

| Risco | Mitigação |
|---|---|
| **A regra trava a recompra da série declarada até a foto nova** | é consequência direta de tratar as duas ordens; está dita ao humano pelo texto da recusa e posta como decisão vetável D2 |
| Recusar caso legítimo | controles no SC4 e no SC14: outra conta, compra zerada, declarada encerrada sem envio, duas declaradas na mesma série, série vendida **sem** par |
| A recusa aparecer só na confirmação | `reading` já devolve o motivo: a tela mostra «Não avança», sem mudança de visão (SC15) |
| Regra valer só numa ordem | SC14 e SC15 cobrem as duas; mutantes 31 e 34 |

## 1. Referência

- ADR-0024, Adendo 2 (`fb95fb0`). Relatório do revisor de `32c284b`.
- Nenhuma biblioteca nova, nenhum comportamento de linguagem novo. Sem pesquisa externa.

## 2. Arquivos e tetos

| Arquivo | O que muda | Linhas (teto) |
|---|---|---|
| `backend/derivatives/ticket/sequencing.py` | três regras | 520 (525) |
| `tests/unit/derivatives/ticket/test_sequencing.py` | SC4 reforçado; SC14 novo | — |
| `tests/unit/derivatives/ticket/test_engine.py` | SC15 novo | — |
| `docs/specs/derivatives/fase4/DL4-PR03E1B.md` | cópia deste cartão | — |

O teto de `sequencing.py` sobe de 505 para 525: as regras do livro precisam de 19 linhas.

## 3. Regra

### 3.1 No plano (`plan_legs`): D-2

A venda declarada passa a ser recusada, com «venda declarada tem cobertura rastreada»,
também quando **o saldo da série na foto é negativo e a série é a ponta vendida de um par
da foto**. São agora quatro casos:

1. o plano tem proteção para ela;
2. o saldo da série na foto é positivo;
3. a série é fonte de proteção desta boleta (Adendo 1 do E1);
4. a série já está vendida na foto **com par** (novo).

Não recusa: série vendida **sem** par na foto; série que é ponta vendida de um par mas
com saldo zero.

### 3.2 No livro, na admissão: D-1, ordem 1

A boleta que **declara** a série S é recusada, com «venda declarada tem cobertura
rastreada», se outra boleta da mesma conta tem ocupação de compra maior que zero em S.

- Ocupação de compra: a quantidade da perna enquanto a compra não chegou a estado final;
  depois, o que executou.
- Compra encerrada com zero executado não conta.

### 3.3 No livro, na admissão: D-1, ordem 2

A boleta que **compra** a série S é recusada, com «série com venda declarada em outra
boleta», se a conta tem venda declarada de S numa boleta que:

- ainda não foi encerrada no livro; **ou**
- já foi encerrada, mas tem ordem de S viva ou executada.

Declarada encerrada sem nada vivo nem executado deixa de contar.

### 3.4 Onde a recusa aparece

A admissão é conferida na confirmação e em `reading`. A boleta recusada fica em rascunho,
não envia nada, e a tela mostra «Não avança» com o motivo, sem mudança na visão.

Duas vendas declaradas da mesma série, em boletas diferentes, continuam permitidas.

## 4. Cenários

Lista completa, extraída por comparação função a função entre `18007fc` e o protótipo.

### 4.1 Teste existente que muda: SC4 (`test_sequencing`)

Ganha três verificações, depois das do Adendo 1:

| Caso | Entrada | Esperado |
|---|---|---|
| L-3 | o B-1 com as pernas invertidas: vende 4 B, vende 4 A declarada, autorização (A, T1, 4) | recusa |
| D-2 | A declarada; foto X +10, A −10, B 0; par (X, A) | recusa |
| controle | a mesma foto, com o par (X, B) no lugar | aceita; `(("A","A",False),)` |

**Nenhum outro teste, auxiliar ou constante muda.**

### 4.2 Testes novos (2)

**SC14 (`test_sequencing`), no livro.** `solta` = venda declarada de 10 A; `trava` = compra
A, vende B. Mesma posição nas contas «sim» e «outra».

| Bloco | Sequência | Esperado |
|---|---|---|
| 1 | admite a trava (T1) | a solta na conta «outra» é admissível; na «sim», `admissible` e `admit` recusam («venda declarada tem cobertura rastreada») |
| 1 | T1 executa 4 de A, finaliza a compra e encerra | a solta continua recusada |
| 2 | admite a trava; finaliza a compra com zero executado | a solta é admitida; disponível 10 |
| 3 | admite a solta (T2) | ela mesma segue admissível; a trava na conta «outra» é admissível; na «sim», `admissible` e `admit` recusam («série com venda declarada em outra boleta») |
| 3 | encerra a T2 sem ordem | a trava passa a ser admissível |
| 4 | admite a solta, reserva 10, encerra | a trava é recusada |
| 4 | executa 3 e libera 7 | a trava continua recusada |
| 5 | admite a solta, reserva 10, libera 10, encerra | a trava é admissível |
| 6 | duas soltas de A (T2 e T3) e uma solta de B (T4) | todas admitidas; disponível 10 |

**SC15 (`test_engine`), no motor.** Venda declarada de A a 1,00 (não executa com o bid a 0,95).

- Ordem 1: a trava confirma aos 2 s. A declarada, aos 3 s, é recusada («venda declarada tem
  cobertura rastreada»), fica em DRAFT, e só a compra de A foi enviada. `reading` aos 3 s
  devolve o mesmo motivo.
- Ordem 2: a declarada confirma aos 2 s. A trava, aos 3 s, é recusada («série com venda
  declarada em outra boleta»), fica em DRAFT, e só a venda de A foi enviada. `reading`
  devolve o motivo. Bid de A em 1,00 aos 4 s: a declarada conclui. A trava, aos 5 s,
  continua recusada.

### 4.3 Vermelho

Com os testes novos e a produção de `18007fc`: **3 falham, 731 passam**. Falham SC4, SC14 e
SC15. No SC4, quem falha é o caso D-2; o L-3 **já passa**, porque a produção está certa nas
duas ordens. A prova do L-3 é o mutante 45.

## 5. Evidência do planejador

`18007fc`, Linux x86_64, Python 3.12.3, pydantic 2.14.4.

- **Portão completo sobre os bytes finais:** **11.758 aprovados, 16 pulados, 261
  subtestes**, código 0.
- Boleta: 734. `mypy backend/ --strict` limpo em 185 arquivos; `pyright backend/` 0 erros.
- **Sete sessões**, base × protótipo: os 15 arquivos idênticos (pelo `verifica.sh`).
- **Vermelho medido:** 3 e 731.
- **Mutantes: 45 de 45**, sem bytecode, em cópia com linha de base de 734. Os 30 anteriores
  foram reaplicados à linha nova de `plan_legs`; os 15 novos estão no §6.
- **`verifica.sh` rodado no protótipo**, com `ALL_PROXY` definido no ambiente: todos os
  blocos em zero (o bloco D, da suíte completa, foi medido à parte, nos mesmos bytes).
- **Sete sondagens no motor** antes dos testes: as duas ordens; compra cancelada sem
  execução; declarada cancelada sem execução; declarada concluída; sobra rastreada de
  boleta parada; duas declaradas na mesma série.

**Defeito do próprio protótipo, pego pelos mutantes:** a primeira versão conferia «outra
boleta» também na regra da ordem 2. O mutante que tirava essa condição sobreviveu: uma
boleta nunca compra a série que ela mesma declara, porque não repete série. A condição era
código morto e saiu.

**Não conferido:** Mac arm64; contêiner; `tests/integration`; concorrência real entre
linhas de execução (a admissão roda dentro do mesmo `Lock` do livro; os testes são
sequenciais).

## 6. Mutantes novos (15)

Um por vez, sem bytecode, cópia com a linha de base conferida. Conta só teste que falha.
Os 30 anteriores continuam obrigatórios. A numeração segue a do E1; os números 41 e
seguintes foram renumerados depois da remoção do código morto.

**Livro, ordem 1**

31. Venda declarada aceita com compra rastreada de outra boleta (SC14, SC15).
32. Ocupação zerada ainda conta como cobertura (SC14).
33. Compra de outra conta conta como cobertura (SC14).

**Livro, ordem 2**

34. Compra aceita com a série declarada em outra boleta (SC14, SC15).
35. Declarada encerrada com execução deixa de contar (SC14).
36. Declarada encerrada sem execução continua contando (SC14).
37. Só ordem viva conta como uso (SC14).
38. Só execução conta como uso (SC14).
39. A declarada bloqueia também outra venda declarada (SC14, SC6).
40. Declarada de outra conta bloqueia a compra (SC14).

**Plano**

41. Série vendida com par da foto pode ser declarada — desfaz o D-2 (SC4).
42. Qualquer ponta vendida de par é recusada, mesmo zerada (SC3, SC6, SC8, SC11 a SC14).
43. Par conferido pelo lado comprado (SC4).
44. Fonte de proteção conferida pela quantidade restante — variante do L-3 (SC4).
45. Série vendida sem par também é recusada (SC4, SC7).

## 7. Critérios de parada

Pare e relate se:

- a `main` diferir de `18007fc` fora de `docs/04_MEM/current_state.md`;
- algum bloco do `verifica.sh` sair diferente de zero;
- algum esperado do §4 não reproduzir;
- mudar qualquer arquivo de saída das sete sessões;
- mudar algum teste fora do SC4, ou for preciso tocar outro arquivo de produção;
- `tests/integration` der resultado diferente da linha de base (as mesmas 4 falhas, pelos
  IDs).

**Ambiente:** o portão roda sem `ALL_PROXY` e `all_proxy` (Adendo 1 do E1, §4). O
`verifica.sh` remove as duas. Não instalar `socksio`.

**Trava de sequência:** o DL4-PR04 não começa antes do DL4-PR03E2.

**Adendos:** vale a pré-autorização de Francisco de 25/11/2026. Fora dela, Francisco decide.

**Reversão:** reverter o commit verde devolve o comportamento de `18007fc`.

## 8. Entrega

1. PR em rascunho aberto antes do primeiro commit de código.
2. **Commit vermelho:** os dois arquivos de teste. Confira 3 e 731.
3. **Commit verde:** `sequencing.py`.
4. `bash DL4-PR03E1B_verifica.sh <patch>` no Mac arm64 em clone limpo e no contêiner Linux.
   Saída inteira na descrição do PR. Todos os blocos em zero.
5. Integração só no contêiner: as mesmas 4 falhas conhecidas, pelos IDs.
6. Os 45 mutantes, com quem derrubou cada um.
7. Copie este cartão para o caminho do §2. Não edite `current_state.md`.
8. Skill `quimera-lab-review` e simplificação v0.2 na cabeça publicada.

**Revisor:** suíte, tipagem e mutantes em ambiente próprio, mais o revisor de contexto
zerado. Três ataques pedidos:

1. duas linhas de execução admitindo ao mesmo tempo a declarada e a trava da mesma série:
   no máximo uma entra;
2. uma terceira boleta com **autorização de cobertura** sobre A, com A declarada em outra
   boleta: procurar caminho em que a sobra de A proteja uma venda;
3. boleta declarada **pausada** ou **parada com ordem viva**: a série continua contando?

## 9. Decisões

### 9.1 De Francisco

- 29/11/2026: «cobertura rastreada» inclui o livro de reservas das boletas abertas. **Este
  cartão a executa**, nas duas ordens.

### 9.2 Do planejador, que Francisco pode vetar

| # | Decisão | Por quê |
|---|---|---|
| D1 | A regra vale **nas duas ordens** | o revisor propôs recusar só a declarada; a ordem inversa produz o mesmo dano |
| D2 | **Depois de uma venda declarada enviada ou executada, nenhuma boleta da conta compra essa série até a foto nova.** Isso inclui recomprá-la | sem isso, a recompra entraria como compra nova, e o livro a ofereceria como proteção de outra venda. A alternativa certa é o livro abater a compra da posição vendida declarada: função nova, cartão próprio |
| D3 | D-2 resolvido por recusa | é a «perna de um tipo só» do Adendo 2; a foto seguinte ficaria inválida e travaria a conta |
| D4 | Série vendida **sem** par na foto continua podendo ser declarada | é aumentar uma venda que já não tem cobertura rastreada; não há contradição |
| D5 | Textos de recusa: o mesmo da regra antiga para quem declara; um novo para quem compra | quem lê a tela precisa saber de que lado está o conflito |

## 10. Depois deste cartão

**DL4-PR03E2 — visão e tela:** visão formato 3 com a declaração por perna; aviso de
verificação; «perda ilimitada» por extenso; rótulo do desembolso para boleta sem compra;
bruto projetado com perna rejeitada (nota N-2 do revisor); S-1; acertos T1 a T3; gabarito
da `bova_descoberta`. Depois dele, DL4-PR04.

Pendências sem cartão: recompra da série declarada na mesma foto (D2); o recibo não
registra confirmação sob cautela; o motor ignora o multiplicador em valores em reais;
validador da curva em `ExpiryView`; as 4 falhas de `tests/integration`; a docstring de
`series_code`; a fonte do spread do DL4-PR07; nome da sessão `bova_vencida`; política de
limpeza de ramos.
