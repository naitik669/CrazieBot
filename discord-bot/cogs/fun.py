import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiohttp
import asyncio
import random
import json
from datetime import datetime, timezone, timedelta

from utils.database import (
    get_or_create_member, update_member, add_coins, get_config, ensure_badge
)
from utils.helpers import (
    get_channel, get_role, now_utc, EIGHTBALL_RESPONSES,
    generate_roast, contains_bad_words
)
from utils.embeds import celebrate, info, error, economy, COL_ORANGE, COL_PINK, COL_PURPLE
import aiosqlite
from utils.database import DB_PATH


TRIVIA_QUESTIONS = [
    {"q": "What year was Discord launched?", "a": "2015"},
    {"q": "How many sides does a hexagon have?", "a": "6"},
    {"q": "What is the capital of Japan?", "a": "Tokyo"},
    {"q": "Which programming language is Discord's backend primarily written in?", "a": "Python"},
    {"q": "What does CPU stand for?", "a": "Central Processing Unit"},
    {"q": "In anime, what is Naruto's signature technique called?", "a": "Shadow Clone Jutsu"},
    {"q": "What was the first video game ever created?", "a": "Tennis for Two"},
    {"q": "What does HTML stand for?", "a": "HyperText Markup Language"},
    {"q": "Which company made Minecraft?", "a": "Mojang"},
    {"q": "What is the highest rank in chess?", "a": "Grandmaster"},
    {"q": "What planet is known as the Red Planet?", "a": "Mars"},
    {"q": "How many megabytes are in a gigabyte?", "a": "1024"},
    {"q": "What is the most-subscribed YouTube channel?", "a": "MrBeast"},
    {"q": "What does RAM stand for?", "a": "Random Access Memory"},
    {"q": "Which game features the character Master Chief?", "a": "Halo"},
]

ACTIVE_TRIVIA: dict[int, dict] = {}

HUG_LINES = [
    "{user} just gave {target} the biggest hug. Someone needed that. 🤗",
    "{user} ran at {target} full speed for a hug. They meant every bit of it. 💙",
    "{user} wrapped {target} in a hug and refused to let go. It's been 3 minutes.",
    "A hug from {user} just landed on {target}. The warmth is real. 🫂",
    "{target} didn't know they needed a hug until {user} gave them one.",
]

HIGHFIVE_LINES = [
    "{user} ✋ {target} — that high five had so much power it echoed.",
    "{user} and {target} just made the most satisfying high five in server history.",
    "{user} smacked {target}'s hand so hard, the server felt it.",
    "High five between {user} and {target}! The energy is immaculate. 🙌",
]

RIZZ_LINES = [
    "{user} walked up to {target} and said something so smooth the chat went quiet.",
    "{user} looked {target} dead in the eyes and deployed the rizz. Unstoppable.",
    "Scientific fact: {user} has more rizz than {target} can handle.",
    "{user} didn't even try and {target} is already impressed. That's godly rizz.",
    "The rizz {user} just used on {target} should be studied in universities.",
]

BIRTHDAY_MESSAGES = [
    "🎂 IT'S {name}'S BIRTHDAY! The Crazie Army shows up for their own!",
    "🥳 {name} is officially one year older and one year more legendary!",
    "🎉 HAPPY BIRTHDAY {name}! CrazieCast wouldn't be the same without you!",
]


class Fun(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.daily_question_task.start()
        self.birthday_check.start()
        self.creator_of_week.start()

    def cog_unload(self):
        self.daily_question_task.cancel()
        self.birthday_check.cancel()
        self.creator_of_week.cancel()

    # ── 8ball ────────────────────────────────────────────────────────────────

    @app_commands.command(name="8ball", description="Ask CrazieBot anything.")
    @app_commands.describe(question="Your burning question")
    async def eightball(self, interaction: discord.Interaction, question: str):
        response = random.choice(EIGHTBALL_RESPONSES)
        e = discord.Embed(
            title="🎱 CrazieBot has spoken",
            color=0x1C1C2C
        )
        e.add_field(name="❓ Question", value=question, inline=False)
        e.add_field(name="🔮 Answer", value=f"**{response}**", inline=False)
        e.set_footer(text="CrazieBot • The oracle of CrazieCast")
        await interaction.response.send_message(embed=e)

    # ── Meme ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="meme", description="Get a random meme from the internet.")
    async def meme(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("https://meme-api.com/gimme") as resp:
                    if resp.status != 200:
                        raise Exception("API down")
                    data = await resp.json()
            e = discord.Embed(title=data.get("title", "Meme"), color=COL_ORANGE)
            e.set_image(url=data.get("url", ""))
            e.add_field(name="📍 Source", value=f"r/{data.get('subreddit', 'memes')}", inline=True)
            e.add_field(name="👍 Upvotes", value=f"{data.get('ups', 0):,}", inline=True)
            e.set_footer(text="CrazieBot • CrazieCast")
            await interaction.followup.send(embed=e)
        except Exception:
            await interaction.followup.send(embed=error("Meme Failed", "The meme machine broke. Even CrazieBot has bad days."))

    # ── Hug, High Five, Rizz ──────────────────────────────────────────────

    @app_commands.command(name="hug", description="Give someone a virtual hug.")
    async def hug(self, interaction: discord.Interaction, member: discord.Member):
        if member.id == interaction.user.id:
            await interaction.response.send_message("Self-hug detected. We don't judge, but it's a bit sad. 💙")
            return
        line = random.choice(HUG_LINES).format(user=interaction.user.mention, target=member.mention)
        e = discord.Embed(description=line, color=COL_PINK)
        e.set_footer(text="CrazieBot • Spreading love in CrazieCast")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="highfive", description="High-five someone.")
    async def highfive(self, interaction: discord.Interaction, member: discord.Member):
        line = random.choice(HIGHFIVE_LINES).format(user=interaction.user.mention, target=member.mention)
        e = discord.Embed(description=line, color=COL_ORANGE)
        e.set_footer(text="CrazieBot • CrazieCast")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="rizz", description="Deploy your rizz on someone.")
    async def rizz(self, interaction: discord.Interaction, member: discord.Member):
        line = random.choice(RIZZ_LINES).format(user=interaction.user.mention, target=member.mention)
        e = discord.Embed(description=line, color=COL_PINK)
        e.set_footer(text="CrazieBot • Rizz department")
        await interaction.response.send_message(embed=e)

    # ── Roast ────────────────────────────────────────────────────────────────

    @app_commands.command(name="roast", description="Roast someone using their actual server stats.")
    async def roast(self, interaction: discord.Interaction, member: discord.Member):
        if member.bot:
            await interaction.response.send_message("You want to roast a bot? Bold. CrazieBot is immune to disrespect.", ephemeral=True)
            return
        data = await get_or_create_member(member.id, interaction.guild.id)
        roast_text = generate_roast(data, member.display_name)
        e = discord.Embed(
            title=f"🔥 Roasting {member.display_name}",
            description=roast_text,
            color=COL_ORANGE
        )
        e.set_thumbnail(url=member.display_avatar.url)
        e.set_footer(text="CrazieBot • All in good fun. Probably.")
        await interaction.response.send_message(embed=e)

    # ── Trivia ───────────────────────────────────────────────────────────────

    @app_commands.command(name="trivia", description="Answer a trivia question and win 75 CrazieCoins!")
    async def trivia(self, interaction: discord.Interaction):
        channel_id = interaction.channel_id
        if channel_id in ACTIVE_TRIVIA:
            await interaction.response.send_message("A trivia question is already active here! Answer it first.", ephemeral=True)
            return

        q = random.choice(TRIVIA_QUESTIONS)
        ACTIVE_TRIVIA[channel_id] = {"answer": q["a"].lower(), "answered": False}

        e = discord.Embed(
            title="🧠 Trivia Time!",
            description=f"**{q['q']}**\n\nFirst correct reply wins **75 CrazieCoins**!\nYou have 15 seconds.",
            color=COL_PURPLE
        )
        e.set_footer(text="CrazieBot • Type your answer in the chat")
        await interaction.response.send_message(embed=e)
        await asyncio.sleep(15)
        if channel_id in ACTIVE_TRIVIA and not ACTIVE_TRIVIA[channel_id]["answered"]:
            ACTIVE_TRIVIA.pop(channel_id, None)
            try:
                await interaction.channel.send(embed=info("Time's up!", f"Nobody got it. The answer was **{q['a']}**. Better luck next time."))
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        channel_id = message.channel.id
        if channel_id in ACTIVE_TRIVIA and not ACTIVE_TRIVIA[channel_id]["answered"]:
            correct = ACTIVE_TRIVIA[channel_id]["answer"]
            if message.content.strip().lower() == correct:
                ACTIVE_TRIVIA[channel_id]["answered"] = True
                ACTIVE_TRIVIA.pop(channel_id, None)
                await add_coins(message.author.id, message.guild.id, 75)
                e = celebrate(
                    "🎉 Correct!",
                    f"{message.author.mention} got it! The answer was **{message.content.strip()}**.\n\n**+75 CrazieCoins** added to their wallet."
                )
                await message.channel.send(embed=e)

    # ── Anonymous thought ─────────────────────────────────────────────────

    @app_commands.command(name="thought", description="Drop an anonymous thought in #thoughts-drop.")
    @app_commands.describe(thought="Your anonymous thought (filtered by CrazieBot)")
    async def thought(self, interaction: discord.Interaction, thought: str):
        bad_words_raw = await get_config("bad_words", "[]")
        bad_words = json.loads(bad_words_raw)
        if bad_words and contains_bad_words(thought, bad_words):
            await interaction.response.send_message(embed=error("Filtered", "Your thought got filtered. Keep it clean."), ephemeral=True)
            return

        thoughts_ch = get_channel(interaction.guild, "THOUGHTS_DROP_CHANNEL_ID")
        if not thoughts_ch:
            await interaction.response.send_message(embed=error("Channel not set", "Thoughts channel isn't configured."), ephemeral=True)
            return

        e = discord.Embed(
            title="💭 Anonymous Thought",
            description=thought,
            color=0x2C2F33
        )
        e.set_footer(text="CrazieBot • Anonymous • CrazieCast")
        e.timestamp = now_utc()
        await thoughts_ch.send(embed=e)
        await interaction.response.send_message("Your thought has been dropped anonymously. 🤫", ephemeral=True)

    # ── Birthday ──────────────────────────────────────────────────────────

    @app_commands.command(name="birthday", description="Register your birthday for a special surprise!")
    @app_commands.describe(month="Month (1-12)", day="Day (1-31)")
    async def birthday_register(self, interaction: discord.Interaction, month: int, day: int):
        if not (1 <= month <= 12) or not (1 <= day <= 31):
            await interaction.response.send_message(embed=error("Invalid date", "Check your month and day values."), ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO birthdays (user_id, birth_month, birth_day) VALUES (?,?,?)",
                (interaction.user.id, month, day)
            )
            await db.commit()
        await interaction.response.send_message(
            embed=info("Birthday Registered 🎂", f"Your birthday is set to **{month}/{day}**. We'll make it special."),
            ephemeral=True
        )

    # ── Poll ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="poll", description="Create a poll with button voting.")
    @app_commands.describe(question="Poll question", option1="Option 1", option2="Option 2", option3="Option 3 (optional)", option4="Option 4 (optional)")
    async def poll(self, interaction: discord.Interaction, question: str, option1: str, option2: str, option3: str = None, option4: str = None):
        options = [o for o in [option1, option2, option3, option4] if o]
        votes = {str(i): 0 for i in range(len(options))}
        voted_users: dict[int, int] = {}

        e = discord.Embed(title=f"📊 {question}", color=COL_PURPLE)
        for i, opt in enumerate(options):
            e.add_field(name=f"Option {i + 1}: {opt}", value="0 votes (0%)", inline=False)
        e.set_footer(text="CrazieBot • Vote using the buttons below")
        e.timestamp = now_utc()

        view = PollView(options, votes, voted_users, question)
        await interaction.response.send_message(embed=e, view=view)

    # ── Confession ───────────────────────────────────────────────────────────

    @app_commands.command(name="confession", description="Submit an anonymous confession for staff review.")
    @app_commands.describe(content="Your confession (reviewed by staff before posting)")
    async def confession(self, interaction: discord.Interaction, content: str):
        bad_words_raw = await get_config("bad_words", "[]")
        bad_words = json.loads(bad_words_raw)
        if bad_words and contains_bad_words(content, bad_words):
            await interaction.response.send_message(embed=error("Filtered", "That didn't pass the filter."), ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO confessions (user_id, content) VALUES (?,?)",
                (interaction.user.id, content)
            )
            await db.commit()
            cur = await db.execute("SELECT last_insert_rowid()")
            conf_id = (await cur.fetchone())[0]

        staff_ch = get_channel(interaction.guild, "STAFF_LOUNGE_CHANNEL_ID")
        if staff_ch:
            e = discord.Embed(title=f"📬 Confession #{conf_id} — Pending Review", description=content, color=0x2C2F33)
            e.set_footer(text="Staff: Use /approve_confession or /deny_confession")
            view = ConfessionReviewView(conf_id)
            await staff_ch.send(embed=e, view=view)

        await interaction.response.send_message("Confession submitted for staff review. Stay anonymous. 🤫", ephemeral=True)

    # ── Tasks ─────────────────────────────────────────────────────────────────

    @tasks.loop(hours=1)
    async def daily_question_task(self):
        now = now_utc()
        target_hour = int(await get_config("daily_question_hour", "18"))
        target_min = int(await get_config("daily_question_minute", "0"))
        if now.hour != target_hour or now.minute != target_min:
            return

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM daily_questions WHERE active = 1 ORDER BY RANDOM() LIMIT 1"
            )
            q = await cur.fetchone()

        if not q:
            return

        for guild in self.bot.guilds:
            dq_ch = get_channel(guild, "DAILY_QUESTION_CHANNEL_ID")
            if dq_ch:
                e = discord.Embed(
                    title="💬 Daily Question",
                    description=f"**{q['question']}**\n\nThread replies get noticed. Top 3 active repliers earn **30 CrazieCoins** 🪙",
                    color=COL_ORANGE
                )
                e.set_footer(text="CrazieBot • CrazieCast — Reply in the thread")
                e.timestamp = now_utc()
                try:
                    msg = await dq_ch.send(embed=e)
                    await msg.create_thread(name=f"Daily Q — {now.strftime('%b %d')}")
                except Exception:
                    pass

    @tasks.loop(hours=1)
    async def birthday_check(self):
        now = now_utc()
        if now.hour != 0:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM birthdays WHERE birth_month = ? AND birth_day = ? AND (last_wished IS NULL OR last_wished < ?)",
                (now.month, now.day, str(now.year))
            )
            birthdays = [dict(r) for r in await cur.fetchall()]

        for guild in self.bot.guilds:
            for bday in birthdays:
                member = guild.get_member(bday["user_id"])
                if not member:
                    continue
                birthday_role = get_role(guild, "ROLE_BIRTHDAY_ID")
                if birthday_role:
                    try:
                        await member.add_roles(birthday_role)
                    except Exception:
                        pass
                await add_coins(member.id, guild.id, 150)
                cel_ch = get_channel(guild, "CELEBRATIONS_CHANNEL_ID")
                if cel_ch:
                    msg = random.choice(BIRTHDAY_MESSAGES).format(name=member.mention)
                    e = celebrate("🎂 BIRTHDAY ALERT!", msg)
                    e.set_thumbnail(url=member.display_avatar.url)
                    e.add_field(name="🎁 Gift", value="**150 CrazieCoins** deposited straight to their wallet!", inline=False)
                    await cel_ch.send(embed=e)
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE birthdays SET last_wished = ? WHERE user_id = ?",
                        (str(now.year), bday["user_id"])
                    )
                    await db.commit()
                await asyncio.sleep(3600)
                if birthday_role:
                    try:
                        await member.remove_roles(birthday_role)
                    except Exception:
                        pass

    @tasks.loop(hours=1)
    async def creator_of_week(self):
        now = now_utc()
        if now.weekday() != 6 or now.hour != 20:
            return
        from utils.database import get_weekly_top_creator
        result = await get_weekly_top_creator()
        if not result:
            return
        for guild in self.bot.guilds:
            member = guild.get_member(result[0])
            if not member:
                continue
            await add_coins(member.id, guild.id, int(await get_config("creator_of_week_coins", "300")))
            ann_ch = get_channel(guild, "ANNOUNCEMENTS_CHANNEL_ID")
            if ann_ch:
                e = celebrate(
                    "🏆 Creator of the Week!",
                    f"{member.mention} is this week's **Creator of the Week** with **{result[1]} ⭐ stars** on their showcase posts!\n\n"
                    f"They've been gifted **{await get_config('creator_of_week_coins', '300')} CrazieCoins**. Earned it."
                )
                e.set_thumbnail(url=member.display_avatar.url)
                await ann_ch.send(embed=e)


class PollView(discord.ui.View):
    def __init__(self, options: list, votes: dict, voted: dict, question: str):
        super().__init__(timeout=86400)
        self.options = options
        self.votes = votes
        self.voted = voted
        self.question = question
        for i, opt in enumerate(options):
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.primary, custom_id=f"poll_vote_{i}")
            btn.callback = self._make_vote_callback(i)
            self.add_item(btn)

    def _make_vote_callback(self, idx: int):
        async def callback(interaction: discord.Interaction):
            user_id = interaction.user.id
            if user_id in self.voted:
                old_idx = self.voted[user_id]
                self.votes[str(old_idx)] = max(0, self.votes[str(old_idx)] - 1)
            self.voted[user_id] = idx
            self.votes[str(idx)] = self.votes.get(str(idx), 0) + 1
            total = sum(self.votes.values())
            e = discord.Embed(title=f"📊 {self.question}", color=0x8B2BE2)
            for i, opt in enumerate(self.options):
                v = self.votes.get(str(i), 0)
                pct = int((v / total) * 100) if total > 0 else 0
                bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
                e.add_field(name=f"Option {i + 1}: {opt}", value=f"`{bar}` {v} votes ({pct}%)", inline=False)
            e.set_footer(text="CrazieBot • Live results")
            e.timestamp = now_utc()
            await interaction.response.edit_message(embed=e, view=self)
        return callback


class ConfessionReviewView(discord.ui.View):
    def __init__(self, conf_id: int):
        super().__init__(timeout=None)
        self.conf_id = conf_id

    @discord.ui.button(label="✅ Approve", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        from utils.helpers import is_staff
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM confessions WHERE id = ?", (self.conf_id,))
            row = await cur.fetchone()
            if not row:
                await interaction.response.send_message("Confession not found.", ephemeral=True)
                return
            await db.execute("UPDATE confessions SET approved=1, posted=1 WHERE id=?", (self.conf_id,))
            await db.commit()

        thoughts_ch = get_channel(interaction.guild, "THOUGHTS_DROP_CHANNEL_ID")
        if thoughts_ch:
            e = discord.Embed(title="📬 Anonymous Confession", description=row["content"], color=0x2C2F33)
            e.set_footer(text="CrazieBot • Anonymous • CrazieCast")
            e.timestamp = now_utc()
            await thoughts_ch.send(embed=e)
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message("Confession approved and posted.", ephemeral=True)

    @discord.ui.button(label="❌ Deny", style=discord.ButtonStyle.danger)
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        from utils.helpers import is_staff
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM confessions WHERE id=?", (self.conf_id,))
            await db.commit()
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message("Confession denied and removed.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Fun(bot))
