"""
╔═══════════════════════════════════════════════════════════════════╗
║                        CrazieBot                                  ║
║                  Built for CrazieCast Discord                     ║
║                                                                   ║
║  Systems:                                                         ║
║  • Welcome & Verification with persistent views                   ║
║  • Role Picker (4 dropdowns, ephemeral, self-assign)              ║
║  • Staff Application Pipeline (modal → review → DM result)       ║
║  • XP & Leveling (message + VC, rank cards, level roles)          ║
║  • Full Economy (coins, shop, daily, coinflip, slots, duel)       ║
║  • Daily & Weekly Quests with live quest board                    ║
║  • Moderation Suite (warn/mute/kick/ban + automod + reports)      ║
║  • Event System (create, join, giveaway, trivia nights)           ║
║  • Content Creator Tools (stream alerts, showcases, collabs)      ║
║  • Fun Commands (8ball, meme, hug, rizz, roast, trivia, polls)    ║
║  • Temp Voice Channels (auto-create, lock, rename, limit)         ║
║  • Analytics & Config (server stats, activity reports, config)    ║
║  • Badge System (11 earnable badges shown on rank card)           ║
║  • Birthday System, Confession Queue, Daily Questions             ║
║  • Anonymous Thoughts with bad-word filtering                     ║
║  • Creator of the Week auto-announcement                          ║
║  • Raid Protection with mod alerts                                ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
"""

import asyncio
import logging
import os
import sys

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
#  Logging
# ─────────────────────────────────────────────────────────────────────────────

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("crazie.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("CrazieBot")

# ─────────────────────────────────────────────────────────────────────────────
#  Bot setup
# ─────────────────────────────────────────────────────────────────────────────

INTENTS = discord.Intents.default()
INTENTS.members = True
INTENTS.message_content = True
INTENTS.presences = True
INTENTS.guilds = True
INTENTS.voice_states = True
INTENTS.reactions = True

COGS = [
    "cogs.verification",
    "cogs.moderation",
    "cogs.leveling",
    "cogs.economy",
    "cogs.quests",
    "cogs.events_system",
    "cogs.content",
    "cogs.fun",
    "cogs.applications",
    "cogs.voice",
    "cogs.analytics",
]


class CrazieBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=INTENTS,
            help_command=None,
            case_insensitive=True,
        )

    async def setup_hook(self):
        from utils.database import init_db
        from cogs.quests import seed_quests

        logger.info("Initialising database...")
        await init_db()
        logger.info("Seeding quests...")
        await seed_quests()

        for cog in COGS:
            try:
                await self.load_extension(cog)
                logger.info(f"✅ Loaded cog: {cog}")
            except Exception as e:
                logger.error(f"❌ Failed to load cog {cog}: {e}", exc_info=True)

        guild_id = os.getenv("GUILD_ID")
        if guild_id and guild_id.isdigit():
            guild = discord.Object(id=int(guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            logger.info(f"Commands synced to guild {guild_id}")
        else:
            await self.tree.sync()
            logger.info("Commands synced globally (may take up to 1 hour)")

    async def on_ready(self):
        logger.info(f"CrazieBot is online — {self.user} ({self.user.id})")
        logger.info(f"Serving {len(self.guilds)} guild(s)")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="the Crazie Army grow 👁️"
            )
        )

    async def on_command_error(self, ctx: commands.Context, error):
        logger.warning(f"Command error: {error}")

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        msg = "Something went sideways. Try again or ping a mod."
        if isinstance(error, discord.app_commands.CommandOnCooldown):
            msg = f"Slow down! Try again in `{error.retry_after:.1f}s`."
        elif isinstance(error, discord.app_commands.MissingPermissions):
            msg = "You don't have permission to use that command."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except Exception:
            pass
        logger.error(f"App command error in /{interaction.command.name if interaction.command else '?'}: {error}")

    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        if message.guild:
            from utils.database import increment_stat
            await increment_stat(message.author.id, message.guild.id, message.channel.id)
            quests_cog = self.get_cog("Quests")
            if quests_cog:
                await quests_cog.increment_quest_type(message.author.id, message.guild.id, "messages")
        await self.process_commands(message)

    async def on_reaction_add(self, reaction: discord.Reaction, user: discord.User):
        quests_cog = self.get_cog("Quests")
        if quests_cog and not user.bot and reaction.message.guild:
            await quests_cog.increment_quest_type(user.id, reaction.message.guild.id, "reactions")

    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if before.channel is None and after.channel is not None:
            quests_cog = self.get_cog("Quests")
            if quests_cog:
                await quests_cog.increment_quest_type(member.id, member.guild.id, "vc_minutes")


# ─────────────────────────────────────────────────────────────────────────────
#  Entrypoint
# ─────────────────────────────────────────────────────────────────────────────

async def main():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        logger.critical("DISCORD_TOKEN not set. Set it in your .env file and restart.")
        sys.exit(1)

    bot = CrazieBot()
    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())


# ─────────────────────────────────────────────────────────────────────────────
#  CRAZIE EXTRAS — Bonus features added by CrazieBot intelligence
# ─────────────────────────────────────────────────────────────────────────────
"""
CRAZIE EXTRAS

1.  GOLD RANK CARDS (Level 100)
    Members who reach Level 100 receive a permanent gold-bordered rank card
    with a gold colour palette. Stored in the database as rank_card_gold = 1.

2.  RAID PROTECTION
    Monitors join timestamps. If 5+ accounts under 7 days old join within
    2 minutes, the bot immediately alerts staff in #mod-room with a @Crazie Mod
    ping and a red RAID ALERT embed.

3.  STREAKS WITH MULTIPLIERS
    Daily rewards scale with streak. Streak 1–6 = 1.01–1.06x. Day 7 = 1.07x.
    Day 100 = 2.0x. Missed a day? Streak resets to zero.

4.  SLOT MACHINE ANIMATION
    The /slots command edits the message twice before showing the result,
    simulating a spinning animation without external libraries.

5.  REAL STAT ROASTS
    /roast pulls the target's actual database stats (coins, warnings, level,
    showcase posts, VC time) and generates roast text using those real numbers.

6.  BOOKMARK SYSTEM
    Members can react 🔖 on any tutorial post and CrazieBot instantly DMs
    them the resource link.

7.  CONFESSION MODERATION QUEUE
    /confession submits to a staff review queue. Staff approve/deny in the
    staff lounge with buttons. Only approved confessions go public.

8.  COLLAB 24H INTEREST DIGEST
    Every 24 hours CrazieBot DMs collab posters a list of people who reacted
    🤝 to their post so they're never lost.

9.  CREATOR OF THE WEEK
    Every Sunday at 8PM UTC, the member with the most ⭐ reactions on
    showcase posts that week is announced in #announcements with 300 coins.

10. BIRTHDAY COIN GIFT + ROLE
    On a member's registered birthday, they get 150 CrazieCoins, a Birthday
    role for 24 hours (auto-removed), and a personalised hype embed in
    #celebrations.

11. PAGINATED MOD HISTORY
    /modhistory builds a paginated view of all warnings + mod actions for any
    member, sorted by date, showing moderator and reason for each entry.

12. TEMP VC INVITE SYSTEM
    /vc_invite lets VC owners whitelist specific members into locked channels,
    giving fine-grained control without unlocking for everyone.

13. THREAD-BASED STAFF REPORTS
    Right-click → Report creates a private thread with the exact message
    content, jump link, reporter identity, and a Resolve button. Clean,
    traceable, archivable.

14. LIVE POLL RESULTS
    /poll creates button-based polls where results update as a live percentage
    bar every time someone votes. Previous vote is overwritten if they switch.

15. TWITCH STREAM MONITOR + ALERT EDIT/DELETE
    When a registered streamer goes offline, the alert embed is deleted from
    #live-alerts automatically, keeping the channel clean.
"""
