"""Draw the figures of the plant warehouse reference and explanation pages.

    uv run --all-extras python scripts/docs/plant_figures.py [out-dir] [svg|png]

Writes four SVG files to `out-dir` (default `docs/assets/plant`):

- `network.svg`: the network of the small reference plant, `sr01_config()`, drawn from `plant_geometry` and
  `plant_network`, with numbered marks on its parts (docs/plant/reference/geometry.md lists them);
- `deadlock-backbone.svg`, `deadlock-swap.svg`, `deadlock-aisle.svg`: schematic drawings of the three deadlock
  shapes of docs/plant/explanation/traffic.md. They are drawings, not recorded frames: the nodes are named as the
  plant names them and the positions are chosen for reading.

Needs matplotlib (the `plot` extra).
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

from simulatte.intralogistics.plant import plant_geometry, plant_network, sr01_config

matplotlib.rcParams["svg.hashsalt"] = "simulatte-docs"  # stable ids in the SVG
matplotlib.rcParams["font.family"] = "DejaVu Sans"

FLOOR = "#9aa0a6"
RACK = "#d8c7a8"
AREA = "#e8eef7"
NODE = "#5f6368"
TWO = "#1a73e8"
MARK = "#c5221f"
HELD = "#fbbc04"
VEHICLES = ("#1a73e8", "#188038", "#c5221f", "#9334e6")


def mark(ax, number: int, x: float, y: float) -> None:
    """A numbered mark, as the page's list under the figure names it."""
    ax.add_patch(Circle((x, y), 0.62, facecolor="white", edgecolor=MARK, linewidth=1.4, zorder=8))
    ax.text(x, y, str(number), ha="center", va="center", fontsize=8.5, color=MARK, weight="bold", zorder=9)


def network(path: Path) -> None:
    config = sr01_config()
    geometry = plant_geometry(config)
    net = plant_network(geometry, config)
    fig, ax = plt.subplots(figsize=(11.5, 4.6))

    # footprints: the racks either side of the aisle, the staging areas
    w = geometry.warehouse
    aisle_y = float(geometry.aisles[0].axis)
    half = float(config.with_defaults().warehouse.aisle_clear_width) / 2
    for y0, y1 in ((float(w.y0), aisle_y - half), (aisle_y + half, float(w.y1))):
        ax.add_patch(Rectangle((float(w.x0), y0), float(w.x1 - w.x0), y1 - y0, facecolor=RACK, edgecolor="none"))
    for area in geometry.areas:
        b = area.box
        ax.add_patch(
            Rectangle(
                (float(b.x0), float(b.y0)),
                float(b.x1 - b.x0),
                float(b.y1 - b.y0),
                facecolor=AREA,
                edgecolor="#8ab4f8",
                linestyle=":",
            )
        )

    nodes = {node.id: node for node in net.graph.nodes}
    drawn = set()
    for node in nodes.values():
        for target, _arc in net.graph.outgoing(node):
            key = frozenset((node.id, target.id))
            if key not in drawn:
                drawn.add(key)
                ax.plot([node.x, target.x], [node.y, target.y], color=FLOOR, linewidth=1.3, zorder=2)
    for node in nodes.values():
        two = net.capacities.get(node.id, 1) == 2
        ax.add_patch(
            Circle((node.x, node.y), 0.2 if two else 0.13, facecolor=TWO if two else NODE, edgecolor="none", zorder=3)
        )

    def label(node_id: str, dx: float, dy: float, **kwargs) -> None:
        node = nodes[node_id]
        ax.text(node.x + dx, node.y + dy, node_id, fontsize=6.5, family="DejaVu Sans Mono", color="#202124", **kwargs)

    label("L1", -0.3, 0.45, ha="right")
    label("A:1", 0.3, 0.4)
    label("A:0", 0.3, 0.35)
    label("W0:in", 0.0, 0.45, ha="center")
    label("W0:0", 0.0, -0.75, ha="center")
    label("W0:5", 0.0, -0.75, ha="center")
    label("W0:out", 0.0, 0.45, ha="center")
    label("B:4", 0.35, 0.3)
    label("B:7", 0.35, 0.3)
    label("SA0.1:3.1", 0.0, 0.5, ha="center")
    label("SA0.1:3.11", 0.0, 0.5, ha="center")
    label("SA0.0:1.1", 0.0, -0.8, ha="center")
    label("C:4", -0.35, 0.3, ha="right")
    label("D0", 0.35, 0.3)
    label("A:base-", -0.3, 0.35, ha="right")
    label("A:base+", 0.3, 0.35)
    label("A:park", -0.3, -0.2, ha="right")
    label("PA", 0.35, -0.2)
    label("A:charge", 0.35, -0.2)
    label("SA", -0.35, -0.2, ha="right")

    line, dock = nodes["L1"], nodes["D0"]
    mark(ax, 1, line.x - 1.6, line.y - 1.0)
    mark(ax, 2, nodes["A:1"].x, 6.6)
    mark(ax, 3, float(w.x0 + w.x1) / 2, float(w.y1) - 0.75)
    mark(ax, 4, float(w.x0 + w.x1) / 2, aisle_y)
    mark(ax, 5, nodes["B:7"].x, 6.6)
    mark(ax, 6, float(geometry.areas[1].box.x0 + geometry.areas[1].box.x1) / 2, 6.6)
    mark(ax, 7, float(geometry.areas[0].box.x0 + geometry.areas[0].box.x1) / 2, float(geometry.areas[0].rows[1]))
    mark(ax, 8, nodes["C:7"].x, 6.6)
    mark(ax, 9, dock.x + 1.7, dock.y - 1.0)
    mark(ax, 10, nodes["C:park"].x - 1.5, nodes["PC"].y)
    mark(ax, 11, nodes["SC"].x - 1.5, nodes["SC"].y)

    ax.annotate("", xy=(34, 7.6), xytext=(1, 7.6), arrowprops={"arrowstyle": "->", "color": FLOOR})
    ax.text(17.5, 7.9, "pallets flow in the direction of x", ha="center", fontsize=7.5, color=NODE)
    ax.set_aspect("equal")
    ax.set_xlim(-3, 38)
    ax.set_ylim(-6, 8.6)
    ax.axis("off")
    fig.savefig(path, bbox_inches="tight", pad_inches=0.05, dpi=170)
    plt.close(fig)


class Sketch:
    """A schematic of a few nodes, arcs and vehicles."""

    def __init__(self, width: float, height: float, xlim: tuple[float, float], ylim: tuple[float, float]) -> None:
        self.fig, self.ax = plt.subplots(figsize=(width, height))
        self.ax.set_aspect("equal")
        self.ax.set_xlim(*xlim)
        self.ax.set_ylim(*ylim)
        self.ax.axis("off")
        self.nodes: dict[str, tuple[float, float]] = {}

    def node(self, name: str, x: float, y: float, *, places: int = 1, dx: float = 0.0, dy: float = -0.62, show=True):
        self.nodes[name] = (x, y)
        if places == 2:
            self.ax.add_patch(
                FancyBboxPatch(
                    (x - 0.78, y - 0.36),
                    1.56,
                    0.72,
                    boxstyle="round,pad=0.02,rounding_size=0.3",
                    facecolor="white",
                    edgecolor=TWO,
                    linewidth=1.4,
                    zorder=3,
                )
            )
        else:
            self.ax.add_patch(Circle((x, y), 0.36, facecolor="white", edgecolor=NODE, linewidth=1.4, zorder=3))
        if show:
            self.ax.text(
                x + dx, y + dy, name, ha="center", va="center", fontsize=7.5, family="DejaVu Sans Mono", color=NODE
            )

    def arc(self, a: str, b: str) -> None:
        (x0, y0), (x1, y1) = self.nodes[a], self.nodes[b]
        self.ax.plot([x0, x1], [y0, y1], color=FLOOR, linewidth=2.2, zorder=1)

    def zone(self, x: float, y: float, w: float, h: float, text: str) -> None:
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.02,rounding_size=0.25",
                facecolor="#fef7e0",
                edgecolor=HELD,
                linestyle="--",
                linewidth=1.2,
                zorder=0,
            )
        )
        self.ax.text(x + w / 2, y + h + 0.28, text, ha="center", fontsize=7.5, color="#b06000")

    def vehicle(self, number: int, at: str, *, offset: float = 0.0, loaded: bool = False) -> tuple[float, float]:
        x, y = self.nodes[at]
        x += offset
        colour = VEHICLES[number - 1]
        self.ax.add_patch(
            FancyBboxPatch(
                (x - 0.26, y - 0.24),
                0.52,
                0.48,
                boxstyle="round,pad=0.02,rounding_size=0.1",
                facecolor=colour,
                edgecolor="#5c3b1e" if loaded else "none",
                linewidth=2.0,
                zorder=5,
            )
        )
        self.ax.text(x, y, str(number), ha="center", va="center", fontsize=8, color="white", weight="bold", zorder=6)
        return x, y

    def wants(self, number: int, start: tuple[float, float], end: tuple[float, float], bend: float = 0.3) -> None:
        self.ax.add_patch(
            FancyArrowPatch(
                start,
                end,
                connectionstyle=f"arc3,rad={bend}",
                arrowstyle="-|>",
                mutation_scale=11,
                linestyle=(0, (4, 2)),
                linewidth=1.5,
                color=VEHICLES[number - 1],
                zorder=4,
            )
        )

    def note(self, x: float, y: float, text: str, *, color: str = "#202124", **kwargs) -> None:
        self.ax.text(x, y, text, fontsize=7.5, color=color, **kwargs)

    def save(self, path: Path) -> None:
        self.fig.savefig(path, bbox_inches="tight", pad_inches=0.05, dpi=170)
        plt.close(self.fig)


def deadlock_backbone(path: Path) -> None:
    s = Sketch(5.2, 4.4, (-4.2, 4.4), (-0.9, 6.3))
    s.node("B:3", 0, 0, places=2, dx=1.45, dy=0)
    s.node("B:4", 0, 2, places=2, dx=1.45, dy=0)
    s.node("B:5", 0, 4, places=2, dx=1.45, dy=0)
    s.node("B:6", 0, 5.6, places=2, dx=1.45, dy=0)
    for a, b in (("B:3", "B:4"), ("B:4", "B:5"), ("B:5", "B:6")):
        s.arc(a, b)
    v1 = s.vehicle(1, "B:5", offset=-0.38)
    v2 = s.vehicle(2, "B:5", offset=0.38)
    v3 = s.vehicle(3, "B:4", offset=-0.38)
    v4 = s.vehicle(4, "B:4", offset=0.38)
    s.wants(1, (v1[0] - 0.3, v1[1] - 0.1), (v3[0] - 0.3, v3[1] + 0.3), bend=0.55)
    s.wants(2, (v2[0] + 0.3, v2[1] - 0.1), (v4[0] + 0.3, v4[1] + 0.3), bend=-0.55)
    s.wants(3, (v3[0] - 0.05, v3[1] + 0.3), (v1[0] - 0.05, v1[1] - 0.3), bend=0.0)
    s.wants(4, (v4[0] + 0.05, v4[1] + 0.3), (v2[0] + 0.05, v2[1] - 0.3), bend=0.0)
    s.note(-4.1, 4.0, "1 and 2 go down:\nthey wait for a\nplace on B:4", va="center")
    s.note(-4.1, 2.0, "3 and 4 go up:\nthey wait for a\nplace on B:5", va="center")
    s.save(path)


def deadlock_swap(path: Path) -> None:
    s = Sketch(6.2, 4.6, (-5.0, 5.0), (-6.2, 1.6))
    s.node("B:0", 0, 0, places=2, dy=0.7)
    s.node("B:base-", -2, 0, dy=0.7)
    s.node("B:base+", 2, 0, dy=0.7)
    s.node("B:park", -2, -2.2, dx=-1.25, dy=0)
    s.node("PB", 0, -2.2, show=False)
    s.node("B:charge", 2, -5, dx=1.45, dy=0)
    s.node("SB", 0, -5, show=False)
    for a, b in (
        ("B:base-", "B:0"),
        ("B:0", "B:base+"),
        ("B:base-", "B:park"),
        ("B:park", "PB"),
        ("B:base+", "B:charge"),
        ("B:charge", "SB"),
    ):
        s.arc(a, b)
    s.ax.plot([0, 0], [0.36, 1.4], color=FLOOR, linewidth=2.2, zorder=1)
    s.note(0.25, 1.2, "backbone B", color=NODE)
    v1 = s.vehicle(1, "B:base+")
    v2 = s.vehicle(2, "B:base-")
    s.wants(1, (v1[0] - 0.2, v1[1] - 0.35), (0.45, -2.0), bend=-0.25)
    s.wants(2, (v2[0] + 0.25, v2[1] - 0.35), (0.3, -4.75), bend=0.3)
    s.note(2.6, -1.4, "1 has charged and\ngoes to park: it asks\nfor B:0, B:base-,\nB:park and PB", va="center")
    s.note(-4.9, -3.9, "2 goes to charge:\nit asks for B:0,\nB:base+, B:charge\nand SB", va="center")
    s.note(0.0, -2.95, "PB, the parking area", color=NODE, ha="center")
    s.note(0.0, -5.75, "SB, the charging station", color=NODE, ha="center")
    s.save(path)


def deadlock_aisle(path: Path) -> None:
    s = Sketch(7.4, 3.0, (-1.2, 12.6), (-1.6, 2.2))
    s.zone(5.2, -0.75, 7.0, 1.5, "rack aisle, zone aisle:W0: one vehicle")
    s.node("L1", 0, 0)
    s.node("A:1", 2.8, 0, places=2)
    s.node("W0:in", 6.0, 0)
    s.node("W0:0", 8.0, 0)
    s.node("W0:1", 10.0, 0)
    s.node("…", 11.6, 0, show=False)
    for a, b in (("L1", "A:1"), ("A:1", "W0:in"), ("W0:in", "W0:0"), ("W0:0", "W0:1"), ("W0:1", "…")):
        s.arc(a, b)
    v1 = s.vehicle(1, "L1", loaded=True)
    v2 = s.vehicle(2, "W0:in")
    s.wants(1, (v1[0] + 0.25, v1[1] + 0.3), (7.6, 0.55), bend=-0.22)
    s.wants(2, (v2[0] - 0.25, v2[1] - 0.3), (0.3, -0.42), bend=-0.2)
    s.note(-1.1, 1.75, "1 has picked up on the line and waits,\nloaded, for the aisle of its rack slot")
    s.note(1.2, -1.45, "2 crosses the aisle and is given the next pallet of the line:\nit waits for the line node")
    s.save(path)


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "docs" / "assets" / "plant"
    suffix = sys.argv[2] if len(sys.argv) > 2 else "svg"  # png is for looking at a figure; the site uses svg
    out.mkdir(parents=True, exist_ok=True)
    network(out / f"network.{suffix}")
    deadlock_backbone(out / f"deadlock-backbone.{suffix}")
    deadlock_swap(out / f"deadlock-swap.{suffix}")
    deadlock_aisle(out / f"deadlock-aisle.{suffix}")
    print(f"wrote 4 figures to {out}")


if __name__ == "__main__":
    main()
