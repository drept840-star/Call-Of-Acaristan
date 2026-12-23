"""Shared kit for the vertical Shorts. Every episode imports this and nothing from outputs/.

    python -m tools.shorts_kit <episode> stills            one still per shot
    python -m tools.shorts_kit <episode> rough             small moving cut with the real voice
    python -m tools.shorts_kit <episode> check             the automatic checks alone
    python -m tools.shorts_kit <episode> approve stills "what the creator said"
    python -m tools.shorts_kit <episode> final             full render and upload package

Modules: gfx (renderer, camera looks, shapes), cast (characters, faces, poses),
sets (props and places), captions, sound, checks, short (episode format, CLI).
An episode is one file in episodes/ that builds a `short.Short` called SHORT.
"""
