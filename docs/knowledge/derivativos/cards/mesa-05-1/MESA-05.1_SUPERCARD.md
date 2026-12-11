---
type: Implementation Card
title: MESA-05.1 — núcleo de leitura de Posições e Recibo
description: Supercartão do planejador. Duas visões tipadas (receipt_view, positions_view), 6 arquivos novos, aplicação remota em PR de rascunho sobre a main 9c15aa7; o prompt do implementador está no §10.
tags: [derivativos, mesa, fase4, cartao, implementador]
status: stable
generated: { by: claude/fable-5.2, at: 2026-12-11T17:40:00Z }
sources:
  - id: patch-vermelho
    resource: /derivativos/cards/mesa-05-1/MESA-05.1_VERMELHO.patch
    title: Patch do commit vermelho (SHA-256 f83f7fa9…b128)
  - id: patch-verde
    resource: /derivativos/cards/mesa-05-1/MESA-05.1_VERDE.patch
    title: Patch do commit verde (SHA-256 82dcac17…1399)
---

# MESA-05.1 — Supercartão: núcleo de leitura de Posições e Recibo

- **Data:** 2026-12-11 (UTC). **Autor:** Claude (planejador). **Dono das decisões:** Francisco.
- **Origem:** pedido do revisor de 11/12/2026 («GO remoto» do Adendo 1 ao MESA-04B, relatório
  `RELATORIO_REVISOR_MESA-04B_AD1_eda841f.md`), com sete condições. Marco: **M2** do
  `FASE4_BLUEPRINT` («o recibo é consultável na tela, com a verificação da cadeia visível»). Este
  cartão entrega o **núcleo de leitura**; a tela é o MESA-05.2.
- **Onde:** ramo **novo** `feat/mesa-05-1-posicoes-e-recibo`, sobre a `main` `9c15aa7`
  (árvore `4bd8d38`). PR **próprio, em rascunho**. Dois commits: vermelho e verde. Não é PR
  empilhado e não depende do PR #227.
- **Tudo em simulador D0.** Nenhuma corretora, ordem de verdade, token, senha ou chamada à OpLab.
  As visões só leem: não decidem, não confirmam, não escrevem no recibo. O motor e o portão humano
  ficam como estão.
- **Para o implementador:** o bloco do §10 (aplicação **remota**, pelo conector). Nada roda no Mac
  agora. A rodada presencial (§11) é depois, na mesma visita do Adendo 2 e do 04B.
- **Integração:** só depois do 04B (o STOP-B do 04B vigia `ticket/`). Ordem fixa:
  Adendo 2 → 04B → **05.1** → 05.2.

## 1. Em uma tela

| O quê | Como ficou |
|---|---|
| Arquivos | **6, todos novos.** 2 módulos em `backend/derivatives/ticket/`, 2 esquemas JSON publicados, 2 arquivos de teste. Nenhum arquivo existente muda. Nada em `desk/`, em `scripts/`, em `tests/architecture/` nem nas fitas. |
| Recibo | `receipt_view(session, ticket)` e `receipt_rows_view(ticket, linhas, expected_head=None)` → `ReceiptView`: **ÍNTEGRO** (todos os eventos, em ordem, com a cabeça) ou **ADULTERADO** (nenhum evento; só o motivo literal de `load_rows`). |
| Posições | `positions_view(session, ticket, now)` → `PositionsView`: por série, saldo da foto inicial, o que a boleta executou (lado, unidades, preço médio do motor) e o saldo resultante. |
| Recusa | Sempre **tipada e com palavras** (`ReceiptViewRefusal`, `PositionsRefusal`), nunca um número no lugar. Ausente é `None` ou linha que não existe; nunca zero. |
| Números | `Decimal` do começo ao fim. Nenhum `float`. O preço médio é o que o motor informa (4 casas); a visão não recalcula. |
| Caminhos | Disjuntos dos 6 do Adendo 2 e dos 19 do 04B: o roteiro prova nos dois sentidos (`comm -23` e `comm -13`), contra o que o ramo toca de fato. |
| Testes | 26 funções novas (44 casos). Vermelho: **44 falham, 1.328 passam, 0 erros de coleta**. Verde: **1.372 passam**. |
| Mutantes | **61 derrubados por falha de teste**; controle INVALIDO. |
| Árvores | vermelho `c8ff8e807721743f60df550e9bb5a8710074db77` · verde `7ae2229276a52c5a4dd1ba1ee892e40565472f90` |
| Junção prevista (sobre `fec0d29`) | `a828f82d2be2ebdd6b8e84380f976042e1042b0e`: 1.441 passam; suíte 12.455 / 16 pulados |

## 2. O que eu conferi antes de desenhar

- **GO do revisor, no GitHub:** PR #227 em rascunho, cabeça `eda841f`, árvore `fccd0c3`, 4 commits
  sobre `9c15aa7` (árvores `fea56f1`, `1ed983b`, `f709e60`, `fccd0c3`). `main` = `9c15aa7`.
- **O que a `main` já tem e este cartão só lê** (lido no código, não no relatório):
  - `receipt.py`: cadeia de hashes só de acréscimo; `load_rows(linhas, expected_head=)` devolve os
    eventos ou levanta `ReceiptError` com três frases literais: «recibo vazio, adulterado ou
    incompleto», «linha de recibo inválida», «formato de recibo desconhecido». O próprio módulo
    avisa: só um hash externo conhecido detecta truncamento.
  - `engine.py`: as chaves que o motor grava no conteúdo de um evento são 17. O evento de prévia
    tem outro formato (`preview` + `digest`) e **não traz o nome da boleta**.
  - `session.py`: `receipt(ticket)` devolve cópia; `summary()` traz conta, eventos e hash do
    recibo por boleta; `check_time(now)` é o relógio do replay.
  - `engine.reading(now).position` (a foto: conta e séries, em unidades) e `engine.legs()`
    (por perna: lado, executado, média com 4 casas). Saldo e execução estão na mesma unidade.
  - `view.py`: a convenção que este cartão repete (modelos congelados, `formato` inteiro, aviso de
    simulado, esquema JSON publicado e preso por teste).
- **`test_ticket_boundaries.py` varre todo módulo de `ticket/`** (sem rede, sem relógio de parede,
  determinismo, só o portão emite decisão). Módulo novo ali **não pede registro**: nenhum arquivo
  de arquitetura precisa mudar. Já `test_desk_boundaries.py` tem lista fechada, e o Adendo 2 a
  edita: por isso nada deste cartão mora em `desk/`.
- **Blueprint da Mesa, não-objetivo:** «Regra nova de motor. Se a Mesa pedir número que o motor
  não tem, é cartão de motor à parte.» Foi o critério para o que ficou de fora (§4.3).

## 3. Requisitos

| # | Requisito | Como se mede (teste · primeiro mutante que ele derruba) |
|---|---|---|
| R1 | Só arquivos novos, fora de `desk/`. `session`, `receipt`, `view`, motor e scripts não mudam. | roteiro: `E_os_6_sao_arquivos_novos`, `E_mesa_scripts_arquitetura_fitas_e_dependencias_intocados` |
| R2 | Visões tipadas, sem HTML e sem servidor: modelos congelados, campo a mais recusado. A lista de imports de cada módulo é fechada por teste (só a boleta, `pydantic`, `json`, `decimal` e tipos): nada de Mesa, HTML ou rede; nenhum `open`. | rv10, rv12, pv9, pv12 |
| R3 | A cadeia do recibo é conferida por `load_rows`, e por **um caminho só**: a sessão viva passa pelas mesmas linhas gravadas. | rv2, rv3 · R11, R12, R37 |
| R4 | Recibo adulterado **não mostra evento algum**: sem contagem, sem cabeça; mostra o motivo literal de `load_rows` e devolve a âncora pedida. | rv3, rv11 · R12, R13, R14, R26–R28 |
| R5 | O limite da conferência está escrito e testado: **sem âncora, cortar o fim ou refazer a cadeia inteira passa**; com âncora, não. | rv4 · R11, R25 |
| R6 | Cada evento é uma linha, na ordem, com número, instante do recibo, evento, rótulo em português e o hash dele. | rv1, rv2, rv7, rv13 · R1, R24, R33 |
| R7 | Ausente não é zero: execução, quantidade e preço existem juntos e só em evento de execução; versão e resumo só em prévia; estado da ordem exige a ordem e exclui o estado da boleta. | rv1, rv6, rv11 · R7, R8, R15–R20 |
| R8 | Cadeia íntegra que a visão não sabe ler é **recusada com palavras**: campo desconhecido, evento de outra boleta, tipo errado, preço fora da forma que o motor grava. | rv5 · R2–R6, R9, R10, R34 |
| R9 | A visão **diz o nome do que guarda sem mostrar** (`nao_exibidos`). Se o motor passar a gravar uma chave nova, um teste acusa. | rv1, rv8 · R29, R32, R35 |
| R10 | Cada versão da prévia é uma linha, com o número e o resumo (digest) dela. | rv14 · R30, R31 |
| R11 | Posições: saldo = foto inicial + compras − vendas executadas pela boleta, em unidades; identidade da série (ativo, tipo, modalidade, strike, vencimento, multiplicador) vem da foto. | pv1, pv2, pv4 · Q1, Q9, Q10, Q17–Q22 |
| R12 | Ausente não é saldo zero: série sem saldo e sem execução **não tem linha**; ordem aberta sem execução não vira movimento; saldo que zera aparece como ZERADA. | pv3, pv4 · Q2, Q3, Q4, Q12 |
| R13 | Recusa tipada nas posições: outra boleta na mesma conta e execução em série fora da foto (`PositionsRefusal`); instante fora do relógio do replay (`SessionRefusal`, da própria sessão). | pv5, pv6, pv8 · Q5–Q8, Q16 |
| R14 | As visões nunca alteram sessão, motor ou recibo. | rv9, pv7 |
| R15 | `Decimal` sempre; o resultado não depende do contexto decimal de quem chama. | rv1, rv5, pv11 · R10, Q9 |
| R16 | Contrato publicado: esquema JSON de cada visão preso por bytes e por SHA; `formato` só aceita o inteiro 1; aviso de simulado presente; o modelo recusa visão que se contradiz. | rv10, rv11, pv9, pv10 · R21–R23, R36, Q13–Q15, Q23, Q24 |

Os mutantes rodam com parada na primeira falha: a coluna mostra o primeiro teste que derruba
cada um, não todos.

## 4. Desenho

### 4.1 Recibo — `backend/derivatives/ticket/receipt_view.py` (186 linhas; teto 190)

```python
receipt_rows_view(ticket: str, lines: Iterable[str], *, expected_head: str | None = None) -> ReceiptView
receipt_view(session: ReplaySession, ticket: str) -> ReceiptView   # = receipt_rows_view(ticket, dump_rows(session.receipt(ticket)))
```

`ReceiptView`: `formato` (1), `aviso`, `boleta`, `integridade` (`INTEGRO` | `ADULTERADO`),
`motivo`, `ancora`, `eventos`, `cabeca`, `linhas`.

`ReceiptEntry` (uma por evento): `seq`, `instante`, `evento`, `rotulo`, `estado_boleta`, `ordem`,
`estado_ordem`, `execucao`, `quantidade`, `preco`, `versao`, `resumo`, `motivo`, `fato`,
`nao_exibidos`, `hash`.

| O que o motor grava | O que a visão faz |
|---|---|
| `ticket`, `state`, `order_id`, `execution`, `quantity`, `price`, `reason`, `fact` | **mostra** (o estado vai para `estado_ordem` se houver ordem; senão, para `estado_boleta`) |
| `decision`, `request`, `protection`, `origin`, `gross`, `report`, `filled`, `series`, `evidence` | **guarda sem traduzir** e diz o nome em `nao_exibidos`. Entram no hash; a tradução deles não é deste cartão. |
| corpo da prévia | mostra `versao` e `resumo`; `nao_exibidos = ("preview",)` |
| qualquer outra chave | **recusa**: «campo desconhecido no recibo: …» |

Exemplo real (sessão `bova_parcial`, boleta T1, linha 5 de 10):

```json
{"seq": 5, "instante": "2026-11-25T14:00:04Z", "evento": "venue_fill", "rotulo": "Execução total",
 "estado_boleta": null, "ordem": "T1:BOVAA1500:1", "estado_ordem": "FILLED",
 "execucao": "T1:BOVAA1500:1#1", "quantidade": 200, "preco": "4.20", "versao": null,
 "resumo": null, "motivo": null, "fato": null, "nao_exibidos": ["gross"], "hash": "…"}
```

Rótulos dos 24 eventos (vetáveis, §5): Divergência · Fato externo · Pausa · Retomada · Prévia ·
Gatilho armado · Gatilho atingido · Confirmação · Boleta negada · Início da execução · Conclusão ·
Parada · Boleta expirada · Estado incerto · Conciliação · Pedido de cancelamento · Ordem aberta ·
Execução parcial · Execução total · Ordem cancelada · Cancelamento recusado, ordem aberta ·
Cancelamento recusado, ordem parcial · Ordem expirada · Ordem rejeitada.

### 4.2 Posições — `backend/derivatives/ticket/positions_view.py` (120 linhas; teto 125)

```python
positions_view(session: ReplaySession, ticket: str, now: datetime) -> PositionsView
```

`PositionsView`: `formato` (1), `aviso`, `boleta`, `conta`, `instante`, `linhas`.

`PositionRow`: `serie`, `ativo`, `tipo`, `modalidade`, `strike`, `vencimento`, `multiplicador`,
`saldo_inicial`, `movimento` (`lado`, `lado_rotulo`, `quantidade`, `preco_medio`) ou `None`,
`saldo`, `situacao` (`COMPRADA` | `VENDIDA` | `ZERADA`).

Exemplo real (`bova_parcial`): `BOVAA1500` 0 → compra de 200 a 4,2000 → **+200 COMPRADA**;
`BOVAA1550` 0 → venda de 100 a 2,1000 → **−100 VENDIDA**. O saldo cancelado da venda não é
posição: aparece no recibo («Ordem cancelada»). São as três coisas que o M2 pede; mostrá-las na
tela é o 05.2.

Conta feita à mão no teste pv4 (desmontagem): a série vendida (−10) é recomprada em 4 a 1,50 e
6 a 1,53, média 1,5180, e zera; continua na tela como ZERADA, porque teve execução. A série que
a boleta não toca fica com o saldo da foto.

### 4.3 Limites escritos (o que a visão **não** prova e **não** faz)

1. **Sem âncora, a conferência prova os elos, não o fim.** Cortar os últimos eventos ou refazer a
   cadeia inteira passa como íntegro. O teste rv4 afirma isso de propósito. De onde vem a âncora
   na tela (por exemplo, o `recibo_hash` do resumo da sessão) é escolha do 05.2.
2. **Recibo só com prévias não carrega o nome da boleta.** As linhas de um recibo assim, de outra
   boleta, passam sob qualquer nome. O nome só é conferido nos eventos que o motor assina com ele.
3. **Adulterado não diz onde quebrou.** `load_rows` não informa a linha; mostrar «os eventos até a
   quebra» pediria regra nova no motor. A visão fecha: não mostra nenhum.
4. **Posições de uma boleta só.** Se outra boleta usa a mesma conta (sessão `rapido`), a visão
   **recusa** com o nome da outra. Somar boletas é regra de consolidação: não inventei.
5. **Sem resultado financeiro.** Não há P/L, marcação a mercado, margem nem custo. O motor não tem
   esses números para posição; seria cartão de motor.
6. **O arquivo de fatos externos** (`fatos_externos.jsonl`) não é recibo de boleta: dado a
   `receipt_rows_view`, é recusado («campo desconhecido…»). Lê-lo fica fora.
7. **Boleta que a sessão não conhece** dá o `KeyError` da própria sessão, igual a `ticket_view`
   hoje. A visão não reembrulha erro da sessão; os testes rv9 e pv8 fixam isso.

## 5. Decisões humanas

Nenhuma bloqueia o cartão. Três escolhas minhas ficam **vetáveis** por Francisco; mudar qualquer
uma é um adendo pequeno (texto e teste literal), não muda o desenho:

- **V-1** os 24 rótulos em português (§4.1);
- **V-2** adulterado mostra só o motivo (limite 3);
- **V-3** posições recusam quando há outra boleta na conta (limite 4).

As decisões F-1, F-2 e F-3 do 04B continuam abertas e **não entram** aqui.

## 6. Árvores, contagens e blobs (medidos na nuvem; Linux x86_64, Python 3.12.3)

| Item | Valor |
|---|---|
| Base | `9c15aa7b8df85872c6a616499066d2b0ceae44b5`, árvore `4bd8d38d0ada5d0c4a5d761f7302c68eb2d06755` |
| Commits | 2: vermelho (2 arquivos de teste), verde (2 módulos + 2 esquemas) |
| Árvores | **`c8ff8e807721743f60df550e9bb5a8710074db77`** · **`7ae2229276a52c5a4dd1ba1ee892e40565472f90`** |
| Vermelho (Mesa, boleta e fronteiras) | **44 falham, 1.328 passam, 0 erros de coleta**; as 44 estão em 26 funções, todas as novas |
| Verde (o mesmo escopo) | **1.372 passam** (eram 1.328) |
| Suíte inteira | **12.386 passam, 16 pulados** (eram 12.342) |
| `mypy --strict` do portão / dos testes | 201 arquivos, sem erro / sem erro |
| `pyright` | 0 erros |
| Mutantes | **61 derrubados por falha de teste** (R 37, Q 24), nenhum por erro; controle INVALIDO |
| Tetos | `receipt_view.py` 186 de 190; `positions_view.py` 120 de 125 |

| Commit | Arquivo (novo) | Linhas | Blob |
|---|---|---|---|
| vermelho | `tests/unit/derivatives/ticket/test_receipt_view.py` | 470 | `ad7cb85374d0f83623b1c2ce71f5e9956b6f2a63` |
| vermelho | `tests/unit/derivatives/ticket/test_positions_view.py` | 320 | `ede84a5949d2d65b81f3ec485ab8e663296e3b5c` |
| verde | `backend/derivatives/ticket/receipt_view.py` | 186 | `aae9ab1612eb38e6261d61ee9f8cf2265c4d9583` |
| verde | `backend/derivatives/ticket/positions_view.py` | 120 | `86008b9f74fbaeb3a7f8d48580a1d7a470e2d4f5` |
| verde | `docs/specs/derivatives/fase4/schemas/recibo.schema.json` | 326 | `d57241fd011d89033c8af0a02b514d918a99c169` |
| verde | `docs/specs/derivatives/fase4/schemas/posicoes.schema.json` | 184 | `1efd6a52ef69670144cc12703ea471f61c10f75d` |

SHA-256 dos esquemas, presos nos testes: recibo `8d429a99…b15d`, posições `71d6fbee…2af4`.

**Vermelho que falha dentro do teste.** Os dois arquivos de teste importam os módulos novos
**dentro** de cada teste (`importlib.import_module`). No commit vermelho, os 1.328 testes que já
existiam passam e os 44 casos novos falham um a um; nenhum arquivo quebra na coleta.

## 7. Mutantes — `MESA_051_mutantes.py`

61 defeitos plantados, um por vez, numa cópia fora do repositório; cada um tem de ser derrubado
por **falha de teste** (pytest sai com 1, há linha FAILED, nenhuma ERROR).

- **R1–R37, recibo.** Rótulo trocado; fato ou motivo que somem; campo desconhecido aceito; evento
  de outra boleta ou sem nome aceito; estado da ordem lido como da boleta; quantidade booleana;
  preço fora da forma; âncora ignorada; cadeia quebrada que sai íntegra; motivo genérico;
  incoerências que o modelo passa a aceitar (R15–R28); campos guardados que deixam de ser
  nomeados; prévia sempre «versão 1»; resumo trocado pelo hash; hash do evento anterior; sessão
  viva lida sem conferir a cadeia.
- **Q1–Q24, posições.** Compra e venda trocadas; série com saldo que some; série vazia que ganha
  linha; ordem aberta que vira movimento; recusa da outra boleta desligada, ou ligada demais;
  execução fora da foto ignorada; média, quantidade, rótulo, multiplicador, modalidade, tipo,
  conta, saldo inicial e strike trocados; relógio do replay ignorado; aviso de simulado some.
- **Controle.** Quebra a sintaxe de `view.py` (módulo que os testes importam no topo): a coleta
  falha e o resultado tem de ser INVALIDO. Quebrar um módulo novo não serviria de controle, porque
  o import dentro do teste transforma erro de sintaxe em falha de teste.

Dois achados meus na primeira rodada dos mutantes, já corrigidos antes de selar: um mutante
equivalente (trocado por outro) e um caso que faltava no teste rv11 (adulterado com linhas). E um
defeito real do meu modelo, pego pelos meus testes: evento que não é execução aceitava
`quantity` sozinho; a regra virou «os três juntos, e só em execução».

## 8. Roteiro e `executa` (nascem com a lição do A3)

1. **O ramo vem do GitHub, só para a frente** (`B_ramo_do_github_neste_clone`): só no GitHub →
   `git fetch origin RAMO:RAMO`; local atrás → avança; iguais ou local à frente → segue;
   divergentes, ou sem ramo em lugar nenhum → **STOP-B**. **O roteiro nunca cria o ramo.**
2. **O vermelho é provado sempre**, também com o ramo já verde: o commit vermelho é extraído
   (`git archive`) para a pasta de saída e os testes rodam lá: 44 falhas, 0 erros de coleta, e só
   nas 26 funções escritas no roteiro.
3. **Reconhece o ramo pelo conteúdo:** `vermelho` (falta o verde: aplica o patch, confere a árvore
   antes de commitar) ou `verde` (caso previsto: não commita nada, só confere).
4. **Só arquivos novos:** `git diff --diff-filter=A` tem os 6 e `--diff-filter=a` está vazio.
5. **Caminhos disjuntos, nos dois sentidos**, contra a lista que o ramo toca de fato:
   `E_caminhos_disjuntos_do_adendo_2_nos_dois_sentidos` (6 caminhos escritos no roteiro) e
   `E_caminhos_disjuntos_do_04b_nos_dois_sentidos` (19). Nota impressa:
   `do_cartao_6 do_outro_6 em_comum_0` e `do_cartao_6 do_outro_19 em_comum_0`.
6. **A `main` do GitHub pode ter andado** (Adendo 2 e 04B integrados): o roteiro confere o ramo
   sobre a base dele e segue. Só para (STOP-B) se a `main` já tiver algum dos 6 arquivos.
7. O resto é o que já valia: cópia de trabalho própria (`git worktree`), diretório principal
   intocado, bytecode isolado, nada publicado antes do verde, nunca push forçado, contagem de
   etapas comparada com a escrita.

Contagens integrais: **61 etapas em zero e 1 pulada** (ramo chega verde; previsto) ou **66 e 0**
(ramo chega só com o vermelho). Linux, modo confere: **50 e 3 puladas**.

**Ensaio** (`MESA-05.1_ensaio.txt`): roteiro, git, patch, prova do vermelho, testes e tipos de
verdade; suíte e mutantes vindos do registro da rodada inteira; `uname`, `docker`, `gh` e
`caffeinate` substitutos.

| Caso | O que se esperava | Visto |
|---|---|---|
| `s1` ramo só no GitHub, **verde** (o caso previsto) | traz o ramo, não commita; Mac 61 + 1 pulada, Linux 50 + 3; `FECHO=OK`; a mesma linha de novo: `JA_ACEITO` | ok |
| `s2` ramo só no GitHub, **só o vermelho** | traz o ramo, faz o verde, 66 de 66, publica (2 commits na origem), `FECHO=OK` | ok |
| `s3` ramo local atrás do GitHub | avança o local, só para a frente; 61 etapas | ok |
| `s4` ramo local e GitHub divergem | STOP-B antes de criar a cópia de trabalho; depois STOP-R2 | ok |
| `s5` o ramo não existe em lugar nenhum | STOP-B; o roteiro não cria o ramo | ok |
| `s6` sem rede | STOP-B de ambiente (`retomada=permitida`); com rede, a mesma linha segue | ok |
| `c2` Mesa no ar | STOP-A de ambiente; depois segue | ok |
| `c3a` a `main` já tem arquivo do cartão | STOP-B (achado); depois STOP-R2 | ok |
| `c3b` a `main` andou com Adendo 2 e 04B (árvore `fec0d29`) | segue: 61 etapas, `ACEITE_MAC=OK` | ok |
| `c4` patch adulterado · `c5` roteiro adulterado | STOP-A · STOP-R1 | ok · ok |
| `c6` o vermelho não falha | STOP-C; o verde não é commitado; nada publicado | ok |
| `c7` teste falha no verde · `c8` mutante vivo | STOP-E e depois STOP-R2 · STOP-G; nada publicado | ok · ok |
| `c9` diretório principal mexido durante a suíte | STOP-H; nada publicado | ok |
| `c10` diretório principal mexido depois da conferência | STOP-Z, sem `ROTEIRO=OK` | ok |
| `c11` Docker fechado · `c12` contêiner para · `c13` `gh` sem login | STOP-L2 e depois `FECHO=OK` · STOP-L3 · STOP-I e depois `FECHO=OK` | ok · ok · ok |

**19 casos, 27 rodadas, todas como esperado.** A primeira rodada do `s6` é conferida só pelas marcas.

**Rodada inteira de verdade** do passo do Mac, no caso previsto (ramo só na origem, verde), com os arquivos selados: suíte e os 61 mutantes rodados pelo próprio roteiro. `nota_ramo=trazido_do_github`, `estado_do_ramo=verde`, `etapas_em_zero=61 (esperado 61)`, `etapas_puladas=1`, `ROTEIRO=OK`, vermelho «44 failed, 1328 passed», suíte «12386 passed, 16 skipped», 61 derrubados e controle INVALIDO, `contagem_de_etapas=integral`, `ACEITE_MAC=OK`.

Não testado por mim: macOS (`bash` 3.2, `shasum`, `pgrep`, `caffeinate`), `zsh`, Docker e imagem
de verdade, `gh` de verdade.

## 9. Integração (depois do 04B) e a árvore prevista

O 05.1 só acrescenta arquivos. Por isso a conferência da junção não depende de adivinhar a `main`:

1. **Critério que vale para qualquer `main`:** a árvore juntada é a árvore da `main` **mais os 6
   blobs do §6, nos 6 caminhos**; nenhum outro caminho muda. (`git diff --name-status main JUNTADA`
   = 6 linhas `A`.)
2. **Árvore prevista**, se a `main` for exatamente base + Adendo 2 + 04B com o Adendo 1 (árvore
   `fec0d29567cd3f151563ad305619b0ff358e49bc`): **`a828f82d2be2ebdd6b8e84380f976042e1042b0e`**,
   `git merge` sem conflito.
3. **Portões de novo na árvore juntada** (medidos por mim na prevista):

| Item | Sobre `fec0d29` | **Com o 05.1** |
|---|---|---|
| Mesa, boleta e fronteiras | 1.397 | **1.441 passam** |
| Suíte inteira | 12.411 / 16 | **12.455 passam, 16 pulados** |
| `mypy --strict` | 200 arquivos | **202 arquivos**, sem erro |
| `pyright` | 0 erros | 0 erros |

4. `test_ticket_boundaries.py` passa a varrer os dois módulos novos sem mudar uma linha (está nos
   1.441). `test_desk_boundaries.py` não os conhece, e não precisa: não moram em `desk/`.
5. **Não integrar antes do 04B.** O STOP-B do roteiro do 04B vigia `ticket/`: com o 05.1 na
   `main`, a rodada presencial do 04B pararia.

## 10. Prompt para o implementador (colar inteiro) — aplicação REMOTA

```text
IMPLEMENTADOR — MESA-05.1 · NÚCLEO DE LEITURA DE POSIÇÕES E RECIBO · APLICAÇÃO REMOTA
Do PLANNER, 11/12/2026. Simulador D0: nada aqui envia ordem de verdade.
Você não escreve código: cria UM ramo novo e publica DOIS commits, com o conteúdo exato de dois
patches, e abre UM PR em rascunho. Pelo conector do GitHub. Nada roda no Mac agora.

0. ANTES — confira e pare se não bater
- Repositório franciscosalido/OPENCLAW. Base: o commit 9c15aa7b8df85872c6a616499066d2b0ceae44b5,
  árvore 4bd8d38d0ada5d0c4a5d761f7302c68eb2d06755 (hoje é a main; se a main tiver andado, veja o
  item 7: não é parada).
- O ramo feat/mesa-05-1-posicoes-e-recibo NÃO existe ainda. Se existir, pare e avise.
- Nenhum dos 6 caminhos abaixo existe na main. Se algum existir, pare e avise.
- Os dois patches e este cartão estão NO GITHUB, no bundle OKF do repositório
  (ramo docs/dl4-current-state, pasta docs/knowledge/derivativos/cards/mesa-05-1/;
  índice em docs/knowledge/index.md). Leia de lá, pelo conector:
  MESA-05.1_VERMELHO.patch  SHA-256 f83f7fa97efd66a9832b8fe532172c34ea5a737ea7f0685612878af80375b128
  MESA-05.1_VERDE.patch     SHA-256 82dcac17553c1c0fda24a1c140f4c6c0008d563f39acc55aff9c4a5c06a31399

1. COMMIT 1 — vermelho (só testes; 2 arquivos NOVOS). Pai: 9c15aa7.
Conteúdo: 9c15aa7 + MESA-05.1_VERMELHO.patch.
  tests/unit/derivatives/ticket/test_receipt_view.py     blob ad7cb85374d0f83623b1c2ce71f5e9956b6f2a63
  tests/unit/derivatives/ticket/test_positions_view.py   blob ede84a5949d2d65b81f3ec485ab8e663296e3b5c
Árvore que TEM de sair: c8ff8e807721743f60df550e9bb5a8710074db77
Mensagem: test(boleta): visões de leitura de Posições e Recibo, com recusa tipada (vermelho do MESA-05.1)

2. COMMIT 2 — verde (só produção e esquemas; 4 arquivos NOVOS). Pai: o commit 1.
Conteúdo: commit 1 + MESA-05.1_VERDE.patch.
  backend/derivatives/ticket/receipt_view.py                  blob aae9ab1612eb38e6261d61ee9f8cf2265c4d9583
  backend/derivatives/ticket/positions_view.py                blob 86008b9f74fbaeb3a7f8d48580a1d7a470e2d4f5
  docs/specs/derivatives/fase4/schemas/recibo.schema.json     blob d57241fd011d89033c8af0a02b514d918a99c169
  docs/specs/derivatives/fase4/schemas/posicoes.schema.json   blob 1efd6a52ef69670144cc12703ea471f61c10f75d
Árvore que TEM de sair: 7ae2229276a52c5a4dd1ba1ee892e40565472f90
Mensagem: feat(boleta): visões tipadas de Posições e Recibo, sem HTML; cadeia do recibo conferida por load_rows (MESA-05.1)

3. A ORDEM QUE EVITA ERRO SEM VOLTA
Para cada commit: monte a árvore, LEIA o SHA dela e compare com o escrito acima ANTES de criar o
commit e ANTES de criar ou mover o ramo. Se o SHA da árvore não bater, não publique: o conteúdo
não é o do patch (fim de linha, espaço, linha final, arquivo a mais). Compare blob por blob para
achar qual. Não «conserte» com um terceiro commit.
Os 6 arquivos são novos: nenhum arquivo existente muda. Um commit por patch.

4. O PR — um, em RASCUNHO, contra a main
Título: MESA-05.1 — núcleo de leitura de Posições e Recibo (rascunho; integra depois do MESA-04B)
Corpo (cole):
  Cartão: docs/knowledge/derivativos/cards/mesa-05-1/MESA-05.1_SUPERCARD.md, no ramo
  docs/dl4-current-state (planejador, 11/12/2026). Base: main 9c15aa7.
  RASCUNHO, SEM MERGE. Ordem de integração fixada pelo revisor: Adendo 2 → 04B → 05.1 → 05.2.
  Duas visões tipadas, sem HTML e sem servidor: positions_view e receipt_view (cadeia conferida por
  load_rows: íntegro ou adulterado). Só 6 arquivos novos, fora de desk/. Simulador D0.
  Árvores: vermelho c8ff8e8, verde 7ae2229. Aplicação remota; a rodada presencial vem depois.
Não é PR empilhado: a base é a main, não o ramo do PR #227.

5. DEPOIS — confira no GitHub e responda com isto
- os SHA dos dois commits;
- a árvore de cada um, lida do GitHub (c8ff8e8… e 7ae2229…);
- o ramo com exatamente 2 commits sobre 9c15aa7b8df85872c6a616499066d2b0ceae44b5;
- o número do PR: aberto, em rascunho, contra a main, na cabeça do commit 2;
- o PR #227 como estava (cabeça eda841f, rascunho): você não tocou nele.

6. NÃO FAÇA
- merge, squash, rebase, push forçado, PR empilhado, tirar qualquer PR do rascunho;
- tocar em arquivo existente, no ramo do PR #227 ou na main;
- criar módulo em backend/derivatives/desk/, página, script ou navegação (é o MESA-05.2);
- usar o nome «05B»;
- rodar qualquer coisa no Mac: a rodada presencial é depois e tem linha própria (§11 do cartão).

7. SE PARAR
- main diferente de 9c15aa7: NÃO é parada. Crie o ramo a partir do commit 9c15aa7 assim mesmo
  (ele continua na história) e avise que a main andou;
- ramo já existente, ou caminho já existente na main: pare e avise;
- árvore que não bate: pare antes de publicar e diga qual arquivo ficou com blob diferente;
- commit já publicado com árvore errada: NÃO force; pare e avise. Quem decide é o planner.
```

## 11. Rodada presencial (depois; a mesma visita do Adendo 2 e do 04B)

O 05.1 não tem prova humana: não há tela. A rodada dele é só o `executa`, e pode rodar em qualquer
ponto da visita, antes ou depois dos merges do Adendo 2 e do 04B (caso `c3b` do ensaio), mas
**antes do merge do próprio 05.1**: com os arquivos do cartão já na `main`, a linha para em STOP-B
(caso `c3a`). A linha:

```text
cd ~/projetos/OPENCLAW/reports/fase04/MESA-05.1/planejador && if [ "$(shasum -a 256 MESA-05.1_executa.sh | cut -c1-64)" = "45d7194b742e6d00749eb472001f08f7ae57454effb71c1994ebed0440d4df08" ]; then bash MESA-05.1_executa.sh; else echo "SHA do executa difere: pare e avise"; fi
```

- **ACEITE 1, Mac** (modo aplica, Darwin arm64): `nota_ramo=trazido_do_github`;
  `estado_do_ramo=verde`; **61 etapas em zero de 61 e 1 pulada** (ou 66 de 66, se só o vermelho
  estiver no GitHub); `C_vermelho_falha_onde_deve=0`; as duas etapas de caminhos disjuntos em
  zero; `ROTEIRO=OK`; cópia removida; diretório principal intocado; `arvore=7ae2229`; 1.372
  passam; suíte «12386 passed, 16 skipped» com Q18 ausente (ou «12387 passed, 15 skipped» com Q18
  presente); 61 mutantes derrubados e o controle INVALIDO.
- **ACEITE 2, Linux** (modo confere, Linux aarch64): `ROTEIRO=OK`; **50 etapas em zero de 50 e 3
  puladas**; `arvore=7ae2229`; vermelho provado; a mesma cabeça do Mac.
- **Paradas:** STOP-A (ambiente: anexo, Mesa no ar, interpretador), STOP-B (ramo: divergiu, não
  existe, sem rede, ou a `main` já tem arquivo do cartão), STOP-C (vermelho), STOP-D (commit
  verde), STOP-E (conferência), STOP-F (suíte), STOP-G (mutantes), STOP-H (publicação), STOP-I
  (PR), STOP-Z (diretório principal mudou), STOP-R0 a R4, STOP-L1 a L3 e STOP-F1 a F4 (do `executa`). Parada de
  ambiente diz `retomada=permitida`: resolva e cole a mesma linha. Parada de achado diz
  `retomada=NAO`: pare e reporte; a linha seguinte responde STOP-R2.

## 12. Evidência do planejador

- GO do Adendo 1 conferido no GitHub antes de começar: §2.
- Protótipo na nuvem sobre `9c15aa7`: árvores, contagens e blobs do §6; vermelho rodado a partir
  do `git archive` do commit vermelho.
- Mutantes: `mutantes.log` com 61 linhas DERRUBADO, 61 com «erros: 0», 1 controle INVALIDO.
- Junção prevista: §9, medida numa árvore de trabalho à parte (Adendo 2 `40ea7fc` + 04B com
  adendo + 05.1).
- Caminhos: interseção vazia com os 6 do Adendo 2 e com os 19 do 04B, medida também fora do
  roteiro.
- Ensaio do roteiro e do `executa`: §8.
- **No Mac (VM Linux aarch64 do aplicativo, Python 3.12.16):** os cinco anexos selados com o SHA do §13; os dois patches, aplicados sobre a `9c15aa7` num clone fora das pastas de Francisco, dão as árvores `c8ff8e8` e `7ae2229`; vermelho 44 falham e 1.328 passam; verde 1.372 passam; `git diff --check` limpo. A linha do §11, colada na VM (caminho adaptado), confere o SHA e para em **STOP-R4** («esta máquina é Linux aarch64»), sem tocar em nada. O repositório do Mac ficou como estava: `main`, `9c15aa7`, limpo, sem o ramo do 05.1.
- **Achado meu nessa conferência, corrigido antes de emitir:** a primeira versão do patch vermelho deixava uma linha em branco sobrando no fim de `test_receipt_view.py` (o `git apply` avisou). É o tipo de byte que um conector «normaliza» e faz a árvore não bater. Removi a linha, refiz os dois commits (as árvores deste cartão já são as novas) e **rodei tudo de novo** com elas: rodada inteira, ensaio completo, junção prevista e a conferência no Mac. A ferramenta que sela os anexos passou a recusar esse erro.
- **Não rodei** nada no macOS de Francisco. No Mac escrevi só na pasta do planejador deste cartão.
  No GitHub, só leitura nos ramos de código; o ramo do 05.1 e o PR são do implementador.

## 13. Anexos — `reports/fase04/MESA-05.1/planejador/`

| Arquivo | SHA-256 |
|---|---|
| `MESA-05.1_executa.sh` | `45d7194b742e6d00749eb472001f08f7ae57454effb71c1994ebed0440d4df08` |
| `MESA-05.1_roteiro.sh` | `eab129a92d6aed7f9f4d565376ccf7178f207cc4bf8a416c090579b54788f7e7` |
| `MESA-05.1_VERMELHO.patch` | `f83f7fa97efd66a9832b8fe532172c34ea5a737ea7f0685612878af80375b128` |
| `MESA-05.1_VERDE.patch` | `82dcac17553c1c0fda24a1c140f4c6c0008d563f39acc55aff9c4a5c06a31399` |
| `MESA_051_mutantes.py` | `7a4b584fe7a8b11c458cfe7008a6adcc82c132eb18f2d9751d1a9f656f72ac79` |
| `MESA-05.1_ensaio.txt` | `dc6e3b0deb45ae39b4a5ab8814322abddeeafb34fad417100d63ca3dbe963b74` |

O `executa` confere o SHA do roteiro; o roteiro confere o do patch verde e o dos mutantes. O
patch vermelho não é aplicado pelo roteiro (o commit vermelho já vem do GitHub e é conferido pela
árvore); está aqui e no projeto para o implementador.

**Onde o implementador lê (qualquer agente, pelo GitHub):** bundle OKF do repositório, ramo
`docs/dl4-current-state`, `docs/knowledge/derivativos/cards/mesa-05-1/` (este cartão e os dois
patches, byte a byte os mesmos). O projeto do Claude e a pasta `reports/` do Mac não são visíveis
para quem aplica pelo conector.

## 14. Fora do 05.1

- **MESA-05.2:** seções de Posições e Recibo na página, navegação, script, de onde vem a âncora, e
  a prova de uso do M2. É o próximo cartão; **não comecei**. Vou prototipá-lo sobre a árvore
  prevista (`a828f82`); o PR só abre quando o 04B tiver árvore final.
- Qualquer decisão F-1, F-2 ou F-3.
- Tradução dos campos guardados (`decision`, `request`, `protection`…), leitura do arquivo de
  fatos externos, consolidação de boletas na mesma conta, P/L e marcação a mercado.
- Merge, que é do revisor, e a integração, que é depois do 04B.
