"""Generate a self-contained SVG from validated telemetry rows."""
from math import ceil


def render(rows, synthetic=False):
    first, last = rows[0].time_s, rows[-1].time_s
    duration = last - first
    peak = max(row.speed_kmh for row in rows)
    top = max(40, 40 * ceil(peak / 40))
    x0, x1 = 90, 1062
    blue, green, red = "#68c5ff", "#64e8bb", "#ff866f"
    muted, ink, grid = "#a3b4c6", "#f0f6fc", "#2a3848"
    source = "SYNTHETIC DEMO" if synthetic else "TELEMETRY"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1110" height="614" '
        'viewBox="0 0 1110 614" role="img" aria-labelledby="title desc">',
        '<title id="title">Speed and pedal inputs over time</title>',
        f'<desc id="desc">{source}. {len(rows)} samples over {duration:.3f} seconds. '
        f'Peak speed {peak:.1f} km/h. Throttle is green and brake is orange.</desc>',
        '<defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1">'
        f'<stop stop-color="{blue}" stop-opacity=".25"/>'
        f'<stop offset="1" stop-color="{blue}" stop-opacity=".015"/>'
        '</linearGradient></defs>',
        '<rect width="1110" height="614" rx="18" fill="#0d1621"/>',
        '<g font-family="DejaVu Sans, Arial, sans-serif">',
    ]
    add = svg.append

    def text(x, y, value, size=14, color=muted, weight=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'fill="{color}" font-weight="{weight}">{value}</text>')

    def line(x, y, x_end, y_end, color=grid, width=1):
        add(f'<path d="M{x} {y}L{x_end} {y_end}" stroke="{color}" stroke-width="{width}"/>')

    def x_pos(row):
        return x0 + (x1 - x0) * ((row.time_s - first) / duration)

    # Preserve the first, last and extrema of each pixel column on long recordings.
    def points(field, bottom, height, maximum):
        def bucket(group):
            return sorted({group[0], min(group), max(group), group[-1]}, key=lambda p: p[1])
        values = []
        group = []
        for i, row in enumerate(rows):
            x = x_pos(row)
            if group and int(x) != int(group[-1][2]):
                values.extend(bucket(group))
                group = []
            group.append((row[field], i, x))
        values.extend(bucket(group))
        return " ".join(f"{x:.2f},{bottom - height * v / maximum:.2f}" for v, _, x in values)

    def trace(coords, color, bottom, fill, opacity, width):
        add(f'<polygon points="{x0},{bottom} {coords} {x1},{bottom}" '
            f'fill="{fill}" opacity="{opacity}"/>')
        add(f'<polyline points="{coords}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>')

    add(f'<path d="M43 69L56 40H65L52 69ZM58 69L71 40H80L67 69Z" fill="{blue}"/>')
    text(95, 64, "SimTelemetry", 28, ink, 700)
    text(1062, 45, source, 13, blue, 700, "end")
    text(1062, 69, f"{len(rows):,} samples   /   {duration:.2f} s", 15, muted, 400, "end")
    line(44, 94, 1066, 94)
    text(x0, 130, "Speed", 20, ink, 700)
    text(169, 130, "km/h")
    text(x1, 130, f"Peak   {peak:.1f} km/h", 15, blue, 700, "end")
    text(x0, 400, "Pedal input", 20, ink, 700)
    for x, name, color in [(825, "Throttle", green), (962, "Brake", red)]:
        line(x, 394, x + 24, 394, color, 4)
        text(x + 33, 400, name, 15, ink, 600)
    for i in range(7):
        x = x0 + i * (x1 - x0) // 6
        line(x, 156, x, 348)
        line(x, 426, x, 546)
        tick = i / 6 * duration
        label = f"{tick:.2f}".rstrip("0").rstrip(".") if duration >= 1 else f"{tick:.3g}"
        text(x, 575, label + " s", 14, muted, 400, "middle")
    for i in range(5):
        y = 348 - i * 48
        line(x0, y, x1, y)
        text(73, y + 5, str(top * i // 4), 14, muted, 400, "end")
    for i in range(3):
        y = 546 - i * 60
        line(x0, y, x1, y)
        text(73, y + 5, str(i * 50) + "%", 14, muted, 400, "end")
    trace(points(1, 348, 192, top), blue, 348, "url(#wash)", 1, 3.2)
    trace(points(2, 546, 120, 1), green, 546, green, .11, 2.8)
    trace(points(3, 546, 120, 1), red, 546, red, .14, 2.8)
    add("</g></svg>")
    return "\n".join(svg) + "\n"
