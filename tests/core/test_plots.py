"""The plots of the time-series collectors, drawn in memory with matplotlib's Agg backend."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from simulatte.collectors import ServerTimeSeries, ShopFloorTimeSeries
from simulatte.environment import Environment
from simulatte.intralogistics import FleetTimeSeries, build_simple_system
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

POINTS = [(0.0, 2), (3.0, 1), (5.0, 4)]


@pytest.fixture(autouse=True)
def shown(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """The axes that ``plt.show`` was called for; no figure is open before the test or stays open after it."""
    plt = pytest.importorskip("matplotlib.pyplot")
    plt.switch_backend("Agg")
    plt.close("all")
    axes: list[Any] = []
    monkeypatch.setattr(plt, "show", lambda: axes.extend(plt.gcf().axes))
    yield axes
    assert len(plt.get_fignums()) == len(axes)  # no figure was made and not shown
    plt.close("all")


@pytest.fixture
def series(env: Environment) -> dict[type, Any]:
    """A collector of each class, by class, at time 9 of a run without events."""
    shopfloor = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=shopfloor, name="saw")
    fleet = build_simple_system(env, n_agvs=1).fleet
    collectors = (ShopFloorTimeSeries(shopfloor), ServerTimeSeries(server), FleetTimeSeries(fleet))
    env.run(until=9)
    return {type(collector): collector for collector in collectors}


def labels(axes: Any) -> tuple[str, str, str]:
    return axes.get_title(), axes.get_xlabel(), axes.get_ylabel()


@pytest.mark.parametrize(
    ("collector", "method", "attribute", "title", "ylabel", "fill"),
    [
        (ShopFloorTimeSeries, "plot_wip", "wip_ts", "Total WIP over time", "WIP (total processing time)", [0.3]),
        (ShopFloorTimeSeries, "plot_job_count", "job_count_ts", "Jobs in system over time", "Job Count", [0.3]),
        (
            ShopFloorTimeSeries,
            "plot_throughput",
            "throughput_ts",
            "Cumulative throughput over time",
            "Completed Jobs",
            [],
        ),
        (ServerTimeSeries, "plot_qt", "qt", "Q(t): Server(id='saw') queue length over time", "Queue Length", [1.0]),
        (ServerTimeSeries, "plot_ut", "ut", "U(t): Server(id='saw') utilization over time", "Utilization rate", [1.0]),
        (
            FleetTimeSeries,
            "plot_fleet_utilization",
            "fleet_utilization_ts",
            "Fleet Utilization Over Time",
            "Fleet Utilization",
            [],
        ),
        (
            FleetTimeSeries,
            "plot_open_requests",
            "open_requests_ts",
            "Open Transport Requests Over Time",
            "Open Requests",
            [],
        ),
        (FleetTimeSeries, "plot_throughput", "throughput_ts", "Throughput Over Time", "Cumulative Missions", []),
    ],
)
def test_step_plots(collector, method, attribute, title, ylabel, fill, series, shown) -> None:
    setattr(series[collector], attribute, list(POINTS))
    getattr(series[collector], method)()
    (axes,) = shown
    assert labels(axes) == (title, "Time" if collector is FleetTimeSeries else "Simulation Time", ylabel)
    (line,) = axes.lines
    points = [*POINTS, (9, 4)] if method == "plot_ut" else POINTS  # the utilization goes on to the current time
    assert line.get_xydata().tolist() == [list(point) for point in points]
    assert line.get_drawstyle() == "steps-post"
    assert [area.get_alpha() for area in axes.collections] == fill


def test_lateness_plot(series, shown) -> None:
    series[ShopFloorTimeSeries].lateness_ts = [(1.0, -2.0), (4.0, 0.0), (6.0, 3.0)]
    series[ShopFloorTimeSeries].plot_lateness()
    (axes,) = shown
    assert labels(axes) == ("Job lateness over time", "Simulation Time", "Lateness (positive = tardy)")
    (jobs,) = axes.collections
    assert jobs.get_offsets().tolist() == [[1.0, -2.0], [4.0, 0.0], [6.0, 3.0]]
    early, tardy = [0.0, 128 / 255, 0.0, 0.6], [1.0, 0.0, 0.0, 0.6]
    assert jobs.get_facecolors().tolist() == [early, early, tardy]
    assert [line.get_ydata() for line in axes.lines] == [[0, 0]]


def test_buffer_fill_plot(series, shown) -> None:
    fills = {"in": POINTS, "out": [(0.0, 0), (4.0, 1)]}
    series[FleetTimeSeries].buffer_fill_ts = fills
    series[FleetTimeSeries].plot_buffer_fill()
    (axes,) = shown
    assert labels(axes) == ("Buffer Fill Over Time", "Time", "Pallets")
    assert {line.get_label(): [tuple(p) for p in line.get_xydata()] for line in axes.lines} == fills
    assert [text.get_text() for text in axes.get_legend().get_texts()] == ["in", "out"]


def test_a_plot_does_not_draw_over_the_one_before(series, shown) -> None:
    plt = pytest.importorskip("matplotlib.pyplot")
    prepared = plt.figure()
    collector = series[ShopFloorTimeSeries]
    collector.wip_ts = collector.job_count_ts = POINTS
    collector.plot_wip()
    collector.plot_job_count()
    assert [axes.get_title() for axes in shown] == ["Total WIP over time", "Jobs in system over time"]
    assert [len(axes.lines) for axes in shown] == [1, 1]
    assert shown[0].figure is prepared


@pytest.mark.parametrize(
    ("collector", "method", "error"),
    [
        (ShopFloorTimeSeries, "plot_wip", "No WIP data"),
        (ShopFloorTimeSeries, "plot_job_count", "No job count data"),
        (ShopFloorTimeSeries, "plot_throughput", "No throughput data"),
        (ShopFloorTimeSeries, "plot_lateness", "No lateness data"),
        (ServerTimeSeries, "plot_qt", "No queue length data"),
    ],
)
def test_production_plots_without_data_raise(collector, method, error, series, shown) -> None:
    with pytest.raises(RuntimeError, match=error):
        getattr(series[collector], method)()
    assert shown == []


@pytest.mark.parametrize("method", ["plot_fleet_utilization", "plot_open_requests", "plot_buffer_fill"])
def test_fleet_plots_without_data_draw_nothing(method, series, shown) -> None:
    series[FleetTimeSeries].buffer_fill_ts = {}
    getattr(series[FleetTimeSeries], method)()
    assert shown == []
