import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import json
import re
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from typing import Optional

from utils.database import (
    add_warning, get_warnings, add_mod_action, get_mod_history,
    get_config, update_member, get_or_create_member
)
from utils.helpers import (
    get_channel, get_role, is_staff, is_mod, parse_duration,
    is_caps_spam, contains_bad_words, contains_link,
    extract_links, is_link_whitelisted, count_mentions, now_utc
)
from utils.embeds import mod_embed, mod_dm_embed, info, success, error, warning_embed


class ReportModal(discord.ui.Modal, title="Report this message"):
    extra = discord.ui.TextInput(
        label="Additional context (optional)",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500,
    )

    def __init__(self, reported_message: discord.Message):
        super().__init__()
        self.reported_message = reported_message

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        reports_ch = get_channel(guild, "MOD_REPORTS_CHANNEL_ID")
        if not reports_ch:
            await interaction.response.send_message("Report channel not configured. Ping a mod directly.", ephemeral=True)
            return

        msg = self.reported_message
        thread_name = f"Report — {msg.author.display_name[:40]}"
        try:
            thread = await reports_ch.create_thread(
                name=thread_name,
                auto_archive_duration=1440,
            )
        except Exception:
            await interaction.response.send_message("Couldn't create a report thread. Ping a mod.", ephemeral=True)
            return

        e = discord.Embed(title="🚨 New Report", color=0xFF3333)
        e.add_field(name="Reported User", value=f"{msg.author.mention} (`{msg.author.id}`)", inline=True)
        e.add_field(name="Reporter", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=True)
        e.add_field(name="Channel", value=msg.channel.mention, inline=True)
        e.add_field(name="Message", value=msg.content[:1024] or "*[No text content]*", inline=False)
        if self.extra.value:
            e.add_field(name="Extra Context", value=self.extra.value, inline=False)
        e.add_field(name="Jump Link", value=f"[Click to view]({msg.jump_url})", inline=False)
        e.set_footer(text="CrazieBot • Use the Resolve button when actioned.")
        e.timestamp = now_utc()

        view = ResolveReportView(thread.id)
        staff_role = get_role(guild, "ROLE_CRAZIE_STAFF_ID")
        ping = staff_role.mention if staff_role else ""
        await thread.send(content=ping, embed=e, view=view)
        await interaction.response.send_message("Your report has been submitted. Staff will handle it. 🔒", ephemeral=True)


class ResolveReportView(discord.ui.View):
    def __init__(self, thread_id: int):
        super().__init__(timeout=None)
        self.thread_id = thread_id

    @discord.ui.button(label="✅ Resolve", style=discord.ButtonStyle.success, custom_id="resolve_report_btn")
    async def resolve(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can resolve reports.", ephemeral=True)
            return
        if isinstance(interaction.channel, discord.Thread):
            await interaction.channel.edit(archived=True, locked=True)
        button.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(f"Report resolved by {interaction.user.mention}.", ephemeral=False)


class TicketCategorySelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="General Help", value="general", emoji="💬"),
            discord.SelectOption(label="Report a User", value="report", emoji="🚨"),
            discord.SelectOption(label="Collab Request", value="collab", emoji="🤝"),
            discord.SelectOption(label="Bug Report", value="bug", emoji="🐛"),
            discord.SelectOption(label="Other", value="other", emoji="📋"),
        ]
        super().__init__(placeholder="Select a category...", options=options, custom_id="ticket_cat_select")

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        category = self.values[0]
        staff_role = get_role(guild, "ROLE_CRAZIE_STAFF_ID")

        channel_labels = {
            "general": "General Help",
            "report": "User Report",
            "collab": "Collab Request",
            "bug": "Bug Report",
            "other": "Other",
        }

        thread_name = f"ticket-{channel_labels[category].lower().replace(' ', '-')}-{member.name[:20]}"
        try:
            logs_ch = get_channel(guild, "BOT_LOGS_CHANNEL_ID")
            target_ch = interaction.channel
            thread = await target_ch.create_thread(
                name=thread_name,
                auto_archive_duration=1440,
                invitable=False,
            )
            await thread.add_user(member)
        except Exception as ex:
            await interaction.response.send_message(f"Couldn't open ticket: {ex}", ephemeral=True)
            return

        e = discord.Embed(
            title=f"🎫 Ticket — {channel_labels[category]}",
            description=(
                f"Hey {member.mention}, you've opened a **{channel_labels[category]}** ticket.\n\n"
                "Please describe your issue in as much detail as possible.\n"
                "Staff will be with you shortly."
            ),
            color=0x3498DB
        )
        e.set_footer(text="CrazieBot • CrazieCast — Someone will be right with you.")
        e.timestamp = now_utc()
        ping = staff_role.mention if staff_role else ""
        await thread.send(content=f"{ping}", embed=e, view=ClaimTicketView(thread.id, member.id))
        await interaction.response.send_message(f"Ticket opened! Head to {thread.mention}.", ephemeral=True)


class ClaimTicketView(discord.ui.View):
    def __init__(self, thread_id: int, opener_id: int):
        super().__init__(timeout=None)
        self.thread_id = thread_id
        self.opener_id = opener_id

    @discord.ui.button(label="🙋 Claim", style=discord.ButtonStyle.primary, custom_id="claim_ticket_btn")
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can claim tickets.", ephemeral=True)
            return
        button.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(f"Ticket claimed by {interaction.user.mention}. Let's get to work.")

    @discord.ui.button(label="🔒 Close", style=discord.ButtonStyle.danger, custom_id="close_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can close tickets.", ephemeral=True)
            return
        if isinstance(interaction.channel, discord.Thread):
            await interaction.response.send_message("Ticket closed. Archiving...")
            await interaction.channel.edit(archived=True, locked=True)


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._spam_tracker: dict[int, list] = defaultdict(list)
        self._raid_tracker: list = []
        self._mute_spam: set = set()

    # ── Slash commands ──────────────────────────────────────────────────────

    @app_commands.command(name="warn", description="[Mod] Warn a member.")
    @app_commands.describe(member="Member to warn", reason="Reason for the warning")
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        if not is_mod(interaction.user):
            await interaction.response.send_message("You don't have permission for that.", ephemeral=True)
            return
        guild = interaction.guild
        count = await add_warning(member.id, guild.id, reason, interaction.user.id)
        await add_mod_action(member.id, guild.id, "warn", reason, interaction.user.id)

        try:
            dm = mod_dm_embed("warn", guild.name, reason, str(interaction.user), appeal_info="Contact a mod.")
            dm.add_field(name="⚠️ Warning Count", value=str(count), inline=True)
            await member.send(embed=dm)
        except discord.Forbidden:
            pass

        threshold = int(await get_config("warn_threshold_timeout", "3"))
        timeout_min = int(await get_config("warn_timeout_minutes", "30"))
        if count >= threshold:
            try:
                duration = timedelta(minutes=timeout_min)
                await member.timeout(duration, reason=f"Auto-timeout: {count} warnings")
                auto_note = f" Auto-timeout applied ({timeout_min}m) — {count} warnings reached."
            except Exception:
                auto_note = ""
        else:
            auto_note = ""

        e = mod_embed(
            f"Warning Issued #{count}",
            f"{member.mention} warned by {interaction.user.mention}.\n**Reason:** {reason}{auto_note}"
        )
        await interaction.response.send_message(embed=e)
        await self._log(guild, f"⚠️ **{interaction.user}** warned **{member}** (#{count}) — {reason}{auto_note}")

    @app_commands.command(name="mute", description="[Mod] Timeout a member.")
    @app_commands.describe(member="Member to mute", duration="Duration (e.g. 10m, 1h, 7d)", reason="Reason")
    async def mute(self, interaction: discord.Interaction, member: discord.Member, duration: str, reason: str = "No reason provided"):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        secs = parse_duration(duration)
        if not secs:
            await interaction.response.send_message("Invalid duration. Use formats like `10m`, `1h`, `7d`.", ephemeral=True)
            return
        try:
            await member.timeout(timedelta(seconds=secs), reason=reason)
        except discord.Forbidden:
            await interaction.response.send_message("Can't mute that member.", ephemeral=True)
            return
        await add_mod_action(member.id, interaction.guild.id, "mute", reason, interaction.user.id, duration)
        try:
            await member.send(embed=mod_dm_embed("mute", interaction.guild.name, reason, str(interaction.user), duration))
        except discord.Forbidden:
            pass
        e = mod_embed("Member Muted", f"{member.mention} timed out for **{duration}**.\n**Reason:** {reason}")
        await interaction.response.send_message(embed=e)
        await self._log(interaction.guild, f"🔇 **{interaction.user}** muted **{member}** for {duration} — {reason}")

    @app_commands.command(name="unmute", description="[Mod] Remove a member's timeout.")
    async def unmute(self, interaction: discord.Interaction, member: discord.Member):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        await member.timeout(None, reason=f"Unmuted by {interaction.user}")
        await interaction.response.send_message(embed=success("Timeout Removed", f"{member.mention} can speak again."))
        await self._log(interaction.guild, f"🔊 **{interaction.user}** unmuted **{member}**")

    @app_commands.command(name="kick", description="[Mod] Kick a member.")
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        await add_mod_action(member.id, interaction.guild.id, "kick", reason, interaction.user.id)
        try:
            await member.send(embed=mod_dm_embed("kick", interaction.guild.name, reason, str(interaction.user)))
        except discord.Forbidden:
            pass
        await member.kick(reason=reason)
        await interaction.response.send_message(embed=mod_embed("Member Kicked", f"{member} was kicked. **Reason:** {reason}"))
        await self._log(interaction.guild, f"👢 **{interaction.user}** kicked **{member}** — {reason}")

    @app_commands.command(name="ban", description="[Mod] Ban a member.")
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided", delete_days: int = 1):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        await add_mod_action(member.id, interaction.guild.id, "ban", reason, interaction.user.id)
        try:
            await member.send(embed=mod_dm_embed("ban", interaction.guild.name, reason, str(interaction.user)))
        except discord.Forbidden:
            pass
        await member.ban(reason=reason, delete_message_days=min(delete_days, 7))
        await interaction.response.send_message(embed=mod_embed("Member Banned", f"{member} was banned.\n**Reason:** {reason}"))
        await self._log(interaction.guild, f"🔨 **{interaction.user}** banned **{member}** — {reason}")

    @app_commands.command(name="unban", description="[Mod] Unban a user by ID.")
    async def unban(self, interaction: discord.Interaction, user_id: str, reason: str = "Unbanned"):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        try:
            user = await self.bot.fetch_user(int(user_id))
            await interaction.guild.unban(user, reason=reason)
            await interaction.response.send_message(embed=success("User Unbanned", f"{user} has been unbanned."))
            await self._log(interaction.guild, f"✅ **{interaction.user}** unbanned **{user}** — {reason}")
        except Exception as e:
            await interaction.response.send_message(embed=error("Unban Failed", str(e)))

    @app_commands.command(name="modhistory", description="Show moderation history for a member.")
    async def modhistory(self, interaction: discord.Interaction, member: discord.Member):
        if not is_staff(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        actions = await get_mod_history(member.id, interaction.guild.id)
        warnings = await get_warnings(member.id, interaction.guild.id)
        if not actions and not warnings:
            await interaction.response.send_message(embed=info("Clean Record", f"{member.mention} has no recorded actions."))
            return

        pages = []
        per_page = 5
        all_entries = [("warn", w["reason"], w["mod_id"], w["created_at"]) for w in warnings] + \
                      [(a["action_type"], a["reason"], a["mod_id"], a["created_at"]) for a in actions]
        all_entries.sort(key=lambda x: x[3], reverse=True)

        for i in range(0, len(all_entries), per_page):
            chunk = all_entries[i:i + per_page]
            e = mod_embed(f"Mod History — {member.display_name}", f"Total entries: {len(all_entries)}")
            for action_type, reason, mod_id, ts in chunk:
                e.add_field(
                    name=f"{action_type.upper()} — <t:{int(datetime.fromisoformat(ts).timestamp())}:R>",
                    value=f"**Reason:** {reason}\n**By:** <@{mod_id}>",
                    inline=False
                )
            pages.append(e)

        if len(pages) == 1:
            await interaction.response.send_message(embed=pages[0])
        else:
            await interaction.response.send_message(embed=pages[0])

    @app_commands.command(name="clear", description="[Mod] Bulk delete messages.")
    async def clear(self, interaction: discord.Interaction, amount: int):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        amount = min(amount, 100)
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"Deleted {len(deleted)} messages.", ephemeral=True)
        await self._log(interaction.guild, f"🗑️ **{interaction.user}** cleared {len(deleted)} messages in {interaction.channel.mention}")

    @app_commands.command(name="slowmode", description="[Mod] Set channel slowmode.")
    async def slowmode(self, interaction: discord.Interaction, seconds: int):
        if not is_mod(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        await interaction.channel.edit(slowmode_delay=seconds)
        await interaction.response.send_message(embed=success("Slowmode Set", f"Slowmode set to **{seconds}s** in this channel."))

    @app_commands.command(name="ticket", description="Open a support ticket.")
    async def ticket(self, interaction: discord.Interaction):
        view = discord.ui.View()
        view.add_item(TicketCategorySelect())
        await interaction.response.send_message(
            embed=info("Open a Ticket", "Select a category below and a private thread will be created for you."),
            view=view,
            ephemeral=True
        )

    # ── Context menu: Report message ────────────────────────────────────────

    @app_commands.context_menu(name="Report to Staff")
    async def report_message(self, interaction: discord.Interaction, message: discord.Message):
        modal = ReportModal(message)
        await interaction.response.send_modal(modal)

    # ── Automod ─────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if not await get_config("automod_enabled", "1") == "1":
            return

        guild = message.guild
        member = message.author
        content = message.content

        bad_words_raw = await get_config("bad_words", "[]")
        bad_words = json.loads(bad_words_raw)
        if bad_words and contains_bad_words(content, bad_words):
            await self._automod_action(message, "Bad word filter triggered.")
            return

        caps_threshold = float(await get_config("caps_percent_threshold", "70")) / 100
        caps_min = int(await get_config("caps_min_length", "15"))
        if is_caps_spam(content, caps_threshold, caps_min):
            await self._automod_action(message, "Excessive caps detected.")
            return

        if count_mentions(message) >= int(await get_config("spam_messages_limit", "4")):
            await self._automod_action(message, "Mass ping detected.")
            await add_mod_action(member.id, guild.id, "auto_mute_masspings", "Mass ping automod", self.bot.user.id, "10m")
            try:
                await member.timeout(timedelta(minutes=10), reason="Mass ping automod")
            except Exception:
                pass
            return

        if await get_config("link_filter_enabled", "1") == "1":
            if contains_link(content):
                whitelist_raw = await get_config("whitelisted_urls", "[]")
                whitelist = json.loads(whitelist_raw)
                for url in extract_links(content):
                    if not is_link_whitelisted(url, whitelist):
                        await self._automod_action(message, "Non-whitelisted link blocked.")
                        return

        now = now_utc().timestamp()
        spam_limit = int(await get_config("spam_messages_limit", "5"))
        spam_window = int(await get_config("spam_window_seconds", "5"))
        self._spam_tracker[member.id] = [t for t in self._spam_tracker[member.id] if now - t < spam_window]
        self._spam_tracker[member.id].append(now)
        if len(self._spam_tracker[member.id]) >= spam_limit:
            if member.id not in self._mute_spam:
                self._mute_spam.add(member.id)
                await self._automod_action(message, "Spam detected — too many messages too fast.")
                await add_mod_action(member.id, guild.id, "auto_mute_spam", "Spam automod", self.bot.user.id, "5m")
                try:
                    await member.timeout(timedelta(minutes=5), reason="Spam automod")
                except Exception:
                    pass
                await asyncio.sleep(300)
                self._mute_spam.discard(member.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        created = member.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        account_age_days = (now_utc() - created).days
        raid_age_threshold = int(await get_config("raid_account_age_days", "7"))

        if account_age_days < raid_age_threshold:
            self._raid_tracker = [t for t in self._raid_tracker if (now_utc().timestamp() - t) < int(await get_config("raid_window_seconds", "120"))]
            self._raid_tracker.append(now_utc().timestamp())
            raid_limit = int(await get_config("raid_join_limit", "5"))
            if len(self._raid_tracker) >= raid_limit:
                self._raid_tracker.clear()
                mod_room = get_channel(guild, "MOD_ROOM_CHANNEL_ID")
                staff_role = get_role(guild, "ROLE_CRAZIE_MOD_ID")
                if mod_room:
                    ping = staff_role.mention if staff_role else ""
                    e = discord.Embed(
                        title="🚨 RAID ALERT — Server Under Attack",
                        description=(
                            f"**{raid_limit}+** new accounts under **{raid_age_threshold} days old** joined in the last "
                            f"{await get_config('raid_window_seconds', '120')} seconds.\n\n"
                            "**Immediate action may be required. Consider enabling Community verification.**"
                        ),
                        color=0xFF0000
                    )
                    e.timestamp = now_utc()
                    await mod_room.send(content=ping, embed=e)

    async def _automod_action(self, message: discord.Message, reason: str):
        try:
            await message.delete()
        except Exception:
            pass
        try:
            await message.channel.send(
                f"{message.author.mention} Message removed — **{reason}**",
                delete_after=6
            )
        except Exception:
            pass
        await self._log(message.guild, f"🤖 **AutoMod** removed message from {message.author.mention} — {reason}")

    async def _log(self, guild: discord.Guild, text: str):
        log_ch = get_channel(guild, "BOT_LOGS_CHANNEL_ID")
        if log_ch:
            e = discord.Embed(description=text, color=0xFF6B00)
            e.timestamp = now_utc()
            await log_ch.send(embed=e)

    async def cog_load(self):
        self.bot.tree.add_command(self.report_message)


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
