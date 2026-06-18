"""Number -> English words, formatted to match the CI/PL wording conventions.

We roll our own converter (no third-party dependency) because the output must
match the exact phrasing used on the documents, e.g.:

    46247.20 -> "FORTY-SIX THOUSAND TWO HUNDRED AND FORTY-SEVEN AND TWENTY CENTS ONLY."
    18       -> "EIGHTEEN"
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen",
]
_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
    "eighty", "ninety",
]
_SCALES = [
    (1_000_000_000_000, "trillion"),
    (1_000_000_000, "billion"),
    (1_000_000, "million"),
    (1_000, "thousand"),
]


def _under_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + ("-" + _ONES[ones] if ones else "")


def _under_thousand(n: int) -> str:
    """0-999 -> words, using British 'hundred and ...' style."""
    hundreds, rest = divmod(n, 100)
    if hundreds and rest:
        return _ONES[hundreds] + " hundred and " + _under_hundred(rest)
    if hundreds:
        return _ONES[hundreds] + " hundred"
    return _under_hundred(rest)


def int_to_words(n: int) -> str:
    """Convert a non-negative integer to lowercase English words."""
    if n < 0:
        raise ValueError("negative numbers are not supported")
    if n < 1000:
        return _under_thousand(n)

    parts: list[str] = []
    remainder = n
    for value, name in _SCALES:
        if remainder >= value:
            chunk, remainder = divmod(remainder, value)
            parts.append(_under_thousand(chunk) + " " + name)
    if remainder:
        # Join the final < 1000 chunk with "and" when there is no hundreds part,
        # matching natural invoice wording (e.g. "... thousand and forty-seven"
        # only when appropriate). When the chunk has hundreds it already reads
        # "... two hundred and forty-seven".
        if remainder < 100:
            parts.append("and " + _under_thousand(remainder))
        else:
            parts.append(_under_thousand(remainder))
    return " ".join(parts)


def _split_amount(amount) -> tuple[int, int]:
    """Return (whole_dollars, cents) rounded half-up to 2 decimals."""
    d = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole = int(d)
    cents = int((d - whole) * 100)
    return whole, cents


def money_in_words(amount, currency: str = "U.S.DOLLARS") -> str:
    """Amount -> uppercase words ending in ONLY.

    >>> money_in_words(46247.20)
    'FORTY-SIX THOUSAND TWO HUNDRED AND FORTY-SEVEN AND TWENTY CENTS ONLY.'
    >>> money_in_words(100)
    'ONE HUNDRED ONLY.'
    """
    whole, cents = _split_amount(amount)
    text = int_to_words(whole)
    if cents:
        text += " and " + int_to_words(cents) + " cents"
    text += " only."
    return text.upper()


def ci_total_say(amount, currency: str = "U.S.DOLLARS") -> str:
    """Full CI line, e.g. 'TOTAL SAY IN U.S.DOLLARS ... ONLY.'"""
    return f"TOTAL SAY IN {currency} {money_in_words(amount, currency)}"


def packages_in_words(n: int) -> str:
    """18 -> 'EIGHTEEN'."""
    return int_to_words(int(n)).upper()


def pl_total_say(n: int) -> str:
    """Full PL line, e.g. 'TOTAL SAYS EIGHTEEN PACKAGES.'"""
    return f"TOTAL SAYS {packages_in_words(n)} PACKAGES."
