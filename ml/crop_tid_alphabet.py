"""Cut the 29 TİD fingerspelling letters out of the Wikimedia Commons plaque photo.

Source: https://commons.wikimedia.org/wiki/File:Turkish_Sign_Language_Alphabet.png
(Zoe3456, CC BY-SA 4.0). The crops are derivatives, so they stay CC BY-SA 4.0;
see frontend/public/tid-alfabe/ATTRIBUTION.md.

One-off asset step, not part of the app runtime (Pillow is not a project dependency):

    curl -L -o /tmp/tid.png https://upload.wikimedia.org/wikipedia/commons/1/12/Turkish_Sign_Language_Alphabet.png
    uv run --with pillow python -m ml.crop_tid_alphabet /tmp/tid.png frontend/public/tid-alfabe
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

# (top, bottom, [(letter, left, right)]) in the 1094x816 original, one tuple per plaque row.
ROWS: list[tuple[int, int, list[tuple[str, int, int]]]] = [
    (
        288,
        388,
        [
            ("A", 163, 262),
            ("B", 258, 328),
            ("C", 330, 404),
            ("Ç", 408, 482),
            ("D", 488, 562),
            ("E", 568, 642),
            ("F", 648, 742),
            ("G", 742, 818),
            ("Ğ", 826, 908),
        ],
    ),
    (
        393,
        495,
        [
            ("H", 168, 247),
            ("I", 252, 298),
            ("İ", 300, 352),
            ("J", 350, 428),
            ("K", 428, 512),
            ("L", 508, 576),
            ("M", 578, 650),
            ("N", 660, 740),
            ("O", 748, 828),
            ("Ö", 832, 910),
        ],
    ),
    (
        503,
        606,
        [
            ("P", 183, 262),
            ("R", 262, 350),
            ("S", 352, 432),
            ("Ş", 424, 512),
            ("T", 508, 582),
            ("U", 580, 634),
            ("Ü", 634, 692),
            ("V", 688, 750),
            ("Y", 752, 804),
            ("Z", 808, 918),
        ],
    ),
]

# ASCII file names: the UI maps letters to these (frontend/src/features/fingerspelling/alphabet.ts).
SLUGS = {
    "Ç": "c-cedilla",
    "Ğ": "g-breve",
    "İ": "i-dot",
    "I": "i-dotless",
    "Ö": "o-umlaut",
    "Ş": "s-cedilla",
    "Ü": "u-umlaut",
}

SCALE = 3
CARD = (360, 320)  # every letter on the same card size, padded with the plaque's own green


def crop_letters(source: Path, out_dir: Path) -> dict[str, str]:
    image = Image.open(source).convert("RGB")
    out_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    for top, bottom, letters in ROWS:
        for letter, left, right in letters:
            crop = image.crop((left, top, right, bottom))
            crop = crop.resize((crop.width * SCALE, crop.height * SCALE), Image.Resampling.LANCZOS)
            corner = image.crop((left, top, left + 6, top + 6))
            background = corner.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
            card = Image.new("RGB", CARD, background)
            card.paste(crop, ((CARD[0] - crop.width) // 2, (CARD[1] - crop.height) // 2))
            name = f"{SLUGS.get(letter, letter.lower())}.webp"
            card.save(out_dir / name, "WEBP", quality=86, method=6)
            files[letter] = name
    return files


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m ml.crop_tid_alphabet <commons-png> <out-dir>")
    written = crop_letters(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(written, ensure_ascii=False))
