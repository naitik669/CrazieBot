import discord
from discord.ext import commands, tasks
from discord import app_commands
import json
import random
from datetime import datetime, timezone

from utils.database import (
    get_active_quests, get_quest_progress, update_quest_progress,
    get_or_create_member, update_member, add_coins, ensure_badge, get_config
)
from utils.helpers import get_channel, now_utc, next_midnight_utc, next_monday_utc, progress_bar
from utils.embeds import info, success, celebrate
import aiosqlite
from utils.database import DB_PATH


QUEST_TYPES = [
    ("messages", "Send {n} messages", 20, 50, False),
    ("messages", "Send {n} messages today", 50, 100, False),
    ("vc_minutes", "Spend {n} minutes in voice", 30, 75, False),
    ("vc_minutes", "Spend {n} minutes in voice", 60, 120, True),
    ("showcase", "Post in a showcase channel", 1, 60, False),
    ("reactions", "React to {n} posts", 10, 30, False),
    ("commands", "Use {n} bot commands", 5, 40, False),
    ("events", "Join an event", 1, 100, True),
    ("collab", "Post a collab request", 1, 80, True),
    ("daily_claim", "Claim your daily reward {n} times", 3, 90, True),
]


async def seed_quests():
    now_ts = now_utc()
    daily_reset = next_midnight_utc()
    weekly_reset = next_monday_utc()

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM quests WHERE reset_at > ?", (now_ts.isoformat(),))
        row = await cur.fetchone()
        if row[0] >= 7:
            return

        await db.execute("DELETE FROM quests WHERE reset_at <= ?", (now_ts.isoformat(),))
        await db.execute("DELETE FROM quest_progress WHERE quest_id NOT IN (SELECT id FROM quests)")
        await db.commit()

        daily_pool = [q for q in QUEST_TYPES if not q[4]]
        weekly_pool = [q for q in QUEST_TYPES if q[4]]

        random.shuffle(daily_pool)
        random.shuffle(weekly_pool)

        for qt in daily_pool[:5]:
            n = random.choice([qt[2], qt[2] * 2])
            title = qt[1].format(n=n)
            await db.execute(
                "INSERT INTO quests (quest_type, title, description, objective, reward, is_weekly, reset_at) VALUES (?,?,?,?,?,?,?)",
                (qt[0], title, f"Objective: {title}", n, qt[3], 0, daily_reset.isoformat())
            )
        for qt in weekly_pool[:2]:
            n = qt[2]
            title = qt[1].format(n=n)
            await db.execute(
                "INSERT INTO quests (quest_type, title, description, objective, reward, is_weekly, reset_at) VALUES (?,?,?,?,?,?,?)",
                (qt[0], title, f"Weekly: {title}", n, qt[3] * 3, 1, weekly_reset.isoformat())
            )
        await db.commit()


class Quests(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.quest_refresh_loop.start()
        self.quest_board_update.start()

    def cog_unload(self):
        self.quest_refresh_loop.cancel()
        self.quest_board_update.cancel()

    @tasks.loop(minutes=30)
    async def quest_refresh_loop(self):
        await seed_quests()

    @tasks.loop(minutes=15)
    async def quest_board_update(self):
        for guild in self.bot.guilds:
            await self._update_quest_board(guild)

    async def _update_quest_board(self, guild: discord.Guild):
        quest_ch = get_channel(guild, "QUEST_BOARD_CHANNEL_ID")
        if not quest_ch:
            return
        quests = await get_active_quests()
        if not quests:
            return

        daily = [q for q in quests if not q["is_weekly"]]
        weekly = [q for q in quests if q["is_weekly"]]

        e = discord.Embed(title="📋 Quest Board", description="Complete quests, earn CrazieCoins, prove your worth.", color=0x8B2BE2)

        daily_reset = next_midnight_utc()
        weekly_reset = next_monday_utc()

        e.add_field(name=f"⚡ Daily Quests — Resets <t:{int(daily_reset.timestamp())}:R>", value="\u200b", inline=False)
        for q in daily:
            e.add_field(
                name=f"📌 {q['title']}",
                value=f"Reward: **{q['reward']} CrazieCoins**",
                inline=True
            )

        e.add_field(name=f"\n🗓️ Weekly Quests — Resets <t:{int(weekly_reset.timestamp())}:R>", value="\u200b", inline=False)
        for q in weekly:
            e.add_field(
                name=f"🌟 {q['title']}",
                value=f"Reward: **{q['reward']} CrazieCoins**",
                inline=True
            )

        e.set_footer(text="CrazieBot • Use /quests to see your personal progress")
        e.timestamp = now_utc()

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT value FROM bot_config WHERE key_name = 'quest_board_msg_id'")
            row = await cur.fetchone()
            msg_id = int(row[0]) if row else None

        if msg_id:
            try:
                msg = await quest_ch.fetch_message(msg_id)
                await msg.edit(embed=e)
                return
            except Exception:
                pass

        msg = await quest_ch.send(embed=e)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO bot_config (key_name, value) VALUES ('quest_board_msg_id', ?)",
                (str(msg.id),)
            )
            await db.commit()

    @app_commands.command(name="quests", description="Check your personal quest progress.")
    async def quests_cmd(self, interaction: discord.Interaction):
        quests = await get_active_quests()
        if not quests:
            await interaction.response.send_message(embed=info("No Quests", "Quest board is being refreshed. Check back soon."), ephemeral=True)
            return

        e = discord.Embed(title="🗺️ Your Quest Progress", color=0x8B2BE2)
        for q in quests:
            prog = await get_quest_progress(interaction.user.id, q["id"])
            current = prog["progress"]
            done = prog["completed"]
            bar = progress_bar(current, q["objective"], 12)
            status = "✅ DONE" if done else bar
            label = "🌟 Weekly" if q["is_weekly"] else "⚡ Daily"
            e.add_field(
                name=f"{label} — {q['title']}",
                value=f"{status}\nReward: **{q['reward']} CrazieCoins**",
                inline=False
            )
        e.set_footer(text="CrazieBot • CrazieCast — Keep grinding.")
        await interaction.response.send_message(embed=e, ephemeral=True)

    async def increment_quest_type(self, user_id: int, guild_id: int, quest_type: str, amount: int = 1):
        quests = await get_active_quests()
        for q in quests:
            if q["quest_type"] == quest_type:
                completed = await update_quest_progress(user_id, q["id"], amount)
                if completed:
                    await add_coins(user_id, guild_id, q["reward"])
                    member_data = await get_or_create_member(user_id, guild_id)
                    new_count = member_data.get("quests_completed", 0) + 1
                    await update_member(user_id, quests_completed=new_count)
                    if new_count >= 20:
                        await ensure_badge(user_id, "Quest Master")
                    guild = self.bot.get_guild(guild_id)
                    if guild:
                        member = guild.get_member(user_id)
                        if member:
                            try:
                                e = celebrate(
                                    "Quest Complete! 🗺️",
                                    f"You finished: **{q['title']}**\n\n**+{q['reward']} CrazieCoins** rewarded!"
                                )
                                await member.send(embed=e)
                            except discord.Forbidden:
                                pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Quests(bot))
