import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import random
from datetime import datetime, timezone, timedelta

import aiosqlite
from utils.database import DB_PATH, add_coins, get_or_create_member, update_member
from utils.helpers import get_channel, get_role, is_staff, now_utc
from utils.embeds import celebrate, info, error


TRIVIA_NIGHT_QUESTIONS = [
    {"q": "What year was YouTube founded?", "a": "2005"},
    {"q": "How many bits in a byte?", "a": "8"},
    {"q": "What is the main programming language used for Android apps?", "a": "Kotlin"},
    {"q": "What color is a YouTube play button for 1M subs?", "a": "Silver"},
    {"q": "What does FPS stand for in gaming?", "a": "Frames Per Second"},
    {"q": "What's the max level in vanilla Minecraft?", "a": "30"},
    {"q": "Who created Fortnite?", "a": "Epic Games"},
    {"q": "What is the most popular streaming platform for gamers?", "a": "Twitch"},
    {"q": "What does UI stand for?", "a": "User Interface"},
    {"q": "What game popularised the 'Battle Royale' genre?", "a": "PlayerUnknown's Battlegrounds"},
]


class EventJoinView(discord.ui.View):
    def __init__(self, event_id: int):
        super().__init__(timeout=None)
        self.event_id = event_id

    @discord.ui.button(label="🎮 Join Event", style=discord.ButtonStyle.success, custom_id="event_join_btn")
    async def join_event(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute(
                    "INSERT INTO event_participants (event_id, user_id) VALUES (?,?)",
                    (self.event_id, interaction.user.id)
                )
                await db.commit()
                joined = True
            except Exception:
                joined = False

        if joined:
            data = await get_or_create_member(interaction.user.id, interaction.guild.id)
            await update_member(interaction.user.id, events_joined=data.get("events_joined", 0) + 1)
            await interaction.response.send_message(
                "You're registered for the event! You'll get a DM reminder 1 hour before it starts. 🎯",
                ephemeral=True
            )
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT * FROM events WHERE id = ?", (self.event_id,))
                db.row_factory = aiosqlite.Row
                ev = await cur.fetchone()
                if ev:
                    start = datetime.fromisoformat(ev["start_time"])
                    reminder_time = start - timedelta(hours=1)
                    now = now_utc()
                    if reminder_time > now:
                        delay = (reminder_time - now).total_seconds()
                        asyncio.create_task(
                            _send_event_reminder(interaction.user, str(ev["name"]), start, delay)
                        )
        else:
            await interaction.response.send_message("You're already registered for this event!", ephemeral=True)


async def _send_event_reminder(user: discord.User, event_name: str, start_time: datetime, delay: float):
    await asyncio.sleep(delay)
    try:
        e = discord.Embed(
            title="⏰ Event Reminder!",
            description=f"**{event_name}** starts in 1 hour!\n\nHead to the event channel and get ready.",
            color=0xFF6B00
        )
        e.set_footer(text="CrazieBot • CrazieCast")
        await user.send(embed=e)
    except Exception:
        pass


class EventModal(discord.ui.Modal, title="Create an Event"):
    name = discord.ui.TextInput(label="Event Name", max_length=100)
    description = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph, max_length=500)
    event_time = discord.ui.TextInput(label="Date & Time (e.g. 2025-01-15 20:00 UTC)", max_length=50)
    prize = discord.ui.TextInput(label="Prize (coins amount)", max_length=20)
    requirements = discord.ui.TextInput(label="Entry Requirements (optional)", required=False, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            start_dt = datetime.strptime(self.event_time.value.strip(), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        except ValueError:
            await interaction.response.send_message(embed=error("Invalid Format", "Use: `YYYY-MM-DD HH:MM UTC`"), ephemeral=True)
            return

        try:
            prize_coins = int(self.prize.value.strip())
        except ValueError:
            prize_coins = 0

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO events (name, description, event_type, prize_coins, start_time, requirements, created_by) VALUES (?,?,?,?,?,?,?)",
                (self.name.value, self.description.value, "general", prize_coins, start_dt.isoformat(),
                 self.requirements.value or None, interaction.user.id)
            )
            await db.commit()
            cur = await db.execute("SELECT last_insert_rowid()")
            event_id = (await cur.fetchone())[0]

        e = discord.Embed(
            title=f"🎉 {self.name.value}",
            description=self.description.value,
            color=0xFF6B00
        )
        e.add_field(name="📅 Starts", value=f"<t:{int(start_dt.timestamp())}:F>", inline=True)
        e.add_field(name="💰 Prize", value=f"**{prize_coins:,} CrazieCoins**", inline=True)
        if self.requirements.value:
            e.add_field(name="📋 Requirements", value=self.requirements.value, inline=False)
        e.add_field(name="⏳ Countdown", value=f"<t:{int(start_dt.timestamp())}:R>", inline=False)
        e.set_footer(text="CrazieBot • CrazieCast — Click Join Event to register!")

        ann_ch = get_channel(interaction.guild, "EVENT_ANNOUNCEMENTS_CHANNEL_ID")
        notif_role = get_role(interaction.guild, "ROLE_EVENTS_PING_ID")
        ping = notif_role.mention if notif_role else ""
        view = EventJoinView(event_id)
        if ann_ch:
            msg = await ann_ch.send(content=ping, embed=e, view=view)
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("UPDATE events SET embed_msg_id = ? WHERE id = ?", (msg.id, event_id))
                await db.commit()

        await interaction.response.send_message(f"Event **{self.name.value}** created and posted!", ephemeral=True)


class GiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: int):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id

    @discord.ui.button(label="🎁 Enter Giveaway", style=discord.ButtonStyle.success, custom_id="giveaway_enter_btn")
    async def enter(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT * FROM giveaways WHERE id = ? AND active = 1", (self.giveaway_id,))
            giveaway = await cur.fetchone()
            if not giveaway:
                await interaction.response.send_message("This giveaway has ended!", ephemeral=True)
                return
            try:
                await db.execute(
                    "INSERT INTO giveaway_entries (giveaway_id, user_id) VALUES (?,?)",
                    (self.giveaway_id, interaction.user.id)
                )
                await db.commit()
                await interaction.response.send_message("You're entered! Good luck! 🍀", ephemeral=True)
            except Exception:
                await interaction.response.send_message("You're already entered!", ephemeral=True)


class EventsSystem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.giveaway_check.start()
        self.event_check.start()

    def cog_unload(self):
        self.giveaway_check.cancel()
        self.event_check.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT id FROM giveaways WHERE active = 1")
            rows = await cur.fetchall()
        for row in rows:
            self.bot.add_view(GiveawayView(row["id"]))

    @app_commands.command(name="create_event", description="[Staff] Create a new server event.")
    async def create_event(self, interaction: discord.Interaction):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        await interaction.response.send_modal(EventModal())

    @app_commands.command(name="end_event", description="[Staff] End an active event and award prizes.")
    @app_commands.describe(event_id="Event ID to end", winner_id="Winner's user ID (optional)")
    async def end_event(self, interaction: discord.Interaction, event_id: int, winner_id: str = None):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM events WHERE id = ?", (event_id,))
            ev = await cur.fetchone()
            if not ev:
                await interaction.response.send_message("Event not found.", ephemeral=True)
                return

        guild = interaction.guild
        if winner_id:
            try:
                winner = await guild.fetch_member(int(winner_id))
            except Exception:
                winner = None
        else:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT user_id FROM event_participants WHERE event_id = ?", (event_id,))
                participants = await cur.fetchall()
            if participants:
                w_id = random.choice(participants)[0]
                try:
                    winner = await guild.fetch_member(w_id)
                except Exception:
                    winner = None
            else:
                winner = None

        if winner:
            await add_coins(winner.id, guild.id, ev["prize_coins"])
            event_champ_role = get_role(guild, "ROLE_EVENT_CHAMPION_ID")
            if event_champ_role:
                try:
                    await winner.add_roles(event_champ_role)
                    asyncio.create_task(_remove_event_champ_role(winner, event_champ_role, 7 * 24 * 3600))
                except Exception:
                    pass

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE events SET active = 0, winner_id = ? WHERE id = ?",
                (winner.id if winner else None, event_id)
            )
            await db.commit()

        ann_ch = get_channel(guild, "ANNOUNCEMENTS_CHANNEL_ID")
        if ann_ch:
            e = celebrate(
                f"🏆 Event Over — {ev['name']}",
                (f"And the winner is... **{winner.mention}**! 🎉\n\n"
                 f"They've been awarded **{ev['prize_coins']:,} CrazieCoins** and the Event Champion role for 7 days!")
                if winner else f"**{ev['name']}** has ended! Thanks to everyone who participated."
            )
            await ann_ch.send(embed=e)

        await interaction.response.send_message("Event ended.", ephemeral=True)

    @app_commands.command(name="giveaway", description="[Staff] Start a giveaway.")
    @app_commands.describe(prize="Prize description", coins="CrazieCoins prize amount", duration="Duration (e.g. 1h, 24h)", requirements="Entry requirements (optional)")
    async def giveaway(self, interaction: discord.Interaction, prize: str, coins: int, duration: str, requirements: str = None):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        from utils.helpers import parse_duration
        secs = parse_duration(duration)
        if not secs:
            await interaction.response.send_message("Invalid duration format.", ephemeral=True)
            return

        end_time = now_utc() + timedelta(seconds=secs)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO giveaways (prize, prize_coins, end_time, requirements, created_by) VALUES (?,?,?,?,?)",
                (prize, coins, end_time.isoformat(), requirements, interaction.user.id)
            )
            await db.commit()
            cur = await db.execute("SELECT last_insert_rowid()")
            giveaway_id = (await cur.fetchone())[0]

        e = discord.Embed(
            title="🎁 GIVEAWAY TIME!",
            description=(
                f"**Prize:** {prize}\n"
                f"**CrazieCoins:** {coins:,} 💰\n"
                f"**Ends:** <t:{int(end_time.timestamp())}:R>\n"
                + (f"**Requirements:** {requirements}" if requirements else "")
            ),
            color=0xFF6B00
        )
        e.set_footer(text="CrazieBot • CrazieCast — Click to enter!")
        e.timestamp = now_utc()

        notif_role = get_role(interaction.guild, "ROLE_GIVEAWAYS_PING_ID")
        ping = notif_role.mention if notif_role else ""
        view = GiveawayView(giveaway_id)
        msg = await interaction.channel.send(content=ping, embed=e, view=view)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE giveaways SET message_id = ? WHERE id = ?", (msg.id, giveaway_id))
            await db.commit()

        await interaction.response.send_message("Giveaway started!", ephemeral=True)

    @tasks.loop(minutes=1)
    async def giveaway_check(self):
        now = now_utc()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM giveaways WHERE active = 1 AND end_time <= ?", (now.isoformat(),))
            ended = [dict(r) for r in await cur.fetchall()]

        for gw in ended:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT user_id FROM giveaway_entries WHERE giveaway_id = ?", (gw["id"],))
                entries = await cur.fetchall()
                await db.execute("UPDATE giveaways SET active = 0 WHERE id = ?", (gw["id"],))
                await db.commit()

            if not entries:
                continue

            winner_row = random.choice(entries)
            winner_id = winner_row[0]
            await add_coins(winner_id, 0, gw["prize_coins"])

            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("UPDATE giveaways SET winner_id = ? WHERE id = ?", (winner_id, gw["id"]))
                await db.commit()

            for guild in self.bot.guilds:
                winner = guild.get_member(winner_id)
                if winner:
                    e = celebrate(
                        "🎉 Giveaway Winner!",
                        f"**{winner.mention}** won the giveaway!\n\n"
                        f"**Prize:** {gw['prize']}\n"
                        f"**CrazieCoins:** +{gw['prize_coins']:,} 💰"
                    )
                    if gw.get("message_id"):
                        try:
                            channel_id = int(gw.get("channel_id", 0))
                            ch = guild.get_channel(channel_id)
                            if ch:
                                await ch.send(embed=e)
                        except Exception:
                            pass

    @tasks.loop(minutes=5)
    async def event_check(self):
        pass


async def _remove_event_champ_role(member: discord.Member, role: discord.Role, delay: float):
    await asyncio.sleep(delay)
    try:
        await member.remove_roles(role)
    except Exception:
        pass


async def setup(bot: commands.Bot):
    await bot.add_cog(EventsSystem(bot))
