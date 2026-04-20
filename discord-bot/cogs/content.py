import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiohttp
import asyncio
import os
from datetime import datetime, timezone

import aiosqlite
from utils.database import (
    DB_PATH, register_showcase_post, add_showcase_star,
    get_or_create_member, ensure_badge, add_coins, get_config
)
from utils.helpers import get_channel, get_role, is_staff, now_utc
from utils.embeds import info, success, error, celebrate


SHOWCASE_CHANNELS = [
    "CREATOR_SHOWCASE_CHANNEL_ID",
    "ART_SHOWCASE_CHANNEL_ID",
    "SHOWROOM_CORNER_CHANNEL_ID",
    "WIP_SHOWCASE_CHANNEL_ID",
]

TWITCH_TOKEN_URL = "https://id.twitch.tv/oauth2/token"
TWITCH_STREAM_URL = "https://api.twitch.tv/helix/streams"

_twitch_token: str = ""
_twitch_token_exp: float = 0


class CollabModal(discord.ui.Modal, title="Post a Collab Request"):
    skill = discord.ui.TextInput(label="Your Skill", max_length=50, placeholder="e.g. Video Editor, 2D Animator")
    looking_for = discord.ui.TextInput(label="What You're Looking For", max_length=100, placeholder="e.g. Thumbnail Designer, Scripter")
    project_type = discord.ui.TextInput(label="Project Type", max_length=100, placeholder="e.g. YouTube series, Short film, Music video")
    timeline = discord.ui.TextInput(label="Timeline", max_length=50, placeholder="e.g. 2 weeks, ASAP, Flexible")
    contact = discord.ui.TextInput(label="How to Contact You", max_length=100, placeholder="e.g. DM me on Discord, @yourhandle")

    async def on_submit(self, interaction: discord.Interaction):
        collab_ch = get_channel(interaction.guild, "COLLAB_BOARD_CHANNEL_ID")
        if not collab_ch:
            await interaction.response.send_message("Collab board channel not configured.", ephemeral=True)
            return

        e = discord.Embed(
            title="🤝 Collab Request",
            description=f"{interaction.user.mention} is looking for a collab partner!",
            color=0x8B2BE2
        )
        e.set_thumbnail(url=interaction.user.display_avatar.url)
        e.add_field(name="🎯 Their Skill", value=self.skill.value, inline=True)
        e.add_field(name="🔍 Looking For", value=self.looking_for.value, inline=True)
        e.add_field(name="🎬 Project Type", value=self.project_type.value, inline=False)
        e.add_field(name="⏰ Timeline", value=self.timeline.value, inline=True)
        e.add_field(name="📩 Contact", value=self.contact.value, inline=True)
        e.set_footer(text="React 🤝 to express interest • CrazieBot will notify the poster daily")
        e.timestamp = now_utc()

        collab_role = get_role(interaction.guild, "ROLE_COLLABS_PING_ID")
        ping = collab_role.mention if collab_role else ""
        msg = await collab_ch.send(content=ping, embed=e)
        await msg.add_reaction("🤝")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO collab_posts (user_id, skill, looking_for, project_type, timeline, contact, message_id) VALUES (?,?,?,?,?,?,?)",
                (interaction.user.id, self.skill.value, self.looking_for.value,
                 self.project_type.value, self.timeline.value, self.contact.value, msg.id)
            )
            await db.commit()

        await interaction.response.send_message("Collab request posted! People can react 🤝 to show interest.", ephemeral=True)


class TutorialModal(discord.ui.Modal, title="Post a Tutorial"):
    title_field = discord.ui.TextInput(label="Tutorial Title", max_length=100)
    skill_level = discord.ui.TextInput(label="Skill Level", max_length=30, placeholder="Beginner / Intermediate / Advanced")
    tools = discord.ui.TextInput(label="Tools Used", max_length=100, placeholder="e.g. Premiere Pro, Python, Blender")
    description = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph, max_length=500)
    link = discord.ui.TextInput(label="Resource Link (optional)", required=False, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        tutorial_ch = get_channel(interaction.guild, "TUTORIAL_DROPS_CHANNEL_ID")
        if not tutorial_ch:
            await interaction.response.send_message("Tutorial channel not configured.", ephemeral=True)
            return

        e = discord.Embed(title=f"📚 {self.title_field.value}", color=0x3498DB)
        e.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
        e.add_field(name="📊 Skill Level", value=self.skill_level.value, inline=True)
        e.add_field(name="🛠️ Tools Used", value=self.tools.value, inline=True)
        e.add_field(name="📋 Description", value=self.description.value, inline=False)
        if self.link.value:
            e.add_field(name="🔗 Resource", value=self.link.value, inline=False)
        e.set_footer(text="React 🔖 to get the link sent to your DMs • CrazieBot")
        e.timestamp = now_utc()

        content_role = get_role(interaction.guild, "ROLE_CONTENT_DROPS_PING_ID")
        ping = content_role.mention if content_role else ""
        msg = await tutorial_ch.send(content=ping, embed=e)
        await msg.add_reaction("🔖")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO bot_config (key_name, value) VALUES (?,?)",
                (f"tutorial_{msg.id}", self.link.value or "")
            )
            await db.commit()

        await interaction.response.send_message("Tutorial posted! Members can react 🔖 to get the link.", ephemeral=True)


class Content(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.stream_check.start()
        self.collab_interest_notify.start()

    def cog_unload(self):
        self.stream_check.cancel()
        self.collab_interest_notify.cancel()

    # ── Showcase reactions ────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        ch_ids = [os.getenv(k) for k in SHOWCASE_CHANNELS if os.getenv(k)]
        if str(message.channel.id) in ch_ids:
            try:
                await message.add_reaction("🔥")
                await message.add_reaction("⭐")
            except Exception:
                pass
            await register_showcase_post(message.author.id, message.channel.id, message.id)
            await ensure_badge(message.author.id, "Crazie Creator")

    @commands.Cog.listener()
    async def on_reaction_add(self, reaction: discord.Reaction, user: discord.User):
        if user.bot:
            return
        if str(reaction.emoji) == "⭐":
            ch_ids = [os.getenv(k) for k in SHOWCASE_CHANNELS if os.getenv(k)]
            if str(reaction.message.channel.id) in ch_ids:
                stars = await add_showcase_star(reaction.message.id)
                if reaction.message.guild:
                    author = reaction.message.author
                    data = await get_or_create_member(author.id, reaction.message.guild.id)
                    await add_coins(author.id, reaction.message.guild.id, 5)

        if str(reaction.emoji) == "🔖":
            if not isinstance(user, discord.Member):
                return
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    "SELECT value FROM bot_config WHERE key_name = ?",
                    (f"tutorial_{reaction.message.id}",)
                )
                row = await cur.fetchone()
            if row and row[0]:
                try:
                    e = discord.Embed(
                        title="🔖 Tutorial Link",
                        description=f"Here's the resource from the tutorial you bookmarked:\n\n{row[0]}",
                        color=0x3498DB
                    )
                    await user.send(embed=e)
                except discord.Forbidden:
                    pass

        if str(reaction.emoji) == "🤝":
            if not isinstance(user, discord.Member):
                return
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    "SELECT id, user_id FROM collab_posts WHERE message_id = ? AND active = 1",
                    (reaction.message.id,)
                )
                row = await cur.fetchone()
                if row:
                    try:
                        await db.execute(
                            "INSERT OR IGNORE INTO collab_interests (post_id, user_id) VALUES (?,?)",
                            (row[0], user.id)
                        )
                        await db.commit()
                    except Exception:
                        pass

    # ── Collab posts ──────────────────────────────────────────────────────

    @app_commands.command(name="collab_post", description="Post a collab request to the board.")
    async def collab_post(self, interaction: discord.Interaction):
        await interaction.response.send_modal(CollabModal())

    @app_commands.command(name="collab_close", description="Close your active collab post.")
    async def collab_close(self, interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT id FROM collab_posts WHERE user_id = ? AND active = 1", (interaction.user.id,)
            )
            row = await cur.fetchone()
            if not row:
                await interaction.response.send_message("No active collab post found.", ephemeral=True)
                return
            await db.execute("UPDATE collab_posts SET active = 0 WHERE id = ?", (row[0],))
            await db.commit()
            collab_count_cur = await db.execute(
                "SELECT COUNT(*) FROM collab_interests WHERE post_id = ? AND notified = 1", (row[0],)
            )
            count = (await collab_count_cur.fetchone())[0]

        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        new_count = data.get("collab_accepts", 0) + 1
        await add_coins(interaction.user.id, interaction.guild.id, new_count * 10)
        if new_count >= 3:
            await ensure_badge(interaction.user.id, "Collab King")

        await interaction.response.send_message(
            f"Collab post closed. **{count}** people were notified as interested.", ephemeral=True
        )

    # ── Tutorial drops ────────────────────────────────────────────────────

    @app_commands.command(name="tutorial_post", description="[Staff/Creator] Post a tutorial to the drops channel.")
    async def tutorial_post(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TutorialModal())

    # ── Stream registrations ──────────────────────────────────────────────

    @app_commands.command(name="register_stream", description="Register your Twitch channel for live alerts.")
    @app_commands.describe(channel_name="Your Twitch channel name")
    async def register_stream(self, interaction: discord.Interaction, channel_name: str):
        streamer_role = get_role(interaction.guild, "ROLE_STREAMER_ID")
        if streamer_role and streamer_role not in interaction.user.roles:
            await interaction.response.send_message("You need the Streamer role to register alerts.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO stream_registrations (user_id, platform, channel_name) VALUES (?,?,?)",
                (interaction.user.id, "twitch", channel_name.lower())
            )
            await db.commit()
        await interaction.response.send_message(
            f"Stream alerts registered for Twitch channel **{channel_name}**! "
            "The bot checks every 3 minutes. Go live and we'll shout you out 🔴", ephemeral=True
        )

    # ── Stream check loop ─────────────────────────────────────────────────

    @tasks.loop(minutes=3)
    async def stream_check(self):
        client_id = os.getenv("TWITCH_CLIENT_ID")
        client_secret = os.getenv("TWITCH_CLIENT_SECRET")
        if not client_id or not client_secret:
            return

        token = await self._get_twitch_token(client_id, client_secret)
        if not token:
            return

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM stream_registrations WHERE platform = 'twitch'")
            registrations = [dict(r) for r in await cur.fetchall()]

        for reg in registrations:
            for guild in self.bot.guilds:
                member = guild.get_member(reg["user_id"])
                if not member:
                    continue
                try:
                    stream_data = await self._check_twitch(reg["channel_name"], token, client_id)
                    is_live = stream_data is not None

                    if is_live and not reg["is_live"]:
                        await self._post_stream_alert(guild, member, stream_data, reg)
                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE stream_registrations SET is_live = 1 WHERE user_id = ? AND platform = 'twitch'",
                                (reg["user_id"],)
                            )
                            await db.commit()
                    elif not is_live and reg["is_live"]:
                        await self._remove_stream_alert(guild, reg)
                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE stream_registrations SET is_live = 0, alert_msg_id = NULL WHERE user_id = ? AND platform = 'twitch'",
                                (reg["user_id"],)
                            )
                            await db.commit()
                except Exception:
                    continue

    async def _get_twitch_token(self, client_id: str, client_secret: str) -> str:
        global _twitch_token, _twitch_token_exp
        import time
        if _twitch_token and time.time() < _twitch_token_exp:
            return _twitch_token
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(TWITCH_TOKEN_URL, params={
                    "client_id": client_id, "client_secret": client_secret, "grant_type": "client_credentials"
                }) as resp:
                    data = await resp.json()
                    _twitch_token = data.get("access_token", "")
                    _twitch_token_exp = time.time() + data.get("expires_in", 3600) - 60
                    return _twitch_token
        except Exception:
            return ""

    async def _check_twitch(self, channel_name: str, token: str, client_id: str):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    TWITCH_STREAM_URL,
                    params={"user_login": channel_name},
                    headers={"Authorization": f"Bearer {token}", "Client-Id": client_id}
                ) as resp:
                    data = await resp.json()
                    streams = data.get("data", [])
                    return streams[0] if streams else None
        except Exception:
            return None

    async def _post_stream_alert(self, guild: discord.Guild, member: discord.Member, stream_data: dict, reg: dict):
        live_ch = get_channel(guild, "LIVE_ALERTS_CHANNEL_ID")
        if not live_ch:
            return
        stream_role = get_role(guild, "ROLE_STREAM_ALERTS_PING_ID")
        ping = stream_role.mention if stream_role else ""

        e = discord.Embed(
            title=f"🔴 {member.display_name} is LIVE!",
            description=stream_data.get("title", "No title"),
            url=f"https://twitch.tv/{reg['channel_name']}",
            color=0x9146FF
        )
        e.set_thumbnail(url=member.display_avatar.url)
        e.add_field(name="🎮 Game", value=stream_data.get("game_name", "Unknown"), inline=True)
        e.add_field(name="👥 Viewers", value=f"{stream_data.get('viewer_count', 0):,}", inline=True)
        e.add_field(name="📺 Watch Now", value=f"[Click here](https://twitch.tv/{reg['channel_name']})", inline=False)
        e.set_footer(text="CrazieBot • CrazieCast Stream Alerts")
        e.timestamp = now_utc()

        msg = await live_ch.send(content=ping, embed=e)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE stream_registrations SET alert_msg_id = ? WHERE user_id = ? AND platform = 'twitch'",
                (msg.id, member.id)
            )
            await db.commit()

    async def _remove_stream_alert(self, guild: discord.Guild, reg: dict):
        if not reg.get("alert_msg_id"):
            return
        live_ch = get_channel(guild, "LIVE_ALERTS_CHANNEL_ID")
        if not live_ch:
            return
        try:
            msg = await live_ch.fetch_message(reg["alert_msg_id"])
            await msg.delete()
        except Exception:
            pass

    @tasks.loop(hours=24)
    async def collab_interest_notify(self):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM collab_posts WHERE active = 1")
            posts = [dict(r) for r in await cur.fetchall()]

        for post in posts:
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute(
                    "SELECT user_id FROM collab_interests WHERE post_id = ? AND notified = 0",
                    (post["id"],)
                )
                interested = [r["user_id"] for r in await cur.fetchall()]
                if interested:
                    await db.execute(
                        "UPDATE collab_interests SET notified = 1 WHERE post_id = ? AND notified = 0",
                        (post["id"],)
                    )
                    await db.commit()

            if not interested:
                continue

            for guild in self.bot.guilds:
                poster = guild.get_member(post["user_id"])
                if not poster:
                    continue
                names = []
                for uid in interested:
                    m = guild.get_member(uid)
                    if m:
                        names.append(f"{m.mention} ({m.display_name})")
                try:
                    e = discord.Embed(
                        title="🤝 New Collab Interests!",
                        description=(
                            f"**{len(names)} people** reacted with 🤝 to your collab post!\n\n"
                            + "\n".join(names[:10])
                            + ("\n*(and more...)*" if len(names) > 10 else "")
                        ),
                        color=0x8B2BE2
                    )
                    e.set_footer(text="CrazieBot • Use /collab_close when you've found your match")
                    await poster.send(embed=e)
                except discord.Forbidden:
                    pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Content(bot))
