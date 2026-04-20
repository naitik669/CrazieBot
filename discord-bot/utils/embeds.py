import discord
from datetime import datetime, timezone

# ─────────────────────────────────────────────────────────────────────────────
#  Colour constants
# ─────────────────────────────────────────────────────────────────────────────
COL_ORANGE   = 0xFF6B00
COL_PURPLE   = 0x8B2BE2
COL_RED      = 0xFF3333
COL_GREEN    = 0x2ECC71
COL_BLUE     = 0x3498DB
COL_GOLD     = 0xFFD700
COL_PINK     = 0xFF69B4
COL_DARK     = 0x1C1C2C

def footer(e: discord.Embed) -> discord.Embed:
    e.set_footer(text="CrazieBot • CrazieCast", icon_url=None)
    e.timestamp = datetime.now(timezone.utc)
    return e

# ─────────────────────────────────────────────────────────────────────────────
#  Generic builders
# ─────────────────────────────────────────────────────────────────────────────

def success(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"✅  {title}", description=description, color=COL_GREEN))

def error(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"❌  {title}", description=description, color=COL_RED))

def info(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"ℹ️  {title}", description=description, color=COL_BLUE))

def warning_embed(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"⚠️  {title}", description=description, color=COL_ORANGE))

def celebrate(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"🎉  {title}", description=description, color=COL_ORANGE))

def economy(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=title, description=description, color=COL_PURPLE))

def mod_embed(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=f"🔨  {title}", description=description, color=COL_RED))

def level_embed(title: str, description: str = "") -> discord.Embed:
    return footer(discord.Embed(title=title, description=description, color=COL_PURPLE))

# ─────────────────────────────────────────────────────────────────────────────
#  DM welcome embed
# ─────────────────────────────────────────────────────────────────────────────

def welcome_dm(member: discord.Member) -> discord.Embed:
    e = discord.Embed(
        title=f"👋 Welcome to CrazieCast, **{member.display_name}**!",
        description=(
            "You just stepped into one of the most fire creator communities on Discord.\n\n"
            "**CrazieCast** is home to streamers, editors, animators, artists, programmers, "
            "and gamers who are all here to grow, collab, and vibe together. "
            "We don't do gatekeeping — everyone gets a seat at this table.\n\u200b"
        ),
        color=COL_ORANGE
    )
    e.add_field(
        name="🎯 What you can do here",
        value=(
            "• Showcase your work and get real feedback\n"
            "• Find collab partners who match your vibe\n"
            "• Climb the XP ladder and unlock roles\n"
            "• Earn CrazieCoins and flex in the shop\n"
            "• Join events, win prizes, and cause problems (the fun kind)"
        ),
        inline=False
    )
    e.add_field(
        name="🚀 Get started",
        value=(
            "1. Head to **#verify** and click the button to unlock the full server\n"
            "2. Check **#start-here** to know the rules and layout\n"
            "3. Drop an intro in **#introductions** and say what you're about"
        ),
        inline=False
    )
    e.set_thumbnail(url=member.display_avatar.url)
    e.set_footer(text="Welcome to the Crazie Army. Don't be shy.")
    e.timestamp = datetime.now(timezone.utc)
    return e

# ─────────────────────────────────────────────────────────────────────────────
#  Verification hype embed
# ─────────────────────────────────────────────────────────────────────────────

def verify_intro_embed(member: discord.Member, hype_line: str) -> discord.Embed:
    created = member.created_at
    joined = member.joined_at or datetime.now(timezone.utc)
    age_days = (datetime.now(timezone.utc) - created.replace(tzinfo=timezone.utc) if created.tzinfo is None else datetime.now(timezone.utc) - created).days
    age_str = f"{age_days // 365}y {age_days % 365}d" if age_days >= 365 else f"{age_days}d"

    e = discord.Embed(description=f"## {hype_line}", color=COL_ORANGE)
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="👤 Username", value=member.mention, inline=True)
    e.add_field(name="📅 Joined Server", value=f"<t:{int(joined.timestamp())}:R>", inline=True)
    e.add_field(name="🕰️ Account Age", value=age_str, inline=True)
    e.set_footer(text="CrazieBot • CrazieCast")
    e.timestamp = datetime.now(timezone.utc)
    return e

# ─────────────────────────────────────────────────────────────────────────────
#  Moderation DM embed
# ─────────────────────────────────────────────────────────────────────────────

def mod_dm_embed(action: str, guild_name: str, reason: str, mod: str, duration: str = None, appeal_info: str = None) -> discord.Embed:
    titles = {
        "warn": ("⚠️ You've been warned", COL_ORANGE),
        "mute": ("🔇 You've been muted", COL_RED),
        "kick": ("👢 You've been kicked", COL_RED),
        "ban": ("🔨 You've been banned", 0x8B0000),
        "unban": ("✅ You've been unbanned", COL_GREEN),
    }
    title, colour = titles.get(action, ("Action taken", COL_RED))
    e = discord.Embed(title=title, description=f"**Server:** {guild_name}", color=colour)
    e.add_field(name="📋 Reason", value=reason, inline=False)
    if duration:
        e.add_field(name="⏱️ Duration", value=duration, inline=True)
    e.add_field(name="🛡️ Taken by", value=mod, inline=True)
    if appeal_info:
        e.add_field(name="📨 Appeals", value=appeal_info, inline=False)
    e.set_footer(text="CrazieBot • CrazieCast — Firm but fair.")
    e.timestamp = datetime.now(timezone.utc)
    return e

# ─────────────────────────────────────────────────────────────────────────────
#  Level-up embed
# ─────────────────────────────────────────────────────────────────────────────

def levelup_embed(member: discord.Member, new_level: int, hype: str, title: str, xp_current: int, xp_needed: int) -> discord.Embed:
    bar_filled = int((xp_current / max(xp_needed, 1)) * 20)
    bar = "█" * bar_filled + "░" * (20 - bar_filled)
    e = discord.Embed(
        title=f"🚀 LEVEL UP — {member.display_name}",
        description=f"**{hype}**\n\n*{title}*",
        color=COL_PURPLE
    )
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="🎯 New Level", value=f"**{new_level}**", inline=True)
    e.add_field(name="🏆 Title", value=title, inline=True)
    e.add_field(name="⚡ XP Progress", value=f"`{bar}` {xp_current}/{xp_needed}", inline=False)
    e.set_footer(text="CrazieBot • CrazieCast")
    e.timestamp = datetime.now(timezone.utc)
    return e
