import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from manim import tempconfig
from PIL import Image

import habtrack_logo as logo

DEFAULT_MARGIN_PX = 0
ICON_SIZES = ((16, 16), (32, 32), (48, 48), (64, 64), (100, 105))
ICON_HEIGHT_FRACTION = 96 / 105


class Builder:
    def __init__(self, outdir: Path, margin: int) -> None:
        self.outdir = outdir.resolve()
        self.outdir.mkdir(parents=True, exist_ok=True)
        self.margin = margin
        self.tmp = Path(tempfile.mkdtemp(prefix="habtrack_"))
        self.renders: dict[tuple, Path] = {}

    def close(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def render(
        self, animated: bool, transparent: bool, width: int, height: int, **options
    ) -> Path:
        key = (animated, transparent, width, height, tuple(sorted(options.items())))
        if key in self.renders:
            return self.renders[key]

        workdir = self.tmp / f"render_{len(self.renders)}"
        media = workdir / "media"
        source = workdir / "scene.py"
        scene = logo.HabTrackLogo if animated else logo.HabTrackLogoStill
        settings = {
            "media_dir": str(media),
            "input_file": str(source),
            "pixel_width": width,
            "pixel_height": height,
            "frame_width": width / logo.PX_PER_UNIT,
            "frame_height": height / logo.PX_PER_UNIT,
            "frame_rate": logo.FPS,
            "background_color": "#FFFFFF" if transparent else logo.BG_COLOR,
            "transparent": transparent,
            "format": "png",
            "save_last_frame": not animated,
            "progress_bar": "none",
            "verbosity": "ERROR",
        }
        with tempconfig(settings):
            scene(**options).render()

        files = sorted((media / "images" / source.stem).glob(f"{scene.__name__}*.png"))
        if not files:
            raise SystemExit(f"Manim wrote no output for {scene.__name__}")
        result = files[0].parent if animated else files[0]
        self.renders[key] = result
        return result

    def content_box(self) -> tuple[int, int, int, int]:
        still = self.render(False, True, logo.CANVAS_PX, logo.CANVAS_PX)
        box = Image.open(still).convert("RGBA").getchannel("A").getbbox()
        if box is None:
            raise SystemExit("Empty logo render")
        return box

    def render_logo(self, animated: bool, transparent: bool, centered: bool) -> Path:
        if not centered:
            return self.render(animated, transparent, logo.CANVAS_PX, logo.CANVAS_PX)
        left, top, right, bottom = self.content_box()
        side = max(right - left, bottom - top) + 2 * self.margin
        return self.render(
            animated,
            transparent,
            side,
            side,
            cx=(left + right) / 2,
            cy=(top + bottom) / 2,
        )

    def output(self, ext: str, centered: bool = False, transparent: bool = False) -> Path:
        name = "habtrack"
        if centered:
            name += "_centered"
        if transparent:
            name += "_transparent"
        return self.outdir / f"{name}.{ext}"

    def png(self, transparent: bool, centered: bool) -> Path:
        still = self.render_logo(False, transparent, centered)
        mode = "RGBA" if transparent else "RGB"
        image = Image.open(still).convert(mode)
        out = self.output("png", centered, transparent)
        image.save(out, optimize=True)
        print(f"PNG  {out}  {image.size[0]}x{image.size[1]}")
        return out

    def gif(self, transparent: bool, centered: bool) -> Path:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise SystemExit("ffmpeg was not found in PATH")
        frames = self.render_logo(True, False, centered)
        palette = (
            f"palettegen={'reserve_transparent=1:' if transparent else ''}"
            "max_colors=64:stats_mode=full"
        )
        filters = f"split[s0][s1];[s0]{palette}[p];[s1][p]paletteuse=dither=none"
        if transparent:
            filters = f"colorkey=0x{logo.BG_COLOR.lstrip('#')}:0.01:0.0,{filters}"
        out = self.output("gif", centered, transparent)
        cmd = [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-framerate",
            str(logo.FPS),
            "-i",
            str(frames / f"{logo.HabTrackLogo.__name__}%04d.png"),
            "-vf",
            filters,
            "-loop",
            "0",
            str(out),
        ]
        result = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        if result.returncode != 0:
            print(result.stdout[-4000:])
            raise SystemExit(f"ffmpeg failed with code {result.returncode}")
        size = Image.open(out).size
        print(f"GIF  {out}  {size[0]}x{size[1]}")
        return out

    def icon(self, transparent: bool) -> Path:
        left, top, right, bottom = self.content_box()
        ref_w, ref_h = right - left, bottom - top
        mode = "RGBA" if transparent else "RGB"
        images = []
        for width, height in reversed(ICON_SIZES):
            glyph_h = max(1, round(height * ICON_HEIGHT_FRACTION))
            zoom = glyph_h / ref_h
            left_px = round((width - ref_w * zoom) / 2)
            top_px = (height - glyph_h) // 2
            still = self.render(
                False,
                transparent,
                width,
                height,
                cx=left + (width / 2 - left_px) / zoom,
                cy=top + (height / 2 - top_px) / zoom,
                zoom=zoom,
                stroke_scale=logo.ICON_STROKE_SCALE,
            )
            images.append(Image.open(still).convert(mode))
        out = self.output("ico", transparent=transparent)
        images[0].save(out, format="ICO", sizes=ICON_SIZES, append_images=images[1:])
        sizes = ", ".join(f"{w}x{h}" for w, h in ICON_SIZES)
        print(f"ICO  {out}  [{sizes}]")
        return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the Hab Track logo, GIF and icon files."
    )
    parser.add_argument("--png", action="store_true", help="static PNG")
    parser.add_argument("--gif", action="store_true", help="animated GIF (50 fps)")
    parser.add_argument("--ico", action="store_true", help="icon .ico")
    parser.add_argument(
        "--centered", action="store_true", help="crop the logo tight and centered (square)"
    )
    parser.add_argument("--no-bg", action="store_true", help="transparent background")
    parser.add_argument("--all", action="store_true", help="build every asset")
    parser.add_argument(
        "--margin",
        type=int,
        default=DEFAULT_MARGIN_PX,
        help=f"margin in px around the H for --centered (default {DEFAULT_MARGIN_PX})",
    )
    parser.add_argument(
        "--outdir", default=".", help="output folder (default: current folder)"
    )
    args = parser.parse_args()

    if not (args.png or args.gif or args.ico or args.all):
        parser.print_help()
        return
    if args.margin < 0:
        parser.error("--margin must be 0 or more")

    builder = Builder(Path(args.outdir), args.margin)
    try:
        if args.all:
            for transparent, centered in ((False, False), (True, False), (True, True)):
                builder.png(transparent=transparent, centered=centered)
                builder.gif(transparent=transparent, centered=centered)
            builder.icon(transparent=False)
            return
        if args.png:
            builder.png(transparent=args.no_bg, centered=args.centered)
        if args.gif:
            builder.gif(transparent=args.no_bg, centered=args.centered)
        if args.ico:
            builder.icon(transparent=args.no_bg)
    finally:
        builder.close()


if __name__ == "__main__":
    main()
