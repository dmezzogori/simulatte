"""Usage: python scripts/docs/intralogistics_figures.py [out-dir]

Draws networks of the intralogistics pages as SVG files, by default into docs/assets/intralogistics. Three are the
network of the tutorial (docs/intralogistics/tutorial/): the one-way loop of step 1, the loop with the parking spur of
step 3, and the whole network with the charger's spur of step 5. One is the network of the how-to on holders
(docs/intralogistics/how-to/use-the-holders.md). The coordinates are those of the pages' programs, in metres, with y
upwards as Studio draws them.
"""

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
