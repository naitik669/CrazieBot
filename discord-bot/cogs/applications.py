import discord
from discord.ext import commands
from discord import app_commands
import aiosqlite

from utils.helpers import get_channel, get_role, is_staff, now_utc
from utils.embeds import info, success, error
from utils.database import DB_PATH


class StaffApplicationModal(discord.ui.Modal, title="Staff Application — CrazieCast"):
    why = discord.ui.TextInput(
        label="Why do you want to be staff?",
        style=discord.TextStyle.paragraph,
        max_length=500,
        placeholder="Tell us your motivation..."
    )
    what_different = discord.ui.TextInput(
        label="What makes you different from others?",
        style=discord.TextStyle.paragraph,
        max_length=500,
        placeholder="What's your edge?"
    )
    hours = discord.ui.TextInput(
        label="Hours per week you can dedicate?",
        style=discord.TextStyle.short,
        max_length=20,
        placeholder="e.g. 15-20 hours"
    )
    timezone = discord.ui.TextInput(
        label="Your timezone?",
        style=discord.TextStyle.short,
        max_length=50,
        placeholder="e.g. UTC+5:30, EST, PST"
    )
    experience = discord.ui.TextInput(
        label="Prior moderation experience?",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False,
        placeholder="Any previous mod roles or relevant experience?"
    )

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user

        review_ch = get_channel(guild, "APPLICATION_REVIEW_CHANNEL_ID")
        mod_role = get_role(guild, "ROLE_CRAZIE_MOD_ID")

        app_embed = discord.Embed(
            title=f"📋 Staff Application — {member.display_name}",
            color=0x8B2BE2
        )
        app_embed.set_thumbnail(url=member.display_avatar.url)
        app_embed.add_field(name="👤 Applicant", value=f"{member.mention} (`{member.id}`)", inline=True)
        app_embed.add_field(name="📅 Submitted", value=f"<t:{int(now_utc().timestamp())}:F>", inline=True)
        app_embed.add_field(name="🎯 Why Staff?", value=self.why.value, inline=False)
        app_embed.add_field(name="⭐ What Makes You Different?", value=self.what_different.value, inline=False)
        app_embed.add_field(name="⏰ Hours/Week", value=self.hours.value, inline=True)
        app_embed.add_field(name="🌍 Timezone", value=self.timezone.value, inline=True)
        app_embed.add_field(name="🛡️ Mod Experience", value=self.experience.value or "None listed", inline=False)
        app_embed.set_footer(text="React ✅ to approve or ❌ to deny. CrazieBot will handle the rest.")

        ping = mod_role.mention if mod_role else ""
        if review_ch:
            review_view = ApplicationReviewView(member.id)
            msg = await review_ch.send(content=ping, embed=app_embed, view=review_view)
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "INSERT OR REPLACE INTO bot_config (key_name, value) VALUES (?,?)",
                    (f"app_msg_{member.id}", str(msg.id))
                )
                await db.commit()

        try:
            dm_embed = discord.Embed(
                title="📬 Application Received!",
                description=(
                    "Your staff application for **CrazieCast** has been submitted successfully!\n\n"
                    "The mod team reviews every application personally. "
                    "You'll hear back regardless of the outcome — we respect the effort it takes to apply.\n\n"
                    "Keep being active, keep contributing, and keep showing up. That's what staff is made of. 💪"
                ),
                color=0x8B2BE2
            )
            dm_embed.set_footer(text="CrazieBot • CrazieCast")
            await member.send(embed=dm_embed)
        except discord.Forbidden:
            pass

        await interaction.response.send_message(
            "✅ Your application has been submitted. We'll be in touch!",
            ephemeral=True
        )


class StaffApplyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="📋 Apply for Staff",
        style=discord.ButtonStyle.primary,
        custom_id="staff_apply_btn_persistent"
    )
    async def apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(StaffApplicationModal())


class ApplicationReviewView(discord.ui.View):
    def __init__(self, applicant_id: int):
        super().__init__(timeout=None)
        self.applicant_id = applicant_id

    @discord.ui.button(label="✅ Approve", style=discord.ButtonStyle.success, custom_id="app_approve_btn")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        guild = interaction.guild
        member = guild.get_member(self.applicant_id)
        if not member:
            await interaction.response.send_message("Member not found in server.", ephemeral=True)
            return

        staff_role = get_role(guild, "ROLE_CRAZIE_STAFF_ID")
        if staff_role:
            try:
                await member.add_roles(staff_role, reason=f"Staff application approved by {interaction.user}")
            except discord.Forbidden:
                pass

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        try:
            e = discord.Embed(
                title="🎉 You're in! Welcome to the Team!",
                description=(
                    "Your staff application for **CrazieCast** has been **approved**!\n\n"
                    "You've been given the **Crazie Staff** role. "
                    "Head to the staff channels, introduce yourself, and get ready to make a difference.\n\n"
                    "The Crazie Army just got stronger. Welcome, Staff. 🔥"
                ),
                color=0x2ECC71
            )
            e.set_footer(text="CrazieBot • CrazieCast Staff Team")
            await member.send(embed=e)
        except discord.Forbidden:
            pass

        await interaction.response.send_message(f"Application approved. {member.mention} is now Crazie Staff.", ephemeral=False)

    @discord.ui.button(label="❌ Deny", style=discord.ButtonStyle.danger, custom_id="app_deny_btn")
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction.user):
            await interaction.response.send_message("Staff only.", ephemeral=True)
            return
        guild = interaction.guild
        member = guild.get_member(self.applicant_id)

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        if member:
            try:
                e = discord.Embed(
                    title="Application Update",
                    description=(
                        "After careful review, your staff application for **CrazieCast** was not approved at this time.\n\n"
                        "This isn't a reflection of your worth as a community member — the team just needed a specific fit "
                        "for this round. Keep contributing, keep being consistent, and apply again in the future.\n\n"
                        "We see you. Keep grinding. 💙"
                    ),
                    color=0xFF6B00
                )
                e.set_footer(text="CrazieBot • CrazieCast")
                await member.send(embed=e)
            except discord.Forbidden:
                pass

        await interaction.response.send_message("Application denied. Member notified via DM.", ephemeral=True)


class Applications(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(StaffApplyView())

    @app_commands.command(name="setup_staff_app", description="[Staff] Post the staff application panel.")
    async def setup_staff_app(self, interaction: discord.Interaction):
        if not is_staff(interaction.user):
            await interaction.response.send_message("No permission.", ephemeral=True)
            return
        e = discord.Embed(
            title="🛡️ Join the CrazieCast Staff Team",
            description=(
                "Think you have what it takes to help run CrazieCast?\n\n"
                "We're always looking for dedicated, fair, and passionate members to join the team.\n\n"
                "**What we look for:**\n"
                "• Active and engaged with the community\n"
                "• Calm under pressure\n"
                "• Fair and consistent\n"
                "• Someone who actually cares about this place\n\n"
                "Click the button below to apply. The team reviews every application personally."
            ),
            color=0x8B2BE2
        )
        e.set_footer(text="CrazieBot • CrazieCast — May the best Crazies lead.")
        await interaction.channel.send(embed=e, view=StaffApplyView())
        await interaction.response.send_message("Staff application panel posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Applications(bot))
