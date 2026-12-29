"""The sightings as a map, drawn as plain SVG with no outside help.

Two panels. The first is the whole world, so you can see at a glance whether
this organism turns up everywhere or in one spot. The second zooms to the
records themselves, with the suggested collection area marked. A record found
for the species itself is drawn solid; one found only for the genus is drawn
hollow, because it is weaker evidence and the map should not pretend otherwise.
"""
import html

from .world import HEIGHT, LAND, WIDTH, project

PALETTE = {
    "sea": "#dfe7ec",
    "land": "#cdc6b4",
    "edge": "#b3ab96",
    "grid": "#c6d0d6",
    "species": "#8c3a1e",
    "genus": "#7d7363",
    "target": "#1f6b4f",
}


def with_coordinates(sightings):
    return [s for s in sightings
            if isinstance(s.get("lat"), float) and isinstance(s.get("lon"), float)]


def bounds(points, pad=8.0):
    """A window around the points, in degrees, kept sane at the edges."""
    lons = [p["lon"] for p in points]
    lats = [p["lat"] for p in points]
    if len(points) == 1:
        pad = max(pad, 12.0)
    west, east = min(lons) - pad, max(lons) + pad
    south, north = min(lats) - pad, max(lats) + pad
    # Keep a 2:1 window, so the zoom panel never squashes the coastline.
    width, height = east - west, north - south
    if width < height * 2:
        grow = (height * 2 - width) / 2
        west, east = west - grow, east + grow
    else:
        grow = (width / 2 - height) / 2
        south, north = south - grow, north + grow
    return (max(west, -180.0), min(east, 180.0),
            max(south, -90.0), min(north, 90.0))


def _graticule(step=30):
    out = []
    del step
    step = 30
    for lon in range(-180, 181, step):
        x, _ = project(lon, 0)
        out.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{HEIGHT:.0f}"/>')
    for lat in range(-90, 91, step):
        _, y = project(0, lat)
        out.append(f'<line x1="0" y1="{y:.1f}" x2="{WIDTH:.0f}" y2="{y:.1f}"/>')
    return "".join(out)


def _dots(points, radius, target=None):
    out = []
    for p in points:
        x, y = project(p["lon"], p["lat"])
        solid = p.get("scope") == "species"
        colour = PALETTE["species"] if solid else PALETTE["genus"]
        fill = colour if solid else "none"
        title = html.escape(", ".join(filter(None, [
            p.get("location") or p.get("country") or "",
            p.get("environment") or "",
            (f"{p['depth']} m" if p.get("depth") else ""),
            p.get("collection_date") or "",
            p.get("accession") or ""])))
        out.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{fill}" '
            f'stroke="{colour}" stroke-width="{radius / 2.5:.2f}" opacity="0.9">'
            f'<title>{title}</title></circle>')
    if target:
        x, y = project(target["lon"], target["lat"])
        out.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius * 4:.1f}" fill="none" '
            f'stroke="{PALETTE["target"]}" stroke-width="{radius / 2:.2f}" '
            f'stroke-dasharray="{radius:.1f} {radius * 0.8:.1f}"/>')
        out.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius * 1.2:.1f}" '
            f'fill="none" stroke="{PALETTE["target"]}" stroke-width="{radius / 2:.2f}"/>')
    return "".join(out)


def _panel(view, points, radius, target, label):
    west, east, south, north = view
    x0, y0 = project(west, north)
    x1, y1 = project(east, south)
    inset = radius * 1.6                 # a marker at the pole must not be cut in half
    y0, y1 = y0 - inset, y1 + inset
    box = f"{x0:.1f} {y0:.1f} {x1 - x0:.1f} {y1 - y0:.1f}"
    ratio = f"{x1 - x0:.1f} / {y1 - y0:.1f}"
    return f"""<figure class=map>
<svg viewBox="{box}" width="100%" style="aspect-ratio:{ratio}" role="img"
     aria-label="{html.escape(label)}" preserveAspectRatio="none">
  <rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}"
        fill="{PALETTE['sea']}"/>
  <g stroke="{PALETTE['grid']}" stroke-width="{radius / 6:.2f}" opacity=".7">{_graticule()}</g>
  <path d="{LAND}" fill="{PALETTE['land']}" stroke="{PALETTE['edge']}"
        stroke-width="{radius / 6:.2f}"/>
  {_dots(points, radius, target)}
</svg>
<figcaption>{html.escape(label)}</figcaption>
</figure>"""


def draw(sightings, target=None):
    """The whole world, then the window the records actually live in."""
    points = with_coordinates(sightings)
    if not points:
        return ""
    species = [p for p in points if p.get("scope") == "species"]
    spread = max(p["lon"] for p in points) - min(p["lon"] for p in points)

    del spread
    caption = (f"Every place this organism has been caught: {len(points)} record(s) "
               f"with coordinates, {len(species)} of them for the species itself. "
               "Solid is the species, hollow is the genus and weaker evidence.")
    world = _panel((-180.0, 180.0, -90.0, 90.0), points, 4.0, None, caption)

    if not target:
        return f'<div class=maps>{world}</div>'

    def elsewhere(point):
        return (abs(point["lat"] - target["lat"]) > 1e-6
                or abs(point["lon"] - target["lon"]) > 1e-6)

    near = [target] + [p for p in points
                       if abs(p["lon"] - target["lon"]) < 25
                       and abs(p["lat"] - target["lat"]) < 25
                       and elsewhere(p)]
    view = bounds(near, pad=14.0)
    degrees = max(view[1] - view[0], 1.0)
    where = ", ".join(filter(None, [
        f"{abs(target['lat']):.2f} degrees {'north' if target['lat'] >= 0 else 'south'}",
        f"{abs(target['lon']):.2f} degrees {'east' if target['lon'] >= 0 else 'west'}",
        target.get("country") or "",
        (f"{target['depth']} m down" if target.get("depth") else "")]))
    close = _panel(view, near, max(degrees / 70.0, 0.25), target,
                   f"Where to go first, ringed in green: {where}.")
    return f'<div class=maps>{world}{close}</div>'
