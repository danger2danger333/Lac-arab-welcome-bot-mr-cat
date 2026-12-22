import io
import os
import time
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps

TOKEN = os.getenv("DISCORD_TOKEN")
WELCOME_CHANNEL_ID = 882622200442679347
BACKGROUND_PATH = "IMG_20261208_172118.jpg"

# ألوان واضحة ومتناسقة مع الخلفية
USERNAME_COLOR = (255, 230, 60, 255)
OUTLINE_COLOR = (12, 12, 18, 255)

# لمنع إرسال الترحيب لنفس العضو مرتين خلال 20 ثانية
recent_welcomes: dict[int, float] = {}


def get_font_or_fallback(size: int, bold: bool = True) -> tuple[ImageFont.ImageFont, bool]:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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

    # 1) صورة العضو: مرفوعة عن قبل وشوي لليمين
    avatar_size = int(min(w, h) * 0.365)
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

    avatar_x = int(w * 0.068)
    avatar_y = int(h * 0.322)
    bg.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)

    # 2) اسم الحساب: محافظ على موقعه الحالي الواضح
    text_x = int(w * 0.50)
    max_width = max(int(w * 0.30), int(w * 0.96) - text_x)
    name_y = int(h * 0.43)

    draw_scaled_text(
        bg,
        (text_x, name_y),
        username,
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
intents.message_content = True
bot = commands.Bot(command_prefix=["!","#"], intents=intents)


@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Logged in as {bot.user} | Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"Logged in as {bot.user} | Sync error: {e}")
        

@bot.event
async def on_member_join(member: discord.Member):
    now = time.monotonic()
    last_time = recent_welcomes.get(member.id, 0.0)
    if now - last_time < 20.0:
        return
    recent_welcomes[member.id] = now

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

def is_admin(member: discord.Member) -> bool:
    return member.guild_permissions.administrator


def can_clear_in_channel(member: discord.Member, channel: discord.abc.GuildChannel) -> bool:
    if is_admin(member):
        return True
    perms = channel.permissions_for(member)
    return bool(perms.manage_messages)


@bot.command(name="clear", aliases=["c", "مسح"])
async def clear_messages(ctx: commands.Context, amount: int):
    if not isinstance(ctx.author, discord.Member) or not isinstance(ctx.channel, discord.abc.GuildChannel):
        return

    if not can_clear_in_channel(ctx.author, ctx.channel):
        await ctx.send(" لا تملك الصلاحية لتنفيذ هذا الامر ❌ ", delete_after=4)
        return

    if amount < 1:
        await ctx.send("يرجى كتابة عدد الرسائل المطلوبة لتنفيذ عملية المسح ❌", delete_after=4)
        return

    max_allowed = 60 if is_admin(ctx.author) else 20
    if amount > max_allowed:
        role_label = "الأدمن" if is_admin(ctx.author) else "صلاحيتك في هذا الروم"
        await ctx.send(f"❌ أقصى حد للمسح لـ {role_label} هو **{max_allowed}** رسالة.", delete_after=5)
        return

    deleted = await ctx.channel.purge(limit=amount + 1)
    count = max(0, len(deleted) - 1)
    await ctx.send(f" تم مسح **{count}** رسالة ✅ ", delete_after=4)

@clear_messages.error
async def clear_error(ctx: commands.Context, error):
    if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
        await ctx.send(" يرجى كتابة عدد الرسائل المطلوبة لتنفيذ عملية المسح  ❌", delete_after=4)

@bot.tree.command(name="clear", description="Delete a group of messages using this command")
async def slash_clear(interaction: discord.Interaction, amount: int):
    if not isinstance(interaction.user, discord.Member) or not isinstance(interaction.channel, discord.abc.GuildChannel):
        return

    if not can_clear_in_channel(interaction.user, interaction.channel):
        await interaction.response.send_message(
            " لا تملك الصلاحية لتنفيذ هذا الأمر ❌ ",
            ephemeral=True,
        )
        return

    if amount < 1:
        await interaction.response.send_message(" يرجى كتابة عدد الرسائل المطلوبة لتنفيذ عملية المسح ❌", ephemeral=True)
        return

    max_allowed = 60 if is_admin(interaction.user) else 20
    if amount > max_allowed:
        role_label = "الأدمن" if is_admin(interaction.user) else "صلاحيتك في هذا الروم"
        await interaction.response.send_message(
            f"❌ أقصى حد للمسح لـ {role_label} هو **{max_allowed}** رسالة.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f" تم مسح **{len(deleted)}** رسالة ✅ ", ephemeral=True)
GUARD_ROLE_ID = 1550683328082870323
GUARD_DAILY_BAN_LIMIT = 3
BAN_WINDOW_SECONDS = 86400

# (guild_id, user_id) -> [window_start_monotonic, count]
guard_ban_usage: dict[tuple[int, int], list[float]] = {}

def has_guard_role(member: discord.Member) -> bool:
    return any(role.id == GUARD_ROLE_ID for role in member.roles)

def can_use_ban(member: discord.Member) -> bool:
    return is_admin(member) or member.guild_permissions.ban_members or has_guard_role(member)

def consume_guard_ban_quota(guild_id: int, member: discord.Member) -> bool:
    if is_admin(member) or member.guild_permissions.ban_members:
        return True
    if not has_guard_role(member):
        return False

    now = time.monotonic()
    key = (guild_id, member.id)
    entry = guard_ban_usage.get(key)

    if entry is None or (now - entry[0]) >= BAN_WINDOW_SECONDS:
        guard_ban_usage[key] = [now, 1]
        return True

    if entry[1] >= GUARD_DAILY_BAN_LIMIT:
        return False

    entry[1] += 1
    return True

async def execute_ban(
    guild: discord.Guild,
    executor: discord.Member,
    target: discord.Member | discord.User,
    reason: str | None = None,
) -> str:
    if not can_use_ban(executor):
        return "لا تمتلك الصلاحية لتنفيذ هذا الأمر ❌"

    if isinstance(target, discord.Member):
        if target.id == guild.owner_id or target.id == guild.me.id:
            return "لا تمتلك الصلاحية لحظر هذا المستخدم ❌"
        if not is_admin(executor) and executor.top_role <= target.top_role:
            return "لا تمتلك الصلاحية لحظر هذا المستخدم ❌"
        if guild.me.top_role <= target.top_role:
            return "لا تمتلك الصلاحية لحظر هذا المستخدم ❌"

    is_guard_only = (
        not is_admin(executor)
        and not executor.guild_permissions.ban_members
        and has_guard_role(executor)
    )
    if is_guard_only and not consume_guard_ban_quota(guild.id, executor):
        return "لا يمكنك الحظر لتجاوزك للحد الأقصى ❌"

    try:
        await guild.ban(target, reason=reason)
        return f" تم حظر {target} من السيرفر ✈️"
    except (discord.Forbidden, discord.HTTPException):
        return "لا تمتلك الصلاحية لحظر هذا العضو ❌"

@bot.command(name="ban", aliases=["باند", "موت", "حظر"])
async def prefix_ban(ctx: commands.Context, member: discord.Member | None = None, *, reason: str | None = None):
    if ctx.guild is None or not isinstance(ctx.author, discord.Member):
        return
    if member is None:
        await ctx.reply("يرجى تحديد العضو المطلوب لتنفيذ هذا الامر ⚠️", mention_author=False)
        return
    msg = await execute_ban(ctx.guild, ctx.author, member, reason)
    await ctx.reply(msg, mention_author=False)

@prefix_ban.error
async def prefix_ban_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
        await ctx.reply("يرجى تحديد العضو المطلوب لتنفيذ الامر ❕", mention_author=False)
@bot.tree.command(name="ban", description="Ban a member from the server during this command ")
async def slash_ban(interaction: discord.Interaction, member: discord.Member, reason: str | None = None):
    if interaction.guild is None or not isinstance(interaction.user, discord.Member):
        return
    msg = await execute_ban(interaction.guild, interaction.user, member, reason)
    await interaction.response.send_message(msg, ephemeral=True)
    
ADVANCED_ADMIN_ROLE_ID = 1584750617677529088
GUARD_DAILY_UNBAN_LIMIT = 3
ADVANCED_ADMIN_DAILY_UNBAN_LIMIT = 4
UNBAN_WINDOW_SECONDS = 86400  # 24 ساعة

unban_usage: dict[tuple[int, int], list[float]] = {}


def has_advanced_admin_role(member: discord.Member) -> bool:
    return any(role.id == ADVANCED_ADMIN_ROLE_ID for role in member.roles)


def has_unlimited_unban_permission(member: discord.Member) -> bool:
    perms = member.guild_permissions
    return is_admin(member) or perms.administrator or perms.ban_members


def get_unban_limit(member: discord.Member) -> int | None:
    """ترجع الحد اليومي لإزالة الحظر، أو None إذا كان غير مسموح."""
    if has_advanced_admin_role(member):
        return ADVANCED_ADMIN_DAILY_UNBAN_LIMIT
    if has_guard_role(member):
        return GUARD_DAILY_UNBAN_LIMIT
    return None


def consume_unban_quota(guild_id: int, member: discord.Member) -> bool:
    if has_unlimited_unban_permission(member):
        return True

    limit = get_unban_limit(member)
    if limit is None:
        return False

    now = time.monotonic()
    key = (guild_id, member.id)
    entry = unban_usage.get(key)

    if entry is None or (now - entry[0]) >= UNBAN_WINDOW_SECONDS:
        unban_usage[key] = [now, 1]
        return True

    if entry[1] >= limit:
        return False

    entry[1] += 1
    return True


async def execute_unban(
    guild: discord.Guild,
    executor: discord.Member,
    target_query: str,
) -> str:
    unlimited = has_unlimited_unban_permission(executor)
    limit = get_unban_limit(executor)

    if not unlimited and limit is None:
        return "لا تمتلك الصلاحية لتنفيذ هذا الأمر ❌"

    cleaned = target_query.strip().lstrip("@")
    target_user: discord.User | None = None

    try:
        if cleaned.isdigit():
            target_id = int(cleaned)
            async for ban_entry in guild.bans(limit=None):
                if ban_entry.user.id == target_id:
                    target_user = ban_entry.user
                    break
        else:
            q_lower = cleaned.lower()
            async for ban_entry in guild.bans(limit=None):
                user = ban_entry.user
                if (
                    user.name.lower() == q_lower
                    or str(user).lower() == q_lower
                    or (user.global_name and user.global_name.lower() == q_lower)
                ):
                    target_user = user
                    break

        if target_user is None:
            return "يرجى تحديد مُعرف المحظور لإزالة الحظر ⚠️"

        if not unlimited and not consume_unban_quota(guild.id, executor):
            return "لا يمكنك إزالة الحظر لتجاوز الحد الأقصى ❌"

        await guild.unban(target_user)
        return f"تم ازالة الحظر من {target_user.name} بنجاح ✅"
    except (discord.Forbidden, discord.HTTPException):
        return "لا تمتلك الصلاحية لتنفيذ هذا الأمر ❌"


@bot.command(name="unban", aliases=["مسكين", "انعاش"])
async def prefix_unban(ctx: commands.Context, *, target: str | None = None):
    if ctx.guild is None or not isinstance(ctx.author, discord.Member):
        return
    if not target or not target.strip():
        await ctx.reply("يرجى تحديد مُعرف المحظور لإزالة الحظر ⚠️", mention_author=False)
        return
    msg = await execute_unban(ctx.guild, ctx.author, target)
    await ctx.reply(msg, mention_author=False)


@bot.tree.command(name="unban", description="Banned users will be unbanned using this command")
async def slash_unban(interaction: discord.Interaction, user: str):
    if interaction.guild is None or not isinstance(interaction.user, discord.Member):
        return
    if not user or not user.strip():
        await interaction.response.send_message("يرجى تحديد مُعرف المحظور لإزالة الحظر ⚠️", ephemeral=True)
        return
    msg = await execute_unban(interaction.guild, interaction.user, user)
    await interaction.response.send_message(msg, ephemeral=True)
    
    
bot.run(TOKEN)
