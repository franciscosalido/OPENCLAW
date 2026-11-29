# DL4-PR03E1 — Supercartão: venda declarada sem cobertura rastreada, no motor

**Data:** 29/11/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `fb95fb0` (Adendo 2 à ADR-0024 integrado, PR #205, autoria de Francisco),
ou a `main` seguinte se a diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. É o primeiro de dois: depois dele vem o DL4-PR03E2 (visão e tela).

**Autoridade:** ADR-0024, **Adendo 2**, itens A2.3, A2.5 e A2.6. Este cartão é a
implementação no simulador que o adendo condiciona a cartão próprio.

**Arquivos que acompanham o cartão:**

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1_PROTOTIPO.patch` | `ebc63f19c10409b39bad75355ad3262a31372e24dd1bb13e8b6b8c9f914903a1` |
| `DL4-PR03E1_verifica.sh` | `433a47a8d194…` |

## 0. Especificação

### 0.1 Objetivo, em uma frase verificável

Uma boleta que **declara**, por série, a venda «sem cobertura rastreada» é planejada,
assinada, confirmada e executada sem esperar compra protetora; a venda sem par e **sem**
declaração continua recusada com o mesmo texto de hoje; nenhuma boleta antiga muda um byte.

### 0.2 Critérios de sucesso (todos medidos; ver §5)

1. Portão: **11.756 aprovados, 16 pulados** (11.738 da base mais 18).
2. As seis sessões atuais: os 13 arquivos de saída idênticos à base; as 7 âncoras iguais.
3. Sessão nova `bova_descoberta`: Concluída, 100 executados a 0,9500, recibo com 6 eventos,
   âncora `13894d37d56b…`, nenhuma recusa.
4. Vermelho: **17 falham, 715 passam** nos testes da boleta.
5. 27 mutantes do §6 derrubados, um a um, por falha de teste.
6. Produção: 38 linhas em 4 arquivos.

### 0.3 O que acontece hoje (lido e executado em `fb95fb0`)

- `plan_legs` recusa a venda sem par: «pareamento ausente ou ambíguo».
- A boleta já tem um campo opcional que **some** da prévia e do resumo quando vazio:
  `coverage`, com `exclude_if`. É o precedente que permite um campo novo sem mexer em
  âncora nenhuma.
- O plano descreve cada venda por uma dependência `(venda, fonte, próprio)`. Venda de
  saldo próprio é `(S, S, True)`. A combinação `(S, S, False)` não existe hoje.
- O recibo grava, em cada ordem de venda, a série que a protege (`protection`).

### 0.4 O que este cartão entrega

1. `untracked_sales` na boleta: a lista das séries declaradas.
2. A declaração entra no resumo criptográfico e na prévia gravada no recibo.
3. `plan_legs`, o livro de reservas e o motor aceitam a venda declarada.
4. Sessão `bova_descoberta`, com fita, roteiro e âncora.
5. G21 e G22 (achado L-1 do revisor do PR #202).

### 0.5 Não-objetivos

| Fora | Por quê | Onde fica |
|---|---|---|
| **Aviso de verificação na tela** e «perda ilimitada» por extenso | visão e tela | DL4-PR03E2 |
| Visão formato 3; gabarito da sessão nova; S-1; acertos T1 a T3 | idem | DL4-PR03E2 |
| Perna parte coberta e parte declarada | Adendo 2, A2.3 | M2 |
| Estimar garantia; modalidade B | Adendo 1, sem cartão | não previsto |
| Rastrear ação ou dinheiro | Adendo 2: o QUIMERA não rastreia | não previsto |
| Qualquer coisa real | ADR-007 e `CLAUDE.md` | — |

Não muda: `guards.py`, `view.py`, `screen.py`, `receipt.py`, `session.py`, `state.py`, o
script de replay, o script da tela, o esquema da visão, as fitas e os roteiros das seis
sessões, o gabarito, `current_state.md`. Nenhuma dependência nova.

### 0.6 Riscos

| Risco | Mitigação |
|---|---|
| **Entre este PR e o E2, a tela mostra a venda declarada sem o aviso de verificação** | só o E2 fecha a regra do Adendo 2. O DL4-PR04 **não começa** antes do E2. Critério de parada do §7 |
| A regra de cobertura enfraquecer para as vendas cobertas | SC5, SC10, SC11; mutantes 11, 18, 20, 21 |
| Mudar uma âncora antiga | critério 2; SC2; mutantes 7 e 8 |
| Erro de montagem virar venda descoberta | a declaração é explícita e contraditória com cobertura rastreada é recusada (SC4, SC9; mutantes 9 a 11) |
| A venda declarada pegar proteção de outra boleta | SC6, SC11; mutante 14 |
| Cartão com frase que o código não cumpre | a lista do §4 saiu de comparação função a função; `verifica.sh` confere os números |

## 1. Referência

- **ADR-0024, Adendo 2** (`fb95fb0`): A2.3 (o que é, declaração, envio, perna de um tipo
  só), A2.5 (dado vinculado ao clique), A2.6 (provas).
- **Pydantic 2.14 (lock 2.14.4), `Field(exclude_if=…)`**: já usado em `coverage` e exigido
  por `require_pydantic` (2.12 ou mais novo). O campo novo usa a mesma técnica. Não reli a
  documentação: o comportamento foi **medido** (SC2, mutantes 7 e 8).
- **Python 3.12**: nada novo. Sem aritmética decimal nova neste PR.
- Sem fonte externa de mercado. Margem e garantia da B3 não entram aqui.

## 2. Arquivos e tetos

| Arquivo | O que muda | Linhas (teto) |
|---|---|---|
| `backend/derivatives/ticket/models.py` | campo `untracked_sales` e duas validações | 241 (245) |
| `backend/derivatives/ticket/digest.py` | a declaração entra nos bytes assinados | 48 (50) |
| `backend/derivatives/ticket/sequencing.py` | plano e livro de reservas | 501 (505) |
| `backend/derivatives/ticket/engine.py` | `protection` nulo na ordem declarada | 578 (580) |
| `docs/specs/derivatives/fase3/schemas/previa.schema.json` | regerado | — |
| `tests/fixtures/…/sessions/bova_descoberta.{replay,roteiro}.json` | **novos** | — |
| `tests/unit/derivatives/ticket/test_{models,sequencing,engine,guards,bova_sessions}.py` | §4 | — |
| `docs/specs/derivatives/fase4/DL4-PR03E1.md` | cópia deste cartão | — |

SHA-256: fita `7b1a621e0859…`, roteiro `ab5c651f4f9c…`, esquema da prévia `ac6abc79643a…`.
O patch tem 12 arquivos; aplica limpo sobre `fb95fb0`.

## 3. Regra

### 3.1 A declaração (`models.py`)

`untracked_sales`: tupla de códigos de série, em `_Ticket` (vale para rascunho e prévia).

- Cada item vira maiúscula; a tupla é ordenada.
- No máximo 4. Some da serialização quando vazia (`exclude_if`).
- Recusas na validação da boleta:
  - item repetido → «declaração duplicada»;
  - item que não é série de uma perna de **venda** desta boleta → «declaração sem venda
    correspondente».

### 3.2 O que o clique assina (`digest.py`)

Com declaração, os bytes canônicos ganham `"untracked_sales":["…"]`, em ordem. Sem
declaração, os bytes são **os de antes**, sem a chave. A prévia gravada no recibo segue a
mesma regra.

### 3.3 O plano (`plan_legs`)

Para cada venda cuja série foi declarada:

- se o plano tem proteção para ela (compra desta boleta, sobra autorizada, recompra), ou se
  o saldo da série na foto é **positivo** → recusa «venda declarada tem cobertura rastreada»;
- senão → dependência `(S, S, False)`, com cota igual à quantidade da perna.

Venda não declarada: nada muda. Sem par, segue «pareamento ausente ou ambíguo».

`LegPlan.untracked(perna)` diz se a perna é venda declarada. A ordem do plano não muda:
compras primeiro, vendas depois.

### 3.4 O livro de reservas

- **Admissão:** a conferência de saldo livre só vale para venda de saldo próprio
  (`próprio` verdadeiro). A venda declarada não tem saldo a conferir.
- **Capacidade:** a venda declarada pode reservar até a própria quantidade, em lotes
  inteiros, descontado o que já está vivo ou executado nas ordens dela. Com `origin` de
  outra boleta, zero. Com a série congelada por fato externo, zero.
- Saldo vendido prévio na foto **não** a transforma em recompra.
- Nenhuma outra boleta ganha ou perde capacidade por causa dela.

### 3.5 O motor

- Nenhuma mudança no envio: como a venda declarada tem capacidade desde a admissão, ela sai
  **no instante da confirmação**, depois das compras da mesma boleta, na mesma passada.
- A guarda de mercado vale igual: leilão ainda recusa a confirmação; cotação antiga não.
- A exposição parcial («desembolso se só a compra executar») de uma boleta só com vendas
  declaradas é **0**; numa boleta mista, é a soma das compras, como hoje.
- No recibo, a ordem da venda declarada grava `"protection": null`. A prévia grava a lista.

### 3.6 Sessão `bova_descoberta`

Posição: só `BOVAA1600` (call 160,00, americana, 15/01/2027), saldo zero, sem pares.

| Evento | Hora | Bid × qtd | Ask × qtd |
|---|---|---|---|
| 1 | 14:00:00 | 0,90 × 500 | 1,00 × 500 |
| 2 | 14:00:01 | 0,90 × 500 | 0,95 × 500 |
| 3 | 14:00:04 | 0,95 × 500 | 1,00 × 500 |

Roteiro: abre a T1 às 14:00:02, depois do evento 2: **vende 100 `BOVAA1600` a 0,95**,
líquido −95,00, teto bruto 95,00, foto `bova-descoberta-2`, declarada. Confirma às
14:00:03. A ordem fica viva (bid 0,90) e executa no evento 3.

Resultado: Concluída; 100 a 0,9500; bruto 95,00 nos três valores; recibo com 6 eventos
(prévia, confirmação, início, ordem viva, execução, conclusão); resumo da prévia
`60ae9ceaae85…`; âncora
`13894d37d56bbb0068f22db6b7aae402a53d778a7ff13cc5335480df4eeba8cf`.

## 4. Cenários

A lista abaixo é **completa**, extraída por comparação de cada função e constante dos cinco
arquivos de teste entre `fb95fb0` e o protótipo.

### 4.1 Testes existentes que mudam

| Teste | O que muda |
|---|---|
| `test_book` (`test_guards`) | dois casos novos na tabela: G21 e G22 |
| `test_v1_preview_serialization_schema…` (`test_models`) | lista de propriedades ganha `untracked_sales`; `maxItems` 4; hash novo do esquema |
| `test_b1_fixtures_are_coherent…` (`test_bova_sessions`) | roda também para `bova_descoberta` |
| `test_b7_script_runs_each_session…` | idem |

Constantes alteradas: `FILES_SHA` e `RUNS` (`test_bova_sessions`), cada uma com uma entrada
nova. Constante nova: `DECLARED`. Auxiliares novos: `sale_draft` (`test_models`), `declared`
(`test_sequencing`), `untracked` (`test_engine`). **Nenhum outro teste, auxiliar ou
constante muda.**

### 4.2 Testes novos: 18 identificadores

**Guardas (2).** Pernas [compra A, venda B]:

| Caso | A | B | Esperado |
|---|---|---|---|
| G21 | leilão, fresca | contínua, 16 s | BLOCKED («leilão», «cotação antiga») |
| G22 | contínua, 16 s | leilão, fresca | BLOCKED («cotação antiga», «leilão») |

**Modelos (2).**

- **SC1:** sem declaração, tupla vazia; `"b"` vira `("B",)`; `("d","a","C","b")` vira
  `("A","B","C","D")`. Recusas: `("A",)` (é compra) e `("Z",)` (não é perna) → «declaração
  sem venda correspondente»; `("B","b")` → «declaração duplicada». Texto vazio, texto com
  espaço, número, texto solto e nulo são recusados. O campo é imutável.
- **SC2:** sem declaração, a chave não aparece na serialização nem nos bytes canônicos. Com
  `("B",)`, os bytes terminam em `,"untracked_sales":["B"]}`; tirando esse trecho, são
  idênticos aos sem declaração. Os resumos diferem. A prévia relida do JSON dá o mesmo
  resumo. No recibo, a primeira prévia não tem a chave e a segunda tem `["B"]`.

**Plano e livro (5).** A = call 10, B = call 11, C = call 12; par (A, B); 10 unidades.

- **SC3:** vende B declarada → dependências `(("B","B",False),)`, cotas `(10,)`,
  `untracked` verdadeiro. A mesma boleta sem declaração → «pareamento ausente ou ambíguo».
  Trava comum → `(("B","A",False),)`, `untracked` falso. Venda de saldo próprio →
  `(("A","A",True),)`, `untracked` falso.
- **SC4:** «venda declarada tem cobertura rastreada» em três casos: trava com B declarada;
  B declarada com saldo +10; A declarada numa posição A +10, B −10. Série fora da posição →
  «posição ausente ou duplicada». B declarada com saldo −5 e **sem par** → aceita.
- **SC5:** boleta mista (compra A, vende B, vende C declarada; −13,00 e 33,00):
  dependências `(("B","A",False), ("C","C",False))`. Admitida: disponível B 0 e C 10.
  Depois de comprar 4 de A: B 4 e C 10.
- **SC6:** venda declarada de 9 em lotes de 3: disponível 9; com `origin="T1"`, 0; reservar
  12 ou 4 → «reserva indisponível»; reservada 6, sobra 3; executa 2 e libera 4, sobra 6.
  Outra boleta, trava comum: disponível 0; compra 10 de A, disponível 10; a declarada segue
  em 6. Série B congelada: disponível 0 e admissão recusada («série com fato externo»).
- **SC7:** saldo −5 sem par, vende 10 declarada: disponível 10.

**Motor (6).** Cotações iniciais: A 0,95 × 1,02 e B 1,45 × 1,55.

- **SC8:** só a venda declarada de B a 1,50. Exposição 0. Confirma aos 2 s: estado WORKING,
  ordem viva, enviada aos 2 s. Bid 1,50 aos 3 s: COMPLETED. Recibo: prévia, confirmação,
  início, ordem viva, execução, conclusão; a prévia traz `["B"]`; a ordem viva traz
  `protection` nulo; bruto 15,00 nos três valores.
- **SC9:** sem declaração, `propose` recusa («pareamento ausente ou ambíguo»), sem prévia,
  sem evento no recibo, sem envio. Trava com B declarada → «venda declarada tem cobertura
  rastreada».
- **SC10:** mista (compra A a 1; vende B a 1,50; vende C a 0,80, declarada; C cotada 0,75 ×
  0,85). Exposição 10. Na confirmação saem, nesta ordem, a compra de A e a venda de C; B
  não sai. Ask de A em 1 aos 3 s: A executa e B sai aos 3 s.
- **SC11:** T1 trava comum e T2 venda declarada de B, confirmadas aos 2 s: saem a compra de
  A (T1) e a venda de B (T2). T2 executa aos 3 s e conclui; T1 continua só com a compra
  viva e **nenhum envio novo**. Aos 4 s A executa e sai a venda de B da T1.
- **SC12:** B em leilão: confirmação recusada («leilão»), estado DRAFT. Volta ao contínuo
  aos 3 s; confirmada aos 3000 s, a venda sai aos 3000 s.
- **SC13:** executa 4 de 10 (PARTIAL, WORKING); cancela aos 4 s; aos 5 s a ordem está
  CANCELLED e a boleta STOPPED; uma só ordem enviada; executado 6,00.

**Sessão BOVA (3).** B1 e B7 para `bova_descoberta` (§3.6) e:

- **B9:** o recibo tem os 6 eventos; a prévia traz `["BOVAA1600"]` e exposição `"0"`; o
  resumo da prévia é o da decisão (`60ae9ceaae85…`); a ordem viva tem `protection` nulo e
  hora 14:00:03; execução de 100 a 0,95. A visão na foto (passo 1, evento 2, 14:00:02), **sem
  mudança de código**: PODE_CONFIRMAR; mercado OK; crédito de 95,00; exposição 0; pior
  resultado nulo com `perda_ilimitada` verdadeiro; melhor 95,00; equilíbrio 160,95;
  inclinação final −100,00.

### 4.3 Vermelho

Com os testes, as fixtures novas e a produção da base: **17 falham, 715 passam**. Falham:
SC1 a SC13, V1 (esquema), B1 e B7 da sessão nova, B9. **G21 e G22 nascem verdes**: fixam
comportamento que já existe; a prova deles é o mutante 25.

## 5. Evidência do planejador

`fb95fb0`, Linux x86_64, Python 3.12.3, pydantic 2.14.4.

- **Portão completo, duas vezes sobre os bytes finais do patch** (uma direta, outra pelo
  `verifica.sh`): **11.756 aprovados, 16 pulados, 261 subtestes**, código 0.
- Boleta: 732 aprovados. `mypy backend/ --strict`: limpo em 185 arquivos. `pyright
  backend/`: 0 erros. `tests/architecture`: 136 aprovados.
- **Seis sessões**, base × protótipo: os 13 arquivos idênticos. Sessão nova: recibo
  `8685f6831248…`, resumo `41b3ccb6aa7d…`.
- **Vermelho medido**: 17 e 715.
- **Mutantes:** 27 plantados, 27 derrubados, sem bytecode, em cópia com a linha de base
  conferida (732). Todos por teste que **falha**; nenhum por erro de coleta. O mutante 21
  também provoca 36 erros de preparação, mas tem 167 falhas próprias.
- **`verifica.sh` rodado no protótipo:** todos os blocos em zero. Rodado com um arquivo
  errado no lugar do patch: o bloco A acusa.
- **Treze sondagens** antes dos testes (venda só declarada; sem declaração; trava declarada;
  mista; duas boletas; saldo vendido com e sem par; saldo comprado; parcial; leilão;
  cotação antiga; resumo; série congelada; recompra posterior).

**As seis lacunas da especificação, fechadas:**

| # | Lacuna | Resposta |
|---|---|---|
| 1 | Livro de reservas sem fonte | capacidade igual à quantidade da perna; nada mais muda (§3.4) |
| 2 | «Desembolso se só a compra executar» sem compras | 0. O rótulo fica estranho numa boleta só com vendas: o E2 reescreve o texto |
| 3 | Estado quando só a declarada executa | os de sempre: WORKING enquanto houver ordem viva ou venda coberta possível; depois COMPLETED ou STOPPED |
| 4 | Perfil no vencimento | a visão já dá `perda_ilimitada` e o equilíbrio para a call vendida (B9). Put vendida fica para o E2, com medida |
| 5 | Recompra posterior | com a posição vendida e sem par na foto, a compra é aceita até o tamanho do saldo vendido; acima disso, «recompra atravessa saldo conciliado» (sondagem; regra antiga) |
| 6 | Véspera de vencimento | `pricing/pre_expiry.py` não importa nada da boleta, nem a boleta importa dele: sem interação |

**Defeitos do próprio protótipo, pegos antes do cartão:**

1. o primeiro `verifica.sh` gravava as saídas da base dentro da árvore da base e usava um
   interpretador de caminho relativo: o bloco F falhou, como devia. Corrigido;
2. o SC1 parecia provar o teto de quatro declarações, mas a recusa vinha de outra regra
   (não há quinta perna de venda). O teto só é conferido pelo esquema (mutante 5);
3. o SC6 tinha uma linha que consultava um livro vazio antes do livro certo. Removida.

**Não conferido pelo planejador:** Mac arm64; `tests/integration`; o contêiner; concorrência
real entre linhas de execução com venda declarada (os testes são sequenciais); put vendida.

## 6. Mutantes obrigatórios

Um por vez, sem bytecode, em cópia cuja linha de base passa inteira. Conta só teste que
falha. Entre parênteses, quem derrubou.

**Declaração e resumo**

1. Declaração aceita nomeando compra ou série ausente (SC1).
2. Declaração duplicada aceita (SC1).
3. Declaração sem ordenar (SC1).
4. Declaração sem maiúsculas (SC1).
5. Declaração sem teto de quatro (V1, pelo esquema).
6. Resumo ignora a declaração (SC2, B7, B9).
7. Resumo grava a declaração vazia (SC2 e outros 12 testes).
8. Prévia grava a declaração vazia (SC2 e outros 8 testes).
26. Esquema publicado sem o campo novo (V1).

**Plano**

9. Venda declarada aceita mesmo com proteção no plano (SC4, SC9).
10. Venda declarada aceita mesmo com saldo comprado (SC4).
11. Declaração inferida da falta de par (SC3, SC9 e 2 antigos).
12. Venda declarada planejada como saldo próprio (SC3 a SC8, SC10 a SC13, B7, B9).
17. O plano nunca reconhece venda declarada (SC3, SC5 a SC8, SC10 a SC13, B7, B9).
18. O plano trata toda venda de saldo próprio como declarada (SC3 e 3 antigos).
27. Venda declarada antes das compras no plano (SC10).

**Livro de reservas**

13. Admissão exige saldo livre da venda declarada (SC5 a SC8, SC10 a SC13, B7, B9).
14. Venda declarada aceita origem de outra boleta (SC6).
15. Venda declarada tratada como recompra com saldo vendido (SC7).
16. Venda declarada ignora série congelada (SC6 e 3 antigos).

**Motor**

19. Recibo grava a série como proteção (SC8, B7, B9).
20. Venda declarada espera as compras da boleta (SC10).
21. Toda venda sai sem esperar proteção (167 testes).
22. Exposição recusa boleta só com venda declarada (SC8, SC11 a SC13, B7, B9).

**Fixtures e guarda**

23. Roteiro sem a declaração (B2, B7, B9).
24. Fita sem o preço que executa (B2, B7, B9).
25. Cautela de outra perna desfaz o bloqueio, variante do revisor (G21).

## 7. Critérios de parada

Pare e relate se:

- a `main` diferir de `fb95fb0` fora de `docs/04_MEM/current_state.md`;
- algum bloco do `verifica.sh` sair diferente de zero;
- algum esperado do §3.6 ou do §4 não reproduzir;
- mudar qualquer arquivo de saída das seis sessões antigas, ou alguma âncora;
- mudar algum teste, auxiliar ou constante fora dos listados no §4.1;
- for preciso tocar em arquivo da lista «Não muda» do §0.5;
- `tests/integration` der resultado diferente da linha de base (as mesmas 4 falhas, pelos
  IDs).

**Trava de sequência:** o DL4-PR04 não começa antes do DL4-PR03E2. Entre os dois PRs, a tela
não mostra o aviso de verificação que o Adendo 2 exige.

**Adendos:** vale a pré-autorização de Francisco de 25/11/2026 (restaurar regra que o
cartão já declara, ou fortalecer teste e mutante). Fora disso, Francisco decide.

**Reversão:** reverter o commit verde devolve a recusa; as fixtures e os testes saem com o
vermelho. Nenhuma boleta antiga é afetada em nenhum dos dois sentidos.

## 8. Entrega

1. **PR em rascunho aberto antes do primeiro commit de código.**
2. **Commit vermelho:** os cinco arquivos de teste e as duas fixtures novas. Confira 17 e 715.
3. **Commit verde:** os quatro arquivos de produção e o esquema da prévia.
4. `bash DL4-PR03E1_verifica.sh <patch>` no Mac arm64 em clone limpo e no contêiner Linux.
   Cole a saída inteira na descrição do PR. Todos os blocos em zero.
5. Integração só no contêiner: as mesmas 4 falhas conhecidas, pelos IDs.
6. Os 27 mutantes do §6, com a lista de quem derrubou cada um.
7. Copie este cartão para o caminho do §2. Não edite `current_state.md`.
8. Skill `quimera-lab-review` e simplificação v0.2 na cabeça publicada.

**Revisor:** suíte, tipagem e mutantes em ambiente próprio. Além do cartão, três ataques
pedidos:

1. concorrência real: duas linhas de execução reservando a mesma venda declarada;
2. uma boleta mista em que a compra é **rejeitada**: a venda declarada já saiu; conferir
   estado, recibo e bruto;
3. reler `_capacity` e `_admission` procurando caminho em que uma venda **coberta** ganhe
   capacidade por existir uma declarada na mesma conta.

## 9. Decisões

### 9.1 Do planejador, que Francisco pode vetar

| # | Decisão | Por quê |
|---|---|---|
| D1 | Declaração que contradiz cobertura rastreada é **recusada**, não ignorada | se o QUIMERA vê a proteção, a venda é coberta e segue a regra de sempre. Aceitar as duas coisas criaria uma venda coberta que sai sem esperar a compra |
| D2 | Na boleta mista, a venda declarada sai junto das compras, sem esperá-las | Adendo 2, A2.3: ela não depende de compra nenhuma |
| D3 | O recibo grava `protection` nulo na ordem declarada | distingue, sem campo novo, de «vendi meu próprio saldo» |
| D4 | Exposição 0 na boleta só com vendas | não há desembolso; o risco dessa boleta é outro, e a tela do E2 o diz |
| D5 | A sessão nova é a mais simples possível: uma perna | a mistura fica coberta pelos testes do motor; a sessão serve à tela e ao gabarito do E2 |
| D6 | O nome do campo é `untracked_sales` | diz o que é sem dizer «descoberta», que o QUIMERA não sabe afirmar |

### 9.2 De Francisco, já tomadas

- Adendo 2 à ADR-0024, integrado por ele em `fb95fb0`.
- As escolhas V1 a V4 da especificação e o alcance estão no texto do Adendo 2 que ele
  aprovou: declarada e não inferida; sai na confirmação; perna de um tipo só; garantia não
  estimada é aviso; simulador e leitura.
- S-1 (idade antiga sempre em laranja): entra no E2.

## 10. Depois deste cartão

**DL4-PR03E2 — visão e tela:** visão formato 3 com a declaração por perna; aviso de
verificação em texto; «perda ilimitada» por extenso e perda máxima da put em reais; rótulo
do desembolso reescrito para boleta sem compra; S-1; acertos T1 a T3; gabarito da
`bova_descoberta`. Depois dele, DL4-PR04.

Pendências sem cartão: o recibo não registra confirmação sob cautela; o motor ignora o
multiplicador do contrato em valores em reais; validador da curva em `ExpiryView`; as 4
falhas de `tests/integration`; a docstring de `series_code`; a fonte do spread do DL4-PR07;
nome da sessão `bova_vencida`; política de limpeza de ramos.
