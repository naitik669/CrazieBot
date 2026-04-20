import discord
from discord.ext import commands, tasks
from discord import app_commands
import json
from datetime import datetime, timezone, timedelta

import aiosqlite
from utils.database import (
    DB_PATH, get_or_create_member, get_config, get_today_stats,
    get_leaderboard, get_coin_leaderboard
)
from utils.helpers import get_channel, is_staff, is_admin, now_utc
from utils.embeds import info, success, error, economy, mod_embed
from utils.rank_card import generate_rank_card
from utils.database import xp_progress


class Config(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.stats_update.start()

    def cog_unload(self):
        self.stats_update.cancel()

    # ── Server stats auto-update ─────────────────────────────────────────

    @tasks.loop(hours=1)
    async def stats_update(self):
        for guild in self.bot.guilds:
            await self._update_server_stats(guild)

    async def _update_server_stats(self, guild: discord.Guild):
        stats_ch = get_channel(guild, "SERVER_STATS_CHANNEL_ID")
        if not stats_ch:
            return

        today_stats = await get_today_stats(guild.id)
        online = sum(1 for m in guild.members if m.status != discord.Status.offline and not m.bot)
        yesterday = (now_utc() - timedelta(days=1)).strftime("%Y-%m-%d")
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT COUNT(*) FROM members WHERE guild_id = ? AND join_date >= ?",
                (guild.id, yesterday)
            )
            new_joins = (await cur.fetchone())[0] or 0
            cur = await db.execute("SELECT SUM(coins) FROM members WHERE guild_id = ?", (guild.id,))
            total_coins = (await cur.fetchone())[0] or 0

        e = discord.Embed(title="📊 CrazieCast Server Stats", color=0x8B2BE2)
        e.add_field(name="👥 Total Members", value=f"**{guild.member_count:,}**", inline=True)
        e.add_field(name="🟢 Online Now", value=f"**{online:,}**", inline=True)
        e.add_field(name="🆕 New Joins (24h)", value=f"**{new_joins:,}**", inline=True)
        e.add_field(name="💬 Messages Today", value=f"**{today_stats.get('total_messages', 0):,}**", inline=True)
        e.add_field(name="💰 Coins in Circulation", value=f"**{total_coins:,}**", inline=True)

        if today_stats.get("top_channel"):
            ch = guild.get_channel(today_stats["top_channel"])
            e.add_field(name="🔥 Most Active Channel", value=ch.mention if ch else "Unknown", inline=True)

        if today_stats.get("top_users"):
            top_str = "\n".join(
                f"{i + 1}. {f'<@{uid}>' if guild.get_member(uid) else f'User #{uid}'}"
                for i, uid in enumerate(today_stats["top_users"])
            )
            e.add_field(name="🏆 Most Active Members", value=top_str, inline=False)

        e.set_footer(text="CrazieBot • Updates every hour")
        e.timestamp = now_utc()

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT value FROM bot_config WHERE key_name = 'server_stats_msg_id'")
            row = await cur.fetchone()
            msg_id = int(row[0]) if row else None

        if msg_id:
            try:
                msg = await stats_ch.fetch_message(msg_id)
                await msg.edit(embed=e)
                return
            except Exception:
                pass

        msg = await stats_ch.send(embed=e)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO bot_config (key_name, value) VALUES ('server_stats_msg_id', ?)",
                (str(msg.id),)
            )
            await db.commit()

    # ── Commands ─────────────────────────────────────────────────────────

    @app_commands.command(name="userinfo", description="Full profile embed for a member.")
    @app_commands.describe(member="Member to look up (default: yourself)")
    async def userinfo(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        data = await get_or_create_member(target.id, interaction.guild.id)
        _, xp_curr, xp_needed = xp_progress(data["xp"])

        e = info(f"Profile — {target.display_name}")
        e.set_thumbnail(url=target.display_avatar.url)
        e.color = 0x3498DB
        e.add_field(name="👤 Username", value=str(target), inline=True)
        e.add_field(name="🆔 ID", value=str(target.id), inline=True)
        e.add_field(name="📅 Joined Server", value=f"<t:{int(target.joined_at.timestamp())}:R>" if target.joined_at else "Unknown", inline=True)
        e.add_field(name="🕰️ Account Created", value=f"<t:{int(target.created_at.timestamp())}:R>", inline=True)
        e.add_field(name="📈 Level", value=str(data["level"]), inline=True)
        e.add_field(name="⚡ XP", value=f"{data['xp']:,}", inline=True)
        e.add_field(name="💰 Coins", value=f"{data.get('coins', 0):,}", inline=True)
        e.add_field(name="⚠️ Warnings", value=str(data.get("warnings", 0)), inline=True)
        badges = json.loads(data.get("badges", "[]"))
        e.add_field(name="🎖️ Badges", value=", ".join(badges) if badges else "None yet", inline=False)
        roles = [r.mention for r in target.roles if r.name != "@everyone"]
        e.add_field(name=f"🏷️ Roles ({len(roles)})", value=" ".join(roles[:10]) or "None", inline=False)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="serverinfo", description="CrazieCast server stats.")
    async def serverinfo(self, interaction: discord.Interaction):
        guild = interaction.guild
        bots = sum(1 for m in guild.members if m.bot)
        e = info(f"Server Info — {guild.name}")
        e.set_thumbnail(url=guild.icon.url if guild.icon else None)
        e.color = 0x3498DB
        e.add_field(name="👥 Members", value=f"{guild.member_count:,} (🤖 {bots} bots)", inline=True)
        e.add_field(name="🚀 Boost Level", value=f"Tier {guild.premium_tier} — {guild.premium_subscription_count} boosts", inline=True)
        e.add_field(name="📅 Created", value=f"<t:{int(guild.created_at.timestamp())}:R>", inline=True)
        e.add_field(name="📢 Channels", value=str(len(guild.channels)), inline=True)
        e.add_field(name="🏷️ Roles", value=str(len(guild.roles)), inline=True)
        e.add_field(name="🌍 Region", value="Global", inline=True)
        top_roles = [r.mention for r in sorted(guild.roles, key=lambda r: r.position, reverse=True)[:5] if r.name != "@everyone"]
        e.add_field(name="👑 Top Roles", value=" ".join(top_roles), inline=False)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="roleinfo", description="Info about a specific role.")
    async def roleinfo(self, interaction: discord.Interaction, role: discord.Role):
        e = info(f"Role Info — {role.name}")
        e.color = role.color.value or 0x3498DB
        e.add_field(name="🆔 ID", value=str(role.id), inline=True)
        e.add_field(name="👥 Members", value=str(len(role.members)), inline=True)
        e.add_field(name="📌 Position", value=str(role.position), inline=True)
        e.add_field(name="🎨 Colour", value=str(role.color), inline=True)
        e.add_field(name="🔔 Mentionable", value="Yes" if role.mentionable else "No", inline=True)
        e.add_field(name="📌 Hoisted", value="Yes" if role.hoist else "No", inline=True)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="activity_report", description="[Staff] Server health report for past 7 or 30 days.")
    @app_commands.describe(days="7 or 30")
    async def activity_report(self, interaction: discord.Interaction, days: int = 7):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)

        since = (now_utc() - timedelta(days=days)).strftime("%Y-%m-%d")
        guild = interaction.guild

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT SUM(count) FROM message_stats WHERE guild_id = ? AND date >= ?",
                (guild.id, since)
            )
            total_messages = (await cur.fetchone())[0] or 0
            cur = await db.execute(
                "SELECT COUNT(*) FROM members WHERE guild_id = ? AND join_date >= ?",
                (guild.id, since)
            )
            new_members = (await cur.fetchone())[0] or 0
            cur = await db.execute(
                "SELECT channel_id, SUM(count) as total FROM message_stats WHERE guild_id = ? AND date >= ? "
                "GROUP BY channel_id ORDER BY total DESC LIMIT 5",
                (guild.id, since)
            )
            top_channels = await cur.fetchall()
            cur = await db.execute(
                "SELECT user_id, SUM(count) as total FROM message_stats WHERE guild_id = ? AND date >= ? "
                "GROUP BY user_id ORDER BY total DESC LIMIT 5",
                (guild.id, since)
            )
            top_users = await cur.fetchall()
            cur = await db.execute(
                "SELECT SUM(coins_earned_total) FROM members WHERE guild_id = ?", (guild.id,)
            )
            total_earned = (await cur.fetchone())[0] or 0

        e = discord.Embed(title=f"📊 Activity Report — Last {days} Days", color=0x8B2BE2)
        e.add_field(name="💬 Total Messages", value=f"{total_messages:,}", inline=True)
        e.add_field(name="🆕 New Members", value=str(new_members), inline=True)
        e.add_field(name="💰 Total Coins Earned", value=f"{total_earned:,}", inline=True)

        if top_channels:
            ch_str = "\n".join(
                f"{i+1}. {guild.get_channel(cid).mention if guild.get_channel(cid) else f'#{cid}'} — {cnt:,} msgs"
                for i, (cid, cnt) in enumerate(top_channels)
            )
            e.add_field(name="🔥 Most Active Channels", value=ch_str, inline=False)

        if top_users:
            user_str = "\n".join(
                f"{i+1}. {f'<@{uid}>' if guild.get_member(uid) else f'User #{uid}'} — {cnt:,} msgs"
                for i, (uid, cnt) in enumerate(top_users)
            )
            e.add_field(name="🏆 Most Active Members", value=user_str, inline=False)

        e.set_footer(text="CrazieBot • Staff Report")
        e.timestamp = now_utc()
        await interaction.followup.send(embed=e, ephemeral=True)

    @app_commands.command(name="config", description="[Admin] Configure bot settings.")
    @app_commands.describe(key="Setting name", value="New value")
    async def config_cmd(self, interaction: discord.Interaction, key: str, value: str):
        if not is_admin(interaction.user):
            await interaction.response.send_message("Admin only.", ephemeral=True)
            return
        from utils.database import set_config
        await set_config(key, value)
        await interaction.response.send_message(embed=success("Config Updated", f"`{key}` = `{value}`"), ephemeral=True)

    @app_commands.command(name="config_view", description="[Admin] View current bot settings.")
    async def config_view(self, interaction: discord.Interaction):
        if not is_admin(interaction.user):
            await interaction.response.send_message("Admin only.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM bot_config ORDER BY key_name")
            rows = [dict(r) for r in await cur.fetchall()]

        e = discord.Embed(title="⚙️ Bot Configuration", color=0x3498DB)
        display_keys = [
            "xp_per_message", "xp_per_vc_minute", "xp_cooldown_seconds",
            "coins_per_message", "xp_multiplier", "daily_base_reward",
            "warn_threshold_timeout", "automod_enabled", "leveling_enabled",
            "economy_enabled", "link_filter_enabled", "creator_of_week_coins",
        ]
        for row in rows:
            if row["key_name"] in display_keys:
                e.add_field(name=f"`{row['key_name']}`", value=row["value"], inline=True)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="add_question", description="[Staff] Add a question to the daily question bank.")
    @app_commands.describe(question="The question to add")
    async def add_question(self, interaction: discord.Interaction, question: str):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("INSERT INTO daily_questions (question) VALUES (?)", (question,))
            await db.commit()
        await interaction.response.send_message(embed=success("Question Added", f"Added: *{question}*"), ephemeral=True)

    @app_commands.command(name="give_coins", description="[Admin] Give CrazieCoins to a member.")
    @app_commands.describe(member="Recipient", amount="Amount to give")
    async def give_coins(self, interaction: discord.Interaction, member: discord.Member, amount: int):
        if not is_admin(interaction.user):
            await interaction.response.send_message("Admin only.", ephemeral=True)
            return
        from utils.database import add_coins
        await add_coins(member.id, interaction.guild.id, amount)
        await interaction.response.send_message(embed=success("Coins Given", f"+**{amount:,}** CrazieCoins → {member.mention}"), ephemeral=True)

    @app_commands.command(name="set_xp", description="[Admin] Set a member's XP directly.")
    @app_commands.describe(member="Target member", xp="XP amount to set")
    async def set_xp(self, interaction: discord.Interaction, member: discord.Member, xp: int):
        if not is_admin(interaction.user):
            await interaction.response.send_message("Admin only.", ephemeral=True)
            return
        from utils.database import update_member, _calc_level
        from utils.database import _calc_level
        new_level = _calc_level(xp)
        await update_member(member.id, xp=xp, level=new_level)
        await interaction.response.send_message(embed=success("XP Set", f"{member.mention} XP → **{xp:,}** (Level {new_level})"), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Config(bot))
