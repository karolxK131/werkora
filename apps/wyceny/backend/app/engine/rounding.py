from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
HOUR_Q = Decimal("0.0001")


def q(value) -> Decimal:
    """Bezpieczna konwersja do Decimal (float przez str, aby uniknąć błędów binarnych)."""
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    return Decimal(value)


def money(value) -> Decimal:
    """Zaokrąglenie kwoty do groszy/centów, metoda handlowa (połówki w górę)."""
    return q(value).quantize(CENT, rounding=ROUND_HALF_UP)


def hours(value) -> Decimal:
    """Roboczogodziny przechowywane z dokładnością 0.0001 h."""
    return q(value).quantize(HOUR_Q, rounding=ROUND_HALF_UP)
