import io
import os
import re
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps

TOKEN = os.getenv("DISCORD_TOKEN")
WELCOME_CHANNEL_ID = 882622200442679347
BACKGROUND_PATH = "IMG_20261208_172118.jpg"

# الوصف الذي يظهر فوق اسم العضو داخل البطاقة
WELCOME_SUBTITLE = "اهلا فيك في عرب كارد"

# ألوان واضحة ومتناسقة مع الخلفية
SUBTITLE_COLOR = (255, 255, 255, 255)
USERNAME_COLOR = (255, 230, 60, 255)
OUTLINE_COLOR = (12, 12, 18, 255)


def fix_arabic(text: str) -> str:
    if not re.search(r"[\u0600-\u06FF]", text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def get_font_or_fallback(size: int, bold: bool = True) -> tuple[ImageFont.ImageFont, bool]:
    """يرجع (الخط، هل_هو_خط_حقيقي_قابل_للتكبير)."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size), True
            except Exception:
                pass
    return ImageFont.load_default(), False


def draw_scaled_text(
    bg: Image.Image,
    xy: tuple[int, int],
    text: str,
    target_height: int,
    max_width: int,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = OUTLINE_COLOR,
    bold: bool = True,
) -> tuple[int, int, int, int]:
    """يرسم نصاً بحجم كبير وواضح حتى لو لم تتوفر خطوط TTF على النظام، ويرجع حدوده (x1, y1, x2, y2)."""
    font, is_truetype = get_font_or_fallback(target_height, bold=bold)
    tmp_draw = ImageDraw.Draw(bg)

    if is_truetype:
        cur_size = target_height
        cur_font = font
        while cur_size > 18:
            bbox = tmp_draw.textbbox((0, 0), text, font=cur_font)
            if (bbox[2] - bbox[0]) <= max_width:
                break
            cur_size -= 4
            cur_font, _ = get_font_or_fallback(cur_size, bold=bold)

        x, y = xy
        radius = max(2, int(cur_size * 0.06))
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if dx == 0 and dy == 0:
                    continue
                if dx * dx + dy * dy <= radius * radius:
                    tmp_draw.text((x + dx, y + dy), text, font=cur_font, fill=outline)
        tmp_draw.text((x, y), text, font=cur_font, fill=fill)
        return tmp_draw.textbbox((x, y), text, font=cur_font)

    # حل احتياطي إذا كان النظام يستخدم خط default الصغير: نرسمه ثم نكبره بحدة عالية
    base_bbox = tmp_draw.textbbox((0, 0), text, font=font)
    bw = max(1, base_bbox[2] - base_bbox[0])
    bh = max(1, base_bbox[3] - base_bbox[1])

    pad = 2
    patch = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch)
    pdraw.text((pad - base_bbox[0], pad - base_bbox[1]), text, font=font, fill=(255, 255, 255, 255))

    scale_by_h = target_height / bh
    scale_by_w = max_width / bw
    scale = max(1.0, min(scale_by_h, scale_by_w))

    new_w = max(1, int(patch.width * scale))
    new_h = max(1, int(patch.height * scale))
    scaled = patch.resize((new_w, new_h), Image.Resampling.NEAREST)

    # إنشاء طبقة الحدود السوداء وطبقة اللون الأساسي
    alpha = scaled.split()[3]
    outline_layer = Image.new("RGBA", (new_w, new_h), outline)
    fill_layer = Image.new("RGBA", (new_w, new_h), fill)

    x, y = xy
    r = max(2, int(target_height * 0.05))
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx == 0 and dy == 0:
                continue
            if dx * dx + dy * dy <= r * r:
                bg.paste(outline_layer, (x + dx, y + dy), alpha)

    bg.paste(fill_layer, (x, y), alpha)
    return (x, y, x + new_w, y + new_h)


def make_welcome_image(avatar_bytes: bytes, username: str) -> io.BytesIO:
    bg = Image.open(BACKGROUND_PATH).convert("RGBA")
    w, h = bg.size

    # 1) صورة العضو: شوي يسار، شوي فوق، وحجم أكبر
    avatar_size = int(min(w, h) * 0.37)
    avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    avatar = ImageOps.fit(
        avatar,
        (avatar_size, avatar_size),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    mask = Image.new("L", (avatar_size, avatar_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)

    circular_avatar = Image.new("RGBA", (avatar_size, avatar_size), (0, 0, 0, 0))
    circular_avatar.paste(avatar, (0, 0), mask)

    avatar_x = int(w * 0.025)
    avatar_y = int(h * 0.33)
    bg.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)

    # 2) الوصف فوق الاسم + الاسم يسار مرة وتكبير شنيع
    text_x = avatar_x + avatar_size + int(w * 0.012)
    max_width = max(int(w * 0.48), (w - int(w * 0.02)) - text_x)

    sub_text = fix_arabic(WELCOME_SUBTITLE)
    sub_y = int(h * 0.37)
    sub_box = draw_scaled_text(
        bg,
        (text_x, sub_y),
        sub_text,
        target_height=max(26, int(h * 0.045)),
        max_width=max_width,
        fill=SUBTITLE_COLOR,
        outline=OUTLINE_COLOR,
        bold=True,
    )

    name_text = fix_arabic(username)
    name_y = sub_box[3] + int(h * 0.015)
    draw_scaled_text(
        bg,
        (text_x, name_y),
        name_text,
        target_height=max(56, int(h * 0.115)),
        max_width=max_width,
        fill=USERNAME_COLOR,
        outline=OUTLINE_COLOR,
        bold=True,
    )

    output = io.BytesIO()
    bg.save(output, format="PNG")
    output.seek(0)
    return output


intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")


@bot.event
async def on_member_join(member: discord.Member):
    channel = bot.get_channel(WELCOME_CHANNEL_ID)
    if channel is None:
        return

    avatar_asset = member.display_avatar.with_size(512)
    avatar_bytes = await avatar_asset.read()
    img_buffer = make_welcome_image(avatar_bytes, member.display_name)

    file = discord.File(fp=img_buffer, filename="welcome.png")
    welcome_message = (
        f"مرحبا بك يا {member.mention} في سيرفرنا {member.guild.name} الاسطوري "
        f"و انت هو الرقم {member.guild.member_count} من اعضاء السيرفر "
        f"نتمنى لك وقتا ممتعا و زيارة ممتعة لك هنا 🔥!"
    )
    await channel.send(content=welcome_message, file=file)


bot.run(TOKEN)
