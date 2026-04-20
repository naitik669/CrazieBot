import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import json
import random
from datetime import datetime, timezone, timedelta

from utils.database import (
    add_xp, get_or_create_member, get_rank, update_member,
    get_leaderboard, ensure_badge, xp_progress, get_config, add_coins
)
from utils.rank_card import generate_rank_card
from utils.helpers import (
    get_channel, get_role, get_level_title, get_level_role_env,
    LEVEL_ROLES_MAP, LEVELUP_HYPE, progress_bar, now_utc
)
from utils.embeds import levelup_embed, level_embed, celebrate


MILESTONE_LEVELS = {20, 35, 50, 75, 100}
MILESTONE_COINS  = {20: 200, 35: 300, 50: 500, 75: 750, 100: 2000}

XP_COOLDOWNS: dict[int, float] = {}


class Leveling(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.vc_tracker: dict[int, float] = {}
        self.vc_loop.start()

    def cog_unload(self):
        self.vc_loop.cancel()

    # ── Message XP ──────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        member_data = await get_or_create_member(message.author.id, message.guild.id)
        chill_role = get_role(message.guild, "ROLE_CHILL_GUY_ID")
        if chill_role and chill_role not in message.author.roles:
            return

        cooldown = float(await get_config("xp_cooldown_seconds", "60"))
        last = XP_COOLDOWNS.get(message.author.id, 0)
        now_ts = now_utc().timestamp()
        if now_ts - last < cooldown:
            return
        XP_COOLDOWNS[message.author.id] = now_ts

        multiplier = float(await get_config("xp_multiplier", "1.0"))
        double_xp_until = member_data.get("double_xp_until")
        if double_xp_until:
            try:
                exp = datetime.fromisoformat(double_xp_until)
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if now_utc() < exp:
                    multiplier *= 2.0
            except Exception:
                pass

        base_xp = int(await get_config("xp_per_message", "15"))
        xp_gain = int(base_xp * multiplier)
        result = await add_xp(message.author.id, message.guild.id, xp_gain)

        coins_per_msg = int(await get_config("coins_per_message", "2"))
        await add_coins(message.author.id, message.guild.id, coins_per_msg)

        await update_member(message.author.id, messages_sent=member_data.get("messages_sent", 0) + 1)

        if message.author.id not in [m.id for m in message.guild.members]:
            return

        if result["leveled_up"]:
            await self._handle_level_up(message.author, message.guild, result["new_level"])

        if member_data.get("first_message_done", 0) == 0:
            await ensure_badge(message.author.id, "First Post")
            await update_member(message.author.id, first_message_done=1)

    # ── Voice XP ────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return
        if before.channel is None and after.channel is not None:
            self.vc_tracker[member.id] = now_utc().timestamp()
        elif before.channel is not None and after.channel is None:
            joined_at = self.vc_tracker.pop(member.id, None)
            if joined_at:
                minutes = int((now_utc().timestamp() - joined_at) / 60)
                if minutes > 0:
                    await self._award_vc_xp(member, minutes)

    @tasks.loop(minutes=5)
    async def vc_loop(self):
        for guild in self.bot.guilds:
            for vc in guild.voice_channels:
                for member in vc.members:
                    if member.bot:
                        continue
                    joined_at = self.vc_tracker.get(member.id)
                    if joined_at:
                        minutes = int((now_utc().timestamp() - joined_at) / 60)
                        if minutes >= 5:
                            await self._award_vc_xp(member, 5)
                            self.vc_tracker[member.id] = now_utc().timestamp()

    async def _award_vc_xp(self, member: discord.Member, minutes: int):
        per_min = int(await get_config("xp_per_vc_minute", "3"))
        coins_per_min = int(await get_config("coins_per_vc_minute", "1"))
        gain = per_min * minutes
        result = await add_xp(member.id, member.guild.id, gain)
        await add_coins(member.id, member.guild.id, coins_per_min * minutes)
        m = await get_or_create_member(member.id, member.guild.id)
        await update_member(member.id, vc_minutes=m.get("vc_minutes", 0) + minutes)
        if result["leveled_up"]:
            await self._handle_level_up(member, member.guild, result["new_level"])
        if m.get("vc_minutes", 0) >= 600:
            await ensure_badge(member.id, "Voice Addict")

    # ── Level up handler ────────────────────────────────────────────────────

    async def _handle_level_up(self, member: discord.Member, guild: discord.Guild, new_level: int):
        title = get_level_title(new_level)
        hype = random.choice(LEVELUP_HYPE)
        member_data = await get_or_create_member(member.id, guild.id)
        _, xp_current, xp_needed = xp_progress(member_data["xp"])

        embed = levelup_embed(member, new_level, hype, title, xp_current, xp_needed)
        level_ch = get_channel(guild, "LEVEL_UP_CHANNEL_ID")

        gold = new_level >= 100
        rank = await get_rank(member.id)
        badges = json.loads(member_data.get("badges", "[]"))
        try:
            buf = await generate_rank_card(
                member.display_name,
                str(member.display_avatar.url),
                new_level,
                member_data["xp"],
                member_data["coins"],
                rank,
                gold=gold,
                badges=badges,
            )
            file = discord.File(buf, filename="rank_card.png")
            embed.set_image(url="attachment://rank_card.png")
        except Exception:
            file = None

        if level_ch:
            if file:
                await level_ch.send(content=member.mention, embed=embed, file=file)
            else:
                await level_ch.send(content=member.mention, embed=embed)

        if new_level >= 100:
            await update_member(member.id, rank_card_gold=1)

        await self._assign_level_role(member, guild, new_level)

        if new_level in MILESTONE_LEVELS:
            bonus = MILESTONE_COINS.get(new_level, 0)
            await add_coins(member.id, guild.id, bonus)
            ann_ch = get_channel(guild, "ANNOUNCEMENTS_CHANNEL_ID")
            if ann_ch:
                e = celebrate(
                    f"🎊 {member.display_name} hit Level {new_level}!",
                    f"{member.mention} just reached **Level {new_level}** — *{title}*!\n\n"
                    f"Gifted **{bonus} CrazieCoins** for the milestone. The Crazie Army rises."
                )
                e.set_thumbnail(url=member.display_avatar.url)
                await ann_ch.send(embed=e)

    async def _assign_level_role(self, member: discord.Member, guild: discord.Guild, new_level: int):
        new_env = get_level_role_env(new_level)
        new_role = get_role(guild, new_env) if new_env else None

        for threshold, env_key in LEVEL_ROLES_MAP.items():
            if threshold != new_level:
                old_role = get_role(guild, env_key)
                if old_role and old_role in member.roles:
                    try:
                        await member.remove_roles(old_role, reason="Level role update")
                    except Exception:
                        pass

        if new_role and new_role not in member.roles:
            try:
                await member.add_roles(new_role, reason=f"Level {new_level} role assigned")
            except Exception:
                pass

    # ── Slash commands ───────────────────────────────────────────────────────

    @app_commands.command(name="rank", description="See your rank card.")
    @app_commands.describe(member="Member to check (default: yourself)")
    async def rank(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        await interaction.response.defer()
        data = await get_or_create_member(target.id, interaction.guild.id)
        rank = await get_rank(target.id)
        _, xp_current, xp_needed = xp_progress(data["xp"])
        badges = json.loads(data.get("badges", "[]"))
        gold = data.get("rank_card_gold", 0) == 1

        try:
            buf = await generate_rank_card(
                target.display_name,
                str(target.display_avatar.url),
                data["level"],
                data["xp"],
                data["coins"],
                rank,
                gold=gold,
                badges=badges,
            )
            file = discord.File(buf, filename="rank_card.png")
            e = level_embed(f"📊 {target.display_name}'s Rank Card")
            e.set_image(url="attachment://rank_card.png")
            await interaction.followup.send(embed=e, file=file)
        except Exception as ex:
            e = level_embed(f"📊 {target.display_name}")
            e.add_field(name="Level", value=str(data["level"]), inline=True)
            e.add_field(name="XP", value=f"{data['xp']:,}", inline=True)
            e.add_field(name="Rank", value=f"#{rank}", inline=True)
            e.add_field(name="Progress", value=progress_bar(xp_current, xp_needed), inline=False)
            await interaction.followup.send(embed=e)

    @app_commands.command(name="leaderboard", description="See the XP leaderboard.")
    async def leaderboard(self, interaction: discord.Interaction):
        await interaction.response.defer()
        top = await get_leaderboard(interaction.guild.id, 10)
        e = level_embed("🏆 XP Leaderboard", "The top climbers in CrazieCast. You coming for them?")
        for i, row in enumerate(top, 1):
            user = interaction.guild.get_member(row["user_id"])
            name = user.display_name if user else f"User #{row['user_id']}"
            medal = ["🥇", "🥈", "🥉"][i - 1] if i <= 3 else f"#{i}"
            e.add_field(
                name=f"{medal} {name}",
                value=f"Level **{row['level']}** — {row['xp']:,} XP",
                inline=False
            )
        await interaction.followup.send(embed=e)

    @app_commands.command(name="badges", description="View your earned and locked badges.")
    @app_commands.describe(member="Member to check (default: yourself)")
    async def badges_cmd(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        data = await get_or_create_member(target.id, interaction.guild.id)
        earned = json.loads(data.get("badges", "[]"))

        all_badges = {
            "First Post": ("✍️", "Send your first message"),
            "Voice Addict": ("🎙️", "Spend 10 hours in voice channels"),
            "Grinder": ("⚙️", "7-day message streak"),
            "Crazie Creator": ("🎨", "Post in a showcase channel"),
            "Event Warrior": ("🏅", "Join 3 events"),
            "Quest Master": ("🗺️", "Complete 20 quests"),
            "Rich Crazie": ("💰", "Hold 1,000+ CrazieCoins at once"),
            "OG": ("👑", "Be in the server for 6+ months"),
            "Booster Badge": ("🚀", "Boost the server"),
            "Collab King": ("🤝", "3 accepted collab posts"),
            "Mystery Maven": ("🎭", "Open a mystery box"),
        }

        e = level_embed(f"🎖️ {target.display_name}'s Badges")
        for badge, (icon, desc) in all_badges.items():
            if badge in earned:
                e.add_field(name=f"{icon} **{badge}** ✅", value=desc, inline=True)
            else:
                e.add_field(name=f"🔒 {badge}", value=f"*{desc}*", inline=True)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="wrapped", description="Your personal CrazieCast Wrapped.")
    async def wrapped(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        e = level_embed(
            f"🎁 {interaction.user.display_name}'s CrazieCast Wrapped",
            "Everything that made your 2024 here."
        )
        e.set_thumbnail(url=interaction.user.display_avatar.url)
        e.add_field(name="💬 Messages Sent", value=f"{data.get('messages_sent', 0):,}", inline=True)
        e.add_field(name="🎙️ VC Hours", value=f"{data.get('vc_minutes', 0) // 60:,}h", inline=True)
        e.add_field(name="💰 Coins Earned", value=f"{data.get('coins_earned_total', 0):,}", inline=True)
        e.add_field(name="🛍️ Coins Spent", value=f"{data.get('coins_spent_total', 0):,}", inline=True)
        e.add_field(name="🗺️ Quests Done", value=str(data.get("quests_completed", 0)), inline=True)
        e.add_field(name="🏅 Events Joined", value=str(data.get("events_joined", 0)), inline=True)
        e.add_field(name="🎨 Showcase Stars", value=str(data.get("showcase_stars", 0)), inline=True)
        e.add_field(name="📈 Level", value=str(data.get("level", 0)), inline=True)
        e.add_field(name="⚠️ Warnings", value=str(data.get("warnings", 0)), inline=True)
        badges = json.loads(data.get("badges", "[]"))
        e.add_field(name="🎖️ Badges", value=", ".join(badges) if badges else "None yet", inline=False)
        await interaction.followup.send(embed=e, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Leveling(bot))
