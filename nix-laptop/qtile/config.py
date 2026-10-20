import re, os, subprocess
from collections.abc import Callable
from libqtile import bar, layout, widget, hook
from libqtile.config import Group, Key, Match, Output, Rule, Screen
from libqtile.lazy import lazy
from qtile_extras import widget as qwidget

from theme.palette import THEME, THEME_NAME, THEME_SCHEME
import custom.wdg_fix as wdg_fix
import custom.barsize as barsize
from theme.generator import apply as apply_theme
from custom.keybinds import audio_widget, build_keys, build_mouse, widget_callbacks
from custom.clock import Clock

wdg_fix.align_widgets()

apply_theme(THEME_NAME, THEME_SCHEME)

mod = "mod4"

GAP = 8
BAR_SIZE = barsize.get()
SCALE = BAR_SIZE / 30

@hook.subscribe.startup_once
def autostart():
    script = os.path.expanduser('~/.config/qtile/autostart.sh')
    subprocess.call(script)

def scaled(px):
    return round(px * SCALE)

keys = build_keys()

groups = [Group(i) for i in "123456789"]

for i in groups:
    keys.extend(
        [
            Key([mod], i.name, lazy.group[i.name].toscreen(), desc=f"Switch to group {i.name}"),
            Key([mod, "shift"], i.name, lazy.window.togroup(i.name, switch_group=False), desc=f"Switch to & move focused window to group {i.name}"),
        ]
    )

layouts = [
    layout.Max(
        border_focus=THEME["accent"],
        border_normal=THEME["outline"],
        border_width=2,
        margin=GAP,
    ),
    layout.Columns(
        border_focus=THEME["accent"],
        border_normal=THEME["outline"],
        border_focus_stack=[THEME["accent"], THEME["accent_soft"]],
        border_normal_stack=THEME["outline"],
        border_width=2,
        margin=GAP,
    ),
]

widget_defaults = dict(
    font="JetBrainsMonoFont",
    fontsize=scaled(12),
    padding=scaled(3),
    background=THEME["bar"],
    foreground=THEME["text"],
)
extension_defaults = widget_defaults.copy()

# logo = os.path.join(os.path.dirname(libqtile.resources.__file__), "logo.png")
screens = [
    Screen(
        top=bar.Bar(
            [
                widget.Sep(linewidth=0, padding=scaled(4)),
                widget.GroupBox(
                    active=THEME["text"],
                    inactive=THEME["inactive"],
                    highlight_method="block",
                    block_highlight_text_color=THEME["on_accent"],
                    this_current_screen_border=THEME["accent"],
                    this_screen_border=THEME["accent_container"],
                    other_current_screen_border=THEME["accent_container"],
                    other_screen_border=THEME["raised"],
                    urgent_alert_method="text",
                    urgent_text=THEME["urgent"],
                    rounded=True,
                    borderwidth=scaled(2),
                    padding_x=scaled(5),
                    padding_y=scaled(2),
                    margin_x=scaled(2),
                    margin_y=scaled(5),
                    hide_unused=True,
                ),
                widget.Sep(linewidth=0, padding=scaled(4)),
                widget.CurrentLayout(foreground=THEME["muted"]),
                widget.Sep(linewidth=0, padding=scaled(4)),
                widget.Prompt(foreground=THEME["text"], background=THEME["raised"]),
                # widget.WindowName(foreground=THEME["text"]),
                widget.TaskList(
                    foreground=THEME["text"],
                    border=THEME["outline"],
                    urgent_border=THEME["urgent"],
                    borderwidth=scaled(2),
                    icon_size=0,
                    title_width_method="uniform",
                    highlight_method="block",
                    txt_minimized="|",
                    txt_floating="~"
                ),
                widget.Chord(
                    chords_colors={
                        "launch": (THEME["accent"], THEME["on_accent"]),
                    },
                    name_transform=lambda name: name.upper(),
                ),
                widget.TextBox(text="|"),
                widget.Systray(icon_size=scaled(14)),
                widget.Sep(linewidth=0, padding=scaled(4)),
                widget.TextBox(text="|"),
                widget.Sep(linewidth=0, padding=scaled(4)),
                audio_widget,
                widget.Sep(linewidth=0, padding=scaled(4)),
                qwidget.UPowerWidget(),
                widget.Sep(linewidth=0, padding=scaled(4)),
                Clock(
                    format="%H:%M:%S",
                    alt_format="%d/%m/%Y | %a | %H:%M:%S",
                    foreground=THEME["accent"],
                ),
                widget.TextBox(
                    name="power_btn",
                    text="Power",
                    foreground=THEME["urgent"],
                    mouse_callbacks=widget_callbacks("power_btn"),
                ),
                widget.Sep(linewidth=0, padding=scaled(4)),
            ],
            BAR_SIZE,
            background=THEME["bar"],
            foreground=THEME["text"],
            # Float the bar as an island: margins are transparent, the rest of
            # the screen shows the root window background.
            margin=[GAP, GAP, 0, GAP],
        ),
        background="#00000000",
        # wallpaper=logo,21
        # wallpaper='~/Downloads/wall.jpg',
        wallpaper_mode="fill",
        # x11_drag_polling_rate = 60,
    ),
]

# Instead of screens, you can define a function here to specify which Screen
# should correspond to which Output.
fake_screens: list[Screen] | None = None

# Instead of screens or fake screens, you can define a function here that
# returns a list of Screen objects based on the list of Outputs; that way you
# can decide based on e.g. the number of screens, or which ports are plugged
# in exactly what do render in each bar for each screen.
generate_screens: Callable[[list[Output]], list[Screen]] | None = None

mouse = build_mouse()

dgroups_key_binder = None

APP_GROUPS = {
    "2": ["waterfox", "zen", "firefox-esr", "firefox"],
    "5": ["thunar", "nautilus"],
}

dgroups_app_rules = []
for group, apps in APP_GROUPS.items():
    wm_class = re.compile("^({})$".format("|".join(apps)), re.IGNORECASE)
    dgroups_app_rules.append(Rule(Match(wm_class=wm_class), group=group))  # type: ignore[arg-type]

follow_mouse_focus = True
bring_front_click = False
floats_kept_above = True
cursor_warp = False
floating_layout = layout.Floating(
    border_focus=THEME["accent"],
    border_normal=THEME["outline"],
    border_width=2,
    float_rules=[
        # Run the utility of `xprop` to see the wm class and name of an X client.
        *layout.Floating.default_float_rules,
        Match(wm_class="confirmreset"),  # gitk
        Match(wm_class="makebranch"),  # gitk
        Match(wm_class="maketag"),  # gitk
        Match(wm_class="ssh-askpass"),  # ssh-askpass
        Match(title="branchdialog"),  # gitk
        Match(title="pinentry"),  # GPG key password entry
        Match(wm_class="pavucontrol"),
        Match(wm_class=".blueman-manager-wrapped"),

    ]
)
auto_fullscreen = True
focus_on_window_activation = "smart"
focus_previous_on_window_remove = False
reconfigure_screens = True

# How long (in seconds) to wait after a screen change event before firing the
# screen_change hook, coalescing bursts of events into a single one.
screen_change_debounce_timeout = 1

# If things like steam games want to auto-minimize themselves when losing
# focus, should we respect this or not?
auto_minimize = True

wl_input_rules = None

wl_xcursor_theme = None
wl_xcursor_size = 24

idle_timers = []  # type: list
idle_inhibitors = []  # type: list

wmname = "LG3D"
