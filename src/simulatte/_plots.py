"""Drawing of the collectors' time series with matplotlib, which the plot methods import when they are called."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Generator, Sequence
    from types import ModuleType

    from matplotlib.axes import Axes


@contextmanager
def axes(plt: ModuleType, title: str, xlabel: str, ylabel: str) -> Generator[Axes]:
    """Give axes of `plt` (``matplotlib.pyplot``) to draw on, then label them and show the figure.

    They are the current axes, so a figure that the caller has prepared is used. Where something is drawn on them
    already, for example the plot before, which ``show`` does not remove with every backend, they are those of a new
    figure."""
    ax = plt.gca()
    if ax.has_data():
        ax = plt.figure().add_subplot()
    yield ax
    ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
    plt.show()


def steps(ax: Axes, points: Sequence[tuple[float, float]], *, fill: float = 0.0, label: str | None = None) -> None:
    """Draw `points`, ``(time, value)`` pairs, as steps, with the area below them filled at the opacity `fill`."""
    x, y = zip(*points, strict=True)
    ax.step(x, y, where="post", label=label)
    if fill:
        ax.fill_between(x, y, step="post", alpha=fill)
