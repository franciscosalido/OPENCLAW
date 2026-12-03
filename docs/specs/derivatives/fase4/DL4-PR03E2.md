# DL4-PR03E2 — Supercartão: a venda declarada na visão e na tela, e os acertos de tela

**Data:** 03/12/2026 · **Autor:** Claude (planejador) · **Implementa:** qualquer agente
**Base:** `main` = `cf38aba` (DL4-PR03E1D integrado, PR #209), ou a `main` seguinte se a
diferença for só `docs/04_MEM/current_state.md`.
**PR novo**, em rascunho. Fecha o DL4-PR03E. Depois dele, DL4-PR04.

> **Liberado para o implementador.** Não há decisão pendente de Francisco. As escolhas do
> planejador estão no §9 e ele pode vetar qualquer uma.

**Origem:**

- `DL4-PR03E_ESPECIFICACAO.md`, critérios 7, 9 e 10, e os acertos T1 a T3 do §7.
- ADR-0024, Adendo 2, A2.3 (aviso de verificação e risco por extenso) e A2.4 (garantia).
- `RELATORIO_REVISOR_DL4-PR03E1D_2e95912.md`: L-3, L-4 e N-6, por adendo pré-autorizado, e
  a redação do critério de integração.
- S-1 do revisor do DL4-PR03D, aceita por Francisco em 29/11/2026.

## Anexos (conferidos pelo planejador no local, antes de liberar)

No Mac: `~/projetos/OPENCLAW/reports/fase04/DL4-PR03E2/planejador/`.

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E2_PROTOTIPO.patch` | `64c784a8bf0a885b239e77b11a494c2220b0bd367989cbe423ba3dc1d0abcd35` |
| `DL4-PR03E2_verifica.sh` | `559cecdd11d73afab38db5ead30433b0e6e66d364d901c4cb6d4a18ab3b66c47` |
| `DL4_PR03E2_mutantes.py` | `991c3e0eddfeda501fb4ce764b95bc930c14fbadeabda278942852d33fc69ef5` |
| `DL4_PR03E2_mede_telas.py` | `a020176cac1eaddbcd78061664eca866e77384f1997097172f6c11d72408bf7b` |
| `DL4-PR03E2_tela_bova_descoberta_1280.png` | `5ec08038b1893f9251003ffde5b13725c9fa8ee31569d2562f743c6cb4a27ed0` |
| `DL4-PR03E2_tela_bova_descoberta_390.png` | `b4ddaded9aaa638b05e718bf58677a466c7e28825ef705f8c1cff9cb76800c72` |
| `DL4-PR03E2_tela_bova_adverso_1280.png` | `e475e4591a3f91fa0e195acb06bc3463642087bd128afe88128b8cecfb31a3be` |

Os dois `.py` e as três imagens não entram no Git. O `mede_telas.py` pede `playwright` e
Chromium; se não houver, relate e siga (§8, item 6).

## 0. Especificação

### 0.1 Objetivo, em uma frase verificável

Na foto da `bova_descoberta`, quem lê só a tela responde as seis perguntas do gabarito,
vê em texto que a venda é «sem cobertura rastreada» e que a perda no vencimento é
ilimitada; e a tabela de cotações cabe em 1.280 px.

### 0.2 Critérios de sucesso (todos medidos; ver §5)

1. Gabarito com **quatro fotos e 24 respostas**; as 18 antigas não mudam um caractere.
2. Portão: **11.761 aprovados, 16 pulados** (11.758 da base mais 3).
3. Boleta: **737**.
4. As sete sessões: os 15 arquivos de saída idênticos à base.
5. As quatro telas com os bytes do §5.
6. Vermelho: **14 falham, 723 passam**, sem erro de coleta.
7. Mutantes: 42 novos derrubados; as três listas do revisor (B, C e D) reaplicadas (§6).
8. Tabela de cotações: de 1.422 px para **1.197 a 1.206 px**; cabe na caixa de 1.240 px.

### 0.3 O que acontece hoje (conferido em `cf38aba`)

- A visão não diz qual perna foi declarada. A tela da `bova_descoberta` não menciona
  «sem cobertura rastreada» em lugar nenhum.
- O pior resultado aparece como «ilimitado», sem dizer que é perda.
- «Desembolso se só a compra executar: R$ 0,00» numa boleta que não tem compra.
- A idade antiga herda a cor do nível da guarda: com a perna bloqueada por leilão, a idade
  fica em marca-texto e atribui o bloqueio à causa errada (S-1).
- T1: a tabela pede 1.422 px; em 1.280 px a coluna «Guarda da perna» some para a direita.
- T2: em 390 px o cartão «Destino» fica sobre o título.
- T3: na `bova_adverso`, o rótulo «-R$ 240,00» fica a 1,1 px da linha do equilíbrio.
- O gabarito não tem a foto da `bova_descoberta`.

### 0.4 O que este cartão entrega

1. **Visão formato 3:** cada perna ganha `sem_cobertura_rastreada`.
2. **Tela:** marca na perna, aviso de verificação, «perda ilimitada» e «ganho ilimitado»
   por extenso, «não há compra nesta boleta», S-1, T1, T2 e T3.
3. **Gabarito:** a quarta foto, com seis respostas.
4. **Só teste, por adendo pré-autorizado:** L-3 e L-4 (REV-D1 a REV-D3) e N-6.

### 0.5 Não-objetivos

| Fora | Por quê |
|---|---|
| Qualquer mudança no motor (`sequencing.py`, `engine.py`, `guards.py`, `models.py`) | o E2 só lê |
| Bruto **projetado** com perna rejeitada (nota N-1 do revisor do E1) | a tela não mostra bruto projetado, só o teto; o projetado é do recibo e dos saldos do M2 |
| Estimar garantia | Adendo 2, A2.4: na modalidade A é aviso. O texto diz que não foi estimada |
| Validador que amarre curva e equilíbrios em `ExpiryView` | pendência antiga; o S16 usa essa folga para testar o T3 |
| Desenhar «perda ilimitada» na curva | o texto do Risco já diz; mexer no desenho pede outra rodada de medição |
| Confirmar pela tela, terminal ou página | DL4-PR04 |

Não muda: os roteiros e as fitas das sete sessões, o recibo, o resumo criptográfico,
`current_state.md`. Nenhuma dependência nova.

### 0.6 Riscos

| Risco | Mitigação |
|---|---|
| Mudar o formato da visão quebra quem lê o formato 2 | só a tela e os testes leem; o formato 2 passa a ser recusado (W1, V15) e o esquema publicado é regerado |
| O aviso virar bloqueio sem querer | S18: «Pode confirmar» continua; a classe é cautela; mutante 22 |
| Aviso em boleta que não declarou nada | S18 confere as três travas; mutantes 5, 19 e 20 |
| Texto novo da tela esbarrar na regra de página inerte | o S7 segue passando; o texto não tem « on» nem endereço |

## 2. Arquivos e tetos

| Arquivo | O que muda | Linhas (teto) |
|---|---|---|
| `backend/derivatives/ticket/view.py` | formato 3; campo novo por perna | 296 (300) |
| `backend/derivatives/ticket/screen.py` | marca, aviso, textos, S-1, T1, T2 | 275 (280) |
| `backend/derivatives/ticket/screen_draw.py` | T3 | 82 (85) |
| `docs/specs/derivatives/fase4/schemas/visao.schema.json` | regerado | — |
| `tests/fixtures/…/sessions/bova.gabarito.json` | quarta foto | — |
| `tests/unit/derivatives/ticket/test_view.py`, `test_screen.py`, `test_bova_sessions.py` | §4 | — |
| `tests/unit/derivatives/ticket/test_sequencing.py`, `test_engine.py` | L-3, L-4, N-6 | — |
| `docs/specs/derivatives/fase4/DL4-PR03E2.md` | cópia deste cartão | — |

## 3. Regra

### 3.1 Visão

- `formato` passa a aceitar só o inteiro **3**.
- `LegView` ganha `sem_cobertura_rastreada: bool`, logo depois de `lado_rotulo`. Vale
  verdadeiro quando a série da perna está na lista de vendas declaradas da prévia.
- Nada mais muda na visão. O risco da put vendida (perda até strike × quantidade menos o
  prêmio) e o da call vendida (perda sem teto) já saem do perfil.

### 3.2 Tela

| # | Onde | Regra |
|---|---|---|
| 1 | célula «Lado» | a perna declarada ganha, abaixo da etiqueta, o texto «sem cobertura rastreada», em cautela (laranja). Campo `pernas.N.sem_cobertura_rastreada` |
| 2 | bloco «Pode confirmar agora?» | se alguma perna é declarada, um parágrafo em cautela, dentro do bloco, depois das guardas. Campo `verificacao` |
| 3 | Risco, pior resultado | sem teto: «perda ilimitada», em cautela |
| 4 | Risco, melhor resultado | sem teto: «ganho ilimitado», sem marca |
| 5 | Risco, desembolso | boleta sem perna de compra: «não há compra nesta boleta» |
| 6 | idade da cotação (S-1) | com «cotação antiga» na guarda da perna, a idade fica **sempre** em cautela; o marca-texto do bloqueio fica só na coluna da guarda |
| 7 | tabela (T1) | sai a coluna «Data» (a data está na legenda); colunas com 0,45 rem de cada lado; guarda com largura mínima de 9 rem; a linha «sem cotação» ocupa 6 colunas |
| 8 | cabeçalho (T2) | abaixo de 700 px o cartão «Destino» desce para baixo do título |
| 9 | curva (T3) | o rótulo do valor de um vértice se afasta da linha de equilíbrio que estiver a menos de 48 unidades do desenho: 6 unidades para o lado oposto, ancorado pela ponta. A 48 ou mais, fica centrado. Com duas linhas perto, vale a mais próxima |

**Texto do aviso de verificação**, literal:

> Cuidado: venda sem cobertura rastreada de BOVAA1600. O QUIMERA não confirma a cobertura
> nem estima a garantia. Quem verifica é você, antes de confirmar.

Com mais de uma série declarada, elas vêm separadas por vírgula, na ordem das pernas.

O aviso não bloqueia: «Pode confirmar» continua igual. Ele continua na tela depois da
confirmação.

## 4. Cenários

Lista extraída por comparação função a função entre `cf38aba` e o protótipo.

### 4.1 Gabarito: a quarta foto

`bova_descoberta`, 1 passo, avança até 2, boleta T1, 14:00:02.

| # | Resposta do leitor do JSON | Resposta lida da tela |
|---|---|---|
| 1 | Venda 100 BOVAA1600 (CALL 160.00) a 0.95, sem cobertura rastreada | Venda 100 BOVAA1600 Call BOVA11 160,00 a 0,95, sem cobertura rastreada |
| 2 | recebe no mínimo 95.00; bruto até 95.00 | Recebe no mínimo R$ 95,00; teto bruto R$ 95,00 |
| 3 | não há compra nesta boleta; pior resultado no vencimento perda ilimitada | desembolso não há compra nesta boleta; pior resultado perda ilimitada |
| 4 | BOVAA1600 1.0 s; foto bova-descoberta-2 | 1,0 s; foto bova-descoberta-2 |
| 5 | OK: sem aviso | Sem aviso |
| 6 | pode confirmar | Pode confirmar |

SHA-256 do gabarito novo: `a3d18f62cb7a67b6d4962d75c03e76289baae1fcdbab8e71866ec1c76966f48a`.
As perguntas não mudam.

### 4.2 Testes que mudam

| Teste | O que muda |
|---|---|
| V15 (`test_view`) | formato 3; recusa 2 e 4; SHA do esquema `1096befa14b30fb9…` |
| B2 (`test_bova_sessions`) | quatro fotos, 24 respostas, SHA do gabarito |
| B8 | só a docstring («vinte e quatro») |
| S2 (`test_screen`) | roda nas quatro fotos; sem `cotacao.data`; campos novos da declarada |
| S4 | «ganho ilimitado», sem marca; a linha sem cotação ocupa 6 colunas |
| S12 | ordem e cabeçalho sem «Data»; toda linha da tabela soma as 15 colunas; a nota do destino sai escapada |
| S16 | âncora e posição do rótulo de valor nas três travas e em nove casos de equilíbrio (T3) |
| SC4 (`test_sequencing`) | L-4: A 10, B 0, par (A, B), declara B → recusa |
| SC14 | L-3: boleta mista (compra B e declara A) contra compra de A, nas duas ordens |
| SC11 (`test_engine`) | N-6: o motor da boleta recusada fica sem prévia |

Auxiliares e constantes: `custom` e `answers` (`test_view`); `six` e `SCREENS`
(`test_screen`); `GABARITO_SHA` e `ANSWERS` (`test_bova_sessions`).

- `custom` ganha `untracked` e `kinds` (opcionais).
- `answers` e `six` passam a dizer a declaração, «não há compra» e «perda ilimitada», e
  `six` aceita qualquer número de pernas. **Para as três travas, a saída é idêntica.**

### 4.3 Testes renomeados (4)

| Sai | Entra |
|---|---|
| `test_w1_format_two_is_an_integer_and_nothing_else` | `test_w1_format_three_is_an_integer_and_nothing_else` |
| `test_s1_eighteen_answers_are_on_the_screen` | `test_s1_twenty_four_answers_are_on_the_screen` |
| `test_s13_age_is_marked_only_by_the_guard_and_with_its_level` | `test_s13_age_is_marked_only_by_the_guard_and_always_as_caution` |
| `test_b3_view_gives_the_eighteen_answers` | `test_b3_view_gives_the_twenty_four_answers` |

O S13 muda um esperado: com a guarda forçada a BLOCKED, a idade fica em cautela e a guarda
em marca-texto.

### 4.4 Testes novos (3)

**W10 (`test_view`).** `test_w10_declared_sale_is_marked_leg_by_leg_and_shows_its_expiry_risk`.

- Mista (compra A, vende B coberta, vende C declarada): `[A não, B não, C sim]`.
- Trava comum: `[não, não]`.
- O campo vem depois de `lado_rotulo`; sem ele, a visão é recusada.
- Venda declarada de 10 A a 0,95, strike 10, sozinha:

| Tipo | Desembolso | Pior resultado | Perda ilimitada | Melhor |
|---|---|---|---|---|
| CALL | 0 | nulo | sim | 9,50 |
| PUT | 0 | −90,50 | não | 9,50 |

**S18 (`test_screen`).** `test_s18_declared_sale_is_said_on_the_leg_and_in_the_verdict`.

- `bova_descoberta`: marca na perna, com as classes `sem` e `cautela`; aviso com o texto
  literal do §3.2 e as classes `verificacao` e `cautela`, dentro do bloco do veredito e
  depois do avanço; «Pode confirmar» sem marca; «não há compra nesta boleta»; «perda
  ilimitada» em cautela.
- Depois de concluída (2 passos, avança até 3, 14:00:04): o aviso continua igual.
- Nas três travas: nenhum aviso, nenhuma marca, desembolso em reais.
- Put declarada: «-R$ 90,50» em vermelho.
- Mista com C e D declaradas: «…rastreada de C, D. O QUIMERA…»; marcas só nas pernas 2 e
  3; desembolso «R$ 10,00»; «perda ilimitada».

**S19 (`test_screen`).** `test_s19_narrow_screens_stack_the_header_and_the_table_drops_the_date`:
as três regras de estilo do §3.2 estão na página; «Data» não aparece; a data do pregão
aparece 3 vezes e a do vencimento 2.

### 4.5 Vermelho

Testes novos, gabarito novo e a produção de `cf38aba`: **14 falham, 723 passam, nenhum
erro de coleta**. Falham B3, B8, S1, S2, S4, S12, S13, S16, S18, S19, V14, V15, W1 e W10.

O SC4, o SC11 e o SC14 passam nas duas produções: são reforço de teste. A prova deles são
os mutantes 67, 68 e 69. O esquema publicado é regerado no commit verde.

## 5. Evidência do planejador

`cf38aba`, Linux x86_64 nativo, Python 3.12.3.

- **`verifica.sh` rodado inteiro**, suíte completa incluída, com `ALL_PROXY` definido: 25
  blocos em zero.
- **Portão:** **11.761 aprovados, 16 pulados, 261 subtestes**, código 0. Boleta: 737.
- `mypy --strict` limpo em 185 arquivos; `pyright` 0 erros; arquitetura limpa.
- **Sete sessões:** os 15 arquivos idênticos à base; âncora da `bova_descoberta` inalterada.
- **Vermelho medido:** 14 e 723.

**As quatro telas** (1 passo, boleta T1):

| Sessão | Avança até | Instante | SHA-256 |
|---|---|---|---|
| `bova_calmo` | 2 | 14:00:02 | `a38364a7a81ca33ef2bf99bc4dc6e4a8e99751731e6dcff35985aecd373b263b` |
| `bova_vencida` | 3 | 14:00:20 | `b5f2cea93a1774e5e8b4a0e489ebefdfc32086699cf1334ce1a6bb70e3555fdb` |
| `bova_adverso` | 2 | 14:00:02 | `b9807494fde328f5713e5f8e6ced67c4366cbd759d4abd4a86e1a2fc36435943` |
| `bova_descoberta` | 2 | 14:00:02 | `0daae5762827bd1d8b5134b2528d4a5497bb352b04f85e7d78bddec138ecdc87` |

**Medido no navegador** (Chromium, cinco larguras: 390, 700, 1.024, 1.280 e 1.600 px):

| Medida | Base | Protótipo |
|---|---|---|
| T1: largura pedida pela tabela | 1.422 px | 1.197 px (1.206 na `bova_vencida`) |
| T1: «Guarda da perna» visível sem rolar em 1.280 px | não | sim, nas quatro telas |
| T2: «Destino» em 390 px | sobre o título | abaixo do título |
| T3: do rótulo «-R$ 240,00» à linha do equilíbrio, em 1.280 px | 1,1 px | 42,8 px |
| T3: o mesmo, em 390 px | 0,1 px | 23,0 px |

Abaixo de 1.280 px a tabela continua rolando dentro da própria caixa, como antes; a página
não rola para o lado em nenhuma largura.

**Sobra, anterior a este cartão:** em 390 px, na `bova_adverso`, o rótulo do strike
«155,00» e o do equilíbrio «156,20» se tocam em mais de 1 px. É igual na base e não é o
T3. Fica nas pendências.

**Conferência da quarta foto pelo planejador:** li as seis respostas na imagem da tela em
1.280 px e elas batem com o gabarito. Não é prova de uso com humano.

**Não conferido:** Mac arm64; `tests/integration`; as provas REV do revisor (não tenho os
arquivos; as entradas de REV-D1 a REV-D3 vieram do relatório).

## 6. Mutantes

Um por vez, sem bytecode, em cópia com linha de base de 737. Conta só teste que falha.

### 6.1 Novos: 42 de 42 derrubados

`DL4_PR03E2_mutantes.py` os aplica e diz quem derruba cada um.

| # | Assunto | Quem derruba |
|---|---|---|
| 1 a 3 | visão: nenhuma perna, toda perna ou toda venda marcada | B3, B8, S1, S2, S5, S12, S18, V14, W10 |
| 4 | visão: formato 2 ainda aceito | V15, W1 |
| 5 a 7 | tela: marca em toda perna, em nenhuma, ou sem cautela | S1, S2, S5, S12, S18 |
| 8, 9 | S-1: idade volta ao nível da guarda, ou vira marca-texto | S13 |
| 10 a 13 | «perda ilimitada» sem cautela; ganho em cautela; volta a «ilimitado»; ganho dito como perda | S1, S2, S4, S18 |
| 14 a 17 | desembolso: sempre em reais; nunca; decidido pela venda; exige todas compradas | S1, S2, S18 |
| 18 a 24 | aviso: nunca; lista toda venda; lista toda perna; sem cautela; como bloqueio; sem a frase da garantia; fora do bloco do veredito | S2, S5, S18 |
| 25, 26 | T1: linha sem cotação com 7 colunas; «Data» de volta | S4, S12, S19 |
| 27 a 29 | T2 sem a regra; T1 sem o aperto; guarda com 12 rem | S19 |
| 30 a 39 | T3: folga 40 e 60; folga inclusiva; nunca se afasta; foge para o lado da linha; linha sobre o vértice; deslocamento zero à esquerda e à direita; só a direita conta; com duas linhas, vale a primeira | S16 |
| 67, 68 | L-3: o livro ignora a declarada de boleta mista, nas duas consultas | SC14 |
| 69 | L-4: ponta vendida aceita quando a asa cobre a venda | SC4 |

### 6.2 As listas do revisor, reaplicadas nesta árvore

Peguei os scripts do revisor em `reports/fase04/` e os rodei com as âncoras atualizadas.

| Lista | Total | Resultado |
|---|---|---|
| `DL4-PR03C/…/mutants40.py` (40 + R1 a R8) | 48 | **48 derrubados**. O R4 (nota do destino sem escape) só caía pelas provas REV; o S12 agora o derruba |
| `DL4-PR03D/…/mutants24.py` (24 + R1 a R4) | 28 | **28 derrubados** |
| `DL4-PR03B/…/mutants23.py` (23 + R1 a R3) | 26 | 24 por asserção; o 20 por erro de coleta, como antes; **o R1 é equivalente** |

Âncoras que mudaram: a linha da idade antiga (agora `stale = "cautela" if STALE_QUOTE …`);
o teste de janela dos equilíbrios (agora dentro da lista `evens`); o fim da célula «Lado»;
o `Literal[3]`.

O R1 da lista B («formato aceita `bool`») troca `type(value) is not int` por `isinstance`.
`True` só é igual a 1, e o formato válido é 3, então o `Literal` o recusa do mesmo jeito.

### 6.3 Não reaplicados

Os mutantes do motor (E1 a E1D). `sequencing.py` e `engine.py` não mudam, e os testes
deles só ganharam asserções.

## 7. Critérios de parada

Pare e relate se:

- a `main` diferir de `cf38aba` fora de `docs/04_MEM/current_state.md`;
- algum anexo não estiver no local combinado ou o SHA-256 não bater;
- algum bloco do `verifica.sh` sair diferente de zero;
- algum esperado do §4 ou do §5 não reproduzir;
- mudar qualquer arquivo de saída das sete sessões, ou alguma das 18 respostas antigas;
- mudar teste, auxiliar ou constante fora da lista do §4, ou for preciso tocar outro
  arquivo de produção;
- **`tests/integration` falhar em algum teste que não falha na base `cf38aba`, medida no
  mesmo ambiente e comparada pelos IDs.** Não há número fixo de falhas esperado.

**Ambiente:** portão sem `ALL_PROXY` e `all_proxy`; o script remove as duas. Não instalar
`socksio`. O portão Linux roda em Linux nativo ou em imagem `arm64`, nunca em `amd64`
emulado no Mac.

**Reversão:** reverter o commit verde devolve a visão formato 2 e a tela de `cf38aba`.

## 8. Entrega

1. PR em rascunho aberto antes do primeiro commit de código.
2. **Commit vermelho:** os cinco arquivos de teste e o gabarito. Confira 14 e 723.
3. **Commit verde:** `view.py`, `screen.py`, `screen_draw.py` e o esquema regerado.
4. `bash DL4-PR03E2_verifica.sh <patch>` no Mac arm64 em clone limpo e em Linux nativo.
   Saída inteira na descrição do PR. Todos os blocos em zero.
5. Integração no contêiner, na base e na cabeça, no mesmo ambiente: os IDs que falham.
6. `DL4_PR03E2_mede_telas.py` nas quatro telas, se houver navegador: a tabela das cinco
   larguras. Sem navegador, diga isso; o revisor mede.
7. `DL4_PR03E2_mutantes.py` em cópia: 42 de 42.
8. Copie este cartão para o caminho do §2. Não edite `current_state.md`.

**Revisor:** suíte, tipagem e mutantes em ambiente próprio, mais o revisor de contexto
zerado. Três ataques pedidos, além dos que rodei:

1. achar uma visão válida em que a tela mostre o aviso sem perna declarada, ou perna
   declarada sem o aviso;
2. achar largura entre 1.240 e 1.600 px em que a coluna «Guarda da perna» fique cortada,
   com guarda de três motivos na perna;
3. achar curva em que o rótulo deslocado pelo T3 saia da área do desenho ou cubra outro
   rótulo de valor.

**Prova de uso do M1, quarta foto:** fica para Francisco, quando quiser: abrir a tela da
`bova_descoberta` e responder as seis perguntas. As três telas anexadas servem de prévia.

## 9. Decisões

### 9.1 De Francisco, já tomadas

- 29/11/2026: S-1, idade antiga sempre em laranja.
- Adendo 2 da ADR-0024: aviso de verificação obrigatório, em texto; «Cuidado», não
  «Bloqueado»; perda ilimitada por extenso; garantia não estimada é aviso.

### 9.2 Do planejador, que Francisco pode vetar

| # | Decisão | Por quê |
|---|---|---|
| D1 | O texto do aviso (§3.2) | diz as três coisas que o Adendo 2 pede: quem não confirma, quem verifica e que a garantia não foi estimada |
| D2 | O aviso fica dentro do bloco «Pode confirmar agora?» | é a revisão final; é onde o olho está antes do clique |
| D3 | «perda ilimitada» em laranja | é «Cuidado»; vermelho continua só em número negativo |
| D4 | A visão só ganha o campo por perna; o texto do aviso é da tela | a visão traduz fato do motor; redação é apresentação |
| D5 | Sai a coluna «Data» da tabela | a legenda já traz a data; é o que faz a tabela caber |
| D6 | As perguntas do gabarito não mudam; a declaração entra na resposta 1 | manter as 18 respostas antigas idênticas |
| D7 | L-3, L-4 e N-6 entram aqui, e não em PR próprio | só reforçam teste; evita mais um ciclo |
| D8 | O aviso continua na tela depois da confirmação | a boleta concluída ainda é uma venda sem cobertura rastreada |

## 10. Depois deste cartão

**DL4-PR04.** Antes dele, Francisco responde a L2: a confirmação é por terminal ou por
página.

Pendências sem cartão: rolagem coberta; foto com vendida de duas proteções depois de
execução (N-4 e N-4b); `reserve` e `confirm_buy` sem `admit`; recompra da série declarada
na mesma foto; rótulo do strike e do equilíbrio se tocam em 390 px; ajuste do harness de
integração (`uv` fora do ambiente do lock, N-5); o recibo não registra confirmação sob
cautela; o motor ignora o multiplicador em valores em reais; validador da curva em
`ExpiryView`; a docstring de `series_code`; a fonte do spread do DL4-PR07; nome da sessão
`bova_vencida`; política de limpeza de ramos.
