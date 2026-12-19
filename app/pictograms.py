"""Built-in pictograms: a form (an icon or a basic shape) in a color, rendered as inline SVG.

Keys:
  "icon:<name>"          icon in its original color      e.g. "icon:book"
  "icon:<name>:<color>"  icon in a palette color         e.g. "icon:book:red"
  "<shape>:<color>"      basic shape in a palette color  e.g. "circle:red"
"""

from markupsafe import Markup, escape

# Shapes are drawn in a 24x24 viewBox.
SHAPES: dict[str, str] = {
    "circle": '<circle cx="12" cy="12" r="9"/>',
    "square": '<rect x="3.5" y="3.5" width="17" height="17" rx="2"/>',
    "triangle": '<polygon points="12,2.5 22,20.5 2,20.5"/>',
    "diamond": '<polygon points="12,1.5 22.5,12 12,22.5 1.5,12"/>',
    "star": '<polygon points="12,1.5 15,8.4 22.5,9.1 16.8,14.1 18.5,21.5 12,17.6 5.5,21.5 7.2,14.1 1.5,9.1 9,8.4"/>',
    "hexagon": '<polygon points="12,2 20.7,7 20.7,17 12,22 3.3,17 3.3,7"/>',
    "heart": '<path d="M12 21.3S2.5 15.4 2.5 8.9A4.9 4.9 0 0 1 12 6.6a4.9 4.9 0 0 1 9.5 2.3c0 6.5-9.5 12.4-9.5 12.4z"/>',
    "cross": '<path d="M8.5 2.5h7v6h6v7h-6v6h-7v-6h-6v-7h6z"/>',
    "ring": '<path fill-rule="evenodd" d="M12 2.5a9.5 9.5 0 1 0 0 19a9.5 9.5 0 1 0 0-19zm0 5a4.5 4.5 0 1 1 0 9a4.5 4.5 0 1 1 0-9z"/>',
    "moon": '<path d="M14.5 2.5a9.5 9.5 0 1 0 7 15.6A8 8 0 0 1 14.5 2.5z"/>',
}

COLORS: dict[str, str] = {
    "red": "#e53935",
    "orange": "#fb8c00",
    "yellow": "#fdd835",
    "green": "#43a047",
    "teal": "#00897b",
    "blue": "#1e88e5",
    "purple": "#8e24aa",
    "pink": "#ec407a",
    "brown": "#6d4c41",
    "gray": "#757575",
}

# Each icon has an original color; any palette color can replace it.
# Everything is drawn in currentColor (set on the <svg>), so recoloring is one CSS property.
_STROKE = 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
ICONS: dict[str, tuple[str, str]] = {
    "heart": (SHAPES["heart"], "#e53935"),
    "bottle": (
        '<path fill-rule="evenodd" d="M10 1.5h4v1.8h-.5v4.1c2 .9 3 2.7 3 5V21a1.5 1.5 0 0 1-1.5 1.5H9'
        'A1.5 1.5 0 0 1 7.5 21v-8.6c0-2.3 1-4.1 3-5V3.3H10zM9.5 13.5v4.5h5v-4.5z"/>',
        "#2e7d32",
    ),
    "dumbbell": (
        '<rect x="1" y="10.75" width="2.5" height="2.5" rx=".5"/>'
        '<rect x="3" y="8" width="2.5" height="8" rx=".8"/>'
        '<rect x="5.5" y="5" width="3" height="14" rx="1"/>'
        '<rect x="8.5" y="10.75" width="7" height="2.5"/>'
        '<rect x="15.5" y="5" width="3" height="14" rx="1"/>'
        '<rect x="18.5" y="8" width="2.5" height="8" rx=".8"/>'
        '<rect x="20.5" y="10.75" width="2.5" height="2.5" rx=".5"/>',
        "#00897b",
    ),
    "beach": (
        '<path d="M6.5 14a5.5 5.5 0 0 1 11 0z"/>'
        f'<path {_STROKE} d="M12 2.5v3M5 5.6l2 2M19 5.6l-2 2M1.5 14h3M19.5 14h3"/>'
        f'<path {_STROKE} d="M2 18c1.7 0 1.7-1.2 3.3-1.2S7 18 8.7 18s1.6-1.2 3.3-1.2 1.6 1.2 3.3 1.2 1.7-1.2 3.3-1.2S20.3 18 22 18'
        'M2 21.8c1.7 0 1.7-1.2 3.3-1.2s1.7 1.2 3.4 1.2 1.6-1.2 3.3-1.2 1.6 1.2 3.3 1.2 1.7-1.2 3.3-1.2 1.7 1.2 3.4 1.2"/>',
        "#fb8c00",
    ),
    "computer": (
        '<path fill-rule="evenodd" d="M2.5 3.5h19A1.5 1.5 0 0 1 23 5v10.5a1.5 1.5 0 0 1-1.5 1.5h-19'
        'A1.5 1.5 0 0 1 1 15.5V5a1.5 1.5 0 0 1 1.5-1.5zM3 5.5V15h18V5.5z"/>'
        '<path d="M10 17h4v2.5h3.5V21h-11v-1.5H10z"/>',
        "#1e88e5",
    ),
    "book": (
        '<path fill-rule="evenodd" d="M6.5 1.5H20v16.5H6.8a1.6 1.6 0 0 0 0 3.2H20v1.5H6.8'
        'A3.3 3.3 0 0 1 3.5 19.4V4.5a3 3 0 0 1 3-3zM8.5 5v2.5h8V5z"/>',
        "#8e24aa",
    ),
    "bed": (
        '<path d="M1.5 4.5h2.5v8.5h18.5v7h-2.5v-2.5h-16V20H1.5z"/>'
        '<rect x="5" y="9" width="5.5" height="3.2" rx="1.6"/>'
        '<path d="M11.5 8.8h8a3 3 0 0 1 3 3v.4h-11z"/>',
        "#3949ab",
    ),
    "cap": (
        '<path fill-rule="evenodd" d="M2.5 16.3C2.5 10.5 5.6 6.5 9.5 6.5S16.3 10.1 16.3 15l5.5.9c1.4.3 1.4 2.1 0 2.3'
        'H3.3a.8.8 0 0 1-.8-.8zM9 8.2c-1.3 2.2-1.8 4.8-1.7 7.8h1.4c-.1-2.9.3-5.4 1.2-7.4z"/>'
        '<circle cx="9.5" cy="5.6" r="1.2"/>',
        "#f4511e",
    ),
    "can": (
        '<rect x="9.5" y="1.3" width="5" height="1.4" rx=".7"/>'
        '<path fill-rule="evenodd" d="M7.8 3.4h8.4l1.3 2.1v13l-1.3 2.1H7.8l-1.3-2.1v-13z'
        'M8.2 10.4c2.6-1.4 5-1.4 7.6 0v2.4c-2.6-1.4-5-1.4-7.6 0z"/>',
        "#c62828",
    ),
    "coffee": (
        '<path fill-rule="evenodd" transform="rotate(-35 12 12)" d="M12 2.5c4.4 0 7 4.3 7 9.5s-2.6 9.5-7 9.5'
        'S5 17.2 5 12s2.6-9.5 7-9.5zM11.4 4.6c-1.9 2.4-.3 4.8.5 7.3s.9 5-.6 7.5c2.6-1.6 3.4-4.6 2.5-7.5'
        's-1.9-5.2-2.4-7.3z"/>',
        "#6d4c41",
    ),
    "car": (
        '<path fill-rule="evenodd" d="M3 11 6 6.3Q6.6 5.5 7.6 5.5H15.8Q16.8 5.5 17.4 6.3L20.5 11H21'
        'Q23 11 23 13V16.5Q23 17.5 22 17.5H20.7A2.7 2.7 0 0 0 15.3 17.5H8.7A2.7 2.7 0 0 0 3.3 17.5H2'
        'Q1 17.5 1 16.5V13Q1 11 3 11zM7.5 11H11.3V7.2H8.9zM12.7 11H18.6L16.2 7.2H12.7z"/>'
        '<circle cx="6" cy="18" r="2.1"/><circle cx="18" cy="18" r="2.1"/>',
        "#1e88e5",
    ),
    "plane": (
        '<path d="M12 1.5c1 0 1.6 1 1.6 2.5v5.2l8.4 5v2.3l-8.4-2.6v4.8l2.6 2v1.8L12 21.4l-4.2 1.1v-1.8'
        'l2.6-2v-4.8L2 16.5v-2.3l8.4-5V4c0-1.5.6-2.5 1.6-2.5z"/>',
        "#039be5",
    ),
    "friends": (
        '<circle cx="8" cy="7" r="3.3"/>'
        '<path d="M1.5 20.5v-1.7c0-3.4 2.9-6.1 6.5-6.1s6.5 2.7 6.5 6.1v1.7z"/>'
        '<circle cx="16.8" cy="8" r="2.7"/>'
        '<path d="M15.4 13.7a6 6 0 0 1 1.4-.2c3.1 0 5.7 2.3 5.7 5.2v1.8H16v-1.7c0-1.9-.2-3.7-.6-5.1z"/>',
        "#ffa000",
    ),
    "workbook": (
        '<path fill-rule="evenodd" d="M5 2.5h8.5A1.5 1.5 0 0 1 15 4v16a1.5 1.5 0 0 1-1.5 1.5H5'
        'A1.5 1.5 0 0 1 3.5 20V4A1.5 1.5 0 0 1 5 2.5zM6.5 7h6v1.5h-6zM6.5 10.5h6V12h-6zM6.5 14h3.5v1.5H6.5z"/>'
        f'<path {_STROKE} d="M2 6h2.5M2 10h2.5M2 14h2.5M2 18h2.5"/>'
        '<path d="M18 4.5a1 1 0 0 1 1-1h1.5a1 1 0 0 1 1 1V17l-1.75 3.5L18 17z"/>',
        "#5e35b1",
    ),
    "cleaning": (
        '<path d="M6.5 2.5h6.3l3.7 1.3v1.4l-3.7-.4v1.5h-6.3z"/>'
        '<path d="M8 7h4v1.5H8z"/>'
        '<path fill-rule="evenodd" d="M7 9h6l1.5 2.6v9.4A1.5 1.5 0 0 1 13 22.5H7A1.5 1.5 0 0 1 5.5 21v-9.4z'
        'M8 13.5h4v5H8z"/>'
        '<path d="M20 1.2l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9zM19.6 8.4l.6 1.4 1.4.6-1.4.6-.6 1.4'
        '-.6-1.4-1.4-.6 1.4-.6z"/>',
        "#7cb342",
    ),
    "washer": (
        '<path fill-rule="evenodd" d="M5 1.5h14A1.5 1.5 0 0 1 20.5 3v18a1.5 1.5 0 0 1-1.5 1.5H5'
        'A1.5 1.5 0 0 1 3.5 21V3A1.5 1.5 0 0 1 5 1.5zM7 3a1 1 0 1 0 0 2a1 1 0 1 0 0-2zM10 3a1 1 0 1 0 0 2'
        'a1 1 0 1 0 0-2zM14.5 3.3v1.4h3.5V3.3zM12 8.2a5.8 5.8 0 1 0 0 11.6a5.8 5.8 0 1 0 0-11.6z"/>'
        '<path d="M8.3 14.3c1.2-.9 2.5-.9 3.7 0s2.5.9 3.7 0a3.7 3.7 0 0 1-7.4 0z"/>',
        "#00acc1",
    ),
    "money": (
        '<path fill-rule="evenodd" d="M2.5 5.5h19A1.5 1.5 0 0 1 23 7v10a1.5 1.5 0 0 1-1.5 1.5h-19'
        'A1.5 1.5 0 0 1 1 17V7a1.5 1.5 0 0 1 1.5-1.5zM12 8.3a3.7 3.7 0 1 0 0 7.4a3.7 3.7 0 1 0 0-7.4z'
        'M5 10.8a1.2 1.2 0 1 0 0 2.4a1.2 1.2 0 1 0 0-2.4zM19 10.8a1.2 1.2 0 1 0 0 2.4a1.2 1.2 0 1 0 0-2.4z"/>'
        '<circle cx="12" cy="12" r="1.7"/>',
        "#388e3c",
    ),
    "atm": (
        '<path fill-rule="evenodd" d="M4.5 1.5h15A1.5 1.5 0 0 1 21 3v10.5a1.5 1.5 0 0 1-1.5 1.5h-15'
        'A1.5 1.5 0 0 1 3 13.5V3a1.5 1.5 0 0 1 1.5-1.5zM5.5 4h13v5h-13zM7.2 10.6h1.8v1.3H7.2zM11.1 10.6h1.8v1.3h-1.8z'
        'M15 10.6h1.8v1.3H15zM7.2 12.6h1.8v1.1H7.2zM11.1 12.6h1.8v1.1h-1.8zM15 12.6h1.8v1.1H15z"/>'
        '<path fill-rule="evenodd" d="M7.8 16.3h8.4a.8.8 0 0 1 .8.8v4.6a.8.8 0 0 1-.8.8H7.8a.8.8 0 0 1-.8-.8v-4.6'
        'a.8.8 0 0 1 .8-.8zM8.6 18.9h3v1.8h-3z"/>',
        "#546e7a",
    ),
    "house": (
        '<path fill-rule="evenodd" d="M12 2.5 22.5 11.5H19.5V21.5H4.5V11.5H1.5zM10 14.5h4v7h-4z"/>'
        '<rect x="15.8" y="3.5" width="2.6" height="5"/>',
        "#d84315",
    ),
    "tea": (
        '<path d="M3.5 8.5h12.5v5.5a5 5 0 0 1-5 5H8.5a5 5 0 0 1-5-5z"/>'
        f'<path {_STROKE} d="M16 10h1.3a2.7 2.7 0 0 1 0 5.4H15.5"/>'
        '<rect x="1.5" y="20" width="17" height="2" rx="1"/>'
        '<path fill="none" stroke="currentColor" stroke-width="1.2" d="M9.5 8.5V5"/>'
        '<rect x="8" y="1.5" width="3" height="3.5" rx=".5"/>',
        "#9e9d24",
    ),
    "champagne": (
        '<path fill-rule="evenodd" d="M8.5 1.5h7l-.6 8.7a2.9 2.9 0 0 1-5.8 0zM9.7 2.8h4.6l-.12 1.9H9.82z"/>'
        '<rect x="11.3" y="12.5" width="1.4" height="7.5"/>'
        '<path d="M7.8 22.5c0-1.6 1.9-2.6 4.2-2.6s4.2 1 4.2 2.6z"/>'
        '<circle cx="18.3" cy="4" r="1.1"/><circle cx="19.8" cy="7.6" r=".85"/><circle cx="17.6" cy="10" r=".65"/>',
        "#f9a825",
    ),
}

# Human-readable names where the key is terse.
LABELS: dict[str, str] = {
    "beach": "beach and sun",
    "can": "soda can",
    "coffee": "coffee bean",
    "workbook": "workbook with pen",
    "washer": "washing machine",
    "atm": "ATM",
    "tea": "cup of tea",
    "champagne": "champagne glass",
}

DEFAULT_KEY = "circle:blue"


def _resolve(key: str) -> tuple[str, str] | None:
    """Return (inner SVG markup, hex color) for a pictogram key, or None if unknown."""
    parts = key.split(":")
    if parts[0] == "icon":
        if len(parts) == 2 and parts[1] in ICONS:
            return ICONS[parts[1]]
        if len(parts) == 3 and parts[1] in ICONS and parts[2] in COLORS:
            return ICONS[parts[1]][0], COLORS[parts[2]]
        return None
    if len(parts) == 2 and parts[0] in SHAPES and parts[1] in COLORS:
        return SHAPES[parts[0]], COLORS[parts[1]]
    return None


def make_key(form: str, color: str | None) -> str:
    """form is "icon:<name>" or "<shape>"; color None means the icon's original color."""
    if form.startswith("icon:"):
        return f"{form}:{color}" if color else form
    return f"{form}:{color or 'blue'}"


def split_key(key: str) -> tuple[str, str | None]:
    """Inverse of make_key: (form, color)."""
    parts = key.split(":")
    if parts[0] == "icon":
        return ":".join(parts[:2]), (parts[2] if len(parts) > 2 else None)
    return parts[0], (parts[1] if len(parts) > 1 else None)


def label(form: str) -> str:
    name = form.removeprefix("icon:")
    return LABELS.get(name, name)


def is_valid(key: str) -> bool:
    return _resolve(key) is not None


def catalogue() -> dict:
    return {
        "icons": [
            {"form": f"icon:{n}", "label": label(n), "hex": hexc, "svg": str(render(f"icon:{n}"))}
            for n, (_, hexc) in ICONS.items()
        ],
        "shapes": [
            {"form": s, "label": s, "svg": str(render(f"{s}:blue"))} for s in SHAPES
        ],
        "colors": [{"name": n, "hex": h} for n, h in COLORS.items()],
    }


# Thin red cross with a black outline, drawn over missed pictograms.
MISSED_CROSS = (
    '<g class="miss-x" fill="none" stroke-linecap="round">'
    '<path d="M5 5L19 19M19 5L5 19" stroke="#000" stroke-width="3.2"/>'
    '<path d="M5 5L19 19M19 5L5 19" stroke="#e53935" stroke-width="1.6"/>'
    "</g>"
)


def render(key: str, css_class: str = "", glow: str | None = None, title: str | None = None) -> Markup:
    resolved = _resolve(key) or _resolve(DEFAULT_KEY)
    inner, hex_color = resolved
    style = f"color:{hex_color}" + (f";--glow:{escape(glow)}" if glow else "")
    classes = "picto" + (f" {css_class}" if css_class else "") + (" glow" if glow else "")
    title_tag = f"<title>{escape(title)}</title>" if title else ""
    if "missed" in css_class.split():
        inner = inner + MISSED_CROSS
    return Markup(
        f'<svg class="{classes}" style="{style}" viewBox="0 0 24 24" fill="currentColor" '
        f'aria-hidden="{"false" if title else "true"}">{title_tag}{inner}</svg>'
    )
