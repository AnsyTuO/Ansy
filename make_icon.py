# make_icon.py
"""
Генерация иконки приложения: ico для .exe + png для превью.
Запуск: python make_icon.py
"""
import os
import math
from PIL import Image, ImageDraw, ImageFilter


OUT_ICO = "icon.ico"
OUT_PNG = "icon_preview.png"

# Палитра в тон приложению
BG_TOP      = (26, 41, 66)       # #1A2942
BG_BOTTOM   = (13, 21, 36)       # #0D1524
GOLD        = (244, 232, 193)    # #F4E8C1
GOLD_SOFT   = (255, 240, 200)    # светлее для блика
GOLD_DARK   = (201, 178, 122)    # тень граней
EDGE_BLUE   = (90, 130, 200)     # тонкая синяя подсветка по краю


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_icon(size=1024, radius_ratio=0.22) -> Image.Image:
    """Рисует иконку в размере size x size (RGBA)."""
    # Рисуем в 2× для более качественного антиалиасинга
    S = size * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # ---------- Фон с вертикальным градиентом + скругление ----------
    radius = int(S * radius_ratio)
    bg = Image.new("RGB", (S, S), BG_TOP)
    bg_draw = ImageDraw.Draw(bg)
    for y in range(S):
        t = y / S
        c = lerp(BG_TOP, BG_BOTTOM, t)
        bg_draw.line([(0, y), (S, y)], fill=c)

    # Маска со скруглением
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [(0, 0), (S - 1, S - 1)], radius=radius, fill=255
    )
    img.paste(bg, (0, 0), mask)

    # ---------- Тонкая золотая рамка по краю ----------
    border = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle(
        [(6, 6), (S - 7, S - 7)],
        radius=radius - 6,
        outline=GOLD + (110,),
        width=max(2, S // 200),
    )
    img.alpha_composite(border)

    # ---------- Мягкое золотое свечение в центре ----------
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = S // 2, int(S * 0.52)
    gd.ellipse(
        [cx - S * 0.32, cy - S * 0.32, cx + S * 0.32, cy + S * 0.32],
        fill=(244, 232, 193, 60),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.07))
    img.alpha_composite(glow)

    # ---------- Кристалл (ромб с гранями) ----------
    # Координаты в долях от S
    top    = (cx,                      int(S * 0.18))
    left   = (int(S * 0.16),           cy)
    right  = (int(S * 0.84),           cy)
    bottom = (cx,                      int(S * 0.86))
    center = (cx,                      cy)

    # Тень под кристаллом
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.polygon([top, left, bottom, right], fill=(0, 0, 0, 180))
    shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.03))
    shadow = shadow.transform(
        shadow.size,
        Image.AFFINE,
        (1, 0, 0, 0, 1, int(S * 0.02)),
        resample=Image.BILINEAR,
    )
    img.alpha_composite(shadow)

    # Основной корпус — верхняя половина светлее
    body = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(body)
    # Верхняя часть (светлая грань)
    bdraw.polygon([top, right, center, left], fill=GOLD + (255,))
    # Нижняя часть (тень)
    bdraw.polygon([left, center, bottom], fill=GOLD_DARK + (255,))
    bdraw.polygon([center, right, bottom], fill=lerp(GOLD_DARK, (0, 0, 0), 0.15) + (255,))
    img.alpha_composite(body)

    # ---------- Внутренние рёбра (тонкие золотые линии) ----------
    edges = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edges)
    lw = max(2, S // 220)
    # вертикальное ребро
    ed.line([top, bottom], fill=(255, 250, 220, 200), width=lw)
    # верхние рёбра
    ed.line([top, left],  fill=(255, 250, 220, 160), width=lw)
    ed.line([top, right], fill=(255, 250, 220, 160), width=lw)
    # средние рёбра
    ed.line([left, center],  fill=(255, 250, 220, 130), width=lw)
    ed.line([right, center], fill=(255, 250, 220, 130), width=lw)
    # нижние рёбра
    ed.line([left, bottom],  fill=(255, 250, 220, 90), width=lw)
    ed.line([right, bottom], fill=(255, 250, 220, 90), width=lw)
    img.alpha_composite(edges)

    # ---------- Блик на верхней грани ----------
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gl = ImageDraw.Draw(gloss)
    gl.polygon(
        [
            (cx,             int(S * 0.22)),
            (int(S * 0.68),  cy - int(S * 0.02)),
            (cx,             cy - int(S * 0.05)),
            (int(S * 0.32),  cy - int(S * 0.02)),
        ],
        fill=(255, 255, 255, 90),
    )
    gloss = gloss.filter(ImageFilter.GaussianBlur(S * 0.006))
    img.alpha_composite(gloss)

    # ---------- Синяя подсветка нижнего края (акцент) ----------
    blue = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd2 = ImageDraw.Draw(blue)
    bd2.polygon(
        [
            (int(S * 0.20), int(S * 0.88)),
            (int(S * 0.80), int(S * 0.88)),
            (int(S * 0.66), int(S * 0.96)),
            (int(S * 0.34), int(S * 0.96)),
        ],
        fill=EDGE_BLUE + (140,),
    )
    blue = blue.filter(ImageFilter.GaussianBlur(S * 0.008))
    img.alpha_composite(blue)

    # Уменьшаем 2× для антиалиасинга
    return img.resize((size, size), Image.LANCZOS)


def main():
    # Большая картинка для превью
    big = make_icon(512)
    big.save(OUT_PNG, "PNG")
    print(f"[icon] ✓ {OUT_PNG}")

    # ICO с несколькими размерами — Windows сам выберет нужный
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [make_icon(s) for s in sizes]
    frames[0].save(
        OUT_ICO,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=frames[1:],
    )
    print(f"[icon] ✓ {OUT_ICO}  ({len(sizes)} размеров)")


if __name__ == "__main__":
    main()