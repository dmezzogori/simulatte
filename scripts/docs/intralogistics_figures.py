"""Usage: python scripts/docs/intralogistics_figures.py [out-dir]

Draws networks of the intralogistics pages as SVG files, by default into docs/assets/intralogistics. Three are the
network of the tutorial (docs/intralogistics/tutorial/): the one-way loop of step 1, the loop with the parking spur of
step 3, and the whole network with the charger's spur of step 5. One is the network of the how-to on holders
(docs/intralogistics/how-to/use-the-holders.md). The coordinates are those of the pages' programs, in metres, with y
upwards as Studio draws them. Two are schematic drawings of the holders reference
(docs/intralogistics/reference/holders.md): the slots of a rack, and the rows of a staging area with their nodes.
Two are networks of the pages on traffic: the corridor with a siding of
docs/intralogistics/how-to/enable-traffic-control.md, and the network with a corridor and a dead-end branch of
docs/intralogistics/explanation/traffic.md, drawn bare and with what two vehicles hold on it. The last is the
diagram of the parts on the overview, docs/intralogistics/index.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCALE = 14  # pixels per metre
LEFT, TOP = 70, 96  # where the point (0, top) of the drawing is, in pixels
NODES = {
    "STORE": (0, 0),
    "N1": (15, 0),
    "LINE": (30, 0),
    "N2": (30, 10),
    "N3": (15, 10),
    "N4": (0, 10),
    "PARK": (15, 16),
    "CHARGE": (0, 16),
}
LOOP = ["STORE", "N1", "LINE", "N2", "N3", "N4"]
INK, MUTED, ARROW = "#0f172a", "#64748b", "#475569"
BUFFER, PARKING, CHARGER = "#92400e", "#475569", "#15803d"


def draw(spurs: list[tuple[str, str]], facilities: list[tuple[str, str, str]]) -> str:
    """The SVG of the loop with `spurs` (two-way arcs) and `facilities` (node, label, colour)."""
    top = 16 if spurs else 10  # the highest y drawn, in metres
    width, height = LEFT * 2 + 30 * SCALE, TOP + top * SCALE + 84

    def xy(name: str) -> tuple[float, float]:
        x, y = NODES[name]
        return LEFT + x * SCALE, TOP + (top - y) * SCALE

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="13">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{ARROW}"/></marker></defs>',
        f'<rect width="{width}" height="{height}" rx="8" fill="#f8fafc"/>',
    ]

    def arc(a: str, b: str, two_way: bool = False) -> None:
        (x1, y1), (x2, y2) = xy(a), xy(b)
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        start = ' marker-start="url(#arrow)"' if two_way else ""
        out.append(
            f'<line x1="{x1 + ux * 11:.1f}" y1="{y1 + uy * 11:.1f}" x2="{x2 - ux * 11:.1f}" y2="{y2 - uy * 11:.1f}" '
            f'stroke="{ARROW}" stroke-width="2" marker-end="url(#arrow)"{start}/>'
        )

    for a, b in zip(LOOP, LOOP[1:] + LOOP[:1], strict=True):
        arc(a, b)
    for a, b in spurs:
        arc(a, b, two_way=True)

    shown = [*LOOP, *(b for _, b in spurs)]
    spur_roots = {a for a, _ in spurs}
    for name in shown:
        x, y = xy(name)
        out.append(f'<circle cx="{x}" cy="{y}" r="7" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        if name in spur_roots:  # beside the node, clear of the spur above it
            out.append(f'<text x="{x + 14}" y="{y + 22}" fill="{INK}">{name}</text>')
        else:
            above = NODES[name][1] > 0
            out.append(
                f'<text x="{x}" y="{y - 16 if above else y + 26}" text-anchor="middle" fill="{INK}">{name}</text>'
            )
    for node, label, colour in facilities:
        x, y = xy(node)
        above = NODES[node][1] > 0
        box_y = y - 62 if above else y + 36
        box_width = 8 * len(label) + 18
        out.append(
            f'<rect x="{x - box_width / 2}" y="{box_y}" width="{box_width}" height="22" rx="4" fill="{colour}"/>'
        )
        out.append(f'<text x="{x}" y="{box_y + 15}" text-anchor="middle" fill="#fff" font-weight="600">{label}</text>')

    bottom = xy("STORE")[1]
    out.append(
        f'<text x="{LEFT + 7.5 * SCALE}" y="{bottom - 10}" text-anchor="middle" fill="{MUTED}" font-size="12">'
        "15 m</text>"
    )
    out.append(
        f'<text x="{LEFT + 30 * SCALE + 12}" y="{bottom - 5 * SCALE + 4}" fill="{MUTED}" font-size="12">10 m</text>'
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def holders() -> str:
    """The SVG of the network of the how-to on holders: a line of ten nodes with a way round the staging row."""
    scale, left, base = 19, 40, 150  # pixels per metre, the x of the first node, the y of the line
    line = {"IN": 0, "R0": 8, "R1": 10, "J1": 18, "SA": 20, "P0": 22, "P1": 24, "EA": 26, "J2": 28, "D": 36}
    width, height = left * 2 + 36 * scale, 230
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" rx="8" fill="#f8fafc"/>',
    ]

    def x(name: str) -> float:
        return left + line[name] * scale

    by = (left + 23 * scale, base - 5 * scale)
    # the row of the staging area, a lane: drawn thicker, under the nodes
    out.append(
        f'<line x1="{x("SA")}" y1="{base}" x2="{x("EA")}" y2="{base}" stroke="#bfdbfe" stroke-width="14" '
        'stroke-linecap="round"/>'
    )
    out.append(f'<line x1="{x("IN")}" y1="{base}" x2="{x("D")}" y2="{base}" stroke="{ARROW}" stroke-width="2"/>')
    for end in ("J1", "J2"):
        out.append(f'<line x1="{x(end)}" y1="{base}" x2="{by[0]}" y2="{by[1]}" stroke="{ARROW}" stroke-width="2"/>')
    for name in line:
        out.append(f'<circle cx="{x(name)}" cy="{base}" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        out.append(f'<text x="{x(name)}" y="{base + 24}" text-anchor="middle" fill="{INK}">{name}</text>')
    out.append(f'<circle cx="{by[0]}" cy="{by[1]}" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>')
    out.append(f'<text x="{by[0] + 12}" y="{by[1] + 4}" fill="{INK}">BY</text>')
    for at, y, label, colour in (
        (x("IN"), base + 36, "Stand", BUFFER),
        ((x("R0") + x("R1")) / 2, base + 36, "Rack", BUFFER),
        ((x("P0") + x("P1")) / 2, base + 36, "Staging area", BUFFER),
        (x("D"), base + 36, "Dock", BUFFER),
        (by[0], by[1] - 36, "Parking", PARKING),
    ):
        box_width = 7.5 * len(label) + 16
        out.append(f'<rect x="{at - box_width / 2}" y="{y}" width="{box_width}" height="22" rx="4" fill="{colour}"/>')
        out.append(f'<text x="{at}" y="{y + 15}" text-anchor="middle" fill="#fff" font-weight="600">{label}</text>')
    out.append(
        f'<text x="{x("SA") + 2}" y="{base - 14}" fill="{MUTED}">start</text>'
        f'<text x="{x("EA") - 2}" y="{base - 14}" text-anchor="end" fill="{MUTED}">end</text>'
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


HEAD = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
    'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12">'
    '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#475569"/></marker></defs>'
    '<rect width="{w}" height="{h}" rx="8" fill="#f8fafc"/>'
)
SLOT, CHOSEN, ZONE = "#e2e8f0", "#fbbf24", "#bfdbfe"


def text(x: float, y: float, label: str, *, anchor: str = "middle", fill: str = INK, bold: bool = False) -> str:
    weight = ' font-weight="600"' if bold else ""
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{fill}"{weight}>{label}</text>'


def node(x: float, y: float, label: str, *, below: bool = True) -> str:
    return f'<circle cx="{x}" cy="{y}" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>' + text(
        x, y + 22 if below else y - 12, label
    )


def rack() -> str:
    """The SVG of a rack of four verticals in spans of two, with two sides and three levels: the plan of the aisle
    and, beside it, the levels of one vertical. The slot (span 1, place 0, right, level 2) is marked."""
    out = [HEAD.format(w=760, h=330)]
    xs, aisle = [120, 210, 300, 390], 170  # the x of each aisle node and the y of the aisle
    out.append(text(255, 26, "Plan: the aisle and its verticals", bold=True))
    for span, (a, b) in enumerate(((xs[0], xs[1]), (xs[2], xs[3]))):
        out.append(f'<path d="M{a - 40},62 v-8 h{b - a + 80} v8" fill="none" stroke="{MUTED}" stroke-width="1.5"/>')
        out.append(text((a + b) / 2, 48, f"span {span}", fill=MUTED))
    for vertical, x in enumerate(xs):
        for side, y in (("left", 76), ("right", 204)):
            chosen = vertical == 2 and side == "right"
            fill = CHOSEN if chosen else SLOT
            out.append(f'<rect x="{x - 40}" y="{y}" width="80" height="56" rx="3" fill="{fill}" stroke="{MUTED}"/>')
            out.append(text(x, y + 33, f"place {vertical % 2}"))
        out.append(node(x, aisle, f"R{vertical}"))
    out.append(
        f'<line x1="{xs[0] + 12}" y1="{aisle}" x2="{xs[3] - 20}" y2="{aisle}" stroke="{ARROW}" stroke-width="2" '
        'marker-end="url(#arrow)"/>'
    )
    for x in xs[1:3]:
        out.append(f'<circle cx="{x}" cy="{aisle}" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>')
    out.append(text(52, 108, "left", fill=MUTED) + text(52, 236, "right", fill=MUTED))
    out.append(text(255, 292, "the aisle, from its first node to its last", fill=MUTED))
    out.append(text(610, 26, "Side view: the vertical of R2, right", bold=True))
    for level, (y, height) in enumerate(((204, "0.0 m"), (140, "1.5 m"), (76, "3.0 m"))):
        fill = CHOSEN if level == 2 else SLOT
        out.append(f'<rect x="540" y="{y}" width="90" height="56" rx="3" fill="{fill}" stroke="{MUTED}"/>')
        out.append(text(585, y + 33, f"level {level}"))
        out.append(text(644, y + 52, height, anchor="start", fill=MUTED))
    out.append(f'<line x1="520" y1="262" x2="700" y2="262" stroke="{INK}" stroke-width="2"/>')
    out.append(text(610, 292, "the floor", fill=MUTED))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def staging() -> str:
    """The SVG of a staging area of two rows of three positions between two one-way aisles: each row with its access
    nodes, its junctions and its zone."""
    out = [HEAD.format(w=760, h=320)]
    left, right, rows = 110, 650, (120, 220)  # the x of the two aisles and the y of the two rows
    for x, label in ((left, "aisle"), (right, "aisle")):
        out.append(
            f'<line x1="{x}" y1="286" x2="{x}" y2="44" stroke="{ARROW}" stroke-width="2" marker-end="url(#arrow)"/>'
        )
        out.append(text(x, 306, label, fill=MUTED))
        out.append(f'<circle cx="{x}" cy="170" r="6" fill="#fff" stroke="{INK}" stroke-width="2"/>')
    columns = [290, 380, 470]
    for r, y in enumerate(rows):
        start, end = 200, 560
        out.append(
            f'<line x1="{start}" y1="{y}" x2="{end}" y2="{y}" stroke="{ZONE}" stroke-width="30" '
            'stroke-linecap="round"/>'
        )
        out.append(
            f'<line x1="{left + 8}" y1="{y}" x2="{right - 8}" y2="{y}" stroke="{ARROW}" stroke-width="2" '
            'marker-start="url(#arrow)" marker-end="url(#arrow)"/>'
        )
        out.append(node(left, y, "") + text(left - 14, y + 4, f"SJ{r}", anchor="end"))
        out.append(node(right, y, "") + text(right + 14, y + 4, f"EJ{r}", anchor="start"))
        out.append(node(start, y, f"SA{r}") + node(end, y, f"EA{r}"))
        for c, x in enumerate(columns):
            out.append(f'<rect x="{x - 26}" y="{y - 11}" width="52" height="22" rx="3" fill="{BUFFER}"/>')
            out.append(text(x, y + 4, f"P{r}{c}", fill="#fff", bold=True))
    out.append(text(200, 76, "start access", fill=MUTED) + text(560, 76, "end access", fill=MUTED))
    out.append(text(380, 306, "SJ, EJ: junctions · SA, EA: access nodes · P: positions", fill=MUTED))
    out.append(text(380, 76, "row 0: one zone, capacity 1", fill=MUTED))
    out.append(text(380, 266, "row 1: one zone, capacity 1", fill=MUTED))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def label_box(x: float, y: float, label: str, colour: str) -> str:
    """A filled label centred on `x`, with its top at `y`."""
    width = 7.5 * len(label) + 16
    return f'<rect x="{x - width / 2}" y="{y}" width="{width}" height="22" rx="4" fill="{colour}"/>' + text(
        x, y + 15, label, fill="#fff", bold=True
    )


def segment(a: tuple[float, float], b: tuple[float, float], *, colour: str = ARROW, width: float = 2) -> str:
    return (
        f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{colour}" stroke-width="{width}" '
        'stroke-linecap="round"/>'
    )


def siding() -> str:
    """The SVG of the network of the how-to on traffic control: a two-way corridor of four nodes with a siding."""
    scale, left, base = 15, 60, 150  # pixels per metre, the x of W, the y of the corridor
    at = {"W": (0, 0), "C": (15, 0), "D": (30, 0), "E": (45, 0), "S": (22.5, 6)}
    xy = {name: (left + x * scale, base - y * scale) for name, (x, y) in at.items()}
    width, height = left * 2 + 45 * scale, 250
    out = [HEAD.format(w=width, h=height)]
    out += [segment(xy[a], xy[b]) for a, b in (("W", "C"), ("C", "D"), ("D", "E"), ("C", "S"), ("S", "D"))]
    out += [node(*xy[name], name, below=name != "S") for name in at]
    out.append(label_box(xy["W"][0], base + 34, "West", BUFFER) + label_box(xy["W"][0], base + 60, "West-In", BUFFER))
    out.append(label_box(xy["E"][0], base + 34, "East", BUFFER) + label_box(xy["E"][0], base + 60, "East-In", BUFFER))
    out.append(label_box(xy["S"][0], xy["S"][1] - 50, "Siding", PARKING))
    out.append(text((xy["W"][0] + xy["C"][0]) / 2, base - 10, "15 m", fill=MUTED))
    out.append(
        text(xy["W"][0], base - 14, "capacity 2", fill=MUTED) + text(xy["E"][0], base - 14, "capacity 2", fill=MUTED)
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def resources() -> str:
    """The SVG of the network of the explanation of traffic: a dead-end branch, a junction with a parking spur and a
    corridor."""
    scale, left, base = 11, 60, 190  # pixels per metre, the x of BAY, the y of the line
    line = ["BAY", "X", "J", "C1", "C2", "K", "OUT"]
    xy = {name: (left + 10 * i * scale, base) for i, name in enumerate(line)}
    xy["PARK"] = (xy["J"][0], base - 10 * scale)
    width, height = left * 2 + 60 * scale, 270
    out = [HEAD.format(w=width, h=height)]
    for first, last, colour, label in (("BAY", "X", "#fde68a", "dead-end branch"), ("C1", "C2", ZONE, "corridor")):
        x0, x1 = xy[first][0] - 26, xy[last][0] + 26
        out.append(f'<rect x="{x0}" y="{base - 30}" width="{x1 - x0}" height="72" rx="10" fill="{colour}"/>')
        out.append(text((x0 + x1) / 2, base + 62, label, fill=MUTED))
    out += [segment(xy[a], xy[b]) for a, b in zip(line, line[1:])]
    out.append(segment(xy["J"], xy["PARK"]))
    out += [node(*xy[name], name) for name in line]
    out.append(node(*xy["PARK"], "PARK", below=False))
    out.append(text(xy["PARK"][0] + 16, xy["PARK"][1] + 4, "capacity 2", anchor="start", fill=MUTED))
    out.append(text(xy["K"][0], base - 14, "capacity 2", fill=MUTED))
    out.append(text(xy["J"][0] + 12, base - 14, "root", anchor="start", fill=MUTED))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def parts() -> str:
    """The SVG of the overview's diagram: a request goes to the coordinator, whose slots decide a mission, which a
    fleet executes on the holders."""
    boxes = [
        ("Transport request", ["a pallet and", "a destination"]),
        ("Coordinator", ["asks its decision slots:", "dispatch, rest, charging"]),
        ("Mission", ["one pallet,", "one vehicle"]),
        ("Fleet", ["vehicles on", "the network"]),
        ("Holders", ["positions that", "hold pallets"]),
    ]
    box, gap, top, tall = 136, 34, 34, 84
    width, height = 20 * 2 + len(boxes) * box + (len(boxes) - 1) * gap, 150
    out = [HEAD.format(w=width, h=height).replace('font-size="12"', 'font-size="13"')]
    for i, (title, lines) in enumerate(boxes):
        x = 20 + i * (box + gap)
        out.append(
            f'<rect x="{x}" y="{top}" width="{box}" height="{tall}" rx="6" fill="#fff" stroke="{INK}" '
            'stroke-width="1.5"/>'
        )
        out.append(text(x + box / 2, top + 26, title, bold=True))
        out += [text(x + box / 2, top + 48 + 17 * k, row, fill=ARROW) for k, row in enumerate(lines)]
        if i:
            out.append(
                f'<line x1="{x - gap + 3}" y1="{top + tall / 2}" x2="{x - 3}" y2="{top + tall / 2}" stroke="{ARROW}" '
                'stroke-width="2" marker-end="url(#arrow)"/>'
            )
    for i, label in ((2, "a decision"), (4, "pick-up, drop-off")):
        out.append(text(20 + i * (box + gap) - gap / 2, top - 10, label, fill=MUTED))
    out.append("</svg>")
    return "\n".join(out) + "\n"


target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "docs/assets/intralogistics"
target.mkdir(parents=True, exist_ok=True)
buffers = [("STORE", "Storage", BUFFER), ("LINE", "Assembly", BUFFER)]
parking = ("PARK", "Parking", PARKING)
(target / "tutorial-loop.svg").write_text(draw([], buffers), encoding="utf-8")
(target / "tutorial-parking.svg").write_text(draw([("N3", "PARK")], [*buffers, parking]), encoding="utf-8")
(target / "tutorial-network.svg").write_text(
    draw([("N3", "PARK"), ("N4", "CHARGE")], [*buffers, parking, ("CHARGE", "Charger", CHARGER)]), encoding="utf-8"
)
(target / "holders-network.svg").write_text(holders(), encoding="utf-8")
(target / "rack-slots.svg").write_text(rack(), encoding="utf-8")
(target / "staging-rows.svg").write_text(staging(), encoding="utf-8")
(target / "siding-network.svg").write_text(siding(), encoding="utf-8")
(target / "traffic-resources.svg").write_text(resources(), encoding="utf-8")
(target / "parts.svg").write_text(parts(), encoding="utf-8")
