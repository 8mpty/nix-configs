from libqtile.lazy import lazy

from custom.paths import CONFIG_DIR

FILE = CONFIG_DIR / "barsize.txt"
DEFAULT = 30
STEP = 2
MINIMUM = 24
MAXIMUM = 56


def get():
    try:
        return int(FILE.read_text())
    except (OSError, ValueError):
        return DEFAULT


def change(step):
    size = get()
    new_size = min(MAXIMUM, max(MINIMUM, size + step * STEP))
    if new_size == size:
        return False
    FILE.write_text(str(new_size))
    return True


@lazy.function
def resize_bar(qtile, step):
    if change(step): qtile.reload_config()
