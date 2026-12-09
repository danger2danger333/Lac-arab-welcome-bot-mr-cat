import io
import os
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps

TOKEN = os.getenv("DISCORD_TOKEN")
WELCOME_CHANNEL_ID = 882622200442679347
BACKGROUND_PATH = "IMG_20261208_172118.jpg"

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


def make_welcome_image(avatar_bytes: bytes, username: str) -> io.BytesIO:
    bg = Image.open(BACKGROUND_PATH).convert("RGBA")

    avatar_size = 240
    avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    avatar = ImageOps.fit(
        avatar,
        (avatar_size, avatar_size),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    mask = Image.new("L", (avatar_size, avatar_size), 0)
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.ellipse((0, 0, avatar_size, avatar_size), fill=255)

    circular_avatar = Image.new("RGBA", (avatar_size, avatar_size), (0, 0, 0, 0))
    circular_avatar.paste(avatar, (0, 0), mask)

    avatar_x = 95
    avatar_y = 335
    bg.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)

    draw = ImageDraw.Draw(bg)
    try:
        font = ImageFont.truetype("arial.ttf", 52)
    except Exception:
        font = ImageFont.load_default()

    name_x = 375
    name_y = 430
    draw.text((name_x, name_y), username, fill=(255, 255, 255), font=font)

    output = io.BytesIO()
    bg.save(output, format="PNG")
    output.seek(0)
    return output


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
        f"مرحباً بك يا {member.mention} | البطاقة العربية الأسطورية LAC في سيرفرنا "
        f"وانتهى الرقم {member.guild.member_count} من أعضاء السيرفر «{member.guild.member_count}» "
        f"! نتمنى لك وقتاً ممتعاً و زيارة ممتعة لك هنا"
    )
    await channel.send(content=welcome_message, file=file)


bot.run(TOKEN)
