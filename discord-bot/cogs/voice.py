import discord
from discord.ext import commands
from discord import app_commands
import os

import aiosqlite
from utils.database import DB_PATH
from utils.helpers import get_channel, is_staff, now_utc
from utils.embeds import success, error, info


class Voice(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ── Temp VC system ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        create_vc_id = os.getenv("CREATE_VC_CHANNEL_ID")
        if create_vc_id and after.channel and str(after.channel.id) == create_vc_id:
            category = after.channel.category
            overwrites = {
                member.guild.default_role: discord.PermissionOverwrite(connect=True, view_channel=True),
                member: discord.PermissionOverwrite(connect=True, manage_channels=True, move_members=True, view_channel=True),
                member.guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True, view_channel=True),
            }
            try:
                new_vc = await member.guild.create_voice_channel(
                    name=f"🎙️ {member.display_name}'s VC",
                    category=category,
                    overwrites=overwrites,
                    reason="Temp VC"
                )
                await member.move_to(new_vc)
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "INSERT OR REPLACE INTO temp_vcs (channel_id, owner_id, guild_id) VALUES (?,?,?)",
                        (new_vc.id, member.id, member.guild.id)
                    )
                    await db.commit()
            except Exception:
                pass

        if before.channel and before.channel.id != (int(create_vc_id) if create_vc_id and create_vc_id.isdigit() else 0):
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (before.channel.id,))
                row = await cur.fetchone()
                if row:
                    if len(before.channel.members) == 0:
                        try:
                            await before.channel.delete(reason="Temp VC empty")
                        except Exception:
                            pass
                        await db.execute("DELETE FROM temp_vcs WHERE channel_id = ?", (before.channel.id,))
                        await db.commit()

    # ── VC commands ───────────────────────────────────────────────────────

    @app_commands.command(name="vc_rename", description="Rename your temporary voice channel.")
    @app_commands.describe(name="New channel name")
    async def vc_rename(self, interaction: discord.Interaction, name: str):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(embed=error("Not in VC", "You need to be in a voice channel."), ephemeral=True)
            return
        vc = interaction.user.voice.channel
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (vc.id,))
            row = await cur.fetchone()
        if not row or row[0] != interaction.user.id:
            await interaction.response.send_message(embed=error("Not your VC", "You can only rename your own temp VC."), ephemeral=True)
            return
        try:
            await vc.edit(name=name[:100])
            await interaction.response.send_message(embed=success("VC Renamed", f"Channel renamed to **{name}**."), ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(embed=error("Failed", str(e)), ephemeral=True)

    @app_commands.command(name="vc_lock", description="Lock your temporary voice channel.")
    async def vc_lock(self, interaction: discord.Interaction):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(embed=error("Not in VC", "Join a voice channel first."), ephemeral=True)
            return
        vc = interaction.user.voice.channel
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (vc.id,))
            row = await cur.fetchone()
        if not row or row[0] != interaction.user.id:
            await interaction.response.send_message(embed=error("Not your VC", "Can only lock your own channel."), ephemeral=True)
            return
        try:
            await vc.set_permissions(interaction.guild.default_role, connect=False)
            await interaction.response.send_message(embed=success("VC Locked", "Nobody else can join. Your private space. 🔒"), ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(embed=error("Failed", str(ex)), ephemeral=True)

    @app_commands.command(name="vc_unlock", description="Unlock your temporary voice channel.")
    async def vc_unlock(self, interaction: discord.Interaction):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(embed=error("Not in VC", "Join a voice channel first."), ephemeral=True)
            return
        vc = interaction.user.voice.channel
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (vc.id,))
            row = await cur.fetchone()
        if not row or row[0] != interaction.user.id:
            await interaction.response.send_message(embed=error("Not your VC", "Can only unlock your own channel."), ephemeral=True)
            return
        try:
            await vc.set_permissions(interaction.guild.default_role, connect=True)
            await interaction.response.send_message(embed=success("VC Unlocked", "Channel is open again. 🔓"), ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(embed=error("Failed", str(ex)), ephemeral=True)

    @app_commands.command(name="vc_limit", description="Set a user limit for your voice channel.")
    @app_commands.describe(limit="Max number of users (0 = unlimited)")
    async def vc_limit(self, interaction: discord.Interaction, limit: int):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(embed=error("Not in VC", "Join a voice channel first."), ephemeral=True)
            return
        vc = interaction.user.voice.channel
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (vc.id,))
            row = await cur.fetchone()
        if not row or row[0] != interaction.user.id:
            await interaction.response.send_message(embed=error("Not your VC", "Can only limit your own channel."), ephemeral=True)
            return
        try:
            await vc.edit(user_limit=max(0, min(limit, 99)))
            msg = f"User limit set to **{limit}**." if limit > 0 else "User limit removed. All welcome."
            await interaction.response.send_message(embed=success("Limit Set", msg), ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(embed=error("Failed", str(ex)), ephemeral=True)

    @app_commands.command(name="vc_invite", description="Invite someone to your locked voice channel.")
    async def vc_invite(self, interaction: discord.Interaction, member: discord.Member):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(embed=error("Not in VC", "Join a voice channel first."), ephemeral=True)
            return
        vc = interaction.user.voice.channel
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT owner_id FROM temp_vcs WHERE channel_id = ?", (vc.id,))
            row = await cur.fetchone()
        if not row or row[0] != interaction.user.id:
            await interaction.response.send_message(embed=error("Not your VC", "Can only invite to your own channel."), ephemeral=True)
            return
        try:
            await vc.set_permissions(member, connect=True, view_channel=True)
            await interaction.response.send_message(embed=success("Invited", f"{member.mention} can now join your VC."), ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(embed=error("Failed", str(ex)), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Voice(bot))
