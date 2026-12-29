
import discord
from discord.ext import commands
import platform
import time

from config import PREFIX, BOT_NAME, VERSION


PREFIXES = PREFIX if isinstance(PREFIX, (tuple, list)) else (PREFIX,)


class Core(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.start_time = time.time()

    # ---------------- READY ----------------

    @commands.Cog.listener()
    async def on_ready(self):
        if getattr(self.bot, "_core_ready", False):
            return

        self.bot._core_ready = True

        print("=" * 50)
        print(f"{BOT_NAME} is online!")
        print(f"Version: {VERSION}")
        print(f"Discord.py: {discord.__version__}")
        print(f"Python: {platform.python_version()}")
        print(f"Servers: {len(self.bot.guilds)}")
        print("=" * 50)

    # ---------------- PING ----------------

    @commands.command(name="ping")
    async def ping(self, ctx):
        latency = round(self.bot.latency * 1000)

        embed = discord.Embed(
            title="🏓 Nayoa Pong!",
            color=discord.Color.green()
        )

        embed.add_field(
            name="Latency",
            value=f"`{latency}ms`",
            inline=True
        )

        embed.add_field(
            name="Status",
            value="🟢 Online",
            inline=True
        )

        await ctx.send(embed=embed)

    # ---------------- BOT INFO ----------------

    @commands.command(name="botinfo", aliases=["about"])
    async def botinfo(self, ctx):
        uptime = int(time.time() - self.start_time)

        days, remainder = divmod(uptime, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        uptime_text = (
            f"{days}d {hours}h {minutes}m {seconds}s"
        )

        users = sum(
            guild.member_count or 0
            for guild in self.bot.guilds
        )

        embed = discord.Embed(
            title=f"✨ {BOT_NAME}",
            description="Your all-in-one Discord community assistant.",
            color=discord.Color.gold()
        )

        if self.bot.user:
            embed.set_thumbnail(
                url=self.bot.user.display_avatar.url
            )

        embed.add_field(
            name="Version",
            value=f"`{VERSION}`",
            inline=True
        )

        embed.add_field(
            name="Servers",
            value=f"`{len(self.bot.guilds)}`",
            inline=True
        )

        embed.add_field(
            name="Users",
            value=f"`{users:,}`",
            inline=True
        )

        embed.add_field(
            name="Latency",
            value=f"`{round(self.bot.latency * 1000)}ms`",
            inline=True
        )

        embed.add_field(
            name="Uptime",
            value=f"`{uptime_text}`",
            inline=True
        )

        embed.add_field(
            name="Prefixes",
            value="`$` and `?`",
            inline=True
        )

        embed.set_footer(
            text=f"{BOT_NAME} • v{VERSION}"
        )

        await ctx.send(embed=embed)

    # ---------------- SERVER COUNT ----------------

    @commands.command(name="servers")
    async def servers(self, ctx):
        users = sum(
            guild.member_count or 0
            for guild in self.bot.guilds
        )

        embed = discord.Embed(
            title="🌐 Nayoa Network",
            color=discord.Color.gold()
        )

        embed.add_field(
            name="Servers",
            value=f"`{len(self.bot.guilds):,}`",
            inline=True
        )

        embed.add_field(
            name="Users",
            value=f"`{users:,}`",
            inline=True
        )

        await ctx.send(embed=embed)

    # ---------------- UPTIME ----------------

    @commands.command(name="uptime")
    async def uptime(self, ctx):
        seconds = int(time.time() - self.start_time)

        days, remainder = divmod(seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        embed = discord.Embed(
            title="⏱️ Nayoa Uptime",
            description=(
                f"`{days}d {hours}h "
                f"{minutes}m {seconds}s`"
            ),
            color=discord.Color.green()
        )

        await ctx.send(embed=embed)

    # ---------------- INVITE ----------------

    @commands.command(name="invite")
    async def invite(self, ctx):
        if not self.bot.user:
            await ctx.send("❌ Bot information isn't ready yet.")
            return

        permissions = discord.Permissions.all()

        invite_url = discord.utils.oauth_url(
            self.bot.user.id,
            permissions=permissions,
            scopes=("bot",)
        )

        embed = discord.Embed(
            title="🔗 Invite Nayoa",
            description=(
                f"[Click here to invite {BOT_NAME}]"
                f"({invite_url})"
            ),
            color=discord.Color.gold()
        )

        await ctx.send(embed=embed)

    # ---------------- HELP ----------------

    @commands.command(name="help")
    async def help(self, ctx, category: str = None):

        categories = {
            "moderation": (
                "🛡️ Moderation",
                "`ban`, `kick`, `timeout`, `warn`, `purge`"
            ),
            "automod": (
                "🤖 AutoMod",
                "`automod`"
            ),
            "tickets": (
                "🎫 Tickets",
                "`ticketpanel`, `ticketsetup`"
            ),
            "economy": (
                "💰 Economy",
                "`balance`, `daily`, `work`, `pay`"
            ),
            "games": (
                "🎮 Games",
                "`dice`, `rps`, `quiz`, `guess`"
            ),
            "leveling": (
                "📈 Leveling",
                "`rank`, `level`, `leaderboard`"
            ),
            "afk": (
                "😴 AFK",
                "`afk`"
            ),
            "giveaways": (
                "🎁 Giveaways",
                "`giveaway`"
            ),
            "utility": (
                "⚙️ Utility",
                "`userinfo`, `serverinfo`, `avatar`"
            ),
            "custom": (
                "✨ Custom Commands",
                "`customadd`, `customlist`"
            ),
            "ai": (
                "🤖 AI",
                "`ai`, `ask`"
            ),
            "music": (
                "🎵 Music",
                "`play`, `pause`, `skip`, `queue`"
            ),
        }

        if category:
            key = category.lower()

            if key not in categories:
                await ctx.send(
                    "❌ Category not found. Use `$help`."
                )
                return

            name, value = categories[key]

            embed = discord.Embed(
                title=name,
                description=value,
                color=discord.Color.gold()
            )

            embed.set_footer(
                text=f"{BOT_NAME} • Use $ or ?"
            )

            await ctx.send(embed=embed)
            return

        embed = discord.Embed(
            title=f"📚 {BOT_NAME} Help",
            description=(
                "**Available prefixes:** `$` and `?`\n"
                "**Examples:** `$ping` or `?ping`\n\n"
                "Use `$help <category>` to view a category."
            ),
            color=discord.Color.gold()
        )

        for key, (name, value) in categories.items():
            embed.add_field(
                name=name,
                value=value,
                inline=False
            )

        embed.add_field(
            name="⭐ General",
            value="`ping`, `botinfo`, `servers`, `uptime`, `invite`",
            inline=False
        )

        embed.set_footer(
            text=f"{BOT_NAME} • v{VERSION}"
        )

        await ctx.send(embed=embed)

    # ---------------- GUILD JOIN ----------------

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        print(
            f"[GUILD JOIN] {guild.name} ({guild.id})"
        )

        owner = guild.owner

        if owner:
            try:
                await owner.send(
                    f"👋 Thanks for adding **{BOT_NAME}** "
                    f"to **{guild.name}**!\n\n"
                    "Use `$help` or `?help` to get started."
                )
            except discord.Forbidden:
                pass

    # ---------------- GUILD REMOVE ----------------

    @commands.Cog.listener()
    async def on_guild_remove(self, guild):
        print(
            f"[GUILD LEFT] {guild.name} ({guild.id})"
        )


async def setup(bot):
    await bot.add_cog(Core(bot))
