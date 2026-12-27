import numpy as np
from manim import (
    CapStyleType,
    Circle,
    LineJointType,
    Scene,
    VGroup,
    VMobject,
    ValueTracker,
    always_redraw,
    config,
    linear,
)

CANVAS_PX = 1332
FRAME_UNITS = 8.0
PX_PER_UNIT = CANVAS_PX / FRAME_UNITS
CENTER_PX = CANVAS_PX / 2.0
FPS = 50

BG_COLOR = "#111111"
FG_COLOR = "#FFFFFF"

STROKE_PX = 37.6
DOT_RADIUS_PX = 50.0

ICON_STROKE_SCALE = 1.35

STROKE_WIDTH = (STROKE_PX / PX_PER_UNIT) / 0.01
DOT_RADIUS = DOT_RADIUS_PX / PX_PER_UNIT

X_LEFT, X_MID_LEFT, X_MID_RIGHT, X_RIGHT = 284.0, 536.1, 794.0, 1046.0
Y_TOP, Y_MIDDLE, Y_LOW, Y_BOTTOM = 228.9, 539.4, 790.65, 1101.45

TRACKS_PX = (
    (
        [
            (X_LEFT, 965.0),
            (X_LEFT, Y_TOP),
            (X_MID_LEFT, Y_TOP),
            (X_MID_LEFT, Y_MIDDLE),
            (X_MID_RIGHT, Y_MIDDLE),
            (X_MID_RIGHT, Y_TOP),
            (921.8, Y_TOP),
        ],
        (283.0, 965.0),
    ),
    (
        [
            (X_RIGHT, 362.4),
            (X_RIGHT, Y_BOTTOM),
            (X_MID_RIGHT, Y_BOTTOM),
            (X_MID_RIGHT, Y_LOW),
            (X_MID_LEFT, Y_LOW),
            (X_MID_LEFT, Y_BOTTOM),
            (403.9, 1098.5),
        ],
        (1046.0, 362.4),
    ),
)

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

config.pixel_width = CANVAS_PX
config.pixel_height = CANVAS_PX
config.frame_width = FRAME_UNITS
config.frame_height = FRAME_UNITS
config.frame_rate = FPS
config.background_color = BG_COLOR


def _to_scene(point_px, cx, cy, zoom):
    x, y = point_px
    # +0.5 px: a GIF pixel index maps to the center of a Manim pixel
    return np.array(
        [
            (x + 0.5 - cx) * zoom / PX_PER_UNIT,
            (cy - (y + 0.5)) * zoom / PX_PER_UNIT,
            0.0,
        ]
    )


def _animation_state(t):
    retract_start = HOLD_START
    retract_end = retract_start + RETRACT_TIME
    shrink_start = retract_end + DOTS_PAUSE
    shrink_end = shrink_start + SHRINK_TIME
    grow_start = shrink_end + EMPTY_HOLD
    grow_end = grow_start + GROW_TIME
    regrow_start = grow_end + DOTS_PAUSE_2
    regrow_end = regrow_start + REGROW_TIME
    assert LOOP_TIME > regrow_end, "timings exceed LOOP_TIME"

    t = t % LOOP_TIME
    if t < retract_start:
        return 0.0, 1.0
    if t < retract_end:
        u = float(np.clip((t - retract_start) / RETRACT_TIME, 0.0, 1.0))
        return 0.5 - 0.5 * np.cos(np.pi * u), 1.0
    if t < shrink_start:
        return 1.0, 1.0
    if t < shrink_end:
        u = (t - shrink_start) / SHRINK_TIME
        return 1.0, 1.0 - u**DOT_SHRINK_POWER
    if t < grow_start:
        return 1.0, 0.0
    if t < grow_end:
        u = (t - grow_start) / GROW_TIME
        return 1.0, 1.0 - (1.0 - u) ** DOT_SHRINK_POWER
    if t < regrow_start:
        return 1.0, 1.0
    if t < regrow_end:
        u = float(np.clip((t - regrow_start) / REGROW_TIME, 0.0, 1.0))
        return 1.0 - (0.5 - 0.5 * np.cos(np.pi * u)), 1.0
    return 0.0, 1.0


def _stroke_prefix(points, length):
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


def build_logo(t, cx=CENTER_PX, cy=CENTER_PX, zoom=1.0, stroke_scale=1.0):
    progress, dot_shrink = _animation_state(t)
    # An empty VGroup with its own style would draw a dot at the origin.
    group = VGroup(stroke_width=0, stroke_opacity=0.0, fill_opacity=0.0)
    for path_px, start_px in TRACKS_PX:
        line = [_to_scene(point, cx, cy, zoom) for point in path_px]
        start = _to_scene(start_px, cx, cy, zoom)
        length = float(sum(np.linalg.norm(b - a) for a, b in zip(line[:-1], line[1:])))
        remaining = (1.0 - progress) * length
        if remaining > 1e-6:
            points, head = _stroke_prefix(line, remaining)
            if len(points) >= 2:
                stroke = VMobject(
                    stroke_color=FG_COLOR,
                    stroke_width=STROKE_WIDTH * zoom * stroke_scale,
                    stroke_opacity=1.0,
                    fill_opacity=0.0,
                    joint_type=LineJointType.ROUND,
                    cap_style=CapStyleType.ROUND,
                )
                stroke.set_points_as_corners(points)
                group.add(stroke)
        else:
            head = start
        if dot_shrink > 1e-3:
            radius = DOT_RADIUS * zoom * dot_shrink
            for position in (start, head):
                dot = Circle(
                    radius=radius, stroke_width=0, fill_color=FG_COLOR, fill_opacity=1.0
                )
                dot.move_to(position)
                group.add(dot)
    return group


class _LogoScene(Scene):
    def __init__(self, **options):
        super().__init__()
        self.options = options

    def logo(self, t):
        return build_logo(t, **self.options)


class HabTrackLogo(_LogoScene):
    def construct(self):
        time = ValueTracker(0.0)
        h_logo = always_redraw(lambda: self.logo(time.get_value()))
        self.add(time, h_logo)
        self.play(
            time.animate.set_value(LOOP_TIME),
            run_time=LOOP_TIME,
            rate_func=linear,
        )


class HabTrackLogoStill(_LogoScene):
    def construct(self):
        self.add(self.logo(0.0))
