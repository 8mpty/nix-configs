import json
import logging
from pathlib import Path

from custom.paths import THEMES_DIR

logger = logging.getLogger(__name__)

THEME_NAME = "pink"
THEME_SCHEME = "dark"
THEME_FILE = THEMES_DIR / f"theme_{THEME_NAME}.json"

def _available_themes() -> list[str]:
    return sorted(path.stem.removeprefix("theme_") for path in THEMES_DIR.glob("theme_*.json"))

def _read_theme(path: Path = THEME_FILE, scheme: str = THEME_SCHEME) -> dict[str, str]:
    try:
        with path.open(encoding="utf-8") as handle:
            colors = json.load(handle)["schemes"][scheme]
    except FileNotFoundError:
        logger.warning(
            "Using built-in colours: %s does not exist (available themes: %s)",
            path,
            ", ".join(_available_themes()) or "none",
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
        logger.error("Using built-in colours, %s has no %r scheme: %s", path, scheme, error)
    else:
        logger.info("Loaded %r scheme from %s", scheme, path)
        return colors
    return {}

MATERIAL = _read_theme()

def _color(role: str, fallback: str) -> str:
    return MATERIAL.get(role, fallback)

THEME = {
    "background": _color("surface", "#191114"),
    "bar": _color("surfaceContainerLow", "#21191C"),
    "raised": _color("surfaceContainerHigh", "#30282B"),
    "text": _color("onSurface", "#EEDFE2"),
    "muted": _color("onSurfaceVariant", "#D5C2C7"),
    "accent": _color("primary", "#FFB0D0"),
    "accent_soft": _color("secondary", "#E1BDC9"),
    "accent_container": _color("primaryContainer", "#6E334E"),
    "on_accent": _color("onPrimary", "#531D37"),
    "inactive": _color("outline", "#9D8C91"),
    "outline": _color("outlineVariant", "#504348"),
    "urgent": _color("error", "#FFB4AB"),
}
