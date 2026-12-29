"""
Makes the picture files of the page "History of AI" from the originals.

    python scripts/build_ai_history_images.py <directory with the originals>

The originals are not in the repository; docs/AI_HISTORY_ASSETS.md says where
each one comes from. The file name of an original is the id of the picture in
content/ai_history/images.py.
"""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image as Picture
from PIL import ImageDraw, ImageOps

from content.ai_history.images import DIRECTORY, IMAGES

TARGET = ROOT / "static" / DIRECTORY

#: Where a crop is anchored (horizontal, vertical), 0 to 1, and how much of the
#: shorter side it covers.
CROPS = {
    "computer-room": ((0.5, 1.0), 1.0),
    "wiener": ((0.7, 0.35), 0.95),
    "weizenbaum": ((0.45, 0.2), 0.95),
    "li": ((0.52, 0.03), 0.5),
}


#: The part of a scan or photo that is used: left, top, right, bottom.
BOXES = {
    "hinton": (195, 26, 819, 650),
    "lecun": (938, 356, 1923, 1341),
    "bengio": (127, 13, 449, 335),
    "gebru": (155, 10, 2223, 2078),
    "lovelace-table": (50, 66, 2130, 1478),
    "data-center": (720, 150, 1920, 900),
    "dartmouth-hall": (40, 22, 984, 698),
    "vax": (6, 182, 1274, 1740),
    "mission-control": (0, 560, 1920, 1840),
}


def cropped(picture, image):
    if image.id in BOXES:
        picture = picture.crop(BOXES[image.id])
    anchor, share = CROPS.get(image.id, ((0.5, 0.5), 1.0))
    if share < 1:
        side = int(min(picture.size) * share)
        left = int((picture.width - side) * anchor[0])
        top = int((picture.height - side) * anchor[1])
        picture = picture.crop((left, top, left + side, top + side))
        anchor = (0.5, 0.5)
    return ImageOps.fit(picture, (image.width, image.height), Picture.Resampling.LANCZOS, centering=anchor)


def lighthouse(size=240):
    """The own drawing for the diagram on image generation."""
    big = size * 4
    picture = Picture.new("RGB", (big, big), (176, 205, 226))
    draw = ImageDraw.Draw(picture)

    def scaled(*points):
        return [(x * big / 100, y * big / 100) for x, y in points]

    draw.ellipse(scaled((12, 12), (27, 27)), fill=(250, 214, 120))
    draw.rectangle(scaled((0, 62), (100, 100)), fill=(46, 103, 143))
    for y in (68, 76, 86):
        draw.line(scaled((5, y), (45, y)), fill=(120, 165, 195), width=big // 90)
    draw.polygon(scaled((42, 100), (52, 72), (70, 66), (88, 70), (100, 80), (100, 100)), fill=(78, 92, 74))
    draw.polygon(scaled((60, 70), (64, 30), (76, 30), (80, 70)), fill=(245, 243, 238))
    draw.polygon(scaled((61.2, 58), (62.4, 46), (77.6, 46), (78.8, 58)), fill=(184, 52, 46))
    draw.rectangle(scaled((61, 27), (79, 30)), fill=(60, 60, 66))
    draw.rectangle(scaled((65, 18), (75, 27)), fill=(252, 226, 140))
    draw.polygon(scaled((63, 18), (70, 10), (77, 18)), fill=(184, 52, 46))
    return picture.resize((size, size), Picture.Resampling.LANCZOS)


def add_noise_steps():
    """Four states from pure noise to the finished drawing."""
    clean = lighthouse()
    generator = random.Random(1956)  # nosec B311  # the same noise every time, no secret
    noise = Picture.frombytes("RGB", clean.size, generator.randbytes(clean.width * clean.height * 3))
    for number, share in enumerate((1, 0.9, 0.65, 0), start=1):
        Picture.blend(clean, noise, share).save(TARGET / f"noise-{number}.webp", quality=70, method=6)


def main(originals: Path) -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    add_noise_steps()
    for image in IMAGES:
        original = next(originals.glob(f"{image.id}.*"), None)
        if original is None:
            print(image.id, "- no original, left as it is")
            continue
        picture = cropped(ImageOps.exif_transpose(Picture.open(original)).convert("RGB"), image)
        for width in image.widths:
            height = round(image.height * width / image.width)
            scaled = picture.resize((width, height), Picture.Resampling.LANCZOS)
            scaled.save(TARGET / f"{image.id}-{width}.webp", quality=74, method=6)
            if image.layout == "portrait":  # so small that AVIF gains nothing
                continue
            scaled.save(TARGET / f"{image.id}-{width}.avif", quality=48, speed=4)
        print(image.id, *(path.stat().st_size // 1024 for path in sorted(TARGET.glob(f"{image.id}-*"))), "KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
