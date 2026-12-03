# DL4-PR03E1C — Supercartão: a ponta comprada de um par não pode ser declarada (D-3) e L-1

**Data:** 03/12/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `ada1c54` (DL4-PR03E1B e Adendo 1 integrados, PR #207), ou a `main`
seguinte se a diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. Entra antes do DL4-PR03E2.

> **D-3 decidida por Francisco em 03/12/2026: sim, recusar.** Cartão liberado para o
> implementador.

**Origem:** `RELATORIO_REVISOR_DL4-PR03E1B_7b2fd9b.md`, achados D-3 e L-1.
**Autoridade:** ADR-0024, Adendo 2, A2.3 («uma perna é de um tipo só»); D3 do cartão E1B.

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1C_PROTOTIPO.patch` | `c644b99150d22075ebaa7674fb303d75f7f6022237f148b19d71fb18882720d3` |
| `DL4-PR03E1C_verifica.sh` | `94138f6c0a7a094f1c2ab8b49bc43573dd5072fc3043f86df4a4b12cc5552f9c` |

## 0. Especificação

### 0.1 Objetivo, em uma frase verificável

A venda declarada de uma série que a foto registra como **ponta comprada de um par** é
recusada no plano, e o filtro de conta no uso de ordens do livro passa a ter teste que o
prende.

### 0.2 Critérios de sucesso (todos medidos; ver §5)

1. Portão: **11.759 aprovados, 16 pulados** (igual à base: nenhum teste novo).
2. Boleta: **735**.
3. As sete sessões: os 15 arquivos de saída idênticos à base.
4. Vermelho: **1 falha (SC4), 734 passam**.
5. Mutantes: 53 derrubados e 1 equivalente, explicado (§6).
6. Produção: um arquivo, `sequencing.py`, +2 −1, de 521 para 522 linhas (teto 530).

### 0.3 O que acontece hoje (reproduzido em `ada1c54`)

- **D-3.** Foto padrão: A 0, B 0, par (A, B). Uma boleta declara a venda de 10 A e é aceita
  (o SC15 faz isso até COMPLETED). A foto seguinte (A −10, par (A, B)) faz todo plano da
  conta ser recusado com «proteção inicial insuficiente». A conta trava.
- **L-1.** Tirar o filtro de conta do conjunto de ordens usadas em `_sold` não derruba
  nenhum dos 735 testes.

### 0.4 Por que recusar, e não «a foto descarta pares zerados»

Medido em `ada1c54`:

| Saída | Efeito nos 735 testes da boleta |
|---|---|
| **Recusar a declarada da ponta comprada** (este cartão) | 2 falham (SC14 e SC15), reescritos aqui |
| Recusar foto com par zerado | **274 falham e 36 dão erro** |

O par zerado não é sujeira da foto: é a **evidência que autoriza montar a trava**. Em
`plan_legs`, a venda coberta só encontra proteção se a foto traz o par (comprada, vendida).
Descartar pares zerados impediria abrir qualquer trava nova.

### 0.5 Não-objetivos

| Fora | Onde fica |
|---|---|
| Afrouxar o validador da foto para aceitar ponta comprada com saldo negativo | não recomendado: abre uma checagem de segurança (§9, D2) |
| `reserve` e `confirm_buy` sem `admit` (N-1 do revisor) | pendências |
| Visão, tela, aviso de verificação | DL4-PR03E2 |

Não muda: `models.py`, `digest.py`, `engine.py`, `guards.py`, `view.py`, `screen.py`,
`receipt.py`, esquemas, fixtures, gabarito, `current_state.md`. Nenhuma dependência nova.

## 2. Arquivos e tetos

| Arquivo | O que muda | Linhas (teto) |
|---|---|---|
| `backend/derivatives/ticket/sequencing.py` | uma condição a mais na recusa da declarada | 522 (530) |
| `tests/unit/derivatives/ticket/test_sequencing.py` | SC4, SC14 e SC16 | — |
| `tests/unit/derivatives/ticket/test_engine.py` | SC15 | — |
| `docs/specs/derivatives/fase4/DL4-PR03E1C.md` | cópia deste cartão | — |

## 3. Regra

Em `plan_legs`, a venda declarada da série S passa a ser recusada, com «venda declarada tem
cobertura rastreada», também quando **S é a ponta comprada de algum par da foto**, com
qualquer saldo. São agora cinco casos:

1. o plano tem proteção para ela;
2. o saldo da série na foto é positivo;
3. a série é fonte de proteção desta boleta;
4. a série já está vendida na foto e é ponta vendida de um par;
5. a série é ponta comprada de um par da foto (novo).

**Consequência para o uso:** na foto que traz o par (A, B), não dá para vender A por
declaração. Para isso, a foto não pode registrar A como proteção de ninguém.

O livro não muda.

## 4. Cenários

Lista extraída por comparação função a função entre `ada1c54` e o protótipo. **Nenhum teste
novo; quatro mudam.** Nenhum auxiliar ou constante muda.

### 4.1 SC4 (`test_sequencing`)

Ganha três verificações no fim. `nua` = foto com A 0 e B 0, **sem par**.

| Caso | Entrada | Esperado |
|---|---|---|
| D-3 | declara 10 A na foto padrão (par (A, B)) | recusa |
| controle | o mesmo, na foto `nua` | aceita; `(("A","A",False),)` |
| fonte sem par | o mesmo, na foto `nua`, com autorização (A, T1, 4) | recusa |

O terceiro caso existe porque os casos do B-1 usam a foto padrão e passam a ser recusados
também pela regra nova. Sem ele, o mutante 28 (tirar a regra do B-1) sobreviveria.

### 4.2 SC14 (`test_sequencing`) e SC15 (`test_engine`)

Os dois declaravam A na foto padrão, o que agora é recusado no plano. Passam a usar a foto
`nua`, e a boleta que rastreia A deixa de ser a trava e vira uma **compra simples de 10 A**
(limite líquido 10, bruto 10). Sequências, textos de recusa e esperados não mudam.

- SC14: troca a foto e o plano rastreado; a declarada de B do último bloco usa a mesma foto.
- SC15: o auxiliar local `buyer` propõe a compra simples; `loose` recebe a foto `nua`.

### 4.3 SC16 (`test_sequencing`): L-1

Ganha um bloco no fim (o REV-F01 do revisor):

| Sequência | Esperado |
|---|---|
| conta «sim»: T1 declara B e é encerrada sem ordem | — |
| conta «outra»: outra T1 declara B e reserva 10 | — |
| trava T2 na conta «sim» | admissível |
| trava T2 na conta «outra» | recusada («série com venda declarada em outra boleta») |

### 4.4 Vermelho

Com os testes novos e a produção de `ada1c54`: **1 falha, 734 passam**. Falha o SC4, no
caso D-3. O SC14 e o SC15 reescritos passam nas duas produções. O bloco da L-1 também: a
prova dele é o mutante 54.

## 5. Evidência do planejador

`ada1c54`, Linux x86_64, Python 3.12.3.

- **Portão completo:** **11.759 aprovados, 16 pulados**, código 0.
- Boleta: 735. `mypy --strict` limpo em 185 arquivos; `pyright` 0 erros; arquitetura limpa.
- **Sete sessões:** os 15 arquivos idênticos à base; âncora da `bova_descoberta` inalterada.
- **Vermelho medido:** 1 e 734.
- **`verifica.sh` rodado inteiro**, bloco D incluído, com `ALL_PROXY` definido: todos os
  blocos em zero.
- **Mutantes:** os 51 anteriores reaplicados (sete com o texto novo da linha) mais 3 novos.
  53 derrubados, 1 equivalente (§6).

**Não conferido:** Mac arm64; contêiner; `tests/integration`; as provas REV do revisor (não
tenho os arquivos).

## 6. Mutantes

Um por vez, sem bytecode, cópia com linha de base de 735. Conta só teste que falha. Os de
número 9, 10, 28, 29, 30, 41 e 44 mudam de texto, porque a linha da recusa mudou.

**Novos**

52. D-3: ponta comprada de par da foto pode ser declarada (SC4).
53. D-3: ponta conferida pelo lado vendido do par (SC3, SC4, SC6, SC8, SC11 a SC13, SC16).
54. L-1 (R1 do revisor): ordem usada em outra conta conta (SC16).

**Equivalente: o 44** (fonte de proteção conferida pela quantidade restante, o L-3 do
E1B). Ele só diferia quando a série declarada era fonte já consumida por outra venda da
boleta. Consumir exige que a série seja ponta comprada de um par, e isso agora é recusado
pela regra nova antes. Não há entrada que separe o mutante do código. Fica registrado, sem
teste.

## 7. Critérios de parada

Pare e relate se:

- a `main` diferir de `ada1c54` fora de `docs/04_MEM/current_state.md`;
- algum bloco do `verifica.sh` sair diferente de zero;
- algum esperado do §4 não reproduzir;
- mudar qualquer arquivo de saída das sete sessões;
- mudar teste fora do SC4, SC14, SC15 e SC16, ou for preciso tocar outro arquivo de produção;
- `tests/integration` der resultado diferente da linha de base (as mesmas 4 falhas, pelos IDs).

**Ambiente:** portão sem `ALL_PROXY` e `all_proxy`; o script remove as duas. Não instalar
`socksio`.

**Trava de sequência:** o DL4-PR04 não começa antes do DL4-PR03E2.

**Reversão:** reverter o commit verde devolve o comportamento de `ada1c54`.

## 8. Entrega

1. PR em rascunho aberto antes do primeiro commit de código.
2. **Commit vermelho:** os dois arquivos de teste. Confira 1 e 734.
3. **Commit verde:** `sequencing.py`.
4. `bash DL4-PR03E1C_verifica.sh <patch>` no Mac arm64 em clone limpo e no contêiner Linux.
   Saída inteira na descrição do PR. Todos os blocos em zero.
5. Integração só no contêiner: as mesmas 4 falhas conhecidas, pelos IDs.
6. Os 54 mutantes, com quem derrubou cada um; o 44 deve sobreviver, pelo motivo do §6.
7. Copie este cartão para o caminho do §2. Não edite `current_state.md`.

**Revisor:** suíte, tipagem e mutantes em ambiente próprio, mais o revisor de contexto
zerado. Dois ataques pedidos:

1. procurar entrada que separe o mutante 44 do código (se existir, o §6 está errado);
2. procurar outra foto seguinte inválida produzida por uma venda declarada aceita: série
   que é ponta comprada **e** vendida em pares diferentes, ou ponta de dois pares.

## 9. Decisões

### 9.1 De Francisco

- 03/12/2026, **D-3: sim.** A venda declarada da ponta comprada de um par da foto é
  recusada. **Este cartão a executa.**

### 9.2 Do planejador, que Francisco pode vetar

| # | Decisão | Por quê |
|---|---|---|
| D1 | A recusa vale com qualquer saldo da ponta comprada | saldo positivo já era recusado; negativo com par já invalida a foto; sobra o zero, que é o caso do D-3 |
| D2 | Não afrouxar o validador da foto | fazer «proteção inicial insuficiente» ignorar ponta comprada negativa sem dívida não quebra nenhum teste, mas abre uma checagem de segurança que nenhum teste prende. Recusar na entrada é o mesmo critério da D3 do E1B |
| D3 | SC14 e SC15 trocam a trava por compra simples | é a única forma de ter compra rastreada e declarada da mesma série na mesma foto |
| D4 | O mutante 44 fica como equivalente, sem teste | não existe entrada que o separe |

## 10. Depois deste cartão

**DL4-PR03E2 — visão e tela**, como previsto. Depois dele, DL4-PR04.

Pendências sem cartão: `reserve` e `confirm_buy` sem `admit` (N-1); recompra da série
declarada na mesma foto; o recibo não registra confirmação sob cautela; o motor ignora o
multiplicador em valores em reais; validador da curva em `ExpiryView`; as 4 falhas de
`tests/integration`; a docstring de `series_code`; a fonte do spread do DL4-PR07; nome da
sessão `bova_vencida`; política de limpeza de ramos.
