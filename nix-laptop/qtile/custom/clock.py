"""Clock widget that toggles between time-only and time + date on left click.

``widget.Clock`` shows just the time; a left click reveals the date as well,
another click hides it again.  The class keeps the name ``Clock`` so the widget
is still ``clock`` on the command interface (``widget['clock']``), and the toggle
is also exposed as the ``toggle_format`` command, so a key can drive it:

    lazy.widget["clock"].toggle_format()
"""

from libqtile import widget
from libqtile.command.base import expose_command

TIME_FORMAT = "%H:%M:%S"
DATE_FORMAT = "%d/%m/%Y | %a | %H:%M:%S"

class Clock(widget.Clock):
    """``widget.Clock`` whose format is swapped by a left click."""

    defaults = [
        ("format", TIME_FORMAT, "Format shown normally; a left click swaps it with 'alt_format'."),
        ("alt_format", DATE_FORMAT, "Format shown while toggled; a left click swaps back."),
    ]  # type: list[tuple[str, object, str]]

    def __init__(self, **config):
        super().__init__(**config)
        self.add_defaults(Clock.defaults)
        self._plain_format = self.format
        self._showing_alt = False
        self.add_callbacks({"Button1": self.toggle_format})

    @expose_command
    def toggle_format(self):
        """Swap between the plain format and ``alt_format``."""
        self._showing_alt = not self._showing_alt
        self.format = self.alt_format if self._showing_alt else self._plain_format
        self.tick()
