from app.generator.words import (
    ci_total_say,
    money_in_words,
    packages_in_words,
    pl_total_say,
    int_to_words,
)


def test_money_with_cents():
    assert money_in_words(46247.20) == (
        "FORTY-SIX THOUSAND TWO HUNDRED AND FORTY-SEVEN AND TWENTY CENTS ONLY."
    )


def test_money_whole():
    assert money_in_words(100) == "ONE HUNDRED ONLY."


def test_ci_total_say():
    assert ci_total_say(46247.20) == (
        "TOTAL SAY IN U.S.DOLLARS FORTY-SIX THOUSAND TWO HUNDRED "
        "AND FORTY-SEVEN AND TWENTY CENTS ONLY."
    )


def test_packages():
    assert packages_in_words(18) == "EIGHTEEN"
    assert pl_total_say(18) == "TOTAL SAYS EIGHTEEN PACKAGES."


def test_int_words():
    assert int_to_words(43120) == "forty-three thousand one hundred and twenty"
    assert int_to_words(64864) == "sixty-four thousand eight hundred and sixty-four"
