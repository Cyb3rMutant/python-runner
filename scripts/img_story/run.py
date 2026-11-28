"""Resizes an uploaded image to 1080x1920 (9:16 portrait, story size)."""

import io

from PIL import Image, ImageOps

WIDTH, HEIGHT = 1080, 1920


def resize_to_story(image_bytes: bytes, mode: str = "crop", bg: str = "black") -> bytes:
    img = Image.open(io.BytesIO(image_bytes))
    # Phone photos often store rotation in EXIF rather than the pixels.
    img = ImageOps.exif_transpose(img).convert("RGB")

    if mode == "crop":
        # Scale to cover the whole frame, then centre-crop the overflow.
        out = ImageOps.fit(img, (WIDTH, HEIGHT), Image.LANCZOS)
    elif mode == "fit":
        # Scale to fit inside the frame, then centre on a solid background.
        img = ImageOps.contain(img, (WIDTH, HEIGHT), Image.LANCZOS)
        out = Image.new("RGB", (WIDTH, HEIGHT), bg)
        out.paste(img, ((WIDTH - img.width) // 2, (HEIGHT - img.height) // 2))
    else:
        raise ValueError(f"unknown mode: {mode!r} (expected crop|fit)")

    buffer = io.BytesIO()
    out.save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


def run(file: bytes | None = None, *, mode: str = "crop", bg: str = "black"):
    if not file:
        raise ValueError("an image file is required")
    return resize_to_story(file, mode=mode, bg=bg), "jpg"
