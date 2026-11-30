# DL4-PR03E1B — Adendo 1: venda coberta e venda declarada da mesma série não convivem

**Data:** 29/11/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Aplica-se a:** PR #207, sobre a cabeça `130e7a1` (base `18007fc`).
**Origem:** `RELATORIO_REVISOR_DL4-PR03E1B_130e7a1.md`, achado bloqueante B-2.
**Decisão de Francisco (29/11/2026): opção (a).** O §0.1 do cartão vale como está escrito:
«coberta de forma rastreada» inclui a **venda coberta**. Este adendo muda um esperado de
teste do DL4-PR03E1 (o SC11) e ajusta outro (o SC6), com esse aval.

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1B_ADENDO_1.patch` | `4bd1035849430bd791674e157fdb3cef5e6f1714afa118a7cd00946ed60fc080` |
| `DL4-PR03E1B_verifica_v2.sh` | `bea5020a13b4ee221c183d0a713ad6bbba92d8f4a9d28ca19c3f3f7f007d2884` |

O `verifica_v2.sh` substitui o `verifica.sh` do cartão. O resto do cartão continua valendo,
com as trocas abaixo.

## 1. O defeito (B-2) e de quem é

T1 é uma trava (compra A, vende B coberta por A). T2 declara a venda de B, na mesma conta.
Nas duas ordens de confirmação, a segunda boleta era aceita. Depois das execuções, a foto
seguinte (A +10, B −20, par (A, B)) faz todo plano da conta ser recusado com «proteção
inicial insuficiente»: a conta trava.

**O erro é do planejador.** O §0.1 do cartão dizia «comprada ou coberta de forma
rastreada», mas a regra do §3 e o protótipo só olhavam a **compra**. O cartão também
manteve o SC11 do E1, que prendia justamente essa convivência como permitida. O
implementador seguiu o cartão; não há defeito de implementação.

## 2. A regra, como fica

No livro, na admissão, para a mesma conta:

| Quem chega | É recusada se outra boleta tem | Texto |
|---|---|---|
| venda **declarada** de S | compra de S com ocupação maior que zero (já valia) | «venda declarada tem cobertura rastreada» |
| venda **declarada** de S | venda **coberta** de S (novo) | «venda declarada tem cobertura rastreada» |
| **compra** de S | venda declarada de S (já valia) | «série com venda declarada em outra boleta» |
| venda **coberta** de S | venda declarada de S (novo) | «série com venda declarada em outra boleta» |

A venda da outra boleta, coberta ou declarada, conta enquanto:

- a boleta não foi encerrada no livro; **ou**
- foi encerrada, mas tem ordem dessa série viva ou executada.

Encerrada sem nada vivo nem executado, deixa de contar. É o mesmo critério do cartão,
agora aplicado aos dois tipos de venda.

Continuam permitidos: duas vendas declaradas da mesma série; duas vendas cobertas da mesma
série; qualquer combinação em contas diferentes.

## 3. O que muda no código

Só `backend/derivatives/ticket/sequencing.py`: +10 −9, de 520 para **521 linhas** (teto
**530**, pela decisão de Francisco).

- `_declared(account)` vira `_sold(account, declared)`: a mesma consulta, com o tipo da
  venda como parâmetro.
- `_admission` consulta `_sold(account, False)` para quem declara e `_sold(account, True)`
  para quem compra ou vende coberto.

`plan_legs`, `engine.py` e os demais arquivos não mudam.

## 4. Testes

Lista extraída por comparação função a função entre `130e7a1` e o protótipo.

| Teste | O que acontece |
|---|---|
| **SC11** (`test_engine`) | **sai** `test_sc11_declared_sale_of_another_ticket_never_uses_this_tickets_protection`; **entra** `test_sc11_declared_and_covered_sale_of_one_series_exclude_each_other` |
| **SC6** (`test_sequencing`) | muda um bloco |
| **SC16** (`test_sequencing`) | novo |

Nenhum outro teste, auxiliar ou constante muda.

**SC11 novo, no motor.** São os dois casos do B-2.

- Ordem 1: a trava confirma aos 2 s. A declarada de B, aos 3 s, é recusada («venda
  declarada tem cobertura rastreada»), fica em DRAFT, só a compra de A foi enviada, e
  `reading` devolve o motivo. A trava segue normal: com o ask de A em 1 aos 4 s, a venda de
  B sai. Depois de a trava concluir, a declarada continua recusada aos 6 s.
- Ordem 2: a declarada confirma aos 2 s. A trava, aos 3 s, é recusada («série com venda
  declarada em outra boleta»), fica em DRAFT, só a venda de B foi enviada, e `reading`
  devolve o motivo. Depois de a declarada concluir, a trava continua recusada aos 5 s.

**SC6.** O bloco que admitia a trava T1 depois da declarada T2 passa a esperar a recusa
(«série com venda declarada em outra boleta»), e o disponível da T2 segue 6. O resto do
teste não muda.

**SC16, no livro.** `solta` = venda declarada de 10 B; `trava` = compra A, vende B.

| Bloco | Sequência | Esperado |
|---|---|---|
| 1 | admite duas travas (T1 e T3) | as duas entram; a solta na conta «outra» é admissível; na «sim», `admissible` e `admit` recusam |
| 1 | finaliza as duas compras com zero e encerra a T1 | a solta continua recusada (a T3 está aberta) |
| 1 | encerra a T3 | a solta é admitida; disponível 10 |
| 2 | trava com compra executada, venda de B reservada (10), encerrada | a solta é recusada |
| 2 | executa 3 e libera 7 | a solta continua recusada |
| 3 | trava com venda reservada e toda liberada, encerrada | a solta é admissível |
| 4 | admite a solta (T2) | ela mesma segue admissível; a trava na conta «outra» é admissível; na «sim», `admissible` e `admit` recusam |
| 4 | encerra a T2 sem ordem | a trava é admitida |

**Vermelho** (testes novos contra a produção de `130e7a1`): **3 falham, 732 passam**.
Falham SC6, SC11 e SC16.

## 5. Evidência do planejador

Sobre `130e7a1`, Linux x86_64, Python 3.12.3.

- **Portão completo:** **11.759 aprovados, 16 pulados, 261 subtestes**, código 0.
- Boleta: **735**. `mypy --strict` limpo em 185 arquivos; `pyright` 0 erros; arquitetura
  limpa.
- **Sete sessões:** os 15 arquivos idênticos à base `18007fc`; âncora da `bova_descoberta`
  inalterada.
- **`verifica_v2.sh` rodado inteiro**, bloco D incluído, com `ALL_PROXY` definido no
  ambiente: todos os blocos em zero.
- **Mutantes: 51 de 51**, sem bytecode, em cópia com linha de base de 735: os 30 do E1, os
  15 do cartão (reaplicados ao código novo) e 6 novos.

**Não conferido:** Mac arm64; contêiner; `tests/integration`; o
`test_rev_bloqueante_b2.py` do revisor (não tenho o arquivo; o SC11 novo cobre os mesmos
dois casos pelo motor).

## 6. Mutantes novos (6)

Os 45 anteriores continuam obrigatórios. Os de número 31 a 40 mudam de texto, porque a
linha mudou; a intenção de cada um é a mesma.

46. **B-2, ordem 1:** declarada aceita com venda coberta da série em outra boleta (SC11, SC16).
47. **B-2, ordem 2:** venda coberta aceita com a série declarada em outra boleta (SC6, SC11, SC16).
48. O livro não distingue venda coberta de declarada (46 falhas).
49. A declarada é barrada por outra declarada, não pela coberta (SC11, SC14, SC16).
50. A coberta é barrada por outra coberta, não pela declarada (49 falhas).
51. Tipo da venda invertido no livro (49 falhas).

## 7. Trocas no cartão

| Onde | Era | Fica |
|---|---|---|
| §0.2 e §5, portão | 11.758 | **11.759** |
| §0.2 e §5, boleta | 734 | **735** |
| §0.2, mutantes | 45 | **51** |
| §2, teto de `sequencing.py` | 525 | **530** |
| §3.2 e §3.3 | só compra | compra **ou venda coberta** (§2 deste adendo) |
| §4.1, «nenhum outro teste muda» | só o SC4 | SC4, **SC6 e SC11** |
| §7, parada por teste fora do SC4 | — | fora do SC4, SC6 e SC11 |
| §8, item 4 | `verifica.sh` | `verifica_v2.sh` com `DL4-PR03E1B_ADENDO_1.patch` |

## 8. Entrega

1. No mesmo PR #207, sobre `130e7a1`.
2. **Commit vermelho:** os dois arquivos de teste. Confira 3 e 732.
3. **Commit verde:** `sequencing.py`.
4. `bash DL4-PR03E1B_verifica_v2.sh <patch do adendo>` no Mac arm64 em clone limpo e no
   contêiner Linux. Saída inteira na descrição do PR. Todos os blocos em zero.
5. Os 51 mutantes, com quem derrubou cada um.
6. Copie este adendo para `docs/specs/derivatives/fase4/DL4-PR03E1B_ADENDO_1.md`.

**Revisor:** o §8 do cartão inteiro na cabeça nova, mais o `test_rev_bloqueante_b2.py`, que
deve passar a falhar ao contrário (as duas ordens recusadas). Um ataque a mais: venda
coberta por **saldo próprio** de S numa boleta e S declarada em outra. Pelo plano não deve
existir caminho (a declarada exige saldo não positivo na foto; a coberta por saldo próprio
exige positivo), mas vale procurar.

## 9. Consequências e decisões

- **Consequência para o uso:** com uma trava aberta que vende B, você não consegue vender
  mais B por declaração em outra boleta, e o inverso, até a foto nova. É o preço de não
  travar a conta.
- **N-2 do revisor, aceita:** a boleta concluída nunca é encerrada no livro, então continua
  contando até a foto nova. É coerente com a D2 do cartão e depende de o livro ser trocado
  a cada foto. O SC11 novo prende esse comportamento nas duas ordens.
- **N-1 do revisor, fora deste adendo:** `confirm_buy` sem `admit` registra compra sem
  ocupação. Não há caminho de produção e a base já era assim. Vai para as pendências:
  fazer `confirm_buy` recusar compra sem ocupação, como o `settle_buy` já faz.
- **SC6 perde uma verificação:** a de que a compra de outra boleta não aumenta o disponível
  da declarada. Esse cruzamento deixou de ser alcançável pela admissão. O mutante 14 do E1
  («venda declarada aceita origem de outra boleta») continua derrubado pelo SC6.
