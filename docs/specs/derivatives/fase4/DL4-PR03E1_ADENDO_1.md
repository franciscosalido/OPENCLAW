# DL4-PR03E1 — Adendo 1: a série declarada não pode ser fonte de proteção (B-1)

**Data:** 29/11/2026 · **Autor:** Claude (planejador) · **PR:** #206, cabeça `0b426a0`
**Origem:** `RELATORIO_REVISOR_DL4-PR03E1_0b426a0.md` — NO-GO por B-1; lacunas L-1 e L-2;
mutantes R1 e R5.
**Natureza:** uma linha de produção e um teste reforçado. Restaura a decisão D1 do próprio
cartão e fortalece teste: cabe na pré-autorização de 25/11/2026. O planejador confirma.

**Arquivos:**

| Arquivo | SHA-256 |
|---|---|
| `DL4-PR03E1_ADENDO_1.patch` (sobre `0b426a0`) | `2bca70bfa2414ebacccf5cf6b5e54ed66b39df27b6be11c23d6fb03bacab0139` |
| `DL4-PR03E1_verifica_v2.sh` | substitui o `verifica.sh` |

## 1. O defeito (B-1)

Erro do planejador, no desenho e no protótipo; o implementador reproduziu o patch fielmente.

O cartão diz, no §3.3, que a venda declarada é recusada «se o plano tem proteção para ela».
Faltou o caso inverso: **a série declarada ser, ela mesma, a proteção de outra venda da
boleta.**

- **Cenário:** a boleta traz a autorização de cobertura (A, T1, 4), que protege a venda de
  4 B. Na mesma boleta, declara a venda de 4 A «sem cobertura rastreada».
- **Em `0b426a0`:** o plano aceita, com dependências `(("A","A",False), ("B","A",False))`.
  A boleta vende a proteção de B, e B fica descoberta com o QUIMERA achando que está coberta.
- **Reproduzido pelo planejador** na cabeça do PR: o caso novo do SC4 falha com «DID NOT
  RAISE» antes da correção.

## 2. A correção

`backend/derivatives/ticket/sequencing.py`, em `plan_legs`, uma linha:

```python
            if candidates or rows[sale.symbol].balance > 0 or sale.symbol in remaining:
```

`remaining` reúne as fontes de proteção desta boleta: as compras e as séries das
autorizações de cobertura. Como uma boleta não repete série entre as pernas, a condição
nova só é verdadeira quando a série declarada é série de uma autorização de cobertura.

**Texto do §3.3 do cartão, como passa a valer.** A venda declarada é recusada com «venda
declarada tem cobertura rastreada» em qualquer um destes três casos:

1. o plano tem proteção para ela;
2. o saldo da série na foto é positivo;
3. **a série é fonte de proteção desta boleta** (novo).

O `sequencing.py` continua com 501 linhas. Nenhum outro arquivo de produção muda.

## 3. O teste: SC4 reforçado

Nenhum teste novo; as contagens do cartão **não mudam** (732 na boleta; 11.756 no portão).
O SC4 ganha cinco verificações:

| Caso | Entrada | Esperado |
|---|---|---|
| L-2, fronteira | B declarada, saldo de B **+1**, sem par | recusa |
| L-1, sobra autorizada | B declarada, com autorização (A, T1, 10) | recusa |
| L-1, recompra | compra B e vende A declarada; posição A +10, B −10 | recusa |
| **B-1** | vende 4 A declarada e 4 B, com autorização (A, T1, 4) | recusa |
| controle | só a venda de 4 B, com a mesma autorização | aceita; `(("B","A",False),)`; não é declarada |

A recusa é sempre «venda declarada tem cobertura rastreada».

**Limite honesto do L-1:** o caso da recompra não isola o ramo da proteção. Para a recompra
existir, o saldo da série vendida tem de ser positivo, e o caso 2 já recusa. O teste fica
como registro; quem prova o ramo da proteção é o caso da sobra autorizada (mutante 29).

**Vermelho deste adendo:** com o teste novo e a produção de `0b426a0`, o SC4 falha (1 falha,
731 aprovados na boleta). Os três primeiros casos já passam; só o B-1 falha.

## 4. O ambiente do Mac (a parada do §7)

O revisor provou, na base, que as 7 falhas vêm de um proxy SOCKS no ambiente
(`ALL_PROXY`) sem o pacote `socksio`. O planejador reproduziu o mecanismo na base
`fb95fb0`: com `ALL_PROXY=socks5://127.0.0.1:1080`, 4 testes de LiteLLM falham num conjunto
em que, sem a variável, todos passam. Não reproduzi os mesmos 7 identificadores.

**Decisão do planejador:** o portão roda **sem** `ALL_PROXY` e `all_proxy` no ambiente. Não
é mudança de requisito: nenhum desses testes depende de rede por desenho, e nenhum importa a
boleta. Instalar `socksio` não é permitido (dependência nova). O `verifica_v2.sh` já remove
as duas variáveis antes de qualquer teste.

## 5. Mutantes

Os 27 do §6 continuam valendo; os de número 9 e 10 passam a partir da linha nova. Entram
três:

28. A série declarada pode ser fonte de proteção de outra venda — desfaz o B-1 (SC4).
29. Contradição só quando a proteção é compra desta boleta — R1 do revisor (SC4).
30. Saldo comprado de uma unidade não conta — R5 do revisor (SC4).

## 6. Evidência do planejador

Cabeça `0b426a0` mais o patch, Linux x86_64, Python 3.12.3, pydantic 2.14.4.

- O código do PR é o patch de referência byte a byte (conferido antes do adendo).
- **Portão completo sobre os bytes finais: 11.756 aprovados, 16 pulados, 261 subtestes.**
- Boleta: 732. `mypy backend/ --strict` limpo; `pyright backend/` 0 erros.
- **Mutantes: 30 plantados, 30 derrubados**, sem bytecode, cópia com linha de base em 732.
- As seis sessões antigas e a `bova_descoberta` não passam pelo caminho alterado; o
  `verifica_v2.sh` confere os 13 arquivos e a âncora de novo.

**Não conferido:** Mac arm64; contêiner; `tests/integration`.

## 7. Fechamento do PR #206, em ordem

1. **Implementador:** commit **vermelho** só com `test_sequencing.py` (1 falha, 731
   aprovados na boleta); depois commit **verde** com a linha de `sequencing.py`. Copie este
   adendo para `docs/specs/derivatives/fase4/DL4-PR03E1_ADENDO_1.md`.
2. **Implementador:** `bash DL4-PR03E1_verifica_v2.sh <patch do adendo>` no Mac e no
   contêiner; saída inteira na descrição do PR; integração no contêiner; os 30 mutantes.
3. **Revisor:** revisão final na cabeça nova. Com GO, integra.

**Critério de parada:** qualquer bloco do `verifica_v2.sh` diferente de zero; qualquer
arquivo tocado além dos dois do patch e da cópia do adendo.

## 8. D-1 — decisão de Francisco, fora deste adendo

O mesmo padrão existe **entre boletas**, e este adendo não o trata.

- **Reproduzido pelo planejador, nas duas ordens:**
  - T1 compra 10 A para cobrir a venda de B. Depois, T2 declara a venda de 10 A e é aceita.
  - T2 declara a venda de 10 A. Depois, T1 compra 10 A como proteção de B e é aceita.
- **Efeito:** na conta, A zera, e a venda de B fica sem a proteção que o QUIMERA registra.
- O cartão é cumprido ao pé da letra: a contradição só é conferida dentro da boleta e
  contra a foto da posição.

**Pergunta:** «cobertura rastreada» inclui o que o livro de reservas rastreia das boletas
abertas da conta, ou só a foto?

Se a resposta for «inclui o livro», a regra tem de valer **nas duas ordens**: uma série com
venda declarada aberta não pode ser fonte de proteção de outra boleta, e uma série que é
fonte de proteção aberta não pode ser declarada. Isso muda o §3.4 do cartão, pede protótipo
e cartão próprio (DL4-PR03E1B), antes do E2.
