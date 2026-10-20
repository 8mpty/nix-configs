#!/usr/bin/env python3
"""Themed rofi cheat-sheet for the qtile keybindings.

Reads ~/.config/qtile/keybinds.json and renders every keyboard shortcut, mouse
binding and bar-widget click as a searchable rofi menu.  It launches rofi
through rofi.sh (when present) so the menu picks up the same GTK-derived colours
as the rest of the rofi setup.

    keybinds-menu.py           # show the menu
    keybinds-menu.py --print   # dump the rendered text instead (for debugging)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

XDG_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
KEYBINDS_FILE = XDG_CONFIG_HOME / "qtile" / "keybinds.json"
LAUNCHER = XDG_CONFIG_HOME / "rofi" / "rofi.sh"

# Modifier tokens -> how they are shown in the cheat-sheet.
MODIFIER_NAMES = {
    "win": "Super",
    "mod4": "Super",
    "alt": "Alt",
    "mod1": "Alt",
    "shift": "Shift",
    "control": "Ctrl",
    "ctrl": "Ctrl",
}

# Key tokens (qtile friendly names / keysym names) -> pretty label.
# Keys in the JSON are matched case-insensitively.
KEY_NAMES = {
    "return": "Enter",
    "enter": "Enter",
    "space": "Space",
    "tab": "Tab",
    "slash": "/",
    "minus": "-",
    "-": "-",
    "equal": "=",
    "=": "=",
    "escape": "Esc",
    "backspace": "Bksp",
    "delete": "Del",
    "home": "Home",
    "num_lock": "Num Lock",
    "caps_lock": "Caps Lock",
    "left_arrow": "\u2190",
    "right_arrow": "\u2192",
    "up_arrow": "\u2191",
    "down_arrow": "\u2193",
    "left": "\u2190",
    "right": "\u2192",
    "up": "\u2191",
    "down": "\u2193",
    "xf86audioraisevolume": "Vol +",
    "xf86audiolowervolume": "Vol \u2212",
    "xf86audiomute": "Mute",
    "xf86audioplay": "Play",
    "xf86audiostop": "Stop",
    "xf86audionext": "Next",
    "xf86audioprev": "Prev",
    "xf86monbrightnessup": "Bright +",
    "xf86monbrightnessdown": "Bright \u2212",
    "xf86kbdlightonoff": "Kbd Light",
    "xf86kbdbrightnessup": "Kbd +",
    "xf86kbdbrightnessdown": "Kbd \u2212",
}

BUTTON_NAMES = {
    "Button1": "Left click",
    "Button2": "Middle click",
    "Button3": "Right click",
    "Button4": "Scroll up",
    "Button5": "Scroll down",
}


def pretty_key(token: str) -> str:
    known = KEY_NAMES.get(token.lower())
    if known:
        return known
    # Single characters read better upper-cased, like keycaps.
    if len(token) == 1:
        return token.upper()
    return token


def pretty_combo(keys: list[str]) -> str:
    return "+".join(MODIFIER_NAMES.get(k.lower(), pretty_key(k)) for k in keys)


def title(name: str) -> str:
    return name.replace("_", " ").title()


def build_blocks(data: dict) -> list[tuple[str, list[tuple[str, str]]]]:
    """Return [(section title, [(key combo, description), ...]), ...]."""
    blocks: list[tuple[str, list[tuple[str, str]]]] = []

    for name, items in (data.get("keyboard") or {}).items():
        rows = [
            (pretty_combo(item.get("keys", [])), item.get("description", ""))
            for item in items
        ]
        blocks.append((title(name), rows))

    mouse = data.get("mouse") or []
    if mouse:
        rows = []
        for bind in mouse:
            mods = [MODIFIER_NAMES.get(m.lower(), m) for m in bind.get("modifiers", [])]
            button = BUTTON_NAMES.get(bind.get("button", ""), bind.get("button", ""))
            rows.append(("+".join(mods + [button]), bind.get("description", "")))
        blocks.append(("Mouse", rows))

    widgets = data.get("widget_mouse_callbacks") or []
    if widgets:
        rows = []
        for entry in widgets:
            widget = entry.get("widget", "").replace("_", " ")
            for button, callback in (entry.get("callbacks") or {}).items():
                combo = BUTTON_NAMES.get(button, button)
                rows.append((combo, f"{widget}: {callback.get('description', '')}"))
        blocks.append(("Bar widget clicks", rows))

    return blocks


def render(blocks: list[tuple[str, list[tuple[str, str]]]]) -> list[str]:
    combo_width = max(
        (len(combo) for _, rows in blocks for combo, _ in rows), default=0
    )
    lines: list[str] = []
    for section, rows in blocks:
        widest = max((len(desc) for _, desc in rows), default=0)
        full = combo_width + 3 + widest
        header = f"\u2500\u2500 {section} "
        lines.append(header + "\u2500" * max(0, full - len(header)))
        for combo, desc in rows:
            lines.append(f"{combo:<{combo_width}}   {desc}")
    return lines


def main(argv: list[str]) -> int:
    try:
        data = json.loads(KEYBINDS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"keybinds-menu: cannot read {KEYBINDS_FILE}: {error}", file=sys.stderr)
        return 1

    lines = render(build_blocks(data))
    if not lines:
        print("keybinds-menu: no keybindings found", file=sys.stderr)
        return 1

    text = "\n".join(lines)

    if "--print" in argv:
        print(text)
        return 0

    longest = max(len(line) for line in lines)
    width = max(520, min(980, int(longest * 8.2) + 120))
    visible = max(8, min(len(lines), 22))

    theme_override = (
        'entry { placeholder: "Search keybinds"; } '
        f"window {{ width: {width}px; }} "
        f"listview {{ lines: {visible}; }} "
        "element-text { vertical-align: 0.5; }"
    )

    launcher = str(LAUNCHER) if LAUNCHER.is_file() else "rofi"
    command = [
        launcher,
        "-dmenu",
        "-i",
        "-no-custom",
        "-p",
        "Keybinds",
        "-theme-str",
        theme_override,
    ]

    try:
        subprocess.run(command, input=text, text=True, check=False)
    except FileNotFoundError:
        print("keybinds-menu: rofi not found", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
