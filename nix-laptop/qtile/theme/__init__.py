"""Everything theming-related for this qtile config.

The three directories here mirror the three stages of the theme pipeline:

``palettes/``
    Material Theme Builder exports, one JSON per palette.  These are the single
    source of truth for every colour on the desktop.

``templates/``
    Hand-editable GTK widget rules, copied verbatim into the generated
    stylesheets below a block of generated ``@define-color`` lines.

``build/``
    Desktop themes generated from the two above, one directory per
    palette/scheme combination.  Entirely regenerable -- nothing here should be
    edited by hand, and it is safe to delete.

``palette.py`` reads the active palette, and ``generator.py`` turns a palette into
the files in ``build/`` and links them into ``$XDG_CONFIG_HOME``.
"""
