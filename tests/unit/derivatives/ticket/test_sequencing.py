"""Oráculos manuais de G2/G3 no simulador."""
from datetime import date
from decimal import Decimal as D, localcontext
from itertools import product

import pytest

from backend.derivatives.ticket.models import Leg, Side, TicketDraft
from backend.derivatives.ticket.sequencing import (
    Fill, Holding, LegPlan, Position, ReservationBook, SequenceRefusal, partial_exposure, plan_legs,
    releasable_quantity, within_signed_limits,
)
from tests.unit.derivatives.ticket.test_models import TIME


def leg(symbol: str, side: Side, price: str, n: int = 10, lot: int = 1) -> Leg:
    """Limite sintético sem inferência pelo símbolo."""
    return Leg(symbol=symbol, side=side, quantity=n, lot_size=lot, limit_price=D(price))


BUY = leg("A", Side.BUY, "1")
SELL = leg("B", Side.SELL, "1.50")


def draft(*legs: Leg, net: str = "-5", gross: str = "25") -> TicketDraft:
    """Versão assinável, valores totais da tabela."""
    return TicketDraft(legs=legs, net_limit=D(net), gross_cap=D(gross),
                       send_deadline=TIME, order_validity=TIME, quote_snapshot_id="q")


def holding(symbol: str, balance: int = 0, multiplier: int = 1, *,
            strike: D | None = None) -> Holding:
    """Identidade e exposição explicitamente conciliadas na conta do cenário."""
    return Holding(symbol=symbol, underlying="ETF", kind="CALL", expiry=date(2027, 1, 15),
                   multiplier=multiplier, balance=balance,
                   strike=strike if strike is not None else D({"A": 10, "B": 11, "C": 12,
                                                               "D": 13}.get(symbol, 14)))


def position(*rows: Holding, account: str = "sim") -> Position:
    """Evidência de A como proteção para B na posição da conta."""
    return Position(account=account, holdings=rows or (holding("A"), holding("B")),
                    pairs=(("A", "B"),))


def test_s03_and_s21() -> None:
    """A compra órfã perde o prêmio; desmontagem recompra a ponta vendida primeiro."""
    t = draft(SELL, BUY)
    assert plan_legs(t, position()).legs == (BUY, SELL)
    assert partial_exposure(t) == D("10.00")
    close_buy, close_sell = leg("B", Side.BUY, "1.50"), leg("A", Side.SELL, "1")
    closing = plan_legs(draft(close_sell, close_buy), position(holding("A", 10), holding("B", -10)))
    assert closing.legs == (close_buy, close_sell)
    assert closing.protection_for(close_sell) == "B"


@pytest.mark.parametrize("rows", [
    (holding("A"),), (holding("A"), holding("B", multiplier=100)),
    (holding("A", -1), holding("B", 1)),
])
def test_unverifiable_or_crossing_positions_refuse(rows: tuple[Holding, ...]) -> None:
    """Somente planos de abertura ou desmontagem com evidência coerente."""
    with pytest.raises(SequenceRefusal):
        plan_legs(draft(SELL, BUY), position(*rows))


def test_s04_rounding() -> None:
    """Enviado, executado e livre são grandezas distintas."""
    assert releasable_quantity(SELL, 0, 0, 0) == 0
    assert releasable_quantity(SELL, 3, 0, 0) == 3
    assert releasable_quantity(leg("B", Side.SELL, "1.50", 12, 3), 7, 2, 1) == 3


def test_s09_cancel_and_late_fill() -> None:
    """Só a boleta que comprou recupera o saldo final confirmado."""
    plan = plan_legs(draft(SELL, BUY), position())
    book = ReservationBook()
    assert book.available(plan, SELL, ticket="T2") == 0
    book.confirm_buy(plan, BUY, "buy-fill", 3, ticket="T1")
    book.reserve(plan, SELL, "ord1", 3, ticket="T1")
    book.confirm_sale("sim", "ord1", "sell-fill1", 1)
    assert book.available(plan, SELL, ticket="T2") == 0
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, SELL, "ord2", 1, ticket="T2")
    # Pedido de cancelamento local não é um fato conciliado.
    book.confirm_sale("sim", "ord1", "sell-fill2", 1)
    assert book.available(plan, SELL, ticket="T2") == 0
    book.confirm_release("sim", "ord1", 1)
    assert book.available(plan, SELL, ticket="T1") == 1
    assert book.available(plan, SELL, ticket="T2") == 0
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, SELL, "ord2", 1, ticket="T2")
    book.reserve(plan, SELL, "ord2", 1, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 0


def test_scope_and_duplicate_fills() -> None:
    """A conta e a série executada delimitam o crédito de proteção."""
    p = plan_legs(draft(BUY, SELL), position())
    other = plan_legs(draft(BUY, SELL), position(account="other"))
    book = ReservationBook()
    book.confirm_buy(p, BUY, "fill", 3, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.confirm_buy(p, BUY, "fill", 3, ticket="T1")
    assert book.available(other, SELL, ticket="T1") == 0
    assert book.available(p, SELL, ticket="T1") == 3


@pytest.mark.parametrize(("buy", "net", "gross", "cost", "fills", "expected"), [
    ("1", "-5", "25", "0", (), True), ("1", "-5.01", "25", "0", (), False),
    ("1", "-5", "24.99", "0", (), False), ("1", "-4.99", "25.01", ".01", (), True),
    ("1", "-5.30", "24.70", "0",
     (Fill(execution="f1", symbol="A", side=Side.BUY, quantity=3, price=D(".90")),),
     True),
    ("2", "5", "35", "0", (), True), ("2", "4.99", "35", "0", (), False),
])
def test_entire_signed_structure(buy: str, net: str, gross: str, cost: str,
                                 fills: tuple[Fill, ...], expected: bool) -> None:
    """Resultados literais calculados na especificação antes de implementar."""
    t = draft(leg("A", Side.BUY, buy), SELL, net=net, gross=gross)
    with localcontext() as ctx:
        ctx.prec = 1
        assert within_signed_limits(t, fills, SELL, known_costs=D(cost)) is expected


@pytest.mark.parametrize("next_leg", [leg("A", Side.BUY, "1.01"), leg("B", Side.SELL, "1.49"),
                                      leg("B", Side.SELL, "1.51")])
def test_s22_individual_price_or_gross_cap(next_leg: Leg) -> None:
    """Não desloca limites nem aceita execução projetada acima do teto bruto."""
    assert not within_signed_limits(draft(BUY, SELL), (), next_leg, known_costs=D("0"))


def test_supplemental_lot_invariant() -> None:
    """Explora todos os saldos pequenos; a tabela manual fixa as fronteiras de referência."""
    for bought, sold, reserved in product(range(8), repeat=3):
        if sold + reserved <= bought:
            n = releasable_quantity(leg("B", Side.SELL, "1", 6, 2), bought, sold, reserved)
            assert 0 <= n <= 6 and n % 2 == 0 and sold + reserved + n <= bought


def test_reservations_race_and_failed_release() -> None:
    """Somente uma reserva concorrente vence; recibos repetidos não alteram saldos."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    p = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(p, BUY, "fill", 3, ticket="origin")

    start = Barrier(8)

    def reserve(i: int) -> bool:
        start.wait(timeout=10)
        try:
            book.reserve(p, SELL, str(i), 3, ticket="origin")
        except SequenceRefusal:
            return False
        return True

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(reserve, range(8)))
    assert sum(results) == 1
    order = str(results.index(True))
    book.confirm_sale("sim", order, "late", 1)
    with pytest.raises(SequenceRefusal):
        book.confirm_sale("sim", order, "late", 1)
    with pytest.raises(SequenceRefusal):
        book.confirm_release("sim", order, 3)
    assert book.available(p, SELL, ticket="next") == 0
    book.confirm_release("sim", order, 2)
    assert book.available(p, SELL, ticket="origin") == 2
    assert book.available(p, SELL, ticket="next") == 0


def test_incompatible_evidence_and_shared_initial_protection() -> None:
    """Uma mesma proteção inicial não cobre duas vendas nem cruza vencimentos."""
    rows = (holding("A", 3), holding("B", -2), holding("C", -2))
    pos = Position(account="sim", holdings=rows, pairs=(("A", "B"), ("A", "C")))
    with pytest.raises(SequenceRefusal):
        plan_legs(draft(BUY, SELL), pos)
    later = holding("B").model_copy(update={"expiry": date(2028, 1, 15)})
    with pytest.raises(SequenceRefusal):
        plan_legs(draft(BUY, SELL), position(holding("A"), later))


def test_separate_protectors_do_not_share_fills() -> None:
    """Uma conta pode ter dois pares elegíveis e saldos independentes."""
    pos = Position(account="sim", holdings=tuple(holding(s) for s in "ABCD"),
                   pairs=(("A", "B"), ("C", "D")))
    c, d = leg("C", Side.BUY, "1"), leg("D", Side.SELL, "1.50")
    p = plan_legs(draft(SELL, d, BUY, c), pos)
    assert p.legs == (BUY, c, SELL, d)
    book = ReservationBook()
    book.confirm_buy(p, BUY, "f1", 2, ticket="T1")
    assert book.available(p, d, ticket="T1") == 0
    assert book.available(p, SELL, ticket="T1") == 2


def test_closing_waits_for_actual_buyback() -> None:
    """S21: proteção original só se libera na proporção recomprada e conciliada."""
    b, a = leg("B", Side.BUY, "1.50"), leg("A", Side.SELL, "1")
    p = plan_legs(draft(a, b), position(holding("A", 10), holding("B", -10)))
    book = ReservationBook()
    assert book.available(p, a, ticket="close") == 0
    book.confirm_buy(p, b, "rebuy", 3, ticket="close")
    assert book.available(p, a, ticket="close") == 3
    book.reserve(p, a, "sell", 3, ticket="close")
    assert book.available(p, a, ticket="other") == 0


def test_signed_projection_rejects_repeats_overfill_wrong_side_and_missing_cost() -> None:
    """Execuções entram uma vez e só dentro da versão em avaliação."""
    t = draft(BUY, SELL)
    fill = Fill(execution="fid", symbol="A", side=Side.BUY, quantity=3, price=D("1"))
    for facts in [(fill, fill), (fill.model_copy(update={"quantity": 11}),),
                  (fill.model_copy(update={"side": Side.SELL}),),
                  (fill.model_copy(update={"price": D("1.01")}),)]:
        assert not within_signed_limits(t, facts, SELL, known_costs=D("0"))
    assert not within_signed_limits(t, (), SELL, known_costs=D("NaN"))
    assert not within_signed_limits(t, (), SELL, known_costs=D(".01"))
    assert partial_exposure(t, known_costs=D(".01")) == D("10.01")


def test_partial_execution_sequences_conserve_each_tickets_protection() -> None:
    """Confronta cada prefixo das 6⁴ sequências com a contabilidade por boleta."""
    plan = plan_legs(draft(BUY, SELL), position())
    for sequence in product(("buy1", "buy2", "reserve1", "reserve2", "fill", "release"), repeat=4):
        book = ReservationBook()
        bought = {"T1": 0, "T2": 0}
        sold = {"T1": 0, "T2": 0}
        live: list[tuple[str, str]] = []  # (ordem, boleta), na ordem de envio
        for i, event in enumerate(sequence):
            identity = str(i)
            if event in ("buy1", "buy2"):
                ticket = "T" + event[-1]
                book.confirm_buy(plan, BUY, identity, 1, ticket=ticket)
                bought[ticket] += 1
            elif event in ("reserve1", "reserve2"):
                ticket = "T" + event[-1]
                occupied = sold[ticket] + sum(owner == ticket for _, owner in live)
                if occupied < bought[ticket]:
                    book.reserve(plan, SELL, identity, 1, ticket=ticket)
                    live.append((identity, ticket))
                else:
                    with pytest.raises(SequenceRefusal):
                        book.reserve(plan, SELL, identity, 1, ticket=ticket)
            elif live:
                order, owner = live.pop(0)
                if event == "fill":
                    book.confirm_sale("sim", order, identity, 1)
                    sold[owner] += 1
                else:
                    book.confirm_release("sim", order, 1)
            for ticket in ("T1", "T2"):
                reserved = sum(owner == ticket for _, owner in live)
                assert book.available(plan, SELL, ticket=ticket) == bought[ticket] - sold[ticket] - reserved
            assert book.available(plan, SELL, ticket="T3") == 0


def test_equivalent_position_row_order_preserves_coverage() -> None:
    """A ordem das linhas preserva a cobertura própria da boleta."""
    t = draft(BUY, SELL)
    rows = tuple(holding(s) for s in "ABCD")
    pairs = (("A", "B"), ("C", "D"))
    p = plan_legs(t, Position(account="sim", holdings=rows, pairs=pairs))
    other = plan_legs(t, Position(account="sim", holdings=rows[::-1], pairs=pairs[::-1]))
    book = ReservationBook()
    book.confirm_buy(p, BUY, "buy1", 3, ticket="T1")
    for equivalent in (p, other):
        assert book.available(equivalent, SELL, ticket="T1") == 3
        assert book.available(equivalent, SELL, ticket="T2") == 0


CONDOR = (leg("A", Side.BUY, "3.00"), leg("D", Side.BUY, "0.50"),
          leg("B", Side.SELL, "2.00"), leg("C", Side.SELL, "1.00"))


@pytest.mark.parametrize(("legs", "cost", "expected"), [
    ((BUY, SELL), "0", "10.00"), (CONDOR, "0", "35.00"), (CONDOR, "0.07", "35.07"),
], ids=["trava", "condor", "condor-com-custo"])
def test_b1_maximum_outlay_without_sales(legs: tuple[Leg, ...], cost: str, expected: str) -> None:
    """Todas as compras podem executar antes da primeira venda, com o custo pago uma vez."""
    ticket = draft(*legs)
    with localcontext() as ctx:
        ctx.prec = 1
        assert partial_exposure(ticket, known_costs=D(cost)) == D(expected)


def test_b1_exposure_without_a_protective_buy_refuses() -> None:
    """Uma venda isolada não admite cálculo de desembolso protetor."""
    with pytest.raises(SequenceRefusal):
        partial_exposure(draft(SELL))


def test_r2_buy_fills_cannot_exceed_signed_quantity() -> None:
    """Comprar 6 e depois mais 5 ultrapassaria as 10 assinadas."""
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "b1", 6, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.confirm_buy(plan, BUY, "b2", 5, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 6


def test_r3_sale_cannot_exceed_live_reservation() -> None:
    """Uma execução recusada deixa disponíveis as quatro unidades da ordem."""
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "b1", 6, ticket="T1")
    book.reserve(plan, SELL, "order", 4, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.confirm_sale("sim", "order", "s1", 5)
    book.confirm_sale("sim", "order", "s1", 1)


def test_r4_release_requires_exact_live_balance() -> None:
    """Com uma venda e três ainda vivas, apenas a baixa exata de três libera cinco."""
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "b1", 6, ticket="T1")
    book.reserve(plan, SELL, "order", 4, ticket="T1")
    book.confirm_sale("sim", "order", "s1", 1)
    with pytest.raises(SequenceRefusal):
        book.confirm_release("sim", "order", 2)
    book.confirm_release("sim", "order", 3)
    assert book.available(plan, SELL, ticket="T1") == 5


@pytest.mark.parametrize("ticket", ["T1", "T2"], ids=["r5a", "r5b"])
@pytest.mark.parametrize("operation", ["confirm_buy", "available"])
def test_changed_account_photo_requires_reconciliation(ticket: str, operation: str) -> None:
    """A mesma conta exige conciliação tanto para a boleta registrada quanto para outra."""
    t = draft(BUY, SELL)
    original = plan_legs(t, position())
    changed = plan_legs(t, position(holding("A", 5), holding("B")))
    book = ReservationBook()
    book.confirm_buy(original, BUY, "seed", 1, ticket="T1")
    with pytest.raises(SequenceRefusal, match="foto divergente"):
        if operation == "confirm_buy":
            book.confirm_buy(changed, BUY, "next", 1, ticket=ticket)
        else:
            book.available(changed, SELL, ticket=ticket)
    assert book.available(original, SELL, ticket="T1") == 1


def test_r5c_same_photo_cannot_replace_registered_ticket_plan() -> None:
    """Aumentar a compra assinada muda o plano mesmo com a mesma foto."""
    plan = plan_legs(draft(BUY, SELL), position())
    changed = plan_legs(draft(leg("A", Side.BUY, "1", 12), SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "seed", 1, ticket="T1")
    with pytest.raises(SequenceRefusal, match="identidade ou plano divergente"):
        book.available(changed, SELL, ticket="T1")


def test_r5d_noncanonical_plan_refuses_before_comparing_photos() -> None:
    """Mesmo sob outra foto, a adulteração da dependência invalida primeiro o plano."""
    t = draft(BUY, SELL)
    plan = plan_legs(t, position())
    changed = plan_legs(t, position(holding("A", 5), holding("B")))
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "seed", 1, ticket="T1")
    with pytest.raises(SequenceRefusal, match="identidade ou plano divergente"):
        book.available(changed._replace(dependencies=()), SELL, ticket="T2")


def test_r6_net_includes_known_cost() -> None:
    """Um centavo de custo reduz o crédito de 5,00 para 4,99."""
    for net, expected in [("-5.00", False), ("-4.99", True)]:
        t = draft(BUY, SELL, net=net, gross="25.01")
        assert within_signed_limits(t, (), SELL, known_costs=D("0.01")) is expected


def test_r7_buyback_cannot_cross_short_balance() -> None:
    """A desmontagem de dez vendidas não admite recompra de vinte."""
    closing = draft(leg("B", Side.BUY, "1.50", 20), leg("A", Side.SELL, "1.00"))
    with pytest.raises(SequenceRefusal, match="recompra atravessa saldo"):
        plan_legs(closing, position(holding("A", 10), holding("B", -10)))


def test_r8_reservation_requires_whole_lots() -> None:
    """De seis unidades, uma reserva de quatro quebra o lote de três."""
    buy, sell = leg("A", Side.BUY, "1", 6, 3), leg("B", Side.SELL, "1.50", 6, 3)
    plan = plan_legs(draft(buy, sell), position())
    book = ReservationBook()
    book.confirm_buy(plan, buy, "b1", 6, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, sell, "order", 4, ticket="T1")
    book.reserve(plan, sell, "order", 3, ticket="T1")
    assert book.available(plan, sell, ticket="T1") == 3


def test_r10_sale_cannot_exceed_planned_protection() -> None:
    """Dez unidades de compra planejada não cobrem vinte de venda."""
    with pytest.raises(SequenceRefusal, match="quantidade de proteção insuficiente"):
        plan_legs(draft(BUY, leg("B", Side.SELL, "1.50", 20)), position())


def test_r11_available_rounds_remaining_ticket_capacity_to_lot() -> None:
    """A conta tem saldo, mas as oito restantes de T1 comportam só dois lotes de três."""
    buy, sell = leg("A", Side.BUY, "1", 9, 3), leg("B", Side.SELL, "1.50", 9, 3)
    plan = plan_legs(draft(buy, sell), position())
    book = ReservationBook()
    book.confirm_buy(plan, buy, "b1", 9, ticket="T1")
    book.confirm_buy(plan, buy, "b2", 9, ticket="T2")
    book.reserve(plan, sell, "order", 3, ticket="T1")
    book.confirm_sale("sim", "order", "s1", 1)
    book.confirm_release("sim", "order", 2)
    assert book.available(plan, sell, ticket="T1") == 6


@pytest.mark.parametrize("ticket", ["", None, 7])
def test_reviewer_book_requires_a_ticket_identity(ticket: object) -> None:
    """Revisor: sem identidade de boleta o livro não credita, não consulta e não reserva."""
    plan, book = plan_legs(draft(BUY, SELL), position()), ReservationBook()
    with pytest.raises(SequenceRefusal, match="identidade"):
        book.confirm_buy(plan, BUY, "e1", 1, ticket=ticket)  # type: ignore[arg-type]
    with pytest.raises(SequenceRefusal, match="identidade"):
        book.available(plan, SELL, ticket=ticket)  # type: ignore[arg-type]
    book.confirm_buy(plan, BUY, "e1", 1, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 1


@pytest.mark.parametrize("cost", [D("-0.01"), D("NaN"), D("Infinity"), 0.01, 1])
def test_reviewer_partial_exposure_refuses_invalid_cost(cost: object) -> None:
    """Revisor: custo negativo, não finito ou fora de Decimal não entra na exposição."""
    with pytest.raises(SequenceRefusal):
        partial_exposure(draft(BUY, SELL), known_costs=cost)  # type: ignore[arg-type]
    assert partial_exposure(draft(BUY, SELL), known_costs=D("0.07")) == D("10.07")


def close_plan(quantity: int = 10, long_balance: int = 10) -> LegPlan:
    """Desmontagens D6, D7 e D10 com os limites totais literais do cartão."""
    net, gross = {6: ("3", "15"), 7: ("3.50", "17.50"), 10: ("5", "25")}[quantity]
    sale = leg("A", Side.SELL, "1", quantity)
    buy = leg("B", Side.BUY, "1.50", quantity)
    return plan_legs(draft(sale, buy, net=net, gross=gross),
                     position(holding("A", long_balance), holding("B", -10)))


def test_k1_conflicting_buybacks_refuse() -> None:
    book = ReservationBook()
    p = close_plan()
    book.admit(p, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.admissible(p, ticket="T2")


def settled_four() -> ReservationBook:
    """Admite dez, credita quatro, encerra a compra."""
    book = ReservationBook()
    p = close_plan()
    book.admit(p, ticket="T1")
    book.confirm_buy(p, p.legs[0], "e1", 4, ticket="T1")
    book.settle_buy("sim", "T1", "B")
    return book


def test_k2_settled_capacity_boundary() -> None:
    book = settled_four()
    book.admissible(close_plan(6), ticket="T2")
    with pytest.raises(SequenceRefusal):
        book.admissible(close_plan(7), ticket="T2")


def test_k3_settlement_caps_later_buy_fills() -> None:
    book = settled_four()
    p = close_plan()
    with pytest.raises(SequenceRefusal):
        book.confirm_buy(p, p.legs[0], "late", 1, ticket="T1")


def test_k4_admissible_is_read_only() -> None:
    book = ReservationBook()
    book.admissible(close_plan(), ticket="T1")
    book.admissible(close_plan(long_balance=12), ticket="T2")


def test_k5_opening_buys_have_independent_capacity() -> None:
    book = ReservationBook()
    p = plan_legs(draft(BUY, SELL), position())
    book.admit(p, ticket="T1")
    book.admit(p, ticket="T2")


def test_k6_admission_is_idempotent() -> None:
    book = ReservationBook()
    p = close_plan()
    book.admit(p, ticket="T1")
    book.admit(p, ticket="T1")
    book.admissible(p, ticket="T1")


def test_k7_failed_admit_leaves_no_occupation() -> None:
    book = ReservationBook()
    p = close_plan()
    book.admit(p, ticket="T1")
    with pytest.raises(SequenceRefusal):
        book.admit(p, ticket="T2")
    with pytest.raises(SequenceRefusal):
        book.settle_buy("sim", "T2", "B")


def test_g3_separate_accounts_can_both_buy_back_ten() -> None:
    """A ocupação de sim não consome o saldo vendido de sim2."""
    book = ReservationBook()
    p = close_plan()
    other = plan_legs(p.draft, p.position.model_copy(update={"account": "sim2"}))
    book.admit(p, ticket="T1")
    book.admit(other, ticket="T2")


def test_g4_distinct_short_series_have_independent_capacity() -> None:
    """Recomprar B não ocupa a capacidade de recomprar D na mesma conta."""
    book = ReservationBook()
    q = Position(account="sim", holdings=(holding("A", 10), holding("B", -10),
                                          holding("C", 10), holding("D", -10)),
                 pairs=(("A", "B"), ("C", "D")))
    cd = draft(leg("C", Side.SELL, "1"), leg("D", Side.BUY, "1.50"), net="5", gross="25")
    book.admit(plan_legs(close_plan().draft, q), ticket="T1")
    book.admit(plan_legs(cd, q), ticket="T2")


def test_g6_admission_remembers_reconciled_position() -> None:
    """A foto da primeira admissão prevalece mesmo antes de qualquer execução."""
    book = ReservationBook()
    book.admit(close_plan(), ticket="T1")
    with pytest.raises(SequenceRefusal, match="foto divergente; conciliação necessária"):
        book.admissible(close_plan(long_balance=12), ticket="T2")


def test_v1_another_ticket_cannot_reserve_owning_tickets_fills() -> None:
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "buy1", 4, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 4
    assert book.available(plan, SELL, ticket="T2") == 0
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, SELL, "sale2", 1, ticket="T2")
    assert book.available(plan, SELL, ticket="T1") == 4


def test_v2_partial_sale_and_release_affect_only_the_owner() -> None:
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()

    def balances() -> tuple[int, int]:
        return book.available(plan, SELL, ticket="T1"), book.available(plan, SELL, ticket="T2")

    book.confirm_buy(plan, BUY, "buy1", 4, ticket="T1")
    book.confirm_buy(plan, BUY, "buy2", 6, ticket="T2")
    book.reserve(plan, SELL, "sale1", 3, ticket="T1")
    assert balances() == (1, 6)
    book.confirm_sale("sim", "sale1", "fill1", 2)
    assert balances() == (1, 6)
    book.confirm_release("sim", "sale1", 1)
    assert balances() == (2, 6)
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, SELL, "sale2", 7, ticket="T2")
    book.reserve(plan, SELL, "sale2", 6, ticket="T2")
    assert balances() == (2, 0)


def test_v3_only_own_buybacks_release_long_protection() -> None:
    plan = close_plan()
    buyback, sale = plan.legs
    book = ReservationBook()
    book.confirm_buy(plan, buyback, "repurchase1", 4, ticket="T1")
    assert book.available(plan, sale, ticket="T1") == 4
    assert book.available(plan, sale, ticket="T2") == 0
    book.confirm_buy(plan, buyback, "repurchase2", 6, ticket="T2")
    book.reserve(plan, sale, "sale1", 4, ticket="T1")
    assert book.available(plan, sale, ticket="T1") == 0
    assert book.available(plan, sale, ticket="T2") == 6


def test_v6_live_and_filled_sales_consume_only_the_paired_series() -> None:
    pos = Position(account="sim", holdings=tuple(holding(s) for s in "ABCD"),
                   pairs=(("A", "B"), ("C", "D")))
    buy_c, sell_d = leg("C", Side.BUY, "1"), leg("D", Side.SELL, "1.50")
    plan = plan_legs(draft(BUY, SELL, buy_c, sell_d), pos)
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "buyA", 2, ticket="T1")
    book.confirm_buy(plan, buy_c, "buyC", 2, ticket="T1")
    book.reserve(plan, SELL, "sellB", 2, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 0
    assert book.available(plan, sell_d, ticket="T1") == 2
    book.confirm_sale("sim", "sellB", "fillB", 2)
    assert book.available(plan, SELL, ticket="T1") == 0
    assert book.available(plan, sell_d, ticket="T1") == 2


def authorized(ticket: TicketDraft, *grants: tuple[str, str, int]) -> TicketDraft:
    """Constrói a versão por validação pública com as autorizações informadas."""
    coverage = tuple({"series": series, "origin": origin, "quantity": qty}
                     for series, origin, qty in grants)
    return TicketDraft.model_validate(dict(ticket) | {"coverage": coverage})


def sale_only(n: int, origin: str = "T1", *, pos: Position | None = None) -> LegPlan:
    """Monta uma venda de B coberta pela série A da boleta de origem."""
    amount = str(D("1.50") * n)
    ticket = draft(leg("B", Side.SELL, "1.50", n), net="-" + amount, gross=amount)
    return plan_legs(authorized(ticket, ("A", origin, n)), pos or position())


def surplus_book(*, bought: int = 10, stopped: bool = True) -> tuple[ReservationBook, LegPlan]:
    """Monta a origem com seis vendas conciliadas e as compras indicadas."""
    book = ReservationBook()
    plan = plan_legs(draft(BUY, SELL), position())
    book.admit(plan, ticket="T1")
    book.confirm_buy(plan, BUY, "origin-buy", bought, ticket="T1")
    book.reserve(plan, SELL, "origin-sale", 6, ticket="T1")
    book.confirm_sale("sim", "origin-sale", "origin-fill", 6)
    if stopped:
        book.close("sim", "T1")
    return book, plan


def test_w3_plan_requires_relevant_sufficient_evidenced_coverage() -> None:
    """O plano exige série documentada, venda correspondente e quantidade suficiente."""
    sell = leg("B", Side.SELL, "1.50", 4)
    bare = draft(sell, net="-6", gross="6")
    only = authorized(bare, ("A", "T1", 4))
    plan = plan_legs(only, position())
    assert plan.legs == (sell,) and plan.dependencies == (("B", "A", False),)
    assert plan.protection_for(sell) == "A"
    assert partial_exposure(only) == D("0")
    assert partial_exposure(only, known_costs=D(".07")) == D(".07")
    with pytest.raises(SequenceRefusal):
        partial_exposure(bare)
    with pytest.raises(SequenceRefusal, match="pareamento ausente ou ambíguo"):
        plan_legs(bare, position())
    five = leg("B", Side.SELL, "1.50", 5)
    with pytest.raises(SequenceRefusal, match="quantidade de proteção insuficiente"):
        plan_legs(authorized(draft(five, net="-7.50", gross="7.50"), ("A", "T1", 4)), position())
    mixed = draft(leg("A", Side.BUY, "1", 1), five, net="-6.50", gross="8.50")
    mixed_plan = plan_legs(authorized(mixed, ("A", "T1", 4)), position())
    assert mixed_plan.dependencies == plan.dependencies
    invalid = (("B", "autorização sem venda correspondente"), ("Z", "série sem evidência"))
    for series, reason in invalid:
        with pytest.raises(SequenceRefusal, match=reason):
            plan_legs(authorized(draft(BUY, SELL), (series, "T1", 4)), position())
    close = authorized(draft(leg("A", Side.SELL, "1", 4), net="-4", gross="4"), ("B", "T1", 4))
    assert plan_legs(close, close_plan().position).dependencies == (("A", "B", True),)


def test_w4_open_origin_cannot_lend() -> None:
    """A cobertura própria permanece com a origem enquanto a boleta estiver aberta."""
    book, origin = surplus_book(stopped=False)
    plan = sale_only(4)
    for admission in (book.admissible, book.admit):
        with pytest.raises(SequenceRefusal, match="boleta de origem não parada"):
            admission(plan, ticket="T2")
    assert book.available(plan, plan.legs[0], ticket="T2", origin="T1") == 0
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, plan.legs[0], "borrow", 1, ticket="T2", origin="T1")
    assert book.available(origin, SELL, ticket="T1") == 4


def test_w5_release_returns_only_unfilled_surplus() -> None:
    """A liberação confirmada devolve à origem apenas o saldo que não executou."""
    book, origin = surplus_book()
    book.close("sim", "T1")
    plan = sale_only(4)
    sale = plan.legs[0]
    assert book.available(origin, SELL, ticket="T1") == 0
    with pytest.raises(SequenceRefusal):
        book.reserve(origin, SELL, "original", 1, ticket="T1")
    assert book.available(plan, sale, ticket="T2") == 0
    assert book.available(plan, sale, ticket="T2", origin="T1") == 4
    book.admit(plan, ticket="T2")
    with pytest.raises(SequenceRefusal):
        book.reserve(plan, sale, "borrow", 4, ticket="T2")
    book.reserve(plan, sale, "borrow", 4, ticket="T2", origin="T1")
    assert book.available(plan, sale, ticket="T2", origin="T1") == 0
    with pytest.raises(SequenceRefusal, match="sobra indisponível"):
        book.admissible(plan, ticket="T3")
    book.confirm_sale("sim", "borrow", "sold", 1)
    book.confirm_release("sim", "borrow", 3)
    assert book.available(plan, sale, ticket="T2", origin="T1") == 3
    book.admissible(plan, ticket="T3")
    assert book.available(plan, sale, ticket="T3", origin="T1") == 3


def test_w6_surplus_and_grant_both_bound_a_sale() -> None:
    """A reserva é limitada pela sobra global e pela autorização individual."""
    book, _ = surplus_book()
    plan = sale_only(3)
    sale = plan.legs[0]
    assert book.available(plan, sale, ticket="T2", origin="T1") == 3
    book.reserve(plan, sale, "borrow", 2, ticket="T2", origin="T1")
    assert book.available(plan, sale, ticket="T2", origin="T1") == 1
    book.confirm_sale("sim", "borrow", "sold", 2)
    assert book.available(plan, sale, ticket="T2", origin="T1") == 1
    other = sale_only(8)
    assert book.available(other, other.legs[0], ticket="T3", origin="T1") == 2


def test_w7_used_grant_stays_exhausted_after_execution() -> None:
    """A execução consome o limite mesmo após a ordem deixar de estar viva."""
    book, _ = surplus_book()
    buy, sale = leg("A", Side.BUY, "1", 2), leg("B", Side.SELL, "1.50", 5)
    ticket = authorized(draft(buy, sale, net="-5.50", gross="9.50"), ("A", "T1", 3))
    p = plan_legs(ticket, position())
    book.admit(p, ticket="T2")
    def balances() -> tuple[int, int]:
        return (book.available(p, sale, ticket="T2"),
                book.available(p, sale, ticket="T2", origin="T1"))
    assert balances() == (0, 3)
    book.reserve(p, sale, "borrow", 3, ticket="T2", origin="T1")
    book.confirm_sale("sim", "borrow", "sold", 3)
    assert balances() == (0, 0)
    book.confirm_buy(p, buy, "own", 2, ticket="T2")
    assert balances() == (2, 0)
    other = sale_only(4)
    assert book.available(other, other.legs[0], ticket="T3", origin="T1") == 1


def test_w8_own_and_borrowed_pools_are_separate() -> None:
    """Reservas em uma origem não debitam outra na mesma perna."""
    book, _ = surplus_book()
    buy = leg("A", Side.BUY, "1", 6)
    p = plan_legs(authorized(draft(buy, SELL, net="-9", gross="21"), ("A", "T1", 4)), position())
    book.admit(p, ticket="T2")
    def balances() -> tuple[int, int]:
        return (book.available(p, SELL, ticket="T2"),
                book.available(p, SELL, ticket="T2", origin="T1"))
    assert balances() == (0, 4)
    book.reserve(p, SELL, "borrow", 4, ticket="T2", origin="T1")
    book.confirm_buy(p, buy, "own", 6, ticket="T2")
    assert balances() == (6, 0)
    book.reserve(p, SELL, "own-sale", 6, ticket="T2")
    assert balances() == (0, 0)


def test_w9_origin_and_account_must_match() -> None:
    """A admissão e a consulta verificam identidade, conta e origem."""
    book, _ = surplus_book()
    own = sale_only(4, "T2")
    with pytest.raises(SequenceRefusal, match="boleta de origem não parada"):
        book.admissible(own, ticket="T2")
    assert book.available(own, own.legs[0], ticket="T2", origin="T2") == 0
    for account, ticket in (("sim", "T9"), ("outra", "T1")):
        with pytest.raises(SequenceRefusal, match="boleta desconhecida"):
            book.close(account, ticket)
    wrong = sale_only(4, "T9")
    assert book.available(wrong, wrong.legs[0], ticket="T2", origin="T1") == 0
    other = sale_only(4, pos=position(account="outra"))
    with pytest.raises(SequenceRefusal, match="boleta de origem não parada"):
        book.admissible(other, ticket="T2")
    assert book.available(other, other.legs[0], ticket="T2", origin="T1") == 0


def test_w10_self_grant_cannot_reopen_a_stopped_origin() -> None:
    """Uma autorização da própria boleta não permite usar sua sobra após a parada."""
    book = ReservationBook()
    p = plan_legs(authorized(draft(BUY, SELL), ("A", "T1", 4)), position())
    book.confirm_buy(p, BUY, "own", 10, ticket="T1")
    assert book.available(p, SELL, ticket="T1") == 10
    assert book.available(p, SELL, ticket="T1", origin="T1") == 0
    book.close("sim", "T1")
    assert book.available(p, SELL, ticket="T1") == 0
    assert book.available(p, SELL, ticket="T1", origin="T1") == 0
    with pytest.raises(SequenceRefusal, match="boleta de origem não parada"):
        book.admissible(p, ticket="T1")


def test_w11_only_one_borrower_reserves_the_surplus() -> None:
    """Oito admissões sem reserva podem disputar a mesma sobra; apenas uma reserva vence."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    book, _ = surplus_book()
    p = sale_only(4)
    barrier = Barrier(8)
    def reserve(i: int) -> bool:
        ticket = f"T{i}"
        book.admit(p, ticket=ticket)
        barrier.wait(timeout=10)
        try:
            book.reserve(p, p.legs[0], f"order-{i}", 4, ticket=ticket, origin="T1")
        except SequenceRefusal:
            return False
        return True
    with ThreadPoolExecutor(max_workers=8) as executor:
        assert sum(executor.map(reserve, range(2, 10))) == 1


def test_w12_late_buy_increases_closed_origins_surplus() -> None:
    """A parada permite conciliar compras que executaram tardiamente."""
    book, origin = surplus_book(bought=6)
    p = sale_only(4)
    with pytest.raises(SequenceRefusal, match="sobra indisponível"):
        book.admissible(p, ticket="T2")
    book.confirm_buy(origin, BUY, "late", 2, ticket="T1")
    book.admissible(p, ticket="T2")
    assert book.available(p, p.legs[0], ticket="T2", origin="T1") == 2


def test_w13_buyback_surplus_can_cover_unwinding() -> None:
    """A recompra da boleta parada libera a proteção longa para a venda autorizada."""
    book = ReservationBook()
    p = close_plan()
    buy, _ = p.legs
    book.admit(p, ticket="T1")
    book.confirm_buy(p, buy, "buyback", 4, ticket="T1")
    book.close("sim", "T1")
    sale = leg("A", Side.SELL, "1", 4)
    other = plan_legs(authorized(draft(sale, net="-4", gross="4"), ("B", "T1", 4)), p.position)
    assert book.available(other, sale, ticket="T2", origin="T1") == 4
    book.admit(other, ticket="T2")
    book.reserve(other, sale, "release-A", 4, ticket="T2", origin="T1")
    assert book.available(other, sale, ticket="T2", origin="T1") == 0


def test_w15_one_protective_buy_covers_two_distinct_sales() -> None:
    """As vendas de B e C concorrem pelas execuções da mesma proteção A."""
    b, c = leg("B", Side.SELL, "1.50", 4), leg("C", Side.SELL, "1.50", 6)
    pos = Position(account="sim", holdings=tuple(holding(s) for s in "ABC"),
                   pairs=(("A", "B"), ("A", "C")))
    p = plan_legs(draft(BUY, b, c), pos)
    book = ReservationBook()
    def balances() -> tuple[int, int]:
        return book.available(p, b, ticket="T1"), book.available(p, c, ticket="T1")
    book.confirm_buy(p, BUY, "first", 5, ticket="T1")
    assert balances() == (4, 5)
    book.reserve(p, b, "sell", 4, ticket="T1")
    assert balances() == (0, 1)
    book.confirm_buy(p, BUY, "second", 5, ticket="T1")
    assert balances() == (0, 6)
    book.confirm_sale("sim", "sell", "sold", 4)
    assert balances() == (0, 6)


def test_w16_account_cannot_buy_back_more_than_it_is_short() -> None:
    """O limite de recompra permanece compartilhado por toda a conta."""
    book = ReservationBook()
    p = close_plan()
    buy, _ = p.legs
    book.confirm_buy(p, buy, "first", 4, ticket="T1")
    book.confirm_buy(p, buy, "second", 6, ticket="T2")
    with pytest.raises(SequenceRefusal, match="execuções excedem posição vendida"):
        book.confirm_buy(p, buy, "excess", 1, ticket="T3")


def test_k2_same_origin_name_is_isolated_by_account() -> None:
    book, _ = surplus_book()
    other = position(account="outra")
    owner = plan_legs(draft(BUY, SELL), other)
    book.admit(owner, ticket="T1")
    book.confirm_buy(owner, BUY, "purchase", 7, ticket="T1")
    borrowers = (sale_only(8), sale_only(8, pos=other))

    def balances() -> tuple[int, ...]:
        return tuple(book.available(p, p.legs[0], ticket="T3", origin="T1") for p in borrowers)

    assert balances() == (4, 0)
    book.close("outra", "T1")
    assert balances() == (4, 7)


def test_k3_each_grant_accounts_for_its_own_fills_and_reservations() -> None:
    book = ReservationBook()
    owner = plan_legs(draft(BUY, SELL), position())
    for name, quantity in (("L1", 5), ("L2", 7)):
        book.confirm_buy(owner, BUY, name, quantity, ticket=name)
        book.close("sim", name)
    sale = leg("B", Side.SELL, "1.50", 8)
    plan = plan_legs(authorized(draft(sale, net="-12", gross="12"),
                                ("A", "L2", 5), ("A", "L1", 3)), position())
    book.admit(plan, ticket="T")

    def balances() -> tuple[int, ...]:
        return tuple(book.available(plan, sale, ticket="T", origin=name) for name in ("L1", "L2"))

    assert balances() == (3, 5)
    book.reserve(plan, sale, "borrow", 2, ticket="T", origin="L1")
    assert balances() == (1, 5)
    book.confirm_sale("sim", "borrow", "fill", 1)
    book.confirm_release("sim", "borrow", 1)
    assert balances() == (2, 5)


def test_k4_stopped_borrower_cannot_reserve_another_origin() -> None:
    book, _ = surplus_book()
    plan = sale_only(4)
    sale = plan.legs[0]
    book.admit(plan, ticket="T2")
    assert book.available(plan, sale, ticket="T2", origin="T1") == 4
    book.close("sim", "T2")
    assert book.available(plan, sale, ticket="T2", origin="T1") == 0
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, sale, "borrow", 1, ticket="T2", origin="T1")
    assert book.available(plan, sale, ticket="T3", origin="T1") == 4


def test_n4_live_reservation_survives_borrower_stop_until_exact_release() -> None:
    """A cedente recupera apenas o saldo vivo que a venue confirmou cancelado."""
    book, _ = surplus_book()
    plan = sale_only(4)
    sale = plan.legs[0]
    book.admit(plan, ticket="T2")
    book.reserve(plan, sale, "borrow", 4, ticket="T2", origin="T1")

    def balances() -> tuple[int, int]:
        return (book.available(plan, sale, ticket="T3", origin="T1"),
                book.available(plan, sale, ticket="T2", origin="T1"))

    book.close("sim", "T2")
    assert balances() == (0, 0)
    book.confirm_sale("sim", "borrow", "late", 1)
    assert balances() == (0, 0)
    with pytest.raises(SequenceRefusal, match="saldo final divergente"):
        book.confirm_release("sim", "borrow", 2)
    assert balances() == (0, 0)
    book.confirm_release("sim", "borrow", 3)
    assert balances() == (3, 0)


def zeroing_draft(n: int, lot: int = 1) -> TicketDraft:
    """Venda de A a um real por unidade, com limites assinados."""
    return draft(leg("A", Side.SELL, "1", n, lot), net=str(-n), gross=str(n))


def test_z1_free_long_sale_plan_and_partial_exposure() -> None:
    p = position(holding("A", 10), holding("B", -6))
    flat = position(holding("A", 10), holding("B"))
    single = Position(account="sim", holdings=(holding("A", 7),), pairs=())
    ticket = zeroing_draft(4)
    for n, photo in [(4, p), (10, flat), (7, single)]:
        one = zeroing_draft(n)
        plan = plan_legs(one, photo)
        assert plan.legs == one.legs and plan.dependencies == (("A", "A", True),)
        assert plan.protection_for(one.legs[0]) == "A"
    for n, photo in [(5, p), (11, flat)]:
        with pytest.raises(SequenceRefusal, match="saldo livre insuficiente"):
            plan_legs(zeroing_draft(n), photo)
    for one, photo in [(zeroing_draft(1), position()), (draft(leg("B", Side.SELL, "1.50", 1)), p)]:
        with pytest.raises(SequenceRefusal, match="pareamento ausente ou ambíguo"):
            plan_legs(one, photo)
    assert close_plan().dependencies == (("A", "B", True),)
    with pytest.raises(SequenceRefusal, match="autorização sem venda correspondente"):
        plan_legs(authorized(ticket, ("A", "T1", 4)), p)
    with pytest.raises(SequenceRefusal):
        partial_exposure(ticket)
    assert partial_exposure(ticket, zeroing=True) == 0
    assert partial_exposure(ticket, zeroing=True, known_costs=D(".07")) == D(".07")


def test_z2_shared_free_long_balance_is_exclusive() -> None:
    p = position(holding("A", 10), holding("B", -6))
    plan = plan_legs(zeroing_draft(4), p)
    sale, = plan.legs
    book = ReservationBook()
    book.admit(plan, ticket="T1")

    def balances() -> tuple[int, int]:
        return (book.available(plan, sale, ticket="T1"), book.available(plan, sale, ticket="T2"))

    assert balances() == (4, 4)
    assert book.available(plan, sale, ticket="T1", origin="T9") == 0
    book.reserve(plan, sale, "one", 3, ticket="T1")
    assert balances() == (1, 1)
    book.confirm_sale("sim", "one", "fill", 2)
    book.confirm_release("sim", "one", 1)
    assert balances() == (2, 2)
    book.admit(plan, ticket="T2")
    book.reserve(plan, sale, "two", 2, ticket="T2")
    assert balances() == (0, 0)
    for admission in (book.admissible, book.admit):
        with pytest.raises(SequenceRefusal, match="saldo livre indisponível"):
            admission(plan_legs(zeroing_draft(1), p), ticket="T3")
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, sale, "three", 1, ticket="T1")
    book.close("sim", "T1")
    book.confirm_release("sim", "two", 2)
    assert balances() == (0, 2)


def test_z3_limits_by_lot_leg_and_account() -> None:
    p = position(holding("A", 10), holding("B", -6))
    book = ReservationBook()
    one = plan_legs(zeroing_draft(1), p)
    four = plan_legs(zeroing_draft(4, 2), p)
    book.reserve(one, one.legs[0], "one", 1, ticket="T9")
    assert book.available(four, four.legs[0], ticket="T1") == 2
    book = ReservationBook()
    p = position(holding("A", 10), holding("B"))
    two = plan_legs(zeroing_draft(2), p)
    nine = plan_legs(zeroing_draft(9), p)
    assert book.available(two, two.legs[0], ticket="T1") == 2
    book.reserve(two, two.legs[0], "one", 2, ticket="T1")
    assert book.available(two, two.legs[0], ticket="T1") == 0
    assert book.available(nine, nine.legs[0], ticket="T2") == 8
    other = plan_legs(zeroing_draft(9), position(*p.holdings, account="outra"))
    assert book.available(other, other.legs[0], ticket="T1") == 9


def test_z4_free_stock_and_confirmed_buybacks_have_separate_capacity() -> None:
    p = position(holding("A", 10), holding("B", -6))
    buy = leg("B", Side.BUY, "1.50", 6)
    paired_sale = leg("A", Side.SELL, "1", 6)
    paired = plan_legs(draft(paired_sale, buy, net="3", gross="15"), p)
    free_sale = plan_legs(zeroing_draft(4), p)
    book = ReservationBook()
    book.admit(paired, ticket="T1")
    book.admit(free_sale, ticket="T2")

    def balances() -> tuple[int, int]:
        return (book.available(paired, paired_sale, ticket="T1"),
                book.available(free_sale, free_sale.legs[0], ticket="T2"))

    assert balances() == (0, 4)
    book.confirm_buy(paired, buy, "fill", 6, ticket="T1")
    assert balances() == (6, 4)
    book.reserve(paired, paired_sale, "paired", 6, ticket="T1")
    assert balances() == (0, 4)
    book.reserve(free_sale, free_sale.legs[0], "free", 4, ticket="T2")
    assert balances() == (0, 0)
    with pytest.raises(SequenceRefusal, match="saldo livre indisponível"):
        book.admissible(plan_legs(zeroing_draft(1), p), ticket="T3")


def test_z3_orders_on_other_free_series_do_not_reduce_capacity() -> None:
    """Na mesma conta, vender X não compromete o saldo inicial de A nem o inverso."""
    photo = Position(account="sim", holdings=(holding("A", 4), holding("X", 3)), pairs=())
    a = plan_legs(zeroing_draft(4), photo)
    x = plan_legs(draft(leg("X", Side.SELL, "1", 3), net="-3", gross="3"), photo)
    book = ReservationBook()
    book.reserve(x, x.legs[0], "x", 2, ticket="T1")
    book.confirm_sale("sim", "x", "executed-x", 1)
    assert book.available(a, a.legs[0], ticket="T2") == 4
    book.reserve(a, a.legs[0], "a", 4, ticket="T2")
    assert book.available(x, x.legs[0], ticket="T1") == 1


def wing_photo() -> Position:
    return Position(account="sim", holdings=tuple(holding(s) for s in "ABC"),
                    pairs=(("A", "B"), ("C", "B")))


def wing_draft(body: int = 10, *, reverse: bool = False,
               net: str = "1", gross: str = "25") -> TicketDraft:
    a, c = leg("A", Side.BUY, "2.00", 5), leg("C", Side.BUY, "0.60", 5)
    b = leg("B", Side.SELL, "1.20", body)
    legs = (c, b, a) if reverse else (a, b, c)
    return draft(*legs, net=net, gross=gross)


def test_b1_allocation_uses_signed_order_and_only_required_wings() -> None:
    photo, ticket = wing_photo(), wing_draft()
    p = plan_legs(ticket, photo)
    a, b, c = ticket.legs
    assert p.legs == (a, c, b)
    both = (("B", "A", False), ("B", "C", False))
    assert p.dependencies == both
    assert p.protections_for(b) == ("A", "C") and p.protection_for(b) == "A"
    assert partial_exposure(ticket) == D("13.00")
    assert plan_legs(wing_draft(reverse=True), photo).dependencies == both[::-1]
    assert plan_legs(wing_draft(6, net="5.80", gross="20.20"), photo).dependencies == both
    assert plan_legs(wing_draft(5, net="7", gross="19"), photo).dependencies == both[:1]
    with pytest.raises(SequenceRefusal, match="quantidade de proteção insuficiente"):
        plan_legs(wing_draft(11, net="-0.20", gross="26.20"), photo)
    assert plan_legs(draft(BUY, SELL), position()).dependencies == both[:1]


def test_b1_photo_refuses_ambiguous_attribution_and_incompatible_strikes() -> None:
    photo = wing_photo()
    cases = [
        ({"holdings": (holding("A"), holding("B"), holding("C", strike=D(11)))},
         "séries incompatíveis"),
        ({"pairs": (("A", "B"), ("A", "B"))}, "atribuição de proteção ambígua"),
        ({"pairs": (("A", "B"), ("B", "C"))}, "atribuição de proteção ambígua"),
        ({"holdings": (holding("A", 1), holding("B", -2), holding("C", 2))},
         "vendida aberta com mais de uma proteção"),
    ]
    for changes, reason in cases:
        with pytest.raises(SequenceRefusal, match=reason):
            plan_legs(wing_draft(), photo.model_copy(update=changes))


def test_b1_split_buy_cannot_protect_two_bodies_twice() -> None:
    photo = Position(account="sim", holdings=tuple(holding(s) for s in "ABD"),
                     pairs=(("A", "B"), ("A", "D")))
    a, b = leg("A", Side.BUY, "2", 5), leg("B", Side.SELL, "1.20", 3)
    good = draft(a, b, leg("D", Side.SELL, "1.20", 2), net="4", gross="16")
    assert plan_legs(good, photo).dependencies == (("B", "A", False), ("D", "A", False))
    with pytest.raises(SequenceRefusal, match="quantidade de proteção insuficiente"):
        plan_legs(draft(a, b, leg("D", Side.SELL, "1.20", 3), net="2.80", gross="17.20"), photo)


def test_b2_executed_units_and_release_stay_with_their_wing() -> None:
    p = plan_legs(wing_draft(), wing_photo())
    a, c, b = p.legs
    book = ReservationBook()
    book.admit(p, ticket="T1")

    def available():
        return tuple(book.available(p, b, ticket="T1", source=s) for s in ("A", "C"))

    assert available() == (0, 0) and book.available(p, b, ticket="T1") == 0
    book.confirm_buy(p, a, "a", 5, ticket="T1")
    assert available() == (5, 0) and book.available(p, b, ticket="T1") == 5
    assert book.available(p, b, ticket="T1", source="Z") == 0
    book.reserve(p, b, "one", 5, ticket="T1", source="A")
    assert available() == (0, 0)
    book.confirm_buy(p, c, "c", 3, ticket="T1")
    assert available() == (0, 3)
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(p, b, "two", 3, ticket="T1", source="A")
    book.reserve(p, b, "two", 3, ticket="T1", source="C")
    assert available() == (0, 0)
    book.confirm_buy(p, c, "c2", 2, ticket="T1")
    assert available() == (0, 2)
    book.confirm_sale("sim", "one", "partial", 2)
    book.confirm_release("sim", "one", 3)
    assert available() == (3, 2)


def test_g1_positive_paired_holding_preserves_seven_free_units() -> None:
    photo = position(holding("A", 7), holding("B", 2))
    assert plan_legs(zeroing_draft(7), photo).dependencies == (("A", "A", True),)
    with pytest.raises(SequenceRefusal, match="saldo livre insuficiente"):
        plan_legs(zeroing_draft(8), photo)


def test_b2_all_orders_share_signed_sale_limit_across_sources() -> None:
    p = plan_legs(wing_draft(6, net="5.80", gross="20.20"), wing_photo())
    a, c, b = p.legs
    book = ReservationBook()
    for buy in (a, c):
        book.confirm_buy(p, buy, buy.symbol, 5, ticket="T1")
    book.reserve(p, b, "C-first", 5, ticket="T1", source="C")
    assert book.available(p, b, ticket="T1", source="A") == 1
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(p, b, "too-many", 2, ticket="T1", source="A")


def test_b1_owned_buy_precedes_alphabetically_ordered_grant_only_sources() -> None:
    photo = Position(account="sim", holdings=tuple(holding(s) for s in "ABCD"),
                     pairs=(("D", "B"), ("A", "B"), ("C", "B")))
    ticket = draft(leg("B", Side.SELL, "1.20", 9), leg("C", Side.BUY, ".60", 3))
    signed = authorized(ticket, ("D", "T1", 3), ("A", "T2", 3))
    assert plan_legs(signed, photo).dependencies == (
        ("B", "C", False), ("B", "A", False), ("B", "D", False),
    )


def test_b1_strike_is_required_positive_exact_money() -> None:
    from pydantic import ValidationError

    fields = holding("A").model_dump(exclude={"strike"})
    with pytest.raises(ValidationError):
        Holding.model_validate(fields)
    for value in (D(0), D(-1), 1.5, D("0.001")):
        with pytest.raises(ValidationError):
            Holding.model_validate(fields | {"strike": value})


def test_b2_only_allocated_sources_can_reserve_even_if_other_wing_filled() -> None:
    plan = plan_legs(wing_draft(5, net="7", gross="19"), wing_photo())
    a, c, sale = plan.legs
    book = ReservationBook()
    book.admit(plan, ticket="T1")
    book.confirm_buy(plan, a, "fill-a", 5, ticket="T1")
    book.confirm_buy(plan, c, "fill-c", 5, ticket="T1")
    assert plan.protections_for(sale) == ("A",)
    for source in ("C", ""):
        assert book.available(plan, sale, ticket="T1", source=source) == 0
        with pytest.raises(SequenceRefusal, match="reserva indisponível"):
            book.reserve(plan, sale, "ordem", 1, ticket="T1", source=source)
    assert book.available(plan, sale, ticket="T1") == 5
    book.reserve(plan, sale, "ordem", 5, ticket="T1")


def test_external_e1_freeze_scopes_new_reservations_to_account_and_series() -> None:
    photo = Position(account="sim", holdings=tuple(holding(x) for x in "ABCD"),
                     pairs=(("A", "B"), ("C", "D")))
    ticket = draft(BUY, SELL)
    p = plan_legs(ticket, photo)
    other = plan_legs(ticket, photo.model_copy(update={"account": "outra"}))
    book = ReservationBook()
    for plan in (other, p):
        book.admit(plan, ticket="T1")
        book.confirm_buy(plan, BUY, "buy", 10, ticket="T1")
    book.reserve(p, SELL, "T1:B:1", 4, ticket="T1")
    assert book.available(p, SELL, ticket="T1") == 6 and book.frozen(p) == ()
    book.freeze("sim", "B")
    assert book.frozen(p) == ("B",) and book.available(p, SELL, ticket="T1") == 0
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(p, SELL, "T1:B:2", 1, ticket="T1")
    book.confirm_sale("sim", "T1:B:1", "x1", 3)
    book.confirm_release("sim", "T1:B:1", 1)
    for check in (book.admissible, book.admit):
        with pytest.raises(SequenceRefusal, match="série com fato externo; foto nova necessária"):
            check(p, ticket="T2")
    independent = plan_legs(draft(leg("C", Side.BUY, "1"), leg("D", Side.SELL, "1.50")), photo)
    assert book.frozen(independent) == ()
    book.admissible(independent, ticket="T3")
    assert book.frozen(other) == () and book.available(other, SELL, ticket="T1") == 10


def test_external_e2_frozen_sources_are_sorted_distinct_and_relevant() -> None:
    plan = plan_legs(draft(BUY, SELL), position())
    book = ReservationBook()
    book.confirm_buy(plan, BUY, "buy", 10, ticket="T1")
    book.freeze("sim", "A")
    assert book.frozen(plan) == ("A",) and book.available(plan, SELL, ticket="T1") == 0
    for symbol in ("C", "B", "B"):
        book.freeze("sim", symbol)
    assert book.frozen(plan) == ("A", "B")


def test_external_book_checks_identity_and_photo_before_freeze_then_grant() -> None:
    book, plan = surplus_book()
    book.freeze("sim", "A")
    with pytest.raises(SequenceRefusal, match="identidade ou plano divergente"):
        book.admit(plan._replace(dependencies=()), ticket="T1")
    changed = plan_legs(plan.draft, position(holding("A", 5), holding("B")))
    with pytest.raises(SequenceRefusal, match="foto divergente"):
        book.admissible(changed, ticket="T2")
    missing_origin = sale_only(1, "nunca-admitida")
    with pytest.raises(SequenceRefusal, match="série com fato externo; foto nova necessária"):
        book.admit(missing_origin, ticket="T3")


def test_external_freezing_one_wing_leaves_other_capacity_until_engine_notified() -> None:
    plan = plan_legs(wing_draft(), wing_photo())
    a, c, b = plan.legs
    book = ReservationBook()
    for buy in (a, c):
        book.confirm_buy(plan, buy, buy.symbol, 5, ticket="T1")
    book.freeze("sim", "A")
    assert book.available(plan, b, ticket="T1", source="A") == 0
    assert book.available(plan, b, ticket="T1", source="C") == 5
    book.reserve(plan, b, "C-only", 5, ticket="T1", source="C")


def shared_source_plan(*, reverse: bool = False) -> LegPlan:
    """Foto do Q1 e repartição de duas vendas entre A e C."""
    photo = Position(account="sim", holdings=tuple(holding(s) for s in "ABCD"),
                     pairs=(("A", "B"), ("C", "B"), ("C", "D")))
    a, c = leg("A", Side.BUY, "2"), leg("C", Side.BUY, ".60")
    b, d = leg("B", Side.SELL, "1.20", 15), leg("D", Side.SELL, ".40", 5)
    legs = (c, d, a, b) if reverse else (a, b, c, d)
    return plan_legs(draft(*legs, net="6", gross="46"), photo)


def test_q1_plan_records_takes_in_signed_order() -> None:
    plan = shared_source_plan()
    _, _, b, d = plan.legs
    assert plan.dependencies == (("B", "A", False), ("B", "C", False), ("D", "C", False))
    assert plan.quotas == (10, 5, 5)
    assert (plan.quota(b, "A"), plan.quota(b, "C"), plan.quota(d, "C")) == (15, 5, 5)
    for sale, source in ((b, "X"), (d, "A")):
        with pytest.raises(SequenceRefusal, match="proteção ausente no plano"):
            plan.quota(sale, source)
    reverse = shared_source_plan(reverse=True)
    assert reverse.dependencies == (("D", "C", False), ("B", "C", False), ("B", "A", False))
    assert reverse.quotas == (5, 5, 10)
    wing = plan_legs(wing_draft(6, net="5.80", gross="20.20"), wing_photo())
    body = wing.legs[-1]
    assert wing.quotas == (5, 1) and (wing.quota(body, "A"), wing.quota(body, "C")) == (6, 6)
    close = plan_legs(zeroing_draft(7), position(holding("A", 7), holding("B", 2)))
    assert close.dependencies == (("A", "A", True),)
    assert close.quotas == (7,) and close.quota(close.legs[0], "A") == 7


def test_q2_shared_source_keeps_each_sales_quota() -> None:
    plan, book = shared_source_plan(), ReservationBook()
    a, c, b, d = plan.legs
    book.confirm_buy(plan, c, "buy-c", 10, ticket="T1")
    assert book.available(plan, b, ticket="T1", source="C") == 5
    assert book.available(plan, d, ticket="T1", source="C") == 5
    assert book.available(plan, b, ticket="T1", source="A") == 0
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, b, "too-many", 6, ticket="T1", source="C")
    book.reserve(plan, b, "b-c", 5, ticket="T1", source="C")
    assert book.available(plan, b, ticket="T1", source="C") == 0
    assert book.available(plan, d, ticket="T1", source="C") == 5
    book.reserve(plan, d, "d-c", 5, ticket="T1", source="C")
    assert book.available(plan, d, ticket="T1", source="C") == 0
    book.confirm_buy(plan, a, "buy-a", 10, ticket="T1")
    assert book.available(plan, b, ticket="T1", source="A") == 10
    book.reserve(plan, b, "b-a", 10, ticket="T1", source="A")
    assert book.available(plan, b, ticket="T1", source="A") == 0
    assert book.available(plan, b, ticket="T1", source="C") == 0


def test_q3_reserving_first_wing_preserves_shared_wing_room() -> None:
    plan, book = shared_source_plan(), ReservationBook()
    a, c, b, d = plan.legs
    for buy in (a, c):
        book.confirm_buy(plan, buy, buy.symbol, 10, ticket="T1")
    book.reserve(plan, b, "b-a", 10, ticket="T1", source="A")
    assert book.available(plan, b, ticket="T1", source="A") == 0
    assert book.available(plan, b, ticket="T1", source="C") == 5
    assert book.available(plan, d, ticket="T1", source="C") == 5
    book.reserve(plan, b, "b-c", 5, ticket="T1", source="C")
    assert book.available(plan, b, ticket="T1", source="C") == 0
    assert book.available(plan, d, ticket="T1", source="C") == 5


def test_q4_confirmed_release_restores_only_the_unfilled_part() -> None:
    plan, book = shared_source_plan(), ReservationBook()
    _, c, b, d = plan.legs
    book.confirm_buy(plan, c, "buy-c", 10, ticket="T1")
    book.reserve(plan, b, "b-c", 5, ticket="T1", source="C")
    book.confirm_sale("sim", "b-c", "fill", 2)
    book.confirm_release("sim", "b-c", 3)
    assert book.available(plan, b, ticket="T1", source="C") == 3
    assert book.available(plan, d, ticket="T1", source="C") == 5


def test_q5_partial_buy_can_be_claimed_first_by_second_sale() -> None:
    plan, book = shared_source_plan(), ReservationBook()
    _, c, b, d = plan.legs
    book.confirm_buy(plan, c, "partial", 5, ticket="T1")
    assert book.available(plan, b, ticket="T1", source="C") == 5
    assert book.available(plan, d, ticket="T1", source="C") == 5
    book.reserve(plan, d, "d-c", 5, ticket="T1", source="C")
    assert book.available(plan, b, ticket="T1", source="C") == 0
    book.confirm_buy(plan, c, "rest", 5, ticket="T1")
    assert book.available(plan, b, ticket="T1", source="C") == 5
    assert book.available(plan, d, ticket="T1", source="C") == 0


def test_shared_quota_is_per_ticket_and_counts_all_origins() -> None:
    plan, book = shared_source_plan(), ReservationBook()
    _, c, b, _ = plan.legs
    for name in ("T1", "T2"):
        book.confirm_buy(plan, c, name, 10, ticket=name)
    book.reserve(plan, b, "first", 5, ticket="T1", source="C")
    assert book.available(plan, b, ticket="T2", source="C") == 5
    signed = authorized(plan.draft, ("C", "T1", 5))
    book.close("sim", "T1")
    other = plan_legs(signed, plan.position)
    book.admit(other, ticket="T3")
    book.confirm_buy(other, c, "third", 3, ticket="T3")
    book.reserve(other, b, "uses-own", 3, ticket="T3", source="C")
    assert book.available(other, b, ticket="T3", source="C", origin="T1") == 2


def open_butterfly(c: int = 10, pairs: tuple[tuple[str, str], ...] = (("A", "B"), ("C", "B")),
                   ) -> Position:
    return Position(account="sim", pairs=pairs, holdings=(
        holding("A", 10), holding("B", -20), holding("C", c), holding("D"),
    ))


def unwind_butterfly() -> TicketDraft:
    return draft(leg("B", Side.BUY, "1.20", 20), leg("A", Side.SELL, "2.00"),
                 leg("C", Side.SELL, ".60"), net="-2", gross="50")


def test_d1_exact_wings_are_fully_pledged_and_unwind_in_signed_order() -> None:
    photo, ticket = open_butterfly(), unwind_butterfly()
    assert photo.unpledged() == {"A": 0, "B": -20, "C": 0, "D": 0}
    plan = plan_legs(ticket, photo)
    assert plan.legs == ticket.legs
    assert plan.dependencies == (("A", "B", True), ("C", "B", True))
    assert plan.quotas == (10, 10)
    assert (plan.quota(plan.legs[1], "B"), plan.quota(plan.legs[2], "B")) == (10, 10)


@pytest.mark.parametrize(("c", "pairs"), [
    (15, (("A", "B"), ("C", "B"))),
    (5, (("A", "B"), ("C", "B"))),
    (10, (("A", "B"), ("C", "B"), ("C", "D"))),
    (10, (("C", "B"), ("A", "B"), ("A", "D"))),
])
def test_d2_ambiguous_open_wings_are_refused(c: int, pairs: tuple[tuple[str, str], ...]) -> None:
    with pytest.raises(SequenceRefusal, match="vendida aberta com mais de uma proteção"):
        plan_legs(unwind_butterfly(), open_butterfly(c, pairs))


def test_d3_wing_sales_require_sufficient_signed_buyback() -> None:
    b, a, c = unwind_butterfly().legs
    buy_ten = leg("B", Side.BUY, "1.20")
    photo = open_butterfly()
    with pytest.raises(SequenceRefusal, match="saldo livre insuficiente"):
        plan_legs(draft(a, net="-20", gross="20"), photo)
    with pytest.raises(SequenceRefusal, match="quantidade de proteção insuficiente"):
        plan_legs(draft(buy_ten, a, c, net="-14", gross="38"), photo)
    with pytest.raises(SequenceRefusal, match="recompra atravessa saldo conciliado"):
        plan_legs(draft(leg("B", Side.BUY, "1.20", 21), a, c, net="-.80", gross="51.20"), photo)
    assert plan_legs(draft(b, a, net="4", gross="44"), photo).dependencies == (("A", "B", True),)
    half = draft(buy_ten, leg("A", Side.SELL, "2", 5), leg("C", Side.SELL, ".60", 5),
                 net="-1", gross="25")
    assert plan_legs(half, photo).quotas == (5, 5)


def test_d4_wings_compete_for_the_same_executed_buybacks() -> None:
    plan, book = plan_legs(unwind_butterfly(), open_butterfly()), ReservationBook()
    b, a, c = plan.legs
    book.admit(plan, ticket="T1")

    def available() -> tuple[int, int]:
        return book.available(plan, a, ticket="T1"), book.available(plan, c, ticket="T1")

    assert available() == (0, 0)
    book.confirm_buy(plan, b, "first", 10, ticket="T1")
    assert available() == (10, 10)
    book.reserve(plan, c, "c1", 6, ticket="T1")
    assert available() == (4, 4)
    book.confirm_buy(plan, b, "second", 10, ticket="T1")
    assert available() == (10, 4)
    book.reserve(plan, a, "a1", 10, ticket="T1")
    book.reserve(plan, c, "c2", 4, ticket="T1")
    assert available() == (0, 0)


def test_d5_preserve_uncovered_balance_and_reverse_exact_pairs() -> None:
    assert position(holding("A", 10), holding("B", -10)).unpledged()["A"] == 0
    assert position(holding("A", 5), holding("B", -10)).unpledged()["A"] == -5
    shared = Position(account="sim", holdings=(holding("A", 12), holding("B", -10),
                                              holding("D", -1)), pairs=(("A", "B"), ("A", "D")))
    assert shared.unpledged()["A"] == 1
    assert open_butterfly(pairs=(("C", "B"), ("A", "B"))).unpledged() == {
        "A": 0, "B": -20, "C": 0, "D": 0,
    }


def test_d6_mount_another_butterfly_on_exact_open_position() -> None:
    plan = plan_legs(wing_draft(), open_butterfly())
    assert plan.dependencies == (("B", "A", False), ("B", "C", False))
    assert plan.quotas == (5, 5)


@pytest.mark.parametrize("invalid_wing", ["A", "C"])
def test_d2_ambiguous_debt_precedes_strike_compatibility(invalid_wing: str) -> None:
    photo = Position(account="sim", pairs=(("A", "B"), ("C", "B")), holdings=(
        holding("A", 1, strike=D(11 if invalid_wing == "A" else 10)), holding("B", -2),
        holding("C", 2, strike=D(11 if invalid_wing == "C" else 12)),
    ))
    with pytest.raises(SequenceRefusal, match="vendida aberta com mais de uma proteção"):
        plan_legs(wing_draft(), photo)


def test_d4_two_buybacks_cannot_dispose_of_the_same_ten_wings() -> None:
    plan = plan_legs(draft(leg("B", Side.BUY, "1.20"), leg("A", Side.SELL, "2.00"),
                           net="-8", gross="32"), open_butterfly())
    b, a = plan.legs
    book = ReservationBook()
    for ticket in ("T1", "T2"):
        book.admit(plan, ticket=ticket)
        book.confirm_buy(plan, b, ticket, 10, ticket=ticket)
    book.reserve(plan, a, "first-sale", 10, ticket="T1")
    assert book.available(plan, a, ticket="T2") == 0
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, a, "second-sale", 1, ticket="T2")


def declared(*legs: Leg, series: tuple[str, ...] = ("B",), net: str = "-15",
             gross: str = "15") -> TicketDraft:
    """Boleta com venda declarada sem cobertura rastreada."""
    return TicketDraft.model_validate(dict(draft(*legs, net=net, gross=gross))
                                      | {"untracked_sales": series})


def bare(account: str = "sim") -> Position:
    """Foto com A e B zeradas e nenhum par: nenhuma das duas é série de estrutura."""
    return Position(account=account, holdings=(holding("A"), holding("B")), pairs=())


def test_sc3_declared_sale_is_planned_without_a_source() -> None:
    """A venda declarada entra no plano sem compra nem saldo; a não declarada segue recusada."""
    plan = plan_legs(declared(SELL), bare())
    assert (plan.legs, plan.dependencies, plan.quotas) == ((SELL,), (("B", "B", False),), (10,))
    assert plan.untracked(SELL) and plan.protections_for(SELL) == ("B",)
    assert plan.quota(SELL, "B") == 10
    with pytest.raises(SequenceRefusal, match="pareamento ausente ou ambíguo"):
        plan_legs(draft(SELL, net="-15", gross="15"), position())
    covered = plan_legs(draft(BUY, SELL), position())
    assert not covered.untracked(SELL) and covered.dependencies == (("B", "A", False),)
    own = plan_legs(draft(leg("A", Side.SELL, "1"), net="-10", gross="10"),
                    position(holding("A", 10), holding("B")))
    assert not own.untracked(own.legs[0]) and own.dependencies == (("A", "A", True),)


def test_sc4_declared_sale_must_have_no_tracked_cover() -> None:
    """Declarar venda que o plano cobre, ou que vende saldo próprio, é contradição e recusa."""
    refusal = "venda declarada tem cobertura rastreada"
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(BUY, SELL, net="-5", gross="25"), position())
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(SELL), position(holding("A"), holding("B", 10)))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(leg("A", Side.SELL, "1"), series=("A",), net="-10", gross="10"),
                  position(holding("A", 10), holding("B", -10)))
    with pytest.raises(SequenceRefusal, match="posição ausente ou duplicada"):
        plan_legs(declared(leg("Z", Side.SELL, "1"), series=("Z",), net="-10", gross="10"),
                  position())
    short = Position(account="sim", holdings=(holding("A"), holding("B", -5)), pairs=())
    assert plan_legs(declared(SELL), short).dependencies == (("B", "B", False),)
    one = Position(account="sim", holdings=(holding("A"), holding("B", 1)), pairs=())
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(SELL), one)
    granted = authorized(declared(SELL), ("A", "T1", 10))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(granted, position())
    buyback = declared(leg("B", Side.BUY, "1.55"), leg("A", Side.SELL, "1"), series=("A",),
                       net="5.50", gross="25.50")
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(buyback, position(holding("A", 10), holding("B", -10)))
    four = leg("A", Side.SELL, "1", 4), leg("B", Side.SELL, "1.50", 4)
    source = authorized(declared(*four, series=("A",), net="-10", gross="10"), ("A", "T1", 4))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(source, position())
    kept = plan_legs(authorized(draft(four[1], net="-6", gross="6"), ("A", "T1", 4)), position())
    assert kept.dependencies == (("B", "A", False),) and not kept.untracked(four[1])
    turned = authorized(declared(four[1], four[0], series=("A",), net="-10", gross="10"),
                        ("A", "T1", 4))
    assert [item.symbol for item in turned.legs] == ["B", "A"]
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(turned, position())
    rows = (holding("X", 10), holding("A", -10), holding("B"))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(leg("A", Side.SELL, "1"), series=("A",), net="-10", gross="10"),
                  Position(account="sim", holdings=rows, pairs=(("X", "A"),)))
    loose = plan_legs(declared(leg("A", Side.SELL, "1"), series=("A",), net="-10", gross="10"),
                      Position(account="sim", holdings=rows, pairs=(("X", "B"),)))
    assert loose.dependencies == (("A", "A", False),)
    long_end = declared(leg("A", Side.SELL, "1"), series=("A",), net="-10", gross="10")
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(long_end, position())
    bare = Position(account="sim", holdings=(holding("A"), holding("B")), pairs=())
    assert plan_legs(long_end, bare).dependencies == (("A", "A", False),)
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(authorized(long_end, ("A", "T1", 4)), bare)
    for rows in ((holding("A"), holding("B")), (holding("A", 4), holding("B"))):
        with pytest.raises(SequenceRefusal, match=refusal):
            plan_legs(declared(SELL), position(*rows))
    three = holding("A"), holding("B"), holding("C")
    body = declared(leg("C", Side.SELL, "1"), series=("C",), net="-10", gross="10")
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(body, Position(account="sim", holdings=three, pairs=(("A", "C"), ("B", "C"))))
    assert plan_legs(body, position(*three)).dependencies == (("C", "C", False),)
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(long_end, Position(account="sim", holdings=three, pairs=(("A", "B"), ("A", "C"))))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(long_end, position(holding("A"), holding("B", 10)))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(declared(SELL), position(holding("A", 10), holding("B")))
    four_rows = (*three, holding("D"))
    two = Position(account="sim", holdings=four_rows, pairs=(("A", "B"), ("C", "D")))
    cover = leg("D", Side.SELL, "1", 4)
    mixed = authorized(declared(leg("A", Side.SELL, "1"), cover, series=("A",), net="-14",
                                gross="14"), ("C", "T1", 4))
    with pytest.raises(SequenceRefusal, match=refusal):
        plan_legs(mixed, two)
    apart = authorized(declared(leg("A", Side.SELL, "1"), cover, series=("A",), net="-14",
                                gross="14"), ("C", "T1", 4))
    kept = plan_legs(apart, Position(account="sim", holdings=four_rows, pairs=(("C", "D"),)))
    assert kept.dependencies == (("A", "A", False), ("D", "C", False))


def test_sc5_mixed_ticket_keeps_the_covered_sale_on_its_protection() -> None:
    """Na boleta mista, só a venda declarada fica sem fonte; a coberta segue presa à compra."""
    other = leg("C", Side.SELL, "0.80")
    rows = position(holding("A"), holding("B"), holding("C"))
    plan = plan_legs(declared(BUY, SELL, other, series=("C",), net="-13", gross="33"), rows)
    assert plan.dependencies == (("B", "A", False), ("C", "C", False))
    assert (plan.untracked(SELL), plan.untracked(other)) == (False, True)
    book = ReservationBook()
    book.admit(plan, ticket="T1")
    assert (book.available(plan, SELL, ticket="T1"),
            book.available(plan, other, ticket="T1")) == (0, 10)
    book.confirm_buy(plan, BUY, "b1", 4, ticket="T1")
    assert (book.available(plan, SELL, ticket="T1"),
            book.available(plan, other, ticket="T1")) == (4, 10)


def test_sc6_book_gives_a_declared_sale_its_own_quantity_and_nothing_else() -> None:
    """A venda declarada reserva até a própria quantidade e não toca outras boletas."""
    sale = leg("B", Side.SELL, "1.50", 9, 3)
    plan = plan_legs(declared(sale, net="-13.50", gross="13.50"), bare())
    book = ReservationBook()
    book.admit(plan, ticket="T2")
    assert book.available(plan, sale, ticket="T2") == 9
    assert book.available(plan, sale, ticket="T2", origin="T1") == 0
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, sale, "big", 12, ticket="T2")
    with pytest.raises(SequenceRefusal, match="reserva indisponível"):
        book.reserve(plan, sale, "odd", 4, ticket="T2")
    book.reserve(plan, sale, "o1", 6, ticket="T2")
    assert book.available(plan, sale, ticket="T2") == 3
    book.confirm_sale("sim", "o1", "s1", 2)
    book.confirm_release("sim", "o1", 4)
    assert book.available(plan, sale, ticket="T2") == 6
    buyer = plan_legs(draft(leg("B", Side.BUY, "1.50"), net="15", gross="15"), bare())
    with pytest.raises(SequenceRefusal, match="série com venda declarada em outra boleta"):
        book.admit(buyer, ticket="T1")
    assert book.available(plan, sale, ticket="T2") == 6
    book.freeze("sim", "B")
    assert book.available(plan, sale, ticket="T2") == 0
    with pytest.raises(SequenceRefusal, match="série com fato externo"):
        book.admissible(plan, ticket="T2")


def test_sc7_declared_sale_on_an_existing_short_is_not_a_buyback() -> None:
    """Com saldo já vendido e sem par, a venda declarada soma a própria quantidade."""
    short = Position(account="sim", holdings=(holding("A"), holding("B", -5)), pairs=())
    plan = plan_legs(declared(SELL), short)
    book = ReservationBook()
    book.admit(plan, ticket="T1")
    assert book.available(plan, SELL, ticket="T1") == 10


def test_sc14_book_refuses_a_declared_series_that_another_ticket_tracks() -> None:
    """Entre boletas e nas duas ordens: série declarada e série de compra não convivem."""
    sale = leg("A", Side.SELL, "1")
    bare = Position(account="sim", holdings=(holding("A"), holding("B")), pairs=())
    loose = plan_legs(declared(sale, series=("A",), net="-10", gross="10"), bare)
    covered = plan_legs(draft(BUY, net="10", gross="10"), bare)
    declared_cover = "venda declarada tem cobertura rastreada"
    declared_elsewhere = "série com venda declarada em outra boleta"
    apart = bare.model_copy(update={"account": "outra"})
    loose_apart = plan_legs(loose.draft, apart)
    covered_apart = plan_legs(covered.draft, apart)

    book = ReservationBook()
    book.admit(covered, ticket="T1")
    book.admissible(loose_apart, ticket="T2")
    with pytest.raises(SequenceRefusal, match=declared_cover):
        book.admissible(loose, ticket="T2")
    with pytest.raises(SequenceRefusal, match=declared_cover):
        book.admit(loose, ticket="T2")
    book.confirm_buy(covered, BUY, "b1", 4, ticket="T1")
    book.settle_buy("sim", "T1", "A")
    book.close("sim", "T1")
    with pytest.raises(SequenceRefusal, match=declared_cover):
        book.admissible(loose, ticket="T2")

    book = ReservationBook()
    book.admit(covered, ticket="T1")
    book.settle_buy("sim", "T1", "A")
    book.admit(loose, ticket="T2")
    assert book.available(loose, sale, ticket="T2") == 10

    book = ReservationBook()
    book.admit(loose, ticket="T2")
    book.admissible(loose, ticket="T2")
    book.admissible(covered_apart, ticket="T1")
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admissible(covered, ticket="T1")
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admit(covered, ticket="T1")
    book.close("sim", "T2")
    book.admissible(covered, ticket="T1")

    book = ReservationBook()
    book.admit(loose, ticket="T2")
    book.reserve(loose, sale, "o1", 10, ticket="T2")
    book.close("sim", "T2")
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admissible(covered, ticket="T1")
    book.confirm_sale("sim", "o1", "s1", 3)
    book.confirm_release("sim", "o1", 7)
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admissible(covered, ticket="T1")

    book = ReservationBook()
    book.admit(loose, ticket="T2")
    book.reserve(loose, sale, "o1", 10, ticket="T2")
    book.confirm_release("sim", "o1", 10)
    book.close("sim", "T2")
    book.admissible(covered, ticket="T1")

    book = ReservationBook()
    book.admit(loose, ticket="T2")
    book.admit(loose, ticket="T3")
    other = plan_legs(declared(SELL), bare)
    book.admit(other, ticket="T4")
    assert book.available(loose, sale, ticket="T3") == 10

    book = ReservationBook()
    other_apart = plan_legs(other.draft, apart)
    buy_b = draft(leg("B", Side.BUY, "1.50"), net="15", gross="15")
    book.admit(other, ticket="T1")
    book.close("sim", "T1")
    book.admit(other_apart, ticket="T1")
    book.reserve(other_apart, SELL, "o1", 10, ticket="T1")
    book.admissible(plan_legs(buy_b, bare), ticket="T2")
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admissible(plan_legs(buy_b, apart), ticket="T2")

    mixed = plan_legs(declared(leg("B", Side.BUY, "1.50"), sale, series=("A",), net="5",
                               gross="25"), bare)
    book = ReservationBook()
    book.admit(covered, ticket="T1")
    with pytest.raises(SequenceRefusal, match=declared_cover):
        book.admissible(mixed, ticket="T2")
    book = ReservationBook()
    book.admit(mixed, ticket="T2")
    book.admissible(mixed, ticket="T2")
    with pytest.raises(SequenceRefusal, match=declared_elsewhere):
        book.admissible(covered, ticket="T1")
    with pytest.raises(SequenceRefusal, match=declared_cover):
        book.admissible(other, ticket="T3")
    book.admissible(plan_legs(buy_b, bare), ticket="T3")
