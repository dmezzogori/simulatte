"""Comparison of what a documented program prints with the output its page shows.

The pages show output copied from one platform. The maths library of another can differ in the last place of a
``log`` or an ``exp``, which can move the last printed digit of a figure. So a figure with decimals may differ from
the shown one by one unit of its last printed place; whole numbers (counts, ids, seeds) and all other text are
compared exactly.
"""

from __future__ import annotations

import re

# A figure with decimals, with its sign: 12.057, -0.58, 81.8 (of "81.8%"). Whole numbers are text.
FIGURE = re.compile(r"[-+]?\d+\.\d+")


def _split(text: str) -> tuple[list[str], list[str]]:
    """The text between the figures, with runs of spaces as one space, and the figures."""
    return [re.sub(r" +", " ", part) for part in FIGURE.split(text)], FIGURE.findall(text)


def same_output(printed: str, shown: str) -> bool:
    """Whether `printed` is `shown`, each figure with decimals within one unit of its last printed place.

    Args:
        printed: What the program wrote.
        shown: The output on the page.

    Returns:
        True when the two have the same text and figures that agree. Runs of spaces count as one space, since a
        figure that gains a digit shifts a padded column.
    """
    if printed == shown:
        return True
    text, figures = _split(printed)
    shown_text, shown_figures = _split(shown)
    if text != shown_text or len(figures) != len(shown_figures):
        return False
    for figure, expected in zip(figures, shown_figures, strict=True):
        places = len(expected.partition(".")[2])
        if len(figure.partition(".")[2]) != places:
            return False
        if abs(float(figure) - float(expected)) > 1.0000001 * 10.0**-places:
            return False
    return True


def assert_same_output(printed: str, shown: str, message: str) -> None:
    """Fail with `message` and both texts when `printed` is not `shown` (see :func:`same_output`)."""
    assert same_output(printed, shown), f"{message}\n--- printed ---\n{printed}\n--- the page shows ---\n{shown}"
