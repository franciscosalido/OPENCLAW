# ADR-0029 — Mesa D0: página local que pede ações, só no simulador

- **Status:** Proposed. Passa a Accepted com o commit de autoria de Francisco na `main`.
- **Data:** 2026-12-06 (UTC). **Autor da minuta:** Claude (planejador). **Dono das decisões:**
  Francisco.
- **Depende de:** ADR-0024 e seus Adendos 1 e 2; ADR-007; `CLAUDE.md`.
- **Revê:** a decisão L2 de 03/12/2026 («confirmação pelo terminal, não por página»).
- **Destino no repositório:** `docs/ADR/ADR-0029-mesa-d0-pagina-local.md`.

## Contexto

Na Fase 4 a tela da boleta é um arquivo HTML estático e toda ação passa pelo terminal
(`confirmar`, `alterar`, `cancelar`, `avancar`). Foi a decisão L2, tomada para não abrir um
servidor antes de haver necessidade. A prova de uso de 05/12 mostrou o custo: a página não
se atualiza sozinha, e ler num lugar e agir em outro atrapalha quem opera.

Em 06/12/2026 Francisco abriu a frente «Mesa»: a interface passa a seguir o fluxo de operação
das plataformas de opções (cadeia no centro, clique no bid ou no ask monta a boleta embaixo),
mantendo a identidade visual do QUIMERA. Esse fluxo exige um processo local que receba o
clique. Este ADR registra a revisão da L2 e os limites desse processo.

O ADR-0024 já previa «serviço local em `127.0.0.1` com autenticação própria» e avisava que
«loopback sozinho não é barreira contra outros processos locais» (§5). Este ADR aplica isso
ao simulador D0 e não vai além dele.

## Decisão

1. **A L2 é revista.** No simulador D0, a página pode pedir ações: montar e alterar o
   rascunho, confirmar uma versão, cancelar uma ordem e avançar o replay. O terminal continua
   existindo, com os mesmos comandos, como caminho de reserva.
2. **Servidor local mínimo.** Só biblioteca padrão do Python, sem FastAPI e sem dependência
   nova. Escuta apenas em `127.0.0.1`. Opera somente sobre replay e dado sintético. É
   iniciado pelo humano no terminal e termina com ele; não é serviço permanente.
3. **Primeiro leitura, depois ações.** O servidor entra em dois cartões: no MESA-03 ele só
   serve a página e o estado; no MESA-04 passa a receber pedidos de ação.
4. **Mesmo caminho de decisão do terminal.** A página pede; o servidor chama o mesmo emissor
   do portão e os mesmos métodos do motor que o terminal chama. Valem as mesmas validações,
   as mesmas recusas e as mesmas frases. Só `gate.py` emite decisão. Nenhuma regra nova de
   motor nasce por causa da página.
5. **Clicar monta, não envia.** Clique no bid prepara uma venda; clique no ask prepara uma
   compra. Esses cliques só mexem no rascunho.
6. **Revisão explícita antes de confirmar.** A revisão mostra as pernas, as quantidades, os
   preços-limite, o custo ou crédito, o risco, a versão e o resumo. A confirmação vale
   exatamente para a versão e o resumo revisados. Se a proposta mudar, a página pede nova
   revisão; a confirmação antiga é recusada, como já acontece no terminal.
7. **Cancelar é ação explícita.** O pedido identifica a ordem escolhida. Cancelar continua
   sendo pedido: vale quando o simulador confirmar.
8. **Barreiras do servidor.** Todo pedido que age exige um segredo de sessão gerado na
   partida; o servidor confere `Host` e `Origin`; só `POST` age e `GET` nunca muda estado;
   não há CORS aberto. O mecanismo exato é fixado e testado no cartão do MESA-04.
9. **A página não esconde o próprio estado.** Ela distingue, à vista, «a tela parou de
   atualizar» de «a cotação desta perna está antiga». A regra da cotação antiga do Adendo 2
   ao ADR-0024 (avisa, não bloqueia) fica como está.

## O que este ADR não faz

- Não libera D1 nem D2, corretora, credencial, dado real ou ordem real. O ADR-007 e as
  vedações do `CLAUDE.md` seguem vigentes.
- Não substitui o portão em dois passos do modo real (ADR-0024, §2): a confirmação com
  verificação presencial a cada ação continua exigida para qualquer envio real. O clique do
  D0 não é essa confirmação.
- Não cria acesso remoto: sem celular, sem túnel, sem escuta fora de `127.0.0.1`.
- Não cria ferramenta de agente: o servidor não é exposto por MCP, e nenhum agente confirma
  ou cancela em nome de Francisco.
- Não autoriza FastAPI, framework de interface nem dependência nova.

## Provas exigidas dos cartões

1. Nenhuma decisão chega ao motor sem um `POST` com o segredo da sessão (mutante obrigatório
   em todo cartão que tenha ação).
2. O servidor recusa pedido com `Host` ou `Origin` de fora e não escuta em outro endereço.
3. Todo teste de recusa do terminal tem o equivalente pela página, com a mesma frase.
4. Prova de uso do MESA-03 com a atualização interrompida: Francisco distingue, olhando só a
   página, tela parada de cotação antiga.
5. Prova de uso do M2 inteira feita na página, sem comando de terminal depois de iniciar.

## Consequências

- O F-1 (tela que avisa que está velha) deixa de ser cartão próprio e vira critério de
  aceite do MESA-03. O visor de recibo passa ao MESA-05.
- O projeto ganha um processo que escuta em rede local. É superfície nova, e por isso o
  item 8 e as provas 1 e 2 são condição, não recomendação.
- Dois caminhos para a mesma ação (terminal e página) custam testes em dobro. Em troca, um
  serve de conferência do outro.

## Governança

Revisável por adendo datado e aprovado por Francisco, com indicação do que substitui.
Aceitar este texto não instala nada, não abre porta e não autoriza implementação fora dos
cartões da frente Mesa.
