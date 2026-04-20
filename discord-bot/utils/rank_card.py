import io
import math
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from utils.helpers import get_level_title, progress_bar
from utils.database import xp_progress

CARD_W, CARD_H = 900, 260
AVATAR_SIZE = 180
BAR_W = 520
BAR_H = 28

# Colour palettes
PALETTE_NORMAL = {
    "bg": (18, 18, 28),
    "bg2": (28, 28, 48),
    "accent": (138, 43, 226),
    "bar_fill": (160, 60, 255),
    "bar_empty": (50, 50, 70),
    "text": (255, 255, 255),
    "sub": (180, 180, 200),
    "xp_text": (200, 180, 255),
}

PALETTE_GOLD = {
    "bg": (30, 22, 10),
    "bg2": (50, 38, 12),
    "accent": (255, 195, 0),
    "bar_fill": (255, 215, 0),
    "bar_empty": (80, 60, 10),
    "text": (255, 255, 220),
    "sub": (230, 200, 120),
    "xp_text": (255, 230, 100),
}

async def fetch_avatar(url: str) -> Image.Image:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                data = await resp.read()
        img = Image.open(io.BytesIO(data)).convert("RGBA").resize((AVATAR_SIZE, AVATAR_SIZE))
        return img
    except Exception:
        img = Image.new("RGBA", (AVATAR_SIZE, AVATAR_SIZE), (80, 80, 100, 255))
        draw = ImageDraw.Draw(img)
        draw.ellipse([0, 0, AVATAR_SIZE - 1, AVATAR_SIZE - 1], fill=(100, 80, 160))
        return img

def circle_crop(img: Image.Image) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([0, 0, img.width - 1, img.height - 1], fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out

def rounded_rect(draw: ImageDraw.Draw, xy, radius: int, fill):
    x0, y0, x1, y1 = xy
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)

def try_font(size: int):
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except Exception:
        try:
            return ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", size)
        except Exception:
            return ImageFont.load_default()

async def generate_rank_card(
    username: str,
    avatar_url: str,
    level: int,
    total_xp: int,
    coins: int,
    rank: int,
    gold: bool = False,
    badges: list = None,
) -> io.BytesIO:
    p = PALETTE_GOLD if gold else PALETTE_NORMAL
    _, xp_current, xp_needed = xp_progress(total_xp)
    title = get_level_title(level)

    card = Image.new("RGBA", (CARD_W, CARD_H), p["bg"])
    draw = ImageDraw.Draw(card)

    # Side gradient panel
    side = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(side)
    for i in range(CARD_W):
        alpha = int(max(0, min(255, (i / CARD_W) * 120)))
        sd.line([(i, 0), (i, CARD_H)], fill=(*p["accent"], alpha))
    card = Image.alpha_composite(card, side)
    draw = ImageDraw.Draw(card)

    # Background detail rectangle
    rounded_rect(draw, (AVATAR_SIZE + 40, 20, CARD_W - 20, CARD_H - 20), 12, p["bg2"])

    # Gold border for level 100
    if gold:
        border = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(border)
        bd.rounded_rectangle([2, 2, CARD_W - 3, CARD_H - 3], radius=14, outline=(255, 215, 0, 220), width=3)
        card = Image.alpha_composite(card, border)
        draw = ImageDraw.Draw(card)

    # Avatar
    avatar = await fetch_avatar(avatar_url)
    cropped = circle_crop(avatar)
    # Glow ring
    glow = Image.new("RGBA", (AVATAR_SIZE + 14, AVATAR_SIZE + 14), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([0, 0, AVATAR_SIZE + 13, AVATAR_SIZE + 13], fill=(*p["accent"], 180))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=4))
    card.paste(glow, (30 - 7, (CARD_H - AVATAR_SIZE) // 2 - 7), glow)
    card.paste(cropped, (30, (CARD_H - AVATAR_SIZE) // 2), cropped)

    # Fonts
    f_name = try_font(30)
    f_title = try_font(18)
    f_sub = try_font(15)
    f_xp = try_font(14)

    text_x = AVATAR_SIZE + 60
    # Username
    draw.text((text_x, 30), f"@{username}", font=f_name, fill=p["text"])
    # Level title
    draw.text((text_x, 70), title, font=f_title, fill=p["accent"])
    # Level badge
    lvl_text = f"LVL {level}"
    draw.rounded_rectangle([CARD_W - 115, 22, CARD_W - 22, 56], radius=10, fill=p["accent"])
    draw.text((CARD_W - 115 + 14, 28), lvl_text, font=f_title, fill=(255, 255, 255))

    # Rank
    draw.text((text_x, 100), f"Rank #{rank}", font=f_sub, fill=p["sub"])

    # XP bar
    bar_x = text_x
    bar_y = 140
    draw.rounded_rectangle([bar_x, bar_y, bar_x + BAR_W, bar_y + BAR_H], radius=BAR_H // 2, fill=p["bar_empty"])
    fill_w = int((xp_current / max(xp_needed, 1)) * BAR_W)
    if fill_w > BAR_H:
        draw.rounded_rectangle([bar_x, bar_y, bar_x + fill_w, bar_y + BAR_H], radius=BAR_H // 2, fill=p["bar_fill"])
    draw.text((bar_x, bar_y + BAR_H + 6), f"XP: {xp_current:,} / {xp_needed:,}", font=f_xp, fill=p["xp_text"])

    # Coins
    draw.text((bar_x, bar_y + BAR_H + 28), f"💰 {coins:,} CrazieCoins", font=f_sub, fill=p["sub"])

    # Badges row
    if badges:
        badge_icons = {"First Post": "✍️", "Voice Addict": "🎙️", "Grinder": "⚙️",
                       "Crazie Creator": "🎨", "Event Warrior": "🏅", "Quest Master": "🗺️",
                       "Rich Crazie": "💰", "OG": "👑", "Booster Badge": "🚀",
                       "Collab King": "🤝", "Mystery Maven": "🎭"}
        badge_str = " ".join(badge_icons.get(b, "🎖️") for b in badges[:8])
        draw.text((text_x, CARD_H - 38), badge_str, font=f_sub, fill=p["sub"])

    # Footer watermark
    draw.text((CARD_W - 145, CARD_H - 24), "CrazieBot • CrazieCast", font=try_font(11), fill=(100, 100, 130))

    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf
