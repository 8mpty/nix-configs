#!/usr/bin/env python3
"""Build desktop themes (GTK 2/3/4, Qt 5/6, kitty) from a Material 3 palette.

The Material Theme Builder exports in ``theme/palettes/theme_<name>.json`` are the
single source of truth.  Material 3 role names (``surface``, ``primary``,
``outline``, ...) map almost one-to-one onto the named colours GTK expects, which
is what makes this work without hand-picked hex values anywhere.

There are two phases, which is what makes switching themes cheap:

1. **Build** every palette/scheme combination into
   ``theme/build/<palette>-<scheme>/``.  Each variant mirrors the layout of
   ``$XDG_CONFIG_HOME``, so the tree is readable and applying it is a plain
   per-file link.
2. **Apply** the active variant by symlinking (or copying, with ``--copy``) its
   files into ``$XDG_CONFIG_HOME``.  ``config.py`` calls ``apply()`` at import
   time, and qtile re-imports the config on every reload, so choosing a different
   ``THEME_NAME``/``THEME_SCHEME`` in ``theme/palette.py`` and reloading qtile is
   enough to switch.  Stale variants are rebuilt automatically.

``settings.ini`` and the qt5ct/qt6ct configs cannot be symlinked, because they
also hold the user's own settings; for those, only our keys are merged in.

Usage::

    python3 theme/generator.py                 # build all variants, then apply
    python3 theme/generator.py --build-all     # build only
    python3 theme/generator.py --apply         # apply only (the fast path)
    python3 theme/generator.py --dry-run       # report without touching anything
    python3 theme/generator.py --list-themes
"""

from __future__ import annotations

import argparse
import colorsys
import json
import logging
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Iterable, Sequence

if __package__ in (None, ""):
    # Allow `python3 theme/generator.py` as well as `python3 -m theme.generator`.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from custom.paths import (  # noqa: E402
    CONFIG_DIR,
    GTK_THEMES_DIR,
    TEMPLATES_DIR,
    THEMES_DIR,
    XDG_CONFIG_HOME,
)
from theme.palette import THEME_NAME, THEME_SCHEME  # noqa: E402

logger = logging.getLogger("gtk_theme")

# This file's path inside the config, used in the "do not edit" banners and to
# recognise files this script wrote.  Derived rather than hard-coded, so renaming
# or moving this module cannot leave stale text behind in generated files.
MODULE = f"{Path(__file__).parent.name}/{Path(__file__).name}"

# Schemes to pre-build for every palette.  The JSONs also carry
# light-medium-contrast and light-high-contrast, which nothing selects by default.
BUILD_SCHEMES = ("dark", "light")

# What a built variant provides, and where each file has to end up to be picked
# up.  Only the active variant can be live, because these names are fixed.
LIVE_LINKS = (
    ("gtk-3.0/gtk.css", "gtk-3.0/gtk.css"),
    ("gtk-4.0/gtk.css", "gtk-4.0/gtk.css"),
    ("gtk-2.0/gtkrc", "gtk-2.0/gtkrc"),
    ("kitty/theme.conf", "kitty/theme.conf"),
)

# Anything this script writes carries this string, so apply() can tell our own
# output from a file the user wrote by hand.
GENERATED_MARKER = MODULE


class PaletteError(Exception):
    """A palette is missing, unreadable, or has no such scheme.

    Deliberately not a SystemExit: ``apply()`` runs inside qtile's config load, and
    SystemExit derives from BaseException, so it would sail straight past the guard
    there and take the whole config down with it.
    """

# Roles a Material Theme Builder export may omit, and the role to borrow from
# instead.  Keeps a slightly older export (or a hand-trimmed one) usable without
# hard-coding any colours here.
FALLBACK_ROLES = {
    "surface_dim": "surfaceContainerLowest",
    "surface_bright": "surface",
    "surface_container_lowest": "surface",
    "surface_container_low": "surfaceContainer",
    "surface_container": "surface",
    "surface_container_high": "surfaceContainer",
    "surface_container_highest": "surfaceContainer",
    "surface_variant": "surfaceContainer",
    "on_surface_variant": "onSurface",
    "outline_variant": "outline",
    "inverse_surface": "onSurface",
    "inverse_on_surface": "surface",
    "inverse_primary": "primary",
    "shadow": "surfaceContainerLowest",
    "scrim": "surfaceContainerLowest",
}

# `@` sequences that are CSS at-rules rather than references to named colours.
CSS_KEYWORDS = {
    "define-color",
    "import",
    "media",
    "keyframes",
    "supports",
    "font-face",
    "namespace",
    "charset",
    "layer",
}

ANSI_HUES = {2: 140, 3: 45, 4: 225, 5: 285, 6: 190}


def _channels(color: str) -> tuple[int, int, int]:
    """Split ``#rgb``/``#rrggbb`` into 0-255 channels."""
    value = color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(char * 2 for char in value)
    if len(value) != 6:
        raise ValueError(f"not an #RRGGBB colour: {color!r}")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _hex(red: int, green: int, blue: int) -> str:
    return f"#{red:02X}{green:02X}{blue:02X}"


def mix(first: str, second: str, amount: float) -> str:
    """Blend ``amount`` of ``second`` into ``first`` (0.0 - 1.0)."""
    start, end = _channels(first), _channels(second)
    return _hex(*(round(a + (b - a) * amount) for a, b in zip(start, end)))


def rgba(color: str, alpha: float) -> str:
    """``#RRGGBB`` to a GTK-compatible ``rgba()`` string."""
    red, green, blue = _channels(color)
    return f"rgba({red}, {green}, {blue}, {alpha:g})"


def argb(color: str, alpha: str = "ff") -> str:
    """``#RRGGBB`` to Qt's ``#AARRGGBB`` order."""
    return f"#{alpha}{color.lstrip('#').upper()}"


def luminance(color: str) -> float:
    """Rough perceptual brightness, enough to order light/dark neutrals by."""
    red, green, blue = (channel / 255 for channel in _channels(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def hsl(hue: float, saturation: float, lightness: float) -> str:
    red, green, blue = colorsys.hls_to_rgb(hue / 360, lightness, saturation)
    return _hex(round(red * 255), round(green * 255), round(blue * 255))


class Palette:
    """A Material 3 scheme, addressed with the snake_case role name.

    ``palette.surface_container_low`` looks up ``surfaceContainerLow`` in the
    JSON, falling back per ``FALLBACK_ROLES`` when a role is absent.  A role that
    cannot be resolved at all becomes magenta, so a bad palette is obvious on
    screen rather than silently grey.
    """

    def __init__(self, colors: dict[str, str], scheme: str) -> None:
        self._colors = {name: str(value) for name, value in colors.items()}
        self._scheme = scheme
        self._missing: set[str] = set()

    def __getattr__(self, role: str) -> str:
        colors = object.__getattribute__(self, "_colors")
        camel = "".join(part.capitalize() if index else part for index, part in enumerate(role.split("_")))
        for candidate in (camel, FALLBACK_ROLES.get(role, "")):
            if candidate and candidate in colors:
                return colors[candidate]
        object.__getattribute__(self, "_missing").add(role)
        return "#FF00FF"

    @property
    def scheme(self) -> str:
        return self._scheme

    @property
    def dark(self) -> bool:
        return luminance(self.surface) < 0.5

    @property
    def missing(self) -> set[str]:
        return set(self._missing)

    def ramp(self) -> list[str]:
        """The five surface containers ordered darkest to lightest.

        Ranking by brightness rather than by role name is what lets the same
        widget rules serve a light and a dark scheme: "one step lighter than the
        container" means the same thing either way.
        """
        return sorted(
            (
                self.surface_container_lowest,
                self.surface_container_low,
                self.surface_container,
                self.surface_container_high,
                self.surface_container_highest,
            ),
            key=luminance,
        )


def named_colors(palette: Palette) -> dict[str, str]:
    """Named colours for the generated CSS, covering Adwaita and libadwaita."""
    dark, less_dark, middle, less_light, light = palette.ramp()
    if palette.dark:
        button_bg, hover_bg, active_bg = less_light, light, middle
    else:
        button_bg, hover_bg, active_bg = middle, less_dark, less_dark

    shade = 0.36 if palette.dark else 0.12

    return {
        # GTK 3 / Adwaita names.
        "theme_bg_color": palette.surface,
        "theme_fg_color": palette.on_surface,
        "theme_base_color": palette.surface_container_lowest,
        "theme_text_color": palette.on_surface,
        "theme_selected_bg_color": palette.primary,
        "theme_selected_fg_color": palette.on_primary,
        "selected_bg_color": palette.primary,
        "selected_fg_color": palette.on_primary,
        "insensitive_bg_color": less_dark,
        "insensitive_base_color": less_dark,
        "insensitive_fg_color": palette.outline,
        "borders": palette.outline_variant,
        "unfocused_borders": mix(palette.outline_variant, palette.surface, 0.5),
        "outline_color": palette.outline,
        "button_bg": button_bg,
        "hover_bg": hover_bg,
        "active_bg": active_bg,
        "checked_bg": palette.primary_container,
        "checked_fg": palette.on_primary_container,
        "link_color": palette.primary,
        "link_visited_color": palette.tertiary,
        "error_color": palette.error,
        # Material 3 has no success/warning roles, so they lean on the other
        # accent families.  Change these two if you want a literal amber/green.
        "success_color": palette.secondary,
        "warning_color": palette.tertiary,
        "wm_bg": palette.surface_container_low,
        "wm_fg": palette.on_surface,
        "wm_border": palette.outline_variant,
        "osd_bg": palette.surface_container_high,
        "osd_fg": palette.on_surface,
        "osd_borders_color": palette.outline,
        "tooltip_bg_color": palette.inverse_surface,
        "tooltip_fg_color": palette.inverse_on_surface,
        "text_view_bg": palette.surface_container_lowest,
        "headerbar_bg_color": palette.surface_container_low,
        "headerbar_fg_color": palette.on_surface,
        "headerbar_border_color": palette.outline_variant,
        "headerbar_backdrop_color": palette.surface,
        "sidebar_bg_color": palette.surface_container_low,
        "sidebar_fg_color": palette.on_surface,
        "sidebar_border_color": palette.outline_variant,
        "sidebar_backdrop_color": palette.surface,
        "menu_bg": palette.surface_container,
        "menu_fg": palette.on_surface,
        "notebook_bg": palette.surface_container_low,
        "notebook_fg": palette.on_surface,
        "trough_color": middle,
        # GTK 4 / libadwaita names.
        "window_bg_color": palette.surface,
        "window_fg_color": palette.on_surface,
        "view_bg_color": palette.surface_container_lowest,
        "view_fg_color": palette.on_surface,
        "card_bg_color": palette.surface_container,
        "card_fg_color": palette.on_surface,
        "dialog_bg_color": palette.surface_container_high,
        "dialog_fg_color": palette.on_surface,
        "popover_bg_color": palette.surface_container,
        "popover_fg_color": palette.on_surface,
        "accent_bg_color": palette.primary,
        "accent_fg_color": palette.on_primary,
        "accent_color": palette.primary,
        "accent_hover": mix(palette.primary, palette.on_primary, 0.12),
        "accent_active": mix(palette.primary, palette.on_primary, 0.24),
        "destructive_bg_color": palette.error,
        "destructive_fg_color": palette.on_error,
        "destructive_color": palette.error,
        "destructive_hover": mix(palette.error, palette.on_error, 0.12),
        "success_bg_color": palette.secondary_container,
        "success_fg_color": palette.on_secondary_container,
        "warning_bg_color": palette.tertiary_container,
        "warning_fg_color": palette.on_tertiary_container,
        "thumbnail_bg_color": palette.surface_container_lowest,
        "thumbnail_fg_color": palette.on_surface,
        # Translucent overlays.  GTK evaluates alpha()/mix() in rules, but a
        # @define-color value has to be a plain colour, so blend here instead.
        "shade_color": rgba(palette.shadow, shade),
        "scrollbar_outline_color": rgba(palette.on_surface, 0.1),
        "headerbar_shade_color": rgba(palette.shadow, round(shade * 0.66, 2)),
        "sidebar_shade_color": rgba(palette.shadow, round(shade * 0.66, 2)),
        "card_shade_color": rgba(palette.shadow, round(shade * 0.44, 2)),
    }


def build_css(palette: Palette, template: str, source: Path) -> str:
    """Generated colour definitions followed by the hand-editable widget rules."""
    rules = (TEMPLATES_DIR / template).read_text(encoding="utf-8")
    definitions = "".join(
        f"@define-color {name} {value};\n" for name, value in named_colors(palette).items()
    )
    banner = (
        "/*\n"
        f" * {template} -- generated by {MODULE}, do not edit here.\n"
        f" * Palette: {source.name} -> schemes.{palette.scheme}\n"
        f" * Widget rules: theme/templates/{template}\n"
        " */\n"
    )
    return f"{banner}\n{definitions}\n{rules}"


def undefined_colors(css: str, defined: Iterable[str]) -> set[str]:
    """Named colours referenced by ``css`` that were never defined."""
    known = set(defined) | CSS_KEYWORDS
    return {name for name in re.findall(r"@([a-z0-9_]+)(?![\w-])", css) if name not in known}


def nested_comments(css: str) -> list[str]:
    """Comments wrapping another comment opener, which GTK refuses to parse.

    GTK reports these as "Theme parsing error: '/*' in comment block" and stops
    processing the file, which silently drops every rule after the comment --
    the colours defined before it still apply, so the result is styled text on an
    unstyled background.  Cheap to check here, painful to debug on screen.
    """
    problems: list[str] = []
    index = 0
    while (start := css.find("/*", index)) != -1:
        end = css.find("*/", start + 2)
        if end == -1:
            problems.append(f"unterminated comment at line {css.count(chr(10), 0, start) + 1}")
            break
        if "/*" in css[start + 2 : end]:
            problems.append(f"nested comment opener at line {css.count(chr(10), 0, start) + 1}")
        index = end + 2
    return problems


def merge_ini(existing: str, values: dict[str, str], section: str) -> str:
    """Set ``values`` in the ``section`` of an INI file, leaving everything else.

    Used for the live files that cannot be symlinked because they mix our keys
    with the user's own: ``settings.ini`` and the qt5ct/qt6ct configs.  Those may
    be hand-written or home-manager generated, so comments and unknown keys are
    preserved and only the keys we own are added or replaced.
    """
    lines = existing.splitlines()
    if not any(line.strip().lower() == section.lower() for line in lines):
        lines.insert(0, section)

    start = next(index for index, line in enumerate(lines) if line.strip().lower() == section.lower())
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].lstrip().startswith("["):
            end = index
            break

    pending = dict(values)
    for index in range(start + 1, end):
        key = lines[index].split("=", 1)[0].strip()
        if key in pending:
            lines[index] = f"{key}={pending.pop(key)}"

    lines[end:end] = [f"{key}={value}" for key, value in pending.items()]
    return "\n".join(lines) + "\n"


GTK2_TEMPLATE = """# Generated by @@MODULE@@ -- do not edit by hand.
#
# GTK 2 predates CSS, so theming means a colour scheme plus widget styles.
# Loaded from ~/.gtkrc-2.0, which includes this file, or by pointing the
# GTK2_RC_FILES environment variable straight at it.

gtk-color-scheme = "@@SCHEME@@"

style "material-default" {
  xthickness = 1
  ythickness = 1

  bg[NORMAL]        = @bg_color
  bg[PRELIGHT]      = @button_bg_hover
  bg[ACTIVE]        = shade(0.9, @bg_color)
  bg[SELECTED]      = @selected_bg_color
  bg[INSENSITIVE]   = shade(0.95, @bg_color)

  fg[NORMAL]        = @fg_color
  fg[PRELIGHT]      = @fg_color
  fg[ACTIVE]        = @fg_color
  fg[SELECTED]      = @selected_fg_color
  fg[INSENSITIVE]   = @muted_color

  base[NORMAL]      = @base_color
  base[PRELIGHT]    = @base_color
  base[SELECTED]    = @selected_bg_color
  base[INSENSITIVE] = shade(0.95, @base_color)

  text[NORMAL]      = @text_color
  text[PRELIGHT]    = @text_color
  text[SELECTED]    = @selected_fg_color
  text[INSENSITIVE] = @muted_color
}

class "GtkWidget" style "material-default"

style "material-button" {
  xthickness = 6
  ythickness = 4

  bg[NORMAL]   = @button_bg
  bg[PRELIGHT] = @button_bg_hover
  bg[ACTIVE]   = shade(0.9, @button_bg)
  bg[SELECTED] = @selected_bg_color
  fg[NORMAL]   = @fg_color
  fg[PRELIGHT] = @fg_color
  fg[ACTIVE]   = @fg_color
}

widget_class "*<GtkButton>" style "material-button"

style "material-view" {
  bg[NORMAL]      = @base_color
  bg[PRELIGHT]    = @base_color
  bg[SELECTED]    = @selected_bg_color
  bg[INSENSITIVE] = shade(0.95, @base_color)
  fg[NORMAL]      = @text_color
  fg[SELECTED]    = @selected_fg_color
  fg[INSENSITIVE] = @muted_color
  base[NORMAL]    = @base_color
  base[SELECTED]  = @selected_bg_color
  text[NORMAL]    = @text_color
  text[SELECTED]  = @selected_fg_color
  text[INSENSITIVE] = @muted_color
}

widget_class "*<GtkEntry>" style "material-view"
widget_class "*<GtkTextView>" style "material-view"
widget_class "*<GtkTreeView>" style "material-view"

style "material-menu" {
  bg[NORMAL]   = @bg_color
  bg[PRELIGHT] = @button_bg_hover
  fg[NORMAL]   = @fg_color
}

widget_class "*<GtkMenu>*" style "material-menu"

style "material-tooltip" {
  bg[NORMAL] = @tooltip_bg_color
  fg[NORMAL] = @tooltip_fg_color
}

widget "gtk-tooltip*" style "material-tooltip"
"""


def build_gtk2(palette: Palette) -> str:
    scheme = "\\n".join(
        f"{name}:{value}"
        for name, value in (
            ("fg_color", palette.on_surface),
            ("bg_color", palette.surface),
            ("base_color", palette.surface_container_lowest),
            ("text_color", palette.on_surface),
            ("selected_bg_color", palette.primary),
            ("selected_fg_color", palette.on_primary),
            ("tooltip_bg_color", palette.inverse_surface),
            ("tooltip_fg_color", palette.inverse_on_surface),
            ("link_color", palette.primary),
            ("alt_bg_color", palette.surface_container_low),
            ("border_color", palette.outline_variant),
            ("button_bg", palette.surface_container_high),
            ("button_bg_hover", palette.surface_container_highest),
            ("muted_color", palette.on_surface_variant),
            ("error_color", palette.error),
        )
    )
    return GTK2_TEMPLATE.replace("@@SCHEME@@", scheme).replace("@@MODULE@@", MODULE)


def _qt_row(
    palette: Palette,
    ramp: Sequence[str],
    *,
    foreground: str,
    button: str,
    bright: str,
    accent: str,
    link: str,
    visited: str,
    on_accent: str,
) -> str:
    """One ``*_colors=`` row in qt5ct's positional order.

    qt5ct/qt6ct store a palette as a flat comma-separated list, so the colours
    only mean something by position.  The order below matches the widely used
    Catppuccin port: window text, button, bright, less bright, dark, less dark,
    normal text, bright text, button text, normal background, window, shadow,
    highlight, highlighted text, link, visited link, alternate background,
    default, tooltip background, tooltip text, placeholder text, accent.
    """
    dark, less_dark, less_bright, _less_light, _light = ramp
    return ", ".join(
        (
            argb(foreground),
            argb(button),
            argb(bright),
            argb(less_bright),
            argb(dark),
            argb(less_dark),
            argb(foreground),
            argb(foreground),
            argb(foreground),
            argb(palette.surface),
            argb(less_dark),
            argb(dark),
            argb(accent),
            argb(on_accent),
            argb(link),
            argb(visited),
            argb(less_bright),
            "#FFFFFFFF" if palette.dark else "#FF000000",
            argb(palette.inverse_surface),
            argb(palette.inverse_on_surface),
            f"#80{palette.on_surface_variant.lstrip('#').upper()}",
            argb(accent),
        )
    )


def build_qt(palette: Palette, name: str) -> str:
    ramp = palette.ramp()
    button = ramp[3] if palette.dark else ramp[2]
    normal = _qt_row(
        palette,
        ramp,
        foreground=palette.on_surface,
        button=button,
        bright=ramp[4],
        accent=palette.primary,
        link=palette.tertiary,
        visited=palette.secondary,
        on_accent=palette.on_primary,
    )
    inactive = _qt_row(
        palette,
        ramp,
        foreground=mix(palette.on_surface, palette.surface, 0.45),
        button=button,
        bright=ramp[4],
        accent=mix(palette.primary, palette.surface, 0.35),
        link=mix(palette.tertiary, palette.surface, 0.35),
        visited=mix(palette.secondary, palette.surface, 0.35),
        on_accent=palette.on_primary,
    )
    disabled = _qt_row(
        palette,
        ramp,
        foreground=mix(palette.on_surface, palette.surface, 0.62),
        button=button,
        bright=ramp[3],
        accent=mix(palette.primary, palette.surface, 0.55),
        link=mix(palette.tertiary, palette.surface, 0.55),
        visited=mix(palette.secondary, palette.surface, 0.55),
        on_accent=mix(palette.on_primary, palette.surface, 0.4),
    )
    return (
        f"# {name} -- generated by {MODULE}, do not edit by hand.\n"
        "[ColorScheme]\n"
        f"active_colors={normal}\n"
        f"inactive_colors={inactive}\n"
        f"disabled_colors={disabled}\n"
    )


def build_kitty(palette: Palette) -> str:
    """kitty colours: direct role mappings plus derived ANSI accents.

    Material 3 only names an accent, an error and a few containers, so the
    remaining ANSI hues are generated around a fixed colour wheel and keep the
    palette's character through the background, foreground and selection.  Red
    is the theme's own error role.
    """
    if palette.dark:
        low, high, lightness = palette.surface_container_lowest, palette.on_surface, 0.72
        brighten = "#FFFFFF"
    else:
        low, high, lightness = palette.on_surface, palette.surface_container_lowest, 0.42
        brighten = "#000000"

    accents = {index: hsl(hue, 0.55, lightness) for index, hue in ANSI_HUES.items()}
    accents[1] = palette.error

    lines = [
        f"background {palette.surface}",
        f"foreground {palette.on_surface}",
        f"cursor {palette.primary}",
        f"cursor_text_color {palette.on_primary}",
        f"selection_background {palette.primary_container}",
        f"selection_foreground {palette.on_primary_container}",
        f"active_border_color {palette.primary}",
        f"inactive_border_color {palette.outline_variant}",
        f"url_color {palette.tertiary}",
        f"color0 {low}",
        f"color7 {mix(low, high, 0.72)}",
        f"color8 {mix(low, high, 0.28)}",
        f"color15 {high}",
    ]
    for index, color in sorted(accents.items()):
        lines.append(f"color{index} {color}")
        lines.append(f"color{index + 8} {mix(color, brighten, 0.2)}")

    banner = (
        f"# kitty theme generated by {MODULE} -- do not edit by hand.\n"
        "# Include it from kitty.conf with:  include theme.conf\n"
    )
    return f"{banner}\n" + "\n".join(lines) + "\n"


def _write(path: Path, text: str, *, dry_run: bool) -> Path:
    """Write ``text`` to ``path``, leaving the file alone when it already matches.

    Reloading qtile with the same theme should not touch a single mtime, so that
    an unchanged config reload is genuinely free.
    """
    if path.exists() and path.read_text(encoding="utf-8", errors="replace") == text:
        return path
    if dry_run:
        logger.info("[dry-run] would write %s (%d bytes)", path, len(text))
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    logger.info("wrote %s", path)
    return path


def _link_or_copy(source: Path, target: Path, *, dry_run: bool, copy: bool) -> Path:
    """Make ``target`` the live copy of a built variant file.

    Repointing a symlink we made, or replacing a file we generated, is safe.  A
    regular file we did *not* generate is moved aside first, so a hand-written
    gtk.css is never destroyed.
    """
    if dry_run:
        logger.info("[dry-run] would %s %s -> %s", "copy" if copy else "link", target, source)
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        if Path(os.readlink(target)) == source:
            return target
        target.unlink()
    elif target.exists():
        if GENERATED_MARKER in target.read_text(encoding="utf-8", errors="replace"):
            target.unlink()
        else:
            backup = target.with_name(f"{target.name}.backup")
            target.rename(backup)
            logger.warning("moved your existing %s aside to %s", target, backup.name)

    if copy:
        shutil.copyfile(source, target)
        logger.info("copied %s", target)
    else:
        target.symlink_to(source)
        logger.info("linked %s", target)
    return target


def _stale(variant: Path, source: Path) -> bool:
    """True when a built variant is missing or older than anything that feeds it.

    The generator itself counts as an input, so changing a colour mapping or the
    widget rules triggers a rebuild on the next config reload.
    """
    outputs = [path for path in variant.rglob("*") if path.is_file()]
    if not outputs:
        return True
    inputs = [source, Path(__file__), *TEMPLATES_DIR.glob("*.css")]
    newest = max(path.stat().st_mtime for path in inputs if path.exists())
    return newest > min(path.stat().st_mtime for path in outputs)


def _ensure_gtk2_include(rc: Path, root: Path, *, dry_run: bool) -> None:
    """Point ``~/.gtkrc-2.0`` at the generated scheme.

    GTK 2 has a fixed search path, so unless ``GTK2_RC_FILES`` is set we need one
    ``include`` line in the user's rc file.  An existing rc file is never
    rewritten -- the line is printed instead so it can be placed deliberately.
    Only the real config root triggers this, so ``--output-root`` stays a preview.
    """
    if root != XDG_CONFIG_HOME:
        logger.info("not touching ~/.gtkrc-2.0 because --output-root is not $XDG_CONFIG_HOME")
        return

    target = Path.home() / ".gtkrc-2.0"
    line = f'include "{rc}"'

    if target.exists():
        if line not in target.read_text(encoding="utf-8", errors="replace"):
            logger.warning("%s already exists; add this line to load the colours:", target)
            logger.warning("  %s", line)
        return

    if dry_run:
        logger.info("[dry-run] would create %s containing %r", target, line)
        return
    target.write_text(f"# Written by {MODULE}\n{line}\n", encoding="utf-8")
    logger.info("created %s", target)


def _available_themes() -> list[str]:
    return sorted(path.stem.removeprefix("theme_") for path in THEMES_DIR.glob("theme_*.json"))


def available_schemes(theme: str) -> list[str]:
    """Scheme names inside a palette JSON, or an empty list if it is unreadable.

    Lets ``build_all`` skip a palette that has no ``light`` scheme rather than
    aborting the whole build, which matters when palettes are added by hand.
    """
    source = THEMES_DIR / f"theme_{theme}.json"
    try:
        return sorted(json.loads(source.read_text(encoding="utf-8"))["schemes"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
        logger.warning("cannot read the schemes in %s: %s", source.name, error)
        return []


def _load(theme: str, scheme: str) -> tuple[Palette, Path]:
    source = THEMES_DIR / f"theme_{theme}.json"
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        colors = data["schemes"][scheme]
    except FileNotFoundError:
        raise PaletteError(
            f"{source.name} does not exist (available palettes: "
            f"{', '.join(_available_themes()) or 'none'})"
        ) from None
    except KeyError:
        schemes = ", ".join(sorted(data.get("schemes", {})))
        raise PaletteError(f"{source.name} has no {scheme!r} scheme (has: {schemes})") from None
    except (OSError, json.JSONDecodeError) as error:
        raise PaletteError(f"cannot read {source}: {error}") from None
    return Palette(colors, scheme), source


def variant_key(theme: str, scheme: str) -> str:
    """Directory name for a built variant, e.g. ``blue-dark``."""
    return f"{theme}-{scheme}"


def variant_label(theme: str, scheme: str) -> str:
    """Qt colour-scheme name for a variant, e.g. ``Material-Blue-Dark``."""
    return f"Material-{theme.capitalize()}-{scheme.capitalize()}"


def build_variant(theme: str, scheme: str, target_dir: Path, *, dry_run: bool = False) -> list[Path]:
    """Generate every per-app file for one palette/scheme into ``target_dir``.

    The layout mirrors ``$XDG_CONFIG_HOME`` so that applying the variant is a
    straight per-file link.  ``settings.ini`` is deliberately not part of a
    variant: it also holds the user's own GTK keys, so it is merged at apply time.
    """
    palette, source = _load(theme, scheme)
    qt_name = variant_label(theme, scheme)
    written: list[Path] = []

    for template, relative in (
        ("gtk-3.0.css", "gtk-3.0/gtk.css"),
        ("gtk-4.0.css", "gtk-4.0/gtk.css"),
    ):
        css = build_css(palette, template, source)
        _check_css(css, palette, template)
        written.append(_write(target_dir / relative, css, dry_run=dry_run))

    written.append(_write(target_dir / "gtk-2.0" / "gtkrc", build_gtk2(palette), dry_run=dry_run))
    written.append(_write(target_dir / "kitty" / "theme.conf", build_kitty(palette), dry_run=dry_run))
    for directory in ("qt5ct", "qt6ct"):
        written.append(
            _write(
                target_dir / directory / f"{qt_name}.conf",
                build_qt(palette, qt_name),
                dry_run=dry_run,
            )
        )

    if palette.missing:
        logger.warning(
            "roles missing from %s (rendered magenta): %s",
            source.name,
            ", ".join(sorted(palette.missing)),
        )
    return written


def build_all(
    themes_root: Path,
    schemes: Sequence[str] = BUILD_SCHEMES,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> list[Path]:
    """Build every palette/scheme variant under ``themes_root``.

    Palettes are discovered from ``theme/palettes/`` on every run, so dropping in
    a new Material Theme Builder export is all it takes to get a new set of
    variants.
    A palette that cannot be read, or that lacks one of the requested schemes, is
    skipped with a warning instead of failing the whole build.
    """
    written: list[Path] = []
    for theme in _available_themes():
        present = available_schemes(theme)
        if not present:
            continue
        for scheme in schemes:
            if scheme not in present:
                logger.warning("%s has no %r scheme; skipping", theme, scheme)
                continue
            variant = themes_root / variant_key(theme, scheme)
            if not force and not _stale(variant, THEMES_DIR / f"theme_{theme}.json"):
                logger.info("%s is up to date", variant.name)
                continue
            logger.info("building %s", variant.name)
            written += build_variant(theme, scheme, variant, dry_run=dry_run)
    return written


def apply(
    theme: str,
    scheme: str,
    *,
    themes_root: Path = GTK_THEMES_DIR,
    live_root: Path = XDG_CONFIG_HOME,
    dry_run: bool = False,
    force: bool = False,
    copy: bool = False,
) -> list[Path]:
    """Make ``theme``/``scheme`` the live desktop theme.

    Called from ``config.py``, so it must never raise: a problem with a theme
    should not stop qtile from starting.  Anything unexpected is logged instead.
    """
    try:
        return _apply(
            theme,
            scheme,
            themes_root=themes_root,
            live_root=live_root,
            dry_run=dry_run,
            force=force,
            copy=copy,
        )
    except PaletteError as error:
        logger.error("cannot apply the %s/%s theme: %s", theme, scheme, error)
        return []
    except Exception:  # noqa: BLE001 - a broken theme must not block the config
        logger.exception("could not apply the %s/%s theme; leaving it as it was", theme, scheme)
        return []


def _apply(
    theme: str,
    scheme: str,
    *,
    themes_root: Path,
    live_root: Path,
    dry_run: bool,
    force: bool,
    copy: bool,
) -> list[Path]:
    # Resolved so that the target of an existing symlink compares equal to it.
    themes_root = Path(themes_root).resolve()
    variant = themes_root / variant_key(theme, scheme)
    if force or _stale(variant, THEMES_DIR / f"theme_{theme}.json"):
        build_variant(theme, scheme, variant, dry_run=dry_run)

    written: list[Path] = []
    for relative, live in LIVE_LINKS:
        written.append(
            _link_or_copy(variant / relative, live_root / live, dry_run=dry_run, copy=copy)
        )
    # Qt picks its colour scheme by file name, so each variant keeps its own.
    qt_name = variant_label(theme, scheme)
    for directory in ("qt5ct", "qt6ct"):
        written.append(
            _link_or_copy(
                variant / directory / f"{qt_name}.conf",
                live_root / directory / "colors" / f"{qt_name}.conf",
                dry_run=dry_run,
                copy=copy,
            )
        )

    written += _prune_dangling(themes_root, live_root, dry_run=dry_run)
    written += _merge_live_settings(theme, scheme, live_root, dry_run=dry_run)

    if live_root == XDG_CONFIG_HOME:
        _ensure_gtk2_include(live_root / "gtk-2.0" / "gtkrc", live_root, dry_run=dry_run)
    return written


def _prune_dangling(themes_root: Path, live_root: Path, *, dry_run: bool) -> list[Path]:
    """Remove links of ours whose variant no longer exists.

    Deleting a palette would otherwise leave its Qt colour scheme behind, and a
    dangling symlink is worse than no file at all -- qt5ct will happily offer it.
    Only links pointing into our own themes tree or config directory are touched,
    so unrelated symlinks in these directories survive.  The config directory is
    included as well so that relocating the build tree cleans up after itself.
    """
    removed: list[Path] = []
    locations = [live for _, live in LIVE_LINKS]
    locations += ["qt5ct/colors", "qt6ct/colors"]

    for location in locations:
        path = live_root / location
        if path.is_symlink():
            candidates = [path]
        elif path.is_dir():
            candidates = sorted(path.iterdir())
        else:
            continue
        for candidate in candidates:
            if not candidate.is_symlink():
                continue
            target = Path(os.readlink(candidate))
            ours = target.is_relative_to(themes_root) or target.is_relative_to(CONFIG_DIR)
            if ours and not target.exists():
                if dry_run:
                    logger.info("[dry-run] would remove the stale link %s", candidate)
                else:
                    candidate.unlink()
                    logger.info("removed the stale link %s", candidate)
                removed.append(candidate)
    return removed


def _merge_live_settings(theme: str, scheme: str, live_root: Path, *, dry_run: bool) -> list[Path]:
    """Update the live files that keep our keys next to the user's own.

    ``settings.ini`` and the qt5ct/qt6ct configs cannot be symlinks without losing
    unrelated settings, so only our keys are merged in.  An existing
    ``gtk-theme-name`` is never overridden.
    """
    written: list[Path] = []
    for version in ("3.0", "4.0"):
        path = live_root / f"gtk-{version}" / "settings.ini"
        existing = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        values = {"gtk-application-prefer-dark-theme": "1" if scheme.startswith("dark") else "0"}
        if "gtk-theme-name" not in existing:
            # GTK 4 has no Adwaita-dark directory; it wants Adwaita plus the
            # prefer-dark flag instead.  A deliberate choice is left alone.
            values["gtk-theme-name"] = "Adwaita"
        written.append(_write(path, merge_ini(existing, values, "[Settings]"), dry_run=dry_run))

    qt_name = variant_label(theme, scheme)
    for directory in ("qt5ct", "qt6ct"):
        path = live_root / directory / f"{directory}.conf"
        if not path.exists():
            continue
        existing = path.read_text(encoding="utf-8", errors="replace")
        scheme_file = live_root / directory / "colors" / f"{qt_name}.conf"
        written.append(
            _write(
                path,
                merge_ini(existing, {"color_scheme_path": scheme_file}, "[Appearance]"),
                dry_run=dry_run,
            )
        )
    return written


def _next_steps(theme: str, scheme: str) -> str:
    return "\n".join(
        (
            "",
            f"Active variant: {variant_key(theme, scheme)}",
            "  GTK 3 apps look better on a base theme built from named colours:",
            "    nix profile install nixpkgs#adw-gtk3, then set",
            "    gtk-theme-name=adw-gtk3-dark in gtk-3.0/settings.ini",
            "  kitty: add `include theme.conf` to ~/.config/kitty/kitty.conf",
            "  Already-running apps keep their old colours until relaunched.",
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gtk_theme.py",
        description="Generate GTK 2/3/4, Qt and kitty themes from a Material 3 palette.",
    )
    parser.add_argument("--theme", default=THEME_NAME, help="active palette (default: %(default)s)")
    parser.add_argument("--scheme", default=THEME_SCHEME, help="active scheme (default: %(default)s)")
    parser.add_argument(
        "--build-all",
        action="store_true",
        help="build every palette x scheme into the themes tree",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="link the active variant into the live config root",
    )
    parser.add_argument(
        "--schemes",
        nargs="+",
        default=list(BUILD_SCHEMES),
        help="schemes to pre-build (default: %(default)s)",
    )
    parser.add_argument(
        "--themes-root",
        type=Path,
        default=GTK_THEMES_DIR,
        help="where variants are built (default: %(default)s)",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=XDG_CONFIG_HOME,
        help="live config root to apply into (default: %(default)s)",
    )
    parser.add_argument("--copy", action="store_true", help="copy instead of symlinking")
    parser.add_argument("--force", action="store_true", help="rebuild even when up to date")
    parser.add_argument("--dry-run", action="store_true", help="report what would happen, change nothing")
    parser.add_argument("--list-themes", action="store_true", help="list available palettes and exit")
    parser.add_argument("--quiet", action="store_true", help="only log problems")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(message)s",
        stream=sys.stderr,
    )

    if args.list_themes:
        print("\n".join(_available_themes()))
        return 0

    # With no explicit action, do the useful thing: refresh the whole tree and
    # make the active variant live.  config.py calls apply() directly, which is
    # the fast path: it only touches the active variant.
    explicit = args.build_all or args.apply
    written: list[Path] = []

    try:
        if args.build_all or not explicit:
            written += build_all(
                args.themes_root,
                tuple(args.schemes),
                dry_run=args.dry_run,
                force=args.force,
            )

        if args.apply or not explicit:
            written += apply(
                args.theme,
                args.scheme,
                themes_root=args.themes_root,
                live_root=args.output_root,
                dry_run=args.dry_run,
                force=args.force,
                copy=args.copy,
            )
    except PaletteError as error:
        logger.error("%s", error)
        return 1

    logger.info("%d file(s) in place for %s", len(written), variant_key(args.theme, args.scheme))
    if not args.quiet:
        print(_next_steps(args.theme, args.scheme))
    return 0


def _check_css(css: str, palette: Palette, template: str) -> None:
    """Report the two mistakes that make GTK silently drop most of a theme."""
    unknown = undefined_colors(css, named_colors(palette))
    if unknown:
        logger.warning("%s references undefined colours: %s", template, ", ".join(sorted(unknown)))
    for problem in nested_comments(css):
        logger.warning("%s would fail to parse: %s", template, problem)


if __name__ == "__main__":
    raise SystemExit(main())
