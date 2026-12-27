"""
Transparent version of the Hab Track logo (white on transparent).
The white background color gives clean white alpha edges (the -t flag keeps
the alpha at 0).

PNG:          manim -qh -s -t habtrack_alpha.py HabTrackLogoAlphaStill
PNG frames:   manim --format=png -t habtrack_alpha.py HabTrackLogoAlpha
Transparent GIF:
    ffmpeg -framerate 50 -i media/images/habtrack_alpha/HabTrackLogoAlpha%04d.png \
        -vf "split[s0][s1];[s0]palettegen=reserve_transparent=1:max_colors=64:stats_mode=full[p];[s1][p]paletteuse=dither=none:alpha_threshold=128" \
        -loop 0 habtrack_transparent.gif
"""

from manim import config

import habtrack_logo as logo

config.background_color = "#FFFFFF"


class HabTrackLogoAlpha(logo.HabTrackLogo):
    pass


class HabTrackLogoAlphaStill(logo.HabTrackLogoStill):
    pass
