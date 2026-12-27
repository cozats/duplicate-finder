"""Create the multiresolution macOS icon and collect local dependency notices."""

import importlib.metadata as metadata
import os
import sys
import sysconfig
from pathlib import Path

from PIL import Image, ImageDraw

stage = Path(os.environ["DF_STAGE"])
root = Path(__file__).resolve().parents[1]


def icon():
    # Draw the same pair of offset photo prints as the in-app mark.
    image = Image.new("RGBA", (2048, 2048))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((202, 220, 1846, 1864), 370, "#11163326")
    draw.rounded_rectangle((202, 202, 1846, 1846), 370, "#f5f6ff")
    back = Image.new("RGBA", image.size)
    ImageDraw.Draw(back).rounded_rectangle((475, 495, 1355, 1595), 138, "#899bff")
    image.alpha_composite(back.rotate(18, center=(915, 1045), resample=Image.Resampling.BICUBIC))
    draw.rounded_rectangle((755, 505, 1635, 1605), 138, "#4052ea")
    draw.ellipse((917, 685, 1109, 877), "#ffffff")
    draw.polygon([(887, 1330), (1136, 1070), (1279, 1220), (1503, 953),
                  (1503, 1422), (887, 1422)], "#ffffff")
    dest = stage / "DuplicateFinder.iconset"
    dest.mkdir()
    for points in (16, 32, 128, 256, 512):
        for factor, suffix in ((1, ""), (2, "@2x")):
            pixels = (points * factor,) * 2
            image.resize(pixels, Image.Resampling.LANCZOS).save(
                dest / f"icon_{points}x{points}{suffix}.png"
            )


def notices():
    text = ["Duplicate Finder • Third-party notices", "Python " + sys.version.split()[0]]
    text.append((Path(sysconfig.get_path("stdlib")) / "LICENSE.txt").read_text())
    for dist in sorted(metadata.distributions(), key=lambda p: p.name.lower()):
        if dist.name.lower() in {"pip", "setuptools", "ds-store", "mac-alias"}:
            continue
        for file in dist.files or []:
            if ".dist-info/" in str(file) and file.name.lower().startswith(("license", "copying", "notice")):
                text.extend((f"{dist.name} {dist.version}", file.locate().read_text(errors="replace")))
    modules = root / "frontend/node_modules"
    for package in ("react", "react-dom", "scheduler", "lucide-react", "@fontsource-variable/inter"):
        text.extend((package, (modules / package / "LICENSE").read_text()))
    (stage / "Third-Party Notices.txt").write_text("\n\n".join(text), encoding="utf-8")


if __name__ == "__main__":
    icon()
    notices()
