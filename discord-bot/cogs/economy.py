import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import random
import json
from datetime import datetime, timezone, timedelta

from utils.database import (
    get_or_create_member, update_member, add_coins, spend_coins,
    get_coin_rank, get_coin_leaderboard, get_config
)
from utils.helpers import (
    get_channel, now_utc, DAILY_MESSAGES, DAILY_STREAK_TIERS,
    DUEL_WIN_LINES, DUEL_LOSE_LINES, EIGHTBALL_RESPONSES,
    mystery_box_reward, spin_slots, calculate_slots_payout, progress_bar
)
from utils.embeds import economy, success, error, info, celebrate, COL_PURPLE, COL_GOLD


SHOP_PAGE_SIZE = 3
PENDING_DUELS: dict[str, dict] = {}


class ShopView(discord.ui.View):
    def __init__(self, items: list, page: int = 0):
        super().__init__(timeout=120)
        self.items = items
        self.page = page
        self.pages = [items[i:i + SHOP_PAGE_SIZE] for i in range(0, len(items), SHOP_PAGE_SIZE)]
        self._update_buttons()

    def _update_buttons(self):
        self.clear_items()
        page_items = self.pages[self.page] if self.pages else []
        for item in page_items:
            btn = discord.ui.Button(
                label=f"{item['name']} — {item['cost']} 💰",
                style=discord.ButtonStyle.primary,
                custom_id=f"shop_buy_{item['id']}",
            )
            btn.callback = self._make_buy_callback(item)
            self.add_item(btn)
        if len(self.pages) > 1:
            if self.page > 0:
                prev_btn = discord.ui.Button(label="◀ Prev", style=discord.ButtonStyle.secondary, custom_id="shop_prev")
                prev_btn.callback = self._prev
                self.add_item(prev_btn)
            if self.page < len(self.pages) - 1:
                next_btn = discord.ui.Button(label="Next ▶", style=discord.ButtonStyle.secondary, custom_id="shop_next")
                next_btn.callback = self._next
                self.add_item(next_btn)

    def _make_buy_callback(self, item: dict):
        async def callback(interaction: discord.Interaction):
            member = interaction.user
            guild = interaction.guild
            success_buy = await spend_coins(member.id, guild.id, item["cost"])
            if not success_buy:
                await interaction.response.send_message(
                    f"Not enough CrazieCoins. You need **{item['cost']}** 💰", ephemeral=True
                )
                return
            await _process_purchase(interaction, item)
        return callback

    async def _prev(self, interaction: discord.Interaction):
        self.page = max(0, self.page - 1)
        self._update_buttons()
        await interaction.response.edit_message(embed=_shop_page_embed(self.pages[self.page], self.page + 1, len(self.pages)), view=self)

    async def _next(self, interaction: discord.Interaction):
        self.page = min(len(self.pages) - 1, self.page + 1)
        self._update_buttons()
        await interaction.response.edit_message(embed=_shop_page_embed(self.pages[self.page], self.page + 1, len(self.pages)), view=self)


def _shop_page_embed(items: list, page: int, total: int) -> discord.Embed:
    e = economy(f"🛍️ CrazieCast Shop — Page {page}/{total}", "Spend your CrazieCoins. You earned them.")
    category_icons = {"cosmetic": "✨", "perk": "⚡", "gamble": "🎲"}
    for item in items:
        icon = category_icons.get(item["category"], "📦")
        e.add_field(
            name=f"{icon} {item['name']} — {item['cost']:,} 💰",
            value=item["description"],
            inline=False
        )
    return e


async def _process_purchase(interaction: discord.Interaction, item: dict):
    import aiosqlite
    from utils.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO purchases (user_id, item_id, price_paid) VALUES (?,?,?)",
            (interaction.user.id, item["id"], item["cost"])
        )
        await db.commit()

    result_msg = f"You purchased **{item['name']}** for **{item['cost']:,} CrazieCoins**."
    if item["item_type"] == "mystery_box":
        reward = mystery_box_reward()
        if reward["coins"] > 0:
            await add_coins(interaction.user.id, interaction.guild.id, reward["coins"])
        result_msg += f"\n\n📦 {reward['msg']}"
    elif item["item_type"] == "double_xp":
        hours = item.get("duration_hours", 24)
        until = (now_utc() + timedelta(hours=hours)).isoformat()
        await update_member(interaction.user.id, double_xp_until=until)
        result_msg += f"\n\n⚡ Double XP active for {hours} hours!"
    elif item["item_type"] == "raffle_ticket":
        result_msg += "\n\n🎟️ Your ticket is in the draw. Check back for results!"

    await interaction.response.send_message(result_msg, ephemeral=True)

    log_ch = get_channel(interaction.guild, "BOT_LOGS_CHANNEL_ID")
    if log_ch:
        e = info("Shop Purchase", f"{interaction.user.mention} bought **{item['name']}** for {item['cost']:,} coins")
        await log_ch.send(embed=e)

    try:
        receipt = economy("🧾 Purchase Receipt", result_msg)
        receipt.add_field(name="Item", value=item["name"], inline=True)
        receipt.add_field(name="Cost", value=f"{item['cost']:,} 💰", inline=True)
        await interaction.user.send(embed=receipt)
    except discord.Forbidden:
        pass


class DuelView(discord.ui.View):
    def __init__(self, challenger: discord.Member, challenged: discord.Member, bet: int, duel_id: str):
        super().__init__(timeout=60)
        self.challenger = challenger
        self.challenged = challenged
        self.bet = bet
        self.duel_id = duel_id

    @discord.ui.button(label="⚔️ Accept Duel", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.challenged.id:
            await interaction.response.send_message("This duel isn't for you.", ephemeral=True)
            return
        self.stop()
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        if not await spend_coins(self.challenged.id, interaction.guild.id, self.bet):
            await interaction.response.send_message("You don't have enough CrazieCoins for this duel.", ephemeral=True)
            await add_coins(self.challenger.id, interaction.guild.id, self.bet)
            return

        winner = random.choice([self.challenger, self.challenged])
        loser = self.challenged if winner == self.challenger else self.challenger
        fee = int(self.bet * 0.05)
        payout = (self.bet * 2) - fee
        await add_coins(winner.id, interaction.guild.id, payout)

        win_line = random.choice(DUEL_WIN_LINES)
        lose_line = random.choice(DUEL_LOSE_LINES)

        e = economy(
            "⚔️ Duel Result",
            f"**{winner.mention}** {win_line}\n\n"
            f"**{loser.mention}** — {lose_line}\n\n"
            f"Prize: **{payout:,} CrazieCoins** (5% house fee applied)"
        )
        await interaction.response.send_message(embed=e)
        PENDING_DUELS.pop(self.duel_id, None)

    @discord.ui.button(label="❌ Decline", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.challenged.id:
            await interaction.response.send_message("Not your duel to decline.", ephemeral=True)
            return
        await add_coins(self.challenger.id, interaction.guild.id, self.bet)
        self.stop()
        await interaction.response.send_message(
            f"{self.challenged.mention} declined the duel. Bet returned to {self.challenger.mention}."
        )
        PENDING_DUELS.pop(self.duel_id, None)

    async def on_timeout(self):
        PENDING_DUELS.pop(self.duel_id, None)


class Economy(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="balance", description="Check your CrazieCoins wallet.")
    @app_commands.describe(member="Member to check (default: yourself)")
    async def balance(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        data = await get_or_create_member(target.id, interaction.guild.id)
        rank = await get_coin_rank(target.id)

        last_daily = data.get("last_daily")
        if last_daily:
            try:
                ld = datetime.fromisoformat(last_daily)
                if ld.tzinfo is None:
                    ld = ld.replace(tzinfo=timezone.utc)
                next_daily = ld + timedelta(hours=23)
                if now_utc() < next_daily:
                    countdown = f"<t:{int(next_daily.timestamp())}:R>"
                else:
                    countdown = "Ready now! Use `/daily`"
            except Exception:
                countdown = "Ready now!"
        else:
            countdown = "Ready now! Use `/daily`"

        e = economy(f"💰 {target.display_name}'s Wallet")
        e.set_thumbnail(url=target.display_avatar.url)
        e.add_field(name="Current Balance", value=f"**{data.get('coins', 0):,}** CrazieCoins", inline=True)
        e.add_field(name="Coin Rank", value=f"**#{rank}** on the server", inline=True)
        e.add_field(name="Lifetime Earned", value=f"{data.get('coins_earned_total', 0):,}", inline=True)
        e.add_field(name="Lifetime Spent", value=f"{data.get('coins_spent_total', 0):,}", inline=True)
        e.add_field(name="Daily Streak", value=f"🔥 {data.get('daily_streak', 0)} days", inline=True)
        e.add_field(name="Next Daily", value=countdown, inline=True)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="daily", description="Claim your daily CrazieCoins reward.")
    async def daily(self, interaction: discord.Interaction):
        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        last_daily = data.get("last_daily")
        streak = data.get("daily_streak", 0)

        if last_daily:
            try:
                ld = datetime.fromisoformat(last_daily)
                if ld.tzinfo is None:
                    ld = ld.replace(tzinfo=timezone.utc)
                if now_utc() < ld + timedelta(hours=23):
                    remaining = ld + timedelta(hours=23)
                    await interaction.response.send_message(
                        embed=error("Too soon!", f"You can claim again <t:{int(remaining.timestamp())}:R>. Don't be greedy. 😅"),
                        ephemeral=True
                    )
                    return
                streak_reset = now_utc() > ld + timedelta(hours=48)
                if streak_reset:
                    streak = 0
            except Exception:
                streak = 0
        else:
            streak = 0

        streak += 1
        base = int(await get_config("daily_base_reward", "100"))
        multiplier = 1.0 + (min(streak, 100) * 0.01)
        reward = int(base * multiplier)

        await add_coins(interaction.user.id, interaction.guild.id, reward)
        await update_member(interaction.user.id, last_daily=now_utc().isoformat(), daily_streak=streak)

        msg = random.choice(DAILY_MESSAGES)
        streak_msg = ""
        for days, text in sorted(DAILY_STREAK_TIERS.items()):
            if streak == days:
                streak_msg = f"\n\n🏆 **Streak Milestone!** {text}"
                break

        e = economy(
            f"💰 Daily Reward Claimed!",
            f"{msg}{streak_msg}"
        )
        e.add_field(name="Reward", value=f"**+{reward:,} CrazieCoins**", inline=True)
        e.add_field(name="Streak", value=f"🔥 {streak} days", inline=True)
        e.add_field(name="Multiplier", value=f"{multiplier:.2f}x", inline=True)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="coinflip", description="Flip a coin and double your bet or lose it all.")
    @app_commands.describe(bet="Amount to bet", side="heads or tails")
    async def coinflip(self, interaction: discord.Interaction, bet: int, side: str):
        if bet <= 0:
            await interaction.response.send_message(embed=error("Invalid bet", "Bet must be positive."), ephemeral=True)
            return
        side = side.lower()
        if side not in ("heads", "tails"):
            await interaction.response.send_message(embed=error("Invalid side", "Choose `heads` or `tails`."), ephemeral=True)
            return
        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        if data.get("coins", 0) < bet:
            await interaction.response.send_message(embed=error("Broke check", f"You only have {data.get('coins', 0):,} CrazieCoins."), ephemeral=True)
            return
        if not await spend_coins(interaction.user.id, interaction.guild.id, bet):
            await interaction.response.send_message(embed=error("Transaction failed", "Couldn't deduct coins."), ephemeral=True)
            return

        result = random.choice(["heads", "tails"])
        won = result == side
        if won:
            await add_coins(interaction.user.id, interaction.guild.id, bet * 2)
            e = celebrate(
                "🪙 You won the flip!",
                f"The coin landed on **{result}** — you called it!\n\n**+{bet:,} CrazieCoins** added to your wallet."
            )
        else:
            e = economy(
                "🪙 Unlucky.",
                f"The coin landed on **{result}** — you called {side}.\n\n**-{bet:,} CrazieCoins** gone. Painful."
            )
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="slots", description="Spin the slot machine.")
    @app_commands.describe(bet="Amount to bet")
    async def slots(self, interaction: discord.Interaction, bet: int):
        if bet <= 0:
            await interaction.response.send_message(embed=error("Invalid bet", "Gotta bet something."), ephemeral=True)
            return
        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        if data.get("coins", 0) < bet:
            await interaction.response.send_message(embed=error("Broke check", f"You have {data.get('coins', 0):,} coins."), ephemeral=True)
            return
        if not await spend_coins(interaction.user.id, interaction.guild.id, bet):
            return

        await interaction.response.defer()
        spin1 = ["🎰", "🎰", "🎰"]
        e = economy("🎰 Spinning...", f"` {' | '.join(spin1)} `")
        msg = await interaction.followup.send(embed=e)
        await asyncio.sleep(0.9)

        spin2 = spin_slots()
        e2 = economy("🎰 Almost...", f"` {' | '.join(spin2[:2])} | 🎰 `")
        await msg.edit(embed=e2)
        await asyncio.sleep(0.8)

        final = spin_slots()
        payout = calculate_slots_payout(final, bet)
        if payout > 0:
            await add_coins(interaction.user.id, interaction.guild.id, payout)
            title = "🎉 WINNER!"
            desc = f"` {' | '.join(final)} `\n\n**+{payout:,} CrazieCoins!** Cash that bag."
            colour = COL_GOLD
        else:
            title = "💀 Nothing."
            desc = f"` {' | '.join(final)} `\n\nBetter luck next time. The machine shows no mercy."
            colour = COL_PURPLE

        e3 = discord.Embed(title=f"🎰 {title}", description=desc, color=colour)
        e3.set_footer(text="CrazieBot • CrazieCast")
        await msg.edit(embed=e3)

    @app_commands.command(name="duel", description="Challenge someone to a coin duel.")
    @app_commands.describe(member="Who to challenge", bet="How many coins to put on the line")
    async def duel(self, interaction: discord.Interaction, member: discord.Member, bet: int):
        if member.id == interaction.user.id:
            await interaction.response.send_message(embed=error("Nice try", "You can't duel yourself."), ephemeral=True)
            return
        if member.bot:
            await interaction.response.send_message(embed=error("Invalid target", "Bots don't carry wallets."), ephemeral=True)
            return
        if bet <= 0:
            await interaction.response.send_message(embed=error("Invalid bet", "Bet must be positive."), ephemeral=True)
            return

        data = await get_or_create_member(interaction.user.id, interaction.guild.id)
        if data.get("coins", 0) < bet:
            await interaction.response.send_message(embed=error("Broke challenger", f"You need {bet:,} coins. You have {data.get('coins', 0):,}."), ephemeral=True)
            return
        if not await spend_coins(interaction.user.id, interaction.guild.id, bet):
            return

        duel_id = f"{interaction.user.id}_{member.id}_{bet}"
        view = DuelView(interaction.user, member, bet, duel_id)
        PENDING_DUELS[duel_id] = view

        e = economy(
            "⚔️ Duel Challenge!",
            f"{interaction.user.mention} challenges {member.mention} to a coin duel!\n\n"
            f"**Bet:** {bet:,} CrazieCoins each\n"
            f"**Winner takes:** {int(bet * 2 * 0.95):,} CrazieCoins\n\n"
            f"{member.mention} — accept or run. You have 60 seconds."
        )
        await interaction.response.send_message(content=member.mention, embed=e, view=view)
        await view.wait()
        if duel_id in PENDING_DUELS:
            await add_coins(interaction.user.id, interaction.guild.id, bet)
            await interaction.followup.send(f"Duel expired — {member.mention} was too scared. Bet returned to {interaction.user.mention}.")

    @app_commands.command(name="mystery_box", description="Open a mystery box (150 CrazieCoins).")
    async def mystery_box(self, interaction: discord.Interaction):
        cost = 150
        if not await spend_coins(interaction.user.id, interaction.guild.id, cost):
            data = await get_or_create_member(interaction.user.id, interaction.guild.id)
            await interaction.response.send_message(embed=error("Not enough coins", f"Mystery box costs {cost} coins. You have {data.get('coins', 0)}."), ephemeral=True)
            return
        reward = mystery_box_reward()
        if reward["coins"] > 0:
            await add_coins(interaction.user.id, interaction.guild.id, reward["coins"])
        e = celebrate("📦 Mystery Box Opened!", reward["msg"])
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="shop", description="Browse the CrazieCast Shop.")
    async def shop(self, interaction: discord.Interaction):
        import aiosqlite
        from utils.database import DB_PATH
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM shop_items WHERE active = 1")
            items = [dict(r) for r in await cur.fetchall()]
        if not items:
            await interaction.response.send_message(embed=info("Shop Empty", "Nothing for sale right now. Check back later."))
            return
        pages = [items[i:i + SHOP_PAGE_SIZE] for i in range(0, len(items), SHOP_PAGE_SIZE)]
        view = ShopView(items)
        await interaction.response.send_message(embed=_shop_page_embed(pages[0], 1, len(pages)), view=view)

    @app_commands.command(name="coin_leaderboard", description="Who's the richest in CrazieCast?")
    async def coin_leaderboard(self, interaction: discord.Interaction):
        top = await get_coin_leaderboard(interaction.guild.id, 10)
        e = economy("💰 Coin Leaderboard", "The biggest wallets in CrazieCast.")
        for i, row in enumerate(top, 1):
            user = interaction.guild.get_member(row["user_id"])
            name = user.display_name if user else f"User #{row['user_id']}"
            medal = ["🥇", "🥈", "🥉"][i - 1] if i <= 3 else f"#{i}"
            e.add_field(name=f"{medal} {name}", value=f"**{row['coins']:,}** CrazieCoins", inline=False)
        await interaction.response.send_message(embed=e)


async def setup(bot: commands.Bot):
    await bot.add_cog(Economy(bot))
