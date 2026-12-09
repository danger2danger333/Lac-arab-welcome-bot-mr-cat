import io
import os
import re
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps

TOKEN = os.getenv("DISCORD_TOKEN")
WELCOME_CHANNEL_ID = 882622200442679347
BACKGROUND_PATH = "IMG_20261208_172118.jpg"

# نص الوصف الذي يظهر فوق اسم العضو داخل المساحة الحمراء
WELCOME_SUBTITLE = "اهلا فيك في عرب كارد"

# ألوان متناسقة مع الخلفية (أحمر، بنفسجي/أزرق داكن، أبيض، وحدود سوداء)
SUBTITLE_COLOR = (20, 20, 28, 255)
USERNAME_COLOR = (52, 24, 138, 255)
OUTLINE_COLOR = (12, 12, 16, 255)


def fix_arabic(text: str) -> str:
    """يعالج الكلمات العربية للعرض الصحيح في Pillow عند توفر مكتبة reshaper/bidi."""
    if not re.search(r"[\u0600-\u06FF]", text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        reshaped = arabic_reshaper.reshape(text)
        return get_display(reshaped)
    except Exception:
        return text


def load_font(size: int, bold: bool = True) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_text_with_outline(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = OUTLINE_COLOR,
    radius: int = 3,
) -> None:
    x, y = xy
    if radius > 0:
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if dx == 0 and dy == 0:
                    continue
                if dx * dx + dy * dy <= radius * radius:
                    draw.text((x + dx, y + dy), text, font=font, fill=outline)
    draw.text((x, y), text, font=font, fill=fill)


def make_welcome_image(avatar_bytes: bytes, username: str) -> io.BytesIO:
    bg = Image.open(BACKGROUND_PATH).convert("RGBA")
    w, h = bg.size

    # 1) وضع صورة العضو مكان شعار الديسكورد الدائري على اليسار
    avatar_size = int(min(w, h) * 0.34)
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

    # إحداثيات مركز الدائرة داخل المستطيل الأحمر في الخلفية
    avatar_x = int(w * 0.045)
    avatar_y = int(h * 0.345)
    bg.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)

    # 2) رسم الوصف فوق الاسم داخل المساحة الحمراء
    draw = ImageDraw.Draw(bg)
    text_area_x = avatar_x + avatar_size + int(w * 0.035)
    max_text_width = max(int(w * 0.48), (w - int(w * 0.04)) - text_area_x)

    subtitle_size = max(24, int(h * 0.042))
    subtitle_font = load_font(subtitle_size, bold=True)
    subtitle_text = fix_arabic(WELCOME_SUBTITLE)

    while subtitle_size > 16:
        bbox = draw.textbbox((0, 0), subtitle_text, font=subtitle_font)
        if (bbox[2] - bbox[0]) <= max_text_width:
            break
        subtitle_size -= 2
        subtitle_font = load_font(subtitle_size, bold=True)

    subtitle_y = int(h * 0.39)
    draw_text_with_outline(
        draw,
        (text_area_x, subtitle_y),
        subtitle_text,
        font=subtitle_font,
        fill=SUBTITLE_COLOR,
        outline=(255, 255, 255, 90),
        radius=1,
    )

    # 3) رسم اسم العضو بحجم كبير وواضح تحت الوصف مباشرة
    name_size = max(36, int(h * 0.072))
    name_font = load_font(name_size, bold=True)
    display_name = fix_arabic(username)

    while name_size > 20:
        bbox = draw.textbbox((0, 0), display_name, font=name_font)
        if (bbox[2] - bbox[0]) <= max_text_width:
            break
        name_size -= 2
        name_font = load_font(name_size, bold=True)

    sub_bbox = draw.textbbox((text_area_x, subtitle_y), subtitle_text, font=subtitle_font)
    name_y = sub_bbox[3] + int(h * 0.022)

    draw_text_with_outline(
        draw,
        (text_area_x, name_y),
        display_name,
        font=name_font,
        fill=USERNAME_COLOR,
        outline=OUTLINE_COLOR,
        radius=max(2, int(name_size * 0.05)),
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
        f"مرحباً بك يا {member.mention} في سيرفرنا **LAC | البطاقة العربية الأسطورية**!\n"
        f"أنت العضو رقم **{member.guild.member_count}** في السيرفر — نتمنى لك وقتاً ممتعاً وزيارة مميزة معنا."
    )
    await channel.send(content=welcome_message, file=file)


bot.run(TOKEN)
    
