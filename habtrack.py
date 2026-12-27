from __future__ import annotations

import argparse
import io
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parent
FPS = 50
CENTER_MARGIN_PX = 40
ICON_SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (100, 105)]
ICON_H_FRACTION = 96 / 105

ALPHA_SCENES = {
    "still": ("habtrack_alpha.py", "HabTrackLogoAlphaStill"),
    "frames": ("habtrack_alpha.py", "HabTrackLogoAlpha"),
}
LOGO_SCENES = {
    "still": ("habtrack_logo.py", "HabTrackLogoStill"),
    "frames": ("habtrack_logo.py", "HabTrackLogo"),
}


def _bg_rgba() -> tuple[int, int, int, int]:
    from habtrack_logo import BG_COLOR

    value = BG_COLOR.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4)) + (255,)


def _run(cmd: list[str]) -> None:
    result = subprocess.run(
        cmd, cwd=str(BASE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if result.returncode != 0:
        print(result.stdout[-4000:])
        raise SystemExit(f"Command failed: {' '.join(cmd)}")


def _content_bbox(image: Image.Image) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(np.array(image.convert("RGBA"))[..., 3])
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _write_ico(path: Path, entries: list[tuple[int, int, bytes]]) -> None:
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = []
    data = []
    for width, height, blob in entries:
        directory.append(
            struct.pack(
                "<BBBBHHII", width % 256, height % 256, 0, 0, 1, 32, len(blob), offset
            )
        )
        data.append(blob)
        offset += len(blob)
    path.write_bytes(header + b"".join(directory) + b"".join(data))


class Builder:
    def __init__(self, outdir: Path, margin: int) -> None:
        self.outdir = outdir
        self.outdir.mkdir(parents=True, exist_ok=True)
        self.margin = margin
        self.tmp = Path(tempfile.mkdtemp(prefix="habtrack_"))
        self.media = self.tmp / "media"
        self._cache: dict[tuple[str, str], Path] = {}
        self._bg = _bg_rgba()

    def close(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def manim(self, scenes: dict[str, tuple[str, str]], kind: str) -> Path:
        module, scene = scenes[kind]
        key = (module, kind, scene)
        if key in self._cache:
            return self._cache[key]
        cmd = [sys.executable, "-m", "manim", "--media_dir", str(self.media)]
        if module == "habtrack_alpha.py":
            cmd.append("-t")
        cmd += ["-s"] if kind == "still" else ["--format", "png"]
        cmd += [module, scene]
        _run(cmd)
        folder = self.media / "images" / Path(module).stem
        if kind == "still":
            found = sorted(folder.glob(f"{scene}_ManimCE_*.png"))
            path = found[-1] if found else None
        else:
            found = sorted(folder.glob(f"{scene}[0-9][0-9][0-9][0-9].png"))
            path = folder if len(found) > 0 else None
        if path is None:
            raise SystemExit(f"Manim output not found for {scene} ({kind})")
        self._cache[key] = path
        return path

    def _frames_pattern(self, folder: Path, scene: str) -> str:
        return str(folder / f"{scene}%04d.png")

    def _centered_box(self) -> tuple[int, int, int, int]:
        still = self.manim(ALPHA_SCENES, "still")
        left, top, right, bottom = _content_bbox(Image.open(still))
        width = right - left
        height = bottom - top
        side = max(width, height) + 2 * self.margin
        x = left - (side - width) // 2
        y = top - (side - height) // 2
        return x, y, side, side

    def _name(self, kind: str, centered: bool, transparent: bool, ext: str) -> Path:
        base = "habtrack"
        if kind == "icon":
            base = "habtrack"
        elif centered:
            base = "habtrack_centered"
        if transparent:
            base += "_transparent"
        return self.outdir / f"{base}.{ext}"

    def png(self, transparent: bool, centered: bool) -> Path:
        if centered:
            still = self.manim(ALPHA_SCENES, "still")
            x, y, w, h = self._centered_box()
            image = Image.open(still).convert("RGBA").crop((x, y, x + w, y + h))
        elif transparent:
            image = Image.open(self.manim(ALPHA_SCENES, "still")).convert("RGBA")
        else:
            image = Image.open(self.manim(LOGO_SCENES, "still")).convert("RGB")
        if not transparent and image.mode == "RGBA":
            canvas = Image.new("RGBA", image.size, self._bg)
            canvas.alpha_composite(image)
            image = canvas
        out = self._name("logo", centered, transparent, "png")
        image.save(out, optimize=True)
        print(f"PNG  {out}  {image.size[0]}x{image.size[1]}")
        return out

    def gif(self, transparent: bool, centered: bool) -> Path:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise SystemExit("ffmpeg was not found in PATH")
        scenes = ALPHA_SCENES if transparent else LOGO_SCENES
        folder = self.manim(scenes, "frames")
        module, scene = scenes["frames"]
        filters = []
        if centered:
            x, y, w, h = self._centered_box()
            filters.append(f"crop={w}:{h}:{x}:{y}")
        palette = "palettegen=" + (
            "reserve_transparent=1:" if transparent else ""
        ) + "max_colors=64:stats_mode=full"
        use = "paletteuse=dither=none" + (":alpha_threshold=128" if transparent else "")
        filters.append(f"split[s0][s1];[s0]{palette}[p];[s1][p]{use}")
        out = self._name("logo", centered, transparent, "gif")
        _run(
            [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-framerate",
                str(FPS),
                "-i",
                self._frames_pattern(folder, scene),
                "-vf",
                ",".join(filters),
                "-loop",
                "0",
                str(out),
            ]
        )
        size = Image.open(out).size
        print(f"GIF  {out}  {size[0]}x{size[1]}")
        return out

    def icon(self, transparent: bool) -> Path:
        master = Image.open(self.manim(ALPHA_SCENES, "still")).convert("RGBA")
        left, top, right, bottom = _content_bbox(master)
        glyph = master.crop((left, top, right, bottom))
        bg = (0, 0, 0, 0) if transparent else self._bg
        entries = []
        for width, height in ICON_SIZES:
            gh = max(1, round(height * ICON_H_FRACTION))
            gw = max(1, round(gh * glyph.width / glyph.height))
            resized = glyph.resize((gw, gh), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (width, height), bg)
            canvas.alpha_composite(resized, ((width - gw) // 2, (height - gh) // 2))
            if not transparent:
                canvas = canvas.convert("RGB")
            buf = io.BytesIO()
            canvas.save(buf, format="PNG", optimize=True)
            entries.append((width, height, buf.getvalue()))
        out = self._name("icon", False, transparent, "ico")
        _write_ico(out, entries)
        sizes = ", ".join(f"{w}x{h}" for w, h in ICON_SIZES)
        print(f"ICO  {out}  [{sizes}]")
        return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the Hab Track logo and icon assets."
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
        default=CENTER_MARGIN_PX,
        help=f"margin in px around the H for --centered (default {CENTER_MARGIN_PX})",
    )
    parser.add_argument(
        "--outdir", default=".", help="output folder (default: current folder)"
    )
    args = parser.parse_args()

    if not (args.png or args.gif or args.ico or args.all):
        parser.print_help()
        return

    builder = Builder(Path(args.outdir), args.margin)
    try:
        if args.all:
            builder.png(transparent=False, centered=False)
            builder.gif(transparent=False, centered=False)
            builder.png(transparent=True, centered=False)
            builder.gif(transparent=True, centered=False)
            builder.png(transparent=True, centered=True)
            builder.gif(transparent=True, centered=True)
            builder.icon(transparent=False)
            return
        transparent = args.no_bg
        if args.png:
            builder.png(transparent=transparent, centered=args.centered)
        if args.gif:
            builder.gif(transparent=transparent, centered=args.centered)
        if args.ico:
            builder.icon(transparent=transparent)
    finally:
        builder.close()


if __name__ == "__main__":
    main()
