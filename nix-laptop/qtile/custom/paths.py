"""Where this config keeps its files.

``config.py`` and the data files it reads (``keybinds.json``, ``barsize.txt``)
live in the config root.  Qtile plumbing lives in ``custom/``, and everything
theming-related lives in ``theme/``: the palette exports, the hand-editable
widget templates, and the desktop themes generated from them.

Anything that needs a path resolves it from here, so the modules can be moved
around without editing paths in every file.

``XDG_CONFIG_HOME`` is where *other* programs look for their config, which is
where ``theme/generator.py`` links the desktop themes it generates.
"""

import os
from pathlib import Path

CUSTOM_DIR = Path(__file__).resolve().parent
CONFIG_DIR = CUSTOM_DIR.parent
THEME_DIR = CONFIG_DIR / "theme"

# Material Theme Builder exports, one per palette.
THEMES_DIR = THEME_DIR / "palettes"
# Hand-editable widget rules, copied verbatim below the generated colours.
TEMPLATES_DIR = THEME_DIR / "templates"
# Pre-built desktop themes, one directory per palette/scheme combination.  These
# are linked into place by theme/generator.py rather than edited by hand, so the
# whole directory is regenerable.
GTK_THEMES_DIR = THEME_DIR / "build"

HOME = Path.home()
XDG_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")