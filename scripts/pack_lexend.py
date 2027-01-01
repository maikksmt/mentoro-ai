"""
Packs Lexend as WOFF2 without changing it.

The authors publish Lexend only as TTF. WOFF2 is compression, and the licence allows it under
the same name as long as the font itself stays as it is (https://openfontlicense.org/ofl-faq/,
2.2.1). So nothing is removed, renamed or calculated anew, and every table is compared afterwards.
Different are only what WOFF2 prescribes: a flag and the checksum in "head", and no "DSIG",
a signature of the uncompressed file.

    pip install fonttools==4.69.1 brotli==1.2.1
    python scripts/pack_lexend.py 'Lexend[wght].ttf'           writes static/fonts/lexend/Lexend-VF.woff2
    python scripts/pack_lexend.py 'Lexend[wght].ttf' --check   only compares

Where the TTF comes from: static/fonts/README.md. The site does not need this script to run.
"""
import hashlib
import io
import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.woff2 import WOFF2FlavorData

ORIGINAL = "3add53e641fbc81da64da4bb254285e2831b52b029527bc0714e2b9610832ee6"
TARGET = Path(__file__).resolve().parent.parent / "static/fonts/lexend/Lexend-VF.woff2"


def tables(data: bytes) -> dict[str, bytes]:
    reader = TTFont(io.BytesIO(data), lazy=True).reader
    return {name: reader[name] for name in reader.tables}


def pack(data: bytes) -> bytes:
    font = TTFont(io.BytesIO(data), lazy=True, recalcBBoxes=False, recalcTimestamp=False)
    font.flavor, font.flavorData = "woff2", WOFF2FlavorData(transformedTables=set())
    out = io.BytesIO()
    font.save(out, reorderTables=False)
    return out.getvalue()


def main() -> None:
    data = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(data).hexdigest() != ORIGINAL:
        sys.exit("This is not the file named in static/fonts/README.md.")
    packed = pack(data)
    before, after = tables(data), tables(packed)
    changed = {name for name in before if before[name] != after.get(name)}
    # Bytes 8 to 11 of "head" are the checksum, 16 and 17 the flags.
    head = {i for i, (old, new) in enumerate(zip(before["head"], after["head"], strict=True)) if old != new}
    if changed != {"DSIG", "head"} or not head <= {8, 9, 10, 11, 16, 17}:
        sys.exit(f"The font would be changed: {sorted(changed)}")
    if "--check" in sys.argv:
        if TARGET.read_bytes() != packed:
            sys.exit(f"{TARGET.name} is not what this script builds.")
    else:
        TARGET.write_bytes(packed)
    print(f"{TARGET.name}: {len(before) - 2} tables unchanged, {len(packed)} bytes")


if __name__ == "__main__":
    main()
