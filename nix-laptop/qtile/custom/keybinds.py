import json, os, subprocess
from libqtile import widget
from libqtile.config import Click, Drag, Key
from libqtile.lazy import lazy
from custom.paths import CONFIG_DIR
from theme.palette import THEME

from custom.barsize import resize_bar

KEYBINDS = json.loads((CONFIG_DIR / "keybinds.json").read_text())

MODIFIERS = KEYBINDS["meta"]["modifiers"]

KEY_NAMES = {}
for group in KEYBINDS["meta"]["keys"].values():
    KEY_NAMES.update(group)

WIDGET_CALLBACKS = {entry["widget"]: entry["callbacks"] for entry in KEYBINDS["widget_mouse_callbacks"]}


def action(command):
    namespace = {"lazy": lazy, "os": os, "pamixer": pamixer, "resize_bar": resize_bar}
    return eval(command, {"__builtins__": {}}, namespace)


def widget_callbacks(name):
    return {button: action(cb["command"]) for button, cb in WIDGET_CALLBACKS.get(name, {}).items()}


def parse_binding(binding):
    keys = binding["keys"]
    key = keys[-1]
    modifiers = [MODIFIERS[m] for m in keys[:-1]]
    return modifiers, KEY_NAMES.get(key.lower(), key)


def build_keys():
    keys = []
    for section in KEYBINDS["keyboard"].values():
        for binding in section:
            modifiers, key = parse_binding(binding)
            keys.append(Key(modifiers, key, action(binding["command"]), desc=binding["description"]))
    return keys


def build_mouse():
    mouse = []
    for binding in KEYBINDS["mouse"]:
        modifiers = [MODIFIERS[m] for m in binding["modifiers"]]
        if binding["type"] == "drag":
            mouse.append(
                Drag(
                    modifiers,
                    binding["button"],
                    action(binding["command"]),
                    start=action(binding["start"]),
                )
            )
        else:
            mouse.append(Click(modifiers, binding["button"], action(binding["command"])))
    return mouse


def audio_text(*args):
    try:
        muted, volume = subprocess.check_output(
            ["pamixer", *args, "--get-volume", "--get-mute"], text=True
        ).split()
    except (OSError, subprocess.CalledProcessError, ValueError):
        return "Audio --"
    return f"{'Muted' if muted == 'true' else 'Vol:'} {volume}%"


@lazy.function
def pamixer(qtile, *args):
    audio_widget.update(audio_text(*args))


audio_widget = widget.GenPollText(
    name="audio_widget",
    func=audio_text,
    update_interval=1,
    foreground=THEME["text"],
    mouse_callbacks=widget_callbacks("audio_widget"),
)
