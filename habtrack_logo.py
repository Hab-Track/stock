"""
Animated Hab Track logo, recreated with Manim to match habtrack.gif.

MP4:          manim -qh habtrack_logo.py HabTrackLogo
Still image:  manim -qh -s habtrack_logo.py HabTrackLogoStill
GIF:          manim --format=png habtrack_logo.py HabTrackLogo
              ffmpeg -framerate 50 -i media/images/habtrack_logo/HabTrackLogo%04d.png \
                  -vf "split[s0][s1];[s0]palettegen=max_colors=64:stats_mode=full[p];[s1][p]paletteuse=dither=none" \
                  -loop 0 habtrack.gif
Transparent versions: see habtrack_alpha.py
"""

from __future__ import annotations

import numpy as np
from manim import (
    Circle,
    LineJointType,
    CapStyleType,
    Scene,
    ValueTracker,
    VGroup,
    VMobject,
    always_redraw,
    config,
    linear,
)

GIF_SIZE = 1332
FRAME_UNITS = 8.0
FPS = 50
BG_COLOR = "#1A1A1A"
FG_COLOR = "#FFFFFF"

STROKE_PX = 37.6
DOT_RADIUS_PX = 50.0

X_LEFT, X_MID_L, X_MID_R, X_RIGHT = 284.0, 536.1, 794.0, 1046.0
Y_TOP, Y_MID, Y_LOW, Y_BOT = 228.9, 539.4, 790.65, 1101.45

PATH_A = [
    (X_LEFT, 965.0),
    (X_LEFT, Y_TOP),
    (X_MID_L, Y_TOP),
    (X_MID_L, Y_MID),
    (X_MID_R, Y_MID),
    (X_MID_R, Y_TOP),
    (921.8, Y_TOP),
]
DOT_A_START = (283.0, 965.0)
DOT_A_END = (921.8, 229.0)

PATH_B = [
    (X_RIGHT, 362.4),
    (X_RIGHT, Y_BOT),
    (X_MID_R, Y_BOT),
    (X_MID_R, Y_LOW),
    (X_MID_L, Y_LOW),
    (X_MID_L, Y_BOT),
    (403.9, 1098.5),
]
DOT_B_START = (1046.0, 362.4)
DOT_B_END = (403.9, 1098.5)

HOLD_START = 0.25
RETRACT_TIME = 2.04
DOTS_PAUSE = 0.04
SHRINK_TIME = 0.24
EMPTY_HOLD = 0.46
GROW_TIME = 0.24
DOTS_PAUSE_2 = 0.04
REGROW_TIME = 2.04
LOOP_TIME = 5.80

DOT_SHRINK_POWER = 1.5

config.pixel_width = GIF_SIZE
config.pixel_height = GIF_SIZE
config.frame_width = FRAME_UNITS
config.frame_height = FRAME_UNITS
config.frame_rate = FPS
config.background_color = BG_COLOR

_PX_PER_UNIT = GIF_SIZE / FRAME_UNITS
_CENTER = GIF_SIZE / 2.0

# width_px = stroke_width * 0.01 * pixels_per_unit
STROKE_WIDTH = (STROKE_PX / _PX_PER_UNIT) / 0.01
DOT_RADIUS = DOT_RADIUS_PX / _PX_PER_UNIT

T_RETRACT_START = HOLD_START
T_RETRACT_END = T_RETRACT_START + RETRACT_TIME
T_SHRINK_START = T_RETRACT_END + DOTS_PAUSE
T_SHRINK_END = T_SHRINK_START + SHRINK_TIME
T_GROW_START = T_SHRINK_END + EMPTY_HOLD
T_GROW_END = T_GROW_START + GROW_TIME
T_REGROW_START = T_GROW_END + DOTS_PAUSE_2
T_REGROW_END = T_REGROW_START + REGROW_TIME
assert LOOP_TIME > T_REGROW_END, "timings exceed LOOP_TIME"


def ease_in_out_sine(u: float) -> float:
    u = float(np.clip(u, 0.0, 1.0))
    return 0.5 - 0.5 * np.cos(np.pi * u)


def _to_scene(point_px: tuple[float, float]) -> np.ndarray:
    x, y = point_px
    # +0.5 px: a GIF pixel index maps to the center of a Manim pixel
    return np.array(
        [
            (x + 0.5 - _CENTER) / _PX_PER_UNIT,
            (_CENTER - (y + 0.5)) / _PX_PER_UNIT,
            0.0,
        ]
    )


def _state(t: float) -> tuple[float, float]:
    """Return (path progress, dot scale) at time t.

    progress 0 = full stroke, 1 = stroke reduced to the start dot.
    """
    t = t % LOOP_TIME
    if t < T_RETRACT_START:
        return 0.0, 1.0
    if t < T_RETRACT_END:
        return ease_in_out_sine((t - T_RETRACT_START) / RETRACT_TIME), 1.0
    if t < T_SHRINK_START:
        return 1.0, 1.0
    if t < T_SHRINK_END:
        u = (t - T_SHRINK_START) / SHRINK_TIME
        return 1.0, 1.0 - u**DOT_SHRINK_POWER
    if t < T_GROW_START:
        return 1.0, 0.0
    if t < T_GROW_END:
        u = (t - T_GROW_START) / GROW_TIME
        return 1.0, 1.0 - (1.0 - u) ** DOT_SHRINK_POWER
    if t < T_REGROW_START:
        return 1.0, 1.0
    if t < T_REGROW_END:
        u = (t - T_REGROW_START) / REGROW_TIME
        return 1.0 - ease_in_out_sine(u), 1.0
    return 0.0, 1.0


def _prefix(points: list[np.ndarray], length: float) -> tuple[list[np.ndarray], np.ndarray]:
    out = [points[0]]
    remaining = length
    if remaining <= 1e-9:
        return out, points[0]
    for a, b in zip(points[:-1], points[1:]):
        seg = b - a
        seg_len = float(np.linalg.norm(seg))
        if seg_len <= 0:
            continue
        if remaining >= seg_len - 1e-9:
            out.append(b)
            remaining -= seg_len
        else:
            out.append(a + seg * (remaining / seg_len))
            break
    return out, out[-1]


def _path_length(points: list[np.ndarray]) -> float:
    return float(sum(np.linalg.norm(b - a) for a, b in zip(points[:-1], points[1:])))


def _make_stroke(points: list[np.ndarray]) -> VMobject:
    stroke = VMobject(
        stroke_color=FG_COLOR,
        stroke_width=STROKE_WIDTH,
        stroke_opacity=1.0,
        fill_opacity=0.0,
        joint_type=LineJointType.ROUND,
        cap_style=CapStyleType.ROUND,
    )
    stroke.set_points_as_corners(points)
    return stroke


def _make_dot(position: np.ndarray, radius: float) -> Circle:
    dot = Circle(radius=radius, stroke_width=0, fill_color=FG_COLOR, fill_opacity=1.0)
    dot.move_to(position)
    return dot


class _Track:
    def __init__(
        self,
        path_px: list[tuple[float, float]],
        dot_start_px: tuple[float, float],
        dot_end_px: tuple[float, float],
    ) -> None:
        self.line = [_to_scene(p) for p in path_px]
        self.start_dot = _to_scene(dot_start_px)
        self.end_dot = _to_scene(dot_end_px)
        self.length = _path_length(self.line)

    def objects(self, progress: float, dot_scale: float) -> list[VMobject]:
        objs: list[VMobject] = []
        remaining = (1.0 - progress) * self.length

        if remaining > 1e-6:
            pts, head = _prefix(self.line, remaining)
            if len(pts) >= 2:
                objs.append(_make_stroke(pts))
            head_pos = head
        else:
            head_pos = self.start_dot

        if dot_scale > 1e-3:
            radius = DOT_RADIUS * dot_scale
            objs.append(_make_dot(self.start_dot, radius))
            objs.append(_make_dot(head_pos, radius))
        return objs


TRACK_A = _Track(PATH_A, DOT_A_START, DOT_A_END)
TRACK_B = _Track(PATH_B, DOT_B_START, DOT_B_END)


def build_logo(t: float) -> VGroup:
    progress, dot_scale = _state(t)
    # The group must have no stroke/fill of its own: an empty VGroup would
    # otherwise draw a small dot at the origin.
    group = VGroup(stroke_width=0, stroke_opacity=0.0, fill_opacity=0.0)
    for track in (TRACK_A, TRACK_B):
        group.add(*track.objects(progress, dot_scale))
    return group


class HabTrackLogo(Scene):
    def construct(self) -> None:
        time = ValueTracker(0.0)
        logo = always_redraw(lambda: build_logo(time.get_value()))
        self.add(time, logo)
        self.play(
            time.animate.set_value(LOOP_TIME),
            run_time=LOOP_TIME,
            rate_func=linear,
        )


class HabTrackLogoStill(Scene):
    def construct(self) -> None:
        self.add(build_logo(0.0))
