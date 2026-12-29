
import discord
from discord.ext import commands

from database.database import db
from utils.checks import guild_only
from utils.embeds import info


class Analytics(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ANALYTICS
    @commands.group(name="analytics", invoke_without_command=True)
    @guild_only()
    async def analytics(self, ctx):
        await ctx.send(
            embed=info(
                "📊 Nayoa Analytics",
                "Use `$analytics overview`, `$analytics members`, "
                "`$analytics channels`, `$analytics roles`, "
                "`$analytics server` or `$analytics activity`."
            )
        )

    # OVERVIEW
    @analytics.command(name="overview")
    async def overview(self, ctx):
        guild = ctx.guild

        total = guild.member_count or 0
        bots = sum(member.bot for member in guild.members)
        humans = total - bots

        online = sum(
            not member.bot and member.status != discord.Status.offline
            for member in guild.members
        )

        embed = info(
            f"📊 {guild.name} Analytics",
            (
                f"👥 **Members:** `{total:,}`\n"
                f"👤 **Humans:** `{humans:,}`\n"
                f"🤖 **Bots:** `{bots:,}`\n"
                f"🟢 **Online:** `{online:,}`\n\n"
                f"💬 **Text Channels:** `{len(guild.text_channels)}`\n"
                f"🔊 **Voice Channels:** `{len(guild.voice_channels)}`\n"
                f"📁 **Categories:** `{len(guild.categories)}`\n"
                f"🎭 **Roles:** `{len(guild.roles)}`\n\n"
                f"📅 **Created:** `{guild.created_at.strftime('%d %b %Y')}`"
            )
        )

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        await ctx.send(embed=embed)

    # MEMBERS
    @analytics.command(name="members")
    async def members(self, ctx):
        guild = ctx.guild

        total = guild.member_count or 0
        humans = sum(not member.bot for member in guild.members)
        bots = sum(member.bot for member in guild.members)

        online = sum(
            member.status != discord.Status.offline
            for member in guild.members
        )
        idle = sum(
            member.status == discord.Status.idle
            for member in guild.members
        )
        dnd = sum(
            member.status == discord.Status.dnd
            for member in guild.members
        )

        await ctx.send(
            embed=info(
                "👥 Member Analytics",
                (
                    f"**Total:** `{total:,}`\n"
                    f"**Humans:** `{humans:,}`\n"
                    f"**Bots:** `{bots:,}`\n\n"
                    f"🟢 **Online:** `{online:,}`\n"
                    f"🟡 **Idle:** `{idle:,}`\n"
                    f"🔴 **DND:** `{dnd:,}`"
                )
            )
        )

    # CHANNELS
    @analytics.command(name="channels")
    async def channels(self, ctx):
        guild = ctx.guild

        await ctx.send(
            embed=info(
                "📺 Channel Analytics",
                (
                    f"💬 **Text:** `{len(guild.text_channels)}`\n"
                    f"🔊 **Voice:** `{len(guild.voice_channels)}`\n"
                    f"🗂️ **Categories:** `{len(guild.categories)}`\n"
                    f"📰 **Forums:** `{len(guild.forums)}`"
                )
            )
        )

    # ROLES
    @analytics.command(name="roles")
    async def roles(self, ctx):
        guild = ctx.guild

        roles = [
            role for role in guild.roles
            if role != guild.default_role
        ]

        managed = sum(role.managed for role in roles)
        normal = len(roles) - managed

        await ctx.send(
            embed=info(
                "🎭 Role Analytics",
                (
                    f"**Total roles:** `{len(roles):,}`\n"
                    f"**Custom roles:** `{normal:,}`\n"
                    f"**Managed roles:** `{managed:,}`"
                )
            )
        )

    # SERVER INFO
    @analytics.command(name="server")
    @commands.has_permissions(manage_guild=True)
    async def server(self, ctx):
        guild = ctx.guild
        owner = guild.owner.mention if guild.owner else "Unknown"

        await ctx.send(
            embed=info(
                f"📊 {guild.name}",
                (
                    f"**Server ID:** `{guild.id}`\n"
                    f"**Owner:** {owner}\n"
                    f"**Members:** `{guild.member_count or 0:,}`\n"
                    f"**Boost Level:** `{guild.premium_tier}`\n"
                    f"**Boosts:** `{guild.premium_subscription_count or 0}`\n"
                    f"**Verification:** `{guild.verification_level.name}`\n"
                    f"**Created:** `{guild.created_at.strftime('%d %b %Y')}`"
                )
            )
        )

    # GUILD ACTIVITY
    @analytics.command(name="activity")
    @commands.has_permissions(manage_guild=True)
    async def activity(self, ctx):
        try:
            rows = await db.fetchall(
                """
                SELECT *
                FROM bot_logs
                WHERE guild_id = ?
                ORDER BY created_at DESC
                LIMIT 10
                """,
                (ctx.guild.id,)
            )
        except Exception:
            rows = []

        if not rows:
            await ctx.send(
                embed=info(
                    "📈 Activity",
                    "No tracked activity is available yet."
                )
            )
            return

        lines = []

        for row in rows:
            action = (
                row["action"]
                if "action" in row.keys()
                else "Activity"
            )
            lines.append(f"• `{action}`")

        await ctx.send(
            embed=info(
                "📈 Recent Activity",
                "\n".join(lines)
            )
        )

    # BOT STATISTICS
    @commands.command(name="statistics", aliases=["stats"])
    @guild_only()
    async def statistics(self, ctx):
        guilds = len(self.bot.guilds)

        members = sum(
            guild.member_count or 0
            for guild in self.bot.guilds
        )

        latency = round(self.bot.latency * 1000)

        await ctx.send(
            embed=info(
                "📊 Nayoa 2.0 Premium Statistics",
                (
                    f"🌐 **Servers:** `{guilds:,}`\n"
                    f"👥 **Users:** `{members:,}`\n"
                    f"📡 **Latency:** `{latency}ms`\n"
                    f"🐍 **Python:** `{discord.__version__}`"
                )
            )
        )


async def setup(bot):
    await bot.add_cog(Analytics(bot))
