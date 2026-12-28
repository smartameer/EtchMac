from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/SFNSDisplay-Bold.otf" if bold else "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    pixels = image.load()
    for y_position in range(height):
        ratio = y_position / max(1, height - 1)
        color = tuple(round(top[index] * (1 - ratio) + bottom[index] * ratio) for index in range(3))
        for x_position in range(width):
            pixels[x_position, y_position] = color
    return image


def add_machine_path(draw: ImageDraw.ImageDraw, origin: tuple[int, int], scale: float) -> None:
    x_origin, y_origin = origin
    path = [
        (0, 70),
        (0, 0),
        (92, 0),
        (92, 68),
        (22, 68),
        (22, 20),
        (70, 20),
        (70, 48),
        (43, 48),
        (43, 38),
    ]
    points = [(x_origin + round(x * scale), y_origin + round(y * scale)) for x, y in path]
    draw.line(points, fill="#ff7a3d", width=max(3, round(8 * scale)), joint="curve")
    end_x, end_y = points[-1]
    radius = max(4, round(7 * scale))
    draw.ellipse((end_x - radius, end_y - radius, end_x + radius, end_y + radius), fill="#ffe3d6")


def generate_icon() -> None:
    size = 1_024
    image = vertical_gradient((size, size), (29, 38, 50), (10, 14, 20)).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((20, 20, size - 20, size - 20), radius=230, fill=255)
    image.putalpha(mask)

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((190, 145, 880, 835), fill=(229, 107, 47, 78))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    image = Image.alpha_composite(image, glow)

    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((155, 175, 869, 849), radius=80, outline="#46576b", width=18)
    draw.line((245, 720, 245, 300, 755, 300), fill="#718399", width=18, joint="curve")
    add_machine_path(draw, (292, 388), 4.35)
    draw.ellipse((214, 690, 278, 754), fill="#6ce5a5", outline="#d8ffeb", width=8)
    image.save(ASSETS / "app-icon-1024.png", optimize=True)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    generate_icon()


if __name__ == "__main__":
    main()
