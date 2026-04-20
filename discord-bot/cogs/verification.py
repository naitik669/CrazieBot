import discord
from discord.ext import commands
from discord import app_commands
import random
import os

from utils.helpers import get_role, get_channel, VERIFY_HYPE
from utils.embeds import welcome_dm, verify_intro_embed, info, success, error
from utils.database import get_or_create_member, ensure_badge


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="✅  Verify Me",
        style=discord.ButtonStyle.success,
        custom_id="verify_button_persistent"
    )
    async def verify_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        guild = interaction.guild

        newcomer_role = get_role(guild, "ROLE_NEWCOMER_ID")
        chill_role = get_role(guild, "ROLE_CHILL_GUY_ID")

        if chill_role and chill_role in member.roles:
            await interaction.response.send_message(
                "You're already in the Crazie Army. No need to verify again.",
                ephemeral=True
            )
            return

        try:
            if newcomer_role and newcomer_role in member.roles:
                await member.remove_roles(newcomer_role, reason="Verification")
            if chill_role:
                await member.add_roles(chill_role, reason="Verification complete")
        except discord.Forbidden:
            await interaction.response.send_message(
                "Ran into a permissions issue. Ping a mod.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            "Done. You're now verified — welcome to the Crazie Army. 🎉",
            ephemeral=True
        )

        intro_channel = get_channel(guild, "INTRODUCTIONS_CHANNEL_ID")
        if intro_channel:
            hype = random.choice(VERIFY_HYPE)
            embed = verify_intro_embed(member, hype)
            await intro_channel.send(embed=embed)

        await ensure_badge(member.id, "First Post")

        log_ch = get_channel(guild, "BOT_LOGS_CHANNEL_ID")
        if log_ch:
            e = info("Member Verified", f"{member.mention} (`{member.id}`) has been verified.")
            await log_ch.send(embed=e)


class RolePickerView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(SkillSelect())
        self.add_item(PlatformSelect())
        self.add_item(NotificationSelect())
        self.add_item(VibeSelect())


class SkillSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Streamer", value="ROLE_STREAMER_ID", emoji="🎮"),
            discord.SelectOption(label="Editor", value="ROLE_EDITOR_ID", emoji="🎬"),
            discord.SelectOption(label="Animator", value="ROLE_ANIMATOR_ID", emoji="✨"),
            discord.SelectOption(label="Artist", value="ROLE_ARTIST_ID", emoji="🎨"),
            discord.SelectOption(label="Programmer", value="ROLE_PROGRAMMER_ID", emoji="💻"),
            discord.SelectOption(label="Gamer", value="ROLE_GAMER_ID", emoji="🕹️"),
            discord.SelectOption(label="Just Vibing", value="ROLE_VIBER_ID", emoji="😎"),
        ]
        super().__init__(
            placeholder="What do you do?",
            options=options,
            custom_id="skill_select_persistent",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        await _assign_role(interaction, self.values[0], "skill")


class PlatformSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="YouTube", value="ROLE_SPECIAL_YOUTUBE_ID", emoji="📺"),
            discord.SelectOption(label="Twitch", value="twitch_none", emoji="💜"),
            discord.SelectOption(label="TikTok", value="tiktok_none", emoji="🎵"),
            discord.SelectOption(label="Instagram", value="instagram_none", emoji="📸"),
            discord.SelectOption(label="None Yet", value="none_platform", emoji="🤷"),
        ]
        super().__init__(
            placeholder="Your platform?",
            options=options,
            custom_id="platform_select_persistent",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val in ("twitch_none", "tiktok_none", "instagram_none", "none_platform"):
            await interaction.response.send_message("Platform noted! No role assigned for that one.", ephemeral=True)
            return
        await _assign_role(interaction, val, "platform")


class NotificationSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Events", value="ROLE_EVENTS_PING_ID", emoji="📅"),
            discord.SelectOption(label="Collabs", value="ROLE_COLLABS_PING_ID", emoji="🤝"),
            discord.SelectOption(label="Giveaways", value="ROLE_GIVEAWAYS_PING_ID", emoji="🎁"),
            discord.SelectOption(label="Stream Alerts", value="ROLE_STREAM_ALERTS_PING_ID", emoji="🔴"),
            discord.SelectOption(label="Content Drops", value="ROLE_CONTENT_DROPS_PING_ID", emoji="📦"),
        ]
        super().__init__(
            placeholder="Notification pings?",
            options=options,
            custom_id="notif_select_persistent",
            min_values=0,
            max_values=5,
        )

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        added = []
        for env_key in self.values:
            role = get_role(guild, env_key)
            if role and role not in member.roles:
                try:
                    await member.add_roles(role, reason="Self-assign notification ping")
                    added.append(role.name)
                except Exception:
                    pass
        msg = f"Pinged for: **{', '.join(added)}**" if added else "No new pings added — you might already have them."
        await interaction.response.send_message(msg, ephemeral=True)


class VibeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Here to Grind", value="grind", emoji="⚙️"),
            discord.SelectOption(label="Here to Chill", value="chill", emoji="🛋️"),
            discord.SelectOption(label="Both", value="both", emoji="🔥"),
        ]
        super().__init__(
            placeholder="What's your vibe?",
            options=options,
            custom_id="vibe_select_persistent",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        vibe_map = {
            "grind": "Grinder detected. The XP leaderboard sees you.",
            "chill": "Chill mode activated. The lounge awaits.",
            "both": "All gas, no brakes. Perfect CrazieCast energy.",
        }
        await interaction.response.send_message(vibe_map.get(self.values[0], "Vibe set!"), ephemeral=True)


async def _assign_role(interaction: discord.Interaction, env_key: str, category: str):
    guild = interaction.guild
    member = interaction.user
    role = get_role(guild, env_key)
    if not role:
        await interaction.response.send_message("That role isn't configured yet. Ping a mod.", ephemeral=True)
        return
    if role in member.roles:
        await member.remove_roles(role, reason="Self-deselect")
        await interaction.response.send_message(f"Removed **{role.name}**.", ephemeral=True)
    else:
        await member.add_roles(role, reason="Self-assign")
        await interaction.response.send_message(f"You're now a **{role.name}**. Respect. 🔥", ephemeral=True)


class Verification(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(VerifyView())
        self.bot.add_view(RolePickerView())

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        newcomer_role = get_role(guild, "ROLE_NEWCOMER_ID")
        if newcomer_role:
            try:
                await member.add_roles(newcomer_role, reason="Auto-assign on join")
            except Exception:
                pass

        await get_or_create_member(member.id, guild.id)

        try:
            embed = welcome_dm(member)
            await member.send(embed=embed)
        except discord.Forbidden:
            pass

        log_ch = get_channel(guild, "BOT_LOGS_CHANNEL_ID")
        if log_ch:
            e = info("Member Joined", f"{member.mention} (`{member.id}`) joined the server.")
            await log_ch.send(embed=e)

    @app_commands.command(name="setup_verify", description="[Staff] Post the verification embed in the verify channel.")
    async def setup_verify(self, interaction: discord.Interaction):
        from utils.helpers import is_staff
        if not is_staff(interaction.user):
            await interaction.response.send_message("You don't have permission to do that.", ephemeral=True)
            return
        embed = discord.Embed(
            title="🔐 Verify Your Account",
            description=(
                "Welcome to **CrazieCast**!\n\n"
                "Click the button below to verify yourself and unlock the full server.\n"
                "By verifying, you agree to follow the rules and join the Crazie Army.\n\n"
                "*It takes two seconds. Do it. We're waiting.*"
            ),
            color=0xFF6B00
        )
        embed.set_footer(text="CrazieBot • CrazieCast")
        await interaction.channel.send(embed=embed, view=VerifyView())
        await interaction.response.send_message("Verification panel posted.", ephemeral=True)

    @app_commands.command(name="setup_roles", description="[Staff] Post the role picker embed in the pickup roles channel.")
    async def setup_roles(self, interaction: discord.Interaction):
        from utils.helpers import is_staff
        if not is_staff(interaction.user):
            await interaction.response.send_message("You don't have permission to do that.", ephemeral=True)
            return
        embed = discord.Embed(
            title="🎭 Pick Your Roles",
            description=(
                "Tell the server who you are and what you're here for.\n"
                "Use the dropdowns below — selections are instant and only visible to you.\n\n"
                "**No judgment. Just vibes.**"
            ),
            color=0x8B2BE2
        )
        embed.add_field(name="🎯 What You Do", value="Skill role — how you spend your time here", inline=False)
        embed.add_field(name="📱 Your Platform", value="Where your content lives", inline=False)
        embed.add_field(name="🔔 Notification Pings", value="What you want to be pinged for", inline=False)
        embed.add_field(name="✨ Your Vibe", value="How you roll in CrazieCast", inline=False)
        embed.set_footer(text="CrazieBot • CrazieCast")
        await interaction.channel.send(embed=embed, view=RolePickerView())
        await interaction.response.send_message("Role picker panel posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Verification(bot))
