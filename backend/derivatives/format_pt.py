"""Formato pt-BR compartilhado pelas telas do Laboratório. Folha: só biblioteca padrão."""
from decimal import MAX_EMAX, MAX_PREC, MIN_EMIN, ROUND_HALF_EVEN, Context, Decimal

ABSENT = "—"
STYLE_LABELS_PT = {"AMERICAN": ("🇺🇸", "Americana"), "EUROPEAN": ("🇪🇺", "Europeia")}
CENT = Decimal("0.01")
EXACT = Context(prec=MAX_PREC, Emin=MIN_EMIN, Emax=MAX_EMAX, capitals=1,
                rounding=ROUND_HALF_EVEN, clamp=0, flags=[], traps=[])
MAX_ADJUSTED = 15


def num(value: Decimal) -> str:
    """Número pt-BR exato, com ao menos duas casas; fora da escala, o texto do motor."""
    if value.is_zero():
        return "0,00"
    sign = "-" if value.is_signed() else ""
    magnitude = value.copy_abs()
    if value.adjusted() > MAX_ADJUSTED:
        return sign + EXACT.to_sci_string(magnitude)
    exponent = magnitude.as_tuple().exponent
    if isinstance(exponent, int) and exponent > -2:
        magnitude = magnitude.quantize(CENT, context=EXACT)
    whole, fraction = format(magnitude, "f").split(".")
    return f"{sign}{int(whole):,}".replace(",", ".") + "," + fraction
