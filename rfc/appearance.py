"""Per-user appearance: accent colour, font, button shape and button colour.

Preferences are kept per account in data/appearance.json and turned into a
small block of CSS custom properties that overrides the stylesheet defaults.
"""
from __future__ import annotations

import colorsys
import json
import os
import re

from . import runtime

# Kept beside the account file, wherever that is allowed to be written.
DATA_DIR = runtime.BUNDLE_DIR


def pref_file() -> str:
    return runtime.state_path("appearance.json")

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

DEFAULTS = {
    "accent": "#5B3F94",
    "button_color": "",        # blank means: follow the accent
    "background": "",          # blank means: the theme's own ground
    "font": "segoe",
    "shape": "pill",
}

# Named colours offered as one-click choices.
ACCENT_PRESETS = [
    ("#5B3F94", "Violet", "the RFC flow diagrams"),
    ("#0A6FB8", "KONA Blue", "matches the WebView API Console"),
    ("#0F766E", "Teal", "cool and quiet"),
    ("#4338CA", "Indigo", "deeper blue"),
    ("#B91C5C", "Rose", "warm and high contrast"),
    ("#B45309", "Amber", "earthy"),
    ("#334155", "Slate", "neutral, almost no hue"),
]

# Page grounds. Each is a light tint; the dark theme keeps the same hue but
# takes it down to a readable near-black, so a choice works in both themes.
BACKGROUND_PRESETS = [
    ("", "Theme default", "violet-tinted grey"),
    ("#FFFFFF", "Plain white", "no tint at all"),
    ("#FBF7F2", "Warm paper", "a hint of cream"),
    ("#F1F6FB", "Cool blue", "slightly cold"),
    ("#F1F9F4", "Mint", "soft green"),
    ("#F6F2FA", "Lilac", "close to the default"),
    ("#EFF1F4", "Slate", "neutral grey"),
]

FONTS = {
    "segoe": ("Segoe UI", '"Segoe UI","Malgun Gothic",system-ui,-apple-system,sans-serif'),
    "system": ("System UI", 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'),
    "trebuchet": ("Trebuchet MS", '"Trebuchet MS","Segoe UI",sans-serif'),
    "verdana": ("Verdana", 'Verdana,"Segoe UI",sans-serif'),
    "georgia": ("Georgia (serif)", 'Georgia,"Times New Roman",serif'),
    "cambria": ("Cambria (serif)", 'Cambria,Georgia,serif'),
    "consolas": ("Consolas (mono)", 'Consolas,"Cascadia Mono","Courier New",monospace'),
}

SHAPES = {
    "pill": ("Pill", "999px"),
    "rounded": ("Rounded", "10px"),
    "soft": ("Soft", "6px"),
    "square": ("Square", "3px"),
}


# ------------------------------------------------------------------ colour
def _rgb(hex_colour: str) -> tuple:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(r: int, g: int, b: int) -> str:
    clamp = lambda v: max(0, min(255, int(round(v))))      # noqa: E731
    return "#{0:02X}{1:02X}{2:02X}".format(clamp(r), clamp(g), clamp(b))


def shade(hex_colour: str, factor: float) -> str:
    """factor < 1 darkens, factor > 1 lightens toward white."""
    r, g, b = _rgb(hex_colour)
    if factor <= 1:
        return _hex(r * factor, g * factor, b * factor)
    t = factor - 1
    return _hex(r + (255 - r) * t, g + (255 - g) * t, b + (255 - b) * t)


def mix(a: str, b: str, t: float) -> str:
    """Blend a towards b. Used for the dark ramp, where multiplying a
    near-black by a factor overshoots badly."""
    ar, ag, ab = _rgb(a)
    br, bg, bb = _rgb(b)
    return _hex(ar + (br - ar) * t, ag + (bg - ag) * t, ab + (bb - ab) * t)


def luminance(hex_colour: str) -> float:
    r, g, b = (c / 255 for c in _rgb(hex_colour))
    adjust = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4   # noqa: E731
    r, g, b = adjust(r), adjust(g), adjust(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def readable_on(hex_colour: str) -> str:
    """Pick white or near-black text for a filled button of this colour."""
    return "#FFFFFF" if luminance(hex_colour) < 0.42 else "#14101F"


def rgba(hex_colour: str, alpha: float) -> str:
    r, g, b = _rgb(hex_colour)
    return f"rgba({r},{g},{b},{alpha})"


# ------------------------------------------------------------- the mascot
# RECO is the one thing on the screen that must not match the screen. It is
# drawn in a colour turned away from the chosen accent, and away from the gold
# it carries on its antenna and its calendar, so it stays visible whatever the
# application is wearing.
GOLD_HUE = 45.0 / 360.0       # the gold of the coin and the calendar frame
# One step round the wheel either way, and a wider step where that step would
# land on gold. A near-opposite colour at full strength vibrates against the
# page; a neighbour at a sensible distance reads as a different colour and
# still sits comfortably beside it.
TURNS = (70, -70, 110, -110)
NEARBY = 11.0 / 360.0         # the smaller turn wins unless the wider one is
                              # clearly further from gold


def _apart(a: float, b: float) -> float:
    """How far apart two hues are, the short way round the wheel."""
    gap = abs(a - b) % 1.0
    return min(gap, 1.0 - gap)


def _hsl(hex_colour: str) -> tuple:
    r, g, b = (c / 255.0 for c in _rgb(hex_colour))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    return hue, sat, light


def _from_hsl(hue: float, sat: float, light: float) -> str:
    r, g, b = colorsys.hls_to_rgb(hue % 1.0, max(0.0, min(1.0, light)),
                                  max(0.0, min(1.0, sat)))
    return _hex(r * 255, g * 255, b * 255)


def mascot_hue(accent: str) -> float:
    """The hue to draw the mascot in, given what the application is wearing.

    Seventy degrees off the accent is a different colour at a glance and still
    a comfortable one beside it. Of the turns offered, take whichever ends up
    furthest from gold - the colour the mascot already carries - with the
    gentler turn preferred where the two are close.
    """
    hue = _hsl(accent)[0]
    best, score = hue + 0.5, -1.0
    for turn in TURNS:
        candidate = (hue + turn / 360.0) % 1.0
        fit = _apart(candidate, GOLD_HUE)
        if abs(turn) == 70:
            fit += NEARBY
        if fit > score:
            best, score = candidate, fit
    return best


# Strong enough to be seen, short of the strength that makes a colour hum
# against the one behind it.
SKIN_LIGHT = (0.58, 0.47)     # saturation, lightness on a light page
SKIN_DARK = (0.54, 0.58)      # a touch lighter on a dark one, never neon


def mascot_css(accent: str, light_accent: str) -> tuple:
    """The mascot's own custom properties, for the light and dark themes."""
    hue = mascot_hue(accent)
    skin = _from_hsl(hue, *SKIN_LIGHT)
    dark_skin = _from_hsl(hue, *SKIN_DARK)
    light = (
        f"--reco-skin:{skin};"
        f"--reco-shade:{_from_hsl(hue, 0.60, 0.36)};"
        f"--reco-visor:{rgba(_from_hsl(hue, 0.55, 0.14), 0.26)};"
        f"--reco-ink:{_from_hsl(hue, 0.52, 0.15)};"
        f"--reco-ring:{accent};"
        f"--reco-glow:{rgba(skin, 0.40)};"
    )
    dark = (
        f"--reco-skin:{dark_skin};"
        f"--reco-shade:{_from_hsl(hue, 0.56, 0.45)};"
        f"--reco-visor:{rgba(_from_hsl(hue, 0.55, 0.10), 0.32)};"
        f"--reco-ink:{_from_hsl(hue, 0.52, 0.12)};"
        f"--reco-ring:{light_accent};"
        f"--reco-glow:{rgba(dark_skin, 0.34)};"
    )
    return light, dark


# ------------------------------------------------------------------ storage
def _load_all() -> dict:
    if not os.path.exists(pref_file()):
        return {}
    try:
        with open(pref_file(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _save_all(data: dict) -> None:
    path = pref_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def clean(raw: dict) -> dict:
    """Keep only values this module recognises; fall back to the defaults."""
    out = dict(DEFAULTS)
    accent = str(raw.get("accent", "")).strip()
    if HEX_RE.match(accent):
        out["accent"] = accent.upper()
    button = str(raw.get("button_color", "")).strip()
    out["button_color"] = button.upper() if HEX_RE.match(button) else ""
    ground = str(raw.get("background", "")).strip()
    out["background"] = ground.upper() if HEX_RE.match(ground) else ""
    font = str(raw.get("font", "")).strip()
    if font in FONTS:
        out["font"] = font
    shape = str(raw.get("shape", "")).strip()
    if shape in SHAPES:
        out["shape"] = shape
    return out


def get(username: str) -> dict:
    return clean(_load_all().get(username or "", {}))


def save(username: str, raw: dict) -> dict:
    prefs = clean(raw)
    data = _load_all()
    data[username or "_default"] = prefs
    _save_all(data)
    return prefs


def reset(username: str) -> dict:
    data = _load_all()
    data.pop(username or "_default", None)
    _save_all(data)
    return dict(DEFAULTS)


# ------------------------------------------------------------------ css
def _ground_css(ground: str) -> tuple:
    """Surfaces, rules and text derived from a chosen page colour.

    Returns the light-theme block and the dark-theme block. A dark choice in
    the light theme flips the text to a light ink so it stays readable.
    """
    dark_choice = luminance(ground) < 0.45

    if dark_choice:
        pale = mix(ground, "#FFFFFF", 0.90)
        light = (
            f"--bg:{ground};"
            f"--surface:{mix(ground, pale, 0.07)};"
            f"--surface-2:{mix(ground, pale, 0.03)};"
            f"--surface-3:{mix(ground, pale, 0.13)};"
            f"--line:{mix(ground, pale, 0.22)};"
            f"--line-soft:{mix(ground, pale, 0.10)};"
            f"--line-hover:{mix(ground, pale, 0.36)};"
            "--text:#F4F1F8;--text-soft:#CFC8DC;--muted:#A79FBA;"
        )
    else:
        light = (
            f"--bg:{ground};"
            f"--surface:{shade(ground, 1.06)};"
            f"--surface-2:{shade(ground, 0.975)};"
            f"--surface-3:{shade(ground, 0.93)};"
            f"--line:{shade(ground, 0.86)};"
            f"--line-soft:{shade(ground, 0.955)};"
            f"--line-hover:{shade(ground, 0.70)};"
        )

    # Same hue, taken down to a near-black the dark palette can sit on, then
    # lifted back towards the chosen colour in small steps for the surfaces.
    r, g, b = _rgb(ground)
    biggest = max(r, g, b) or 1
    tint = _hex(18 + r / biggest * 7, 14 + g / biggest * 7, 26 + b / biggest * 7)
    toward = ground if not dark_choice else mix(ground, "#FFFFFF", 0.80)
    dark = (
        f"--bg:{tint};"
        f"--surface:{mix(tint, toward, 0.07)};"
        f"--surface-2:{mix(tint, toward, 0.03)};"
        f"--surface-3:{mix(tint, toward, 0.13)};"
        f"--line:{mix(tint, toward, 0.22)};"
        f"--line-soft:{mix(tint, toward, 0.10)};"
        f"--line-hover:{mix(tint, toward, 0.36)};"
    )
    return light, dark


def css(prefs: dict) -> str:
    """CSS custom properties that override the stylesheet defaults."""
    prefs = clean(prefs)
    accent = prefs["accent"]
    button = prefs["button_color"] or accent
    radius = SHAPES[prefs["shape"]][1]
    font = FONTS[prefs["font"]][1]

    light_accent = shade(accent, 1.45)     # readable on a dark ground
    hover = shade(button, 0.85)

    ground_light, ground_dark = _ground_css(prefs["background"]) if prefs["background"]         else ("", "")
    reco_light, reco_dark = mascot_css(accent, light_accent)

    return (
        ":root{"
        f"--font:{font};"
        f"--btn-radius:{radius};"
        f"--accent:{accent};"
        f"--accent-ink:{shade(accent, 0.72)};"
        f"--accent-fill:{button};"
        f"--accent-fill-hover:{hover};"
        f"--on-accent:{readable_on(button)};"
        f"--accent-glow:{rgba(button, 0.30)};"
        f"--accent-ring:{rgba(accent, 0.20)};"
        + reco_light
        + ground_light +
        "}"
        ':root[data-theme="dark"]{'
        f"--accent:{light_accent};"
        f"--accent-ink:{shade(accent, 1.65)};"
        f"--accent-fill:{button};"
        f"--accent-fill-hover:{shade(button, 1.15)};"
        f"--on-accent:{readable_on(button)};"
        f"--accent-glow:{rgba(button, 0.42)};"
        f"--accent-ring:{rgba(light_accent, 0.24)};"
        + reco_dark
        + ground_dark +
        "}"
        ".btn,.btn--primary,.btn.primary,.themebtn{"
        f"border-radius:{radius};"
        "}"
    )


def summary(prefs: dict) -> dict:
    """Human-readable labels, for the settings screen."""
    prefs = clean(prefs)
    return {
        "accent": prefs["accent"],
        "button_color": prefs["button_color"] or prefs["accent"],
        "button_follows_accent": not prefs["button_color"],
        "background": prefs["background"],
        "background_follows_theme": not prefs["background"],
        "font_label": FONTS[prefs["font"]][0],
        "shape_label": SHAPES[prefs["shape"]][0],
        "radius": SHAPES[prefs["shape"]][1],
    }
