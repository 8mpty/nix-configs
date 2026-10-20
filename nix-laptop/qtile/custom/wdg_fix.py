from libqtile import bar, widget
from libqtile.widget import base

# Bumped whenever a patch below changes, so an edited module is re-applied on the
# next `reload_config()` instead of being skipped as "already patched".
_PATCH_VERSION = 1


def _patch(owner, name: str, build) -> None:
    """Replace ``owner.<name>`` with ``build(stock)``, safely across reloads.

    qtile re-imports the config module *and* this one on every
    ``reload_config()``.  A patch must therefore know the method it replaced,
    otherwise the next generation wraps its own wrapper and the delegation
    recurses until the interpreter gives up.  The replacement records both the
    method it replaced (``_baralign_original``) and the version it came from
    (``_baralign_version``), so an up-to-date patch is left alone and an
    out-of-date one is unwrapped before it is replaced.
    """
    installed = getattr(owner, name)
    if getattr(installed, "_baralign_version", None) == _PATCH_VERSION:
        return

    stock = getattr(installed, "_baralign_original", installed)
    replacement = build(stock)
    setattr(replacement, "_baralign_version", _PATCH_VERSION)
    setattr(replacement, "_baralign_original", stock)
    setattr(owner, name, replacement)


def _text_draw_patch(stock):
    """Build ``_TextBox.draw`` without libqtile's 1px downward nudge.

    libqtile draws at ``(bar.size - line_height) / 2 + 1``, which leaves the
    glyph ink 1px below centre; the GroupBox/TaskList badges have no such nudge,
    so plain text looked lower than the badges.  Only the common case (horizontal
    bar, no scrolling) is re-implemented, anything else goes back to libqtile.
    """

    def draw(self) -> None:
        if self._should_scroll or not (self.bar.horizontal or self.rotate):
            stock(self)
            return
        if not self.can_draw():
            return

        self.drawer.clear(self.background or self.bar.background)
        self.drawer.ctx.save()
        self.rotate_drawer()

        x = self.padding if self.length_type != bar.STATIC else 0
        y = (self.bar.size - self.layout.height) / 2  # libqtile adds "+ 1" here

        self.layout.draw(x - self._scroll_offset, y)
        self.drawer.ctx.restore()

        self.draw_at_default_position()

    return draw


def align_text_widgets() -> None:
    """Centre the ink of every ``_TextBox`` based widget.

    Without this, ``Clock``/``TextBox``/``CurrentLayout``/``Prompt``/
    ``GenPollText`` text sits 1px lower than the GroupBox and TaskList badges.
    """
    _patch(base._TextBox, "draw", _text_draw_patch)


def _task_box_patch(stock):
    """Build ``TaskList.drawbox`` that centres the box it is about to draw.

    libqtile pins each box to ``margin_y``, an absolute offset from the top of
    the bar, which only lines up with the GroupBox badges at one particular bar
    size.  libqtile sets the text layout up inside ``drawbox``, so do the same
    here to measure the box height, then centre it with the GroupBox rule:
    ``(bar.size - framed.height) / 2``, where the framed height is the line
    height plus the padding above and below.
    """

    def drawbox(
        self,
        offset,
        text,
        bordercolor,
        textcolor,
        width=None,
        rounded=False,
        block=False,
        icon=None,
    ):
        if self.bar.horizontal:
            self.drawtext(text, textcolor, width)
            self.margin_y = (self.bar.size - (self.layout.height + self.padding_top * 2)) / 2

        stock(
            self,
            offset,
            text,
            bordercolor,
            textcolor,
            width=width,
            rounded=rounded,
            block=block,
            icon=icon,
        )

    return drawbox


def align_task_boxes() -> None:
    """Centre TaskList task boxes instead of pinning them to ``margin_y``."""
    _patch(widget.TaskList, "drawbox", _task_box_patch)


def align_widgets() -> None:
    """Apply every alignment fix in this module (see the module docstring)."""
    align_text_widgets()
    align_task_boxes()