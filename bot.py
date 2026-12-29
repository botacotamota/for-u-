
import asyncio
import discord
from discord.ext import commands

from config import TOKEN, PREFIX, BOT_NAME, VERSION
from database.database import db


# Support both prefixes: $ and ?
PREFIXES = PREFIX if isinstance(PREFIX, (tuple, list)) else (PREFIX,)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


class Nayoa(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned_or(*PREFIXES),
            intents=intents,
            help_command=None
        )

        self.db = db
        self.maintenance_mode = False
        self._nayoa_ready = False

    async def setup_hook(self):
        await self.db.initialize()

        cogs = [
            "cogs.core",
            "cogs.moderation",
            "cogs.afk",
            "cogs.economy",
            "cogs.games",
            "cogs.tickets",
            "cogs.welcome",
            "cogs.automod",
            "cogs.leveling",
            "cogs.giveaways",
            "cogs.utility",
            "cogs.custom_commands",
            "cogs.analytics",
            "cogs.automation",
            "cogs.premium",
            "cogs.music",
            "cogs.ai",
            "cogs.owner",
            "cogs.logging",
        ]

        failed = []

        for cog in cogs:
            try:
                await self.load_extension(cog)
                print(f"[NAYOA] Loaded: {cog}")
            except Exception as e:
                failed.append((cog, e))
                print(
                    f"[NAYOA] FAILED: {cog} "
                    f"-> {type(e).__name__}: {e}"
                )

        # Remove globally registered slash commands.
        try:
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
            print("[NAYOA] Global slash commands removed.")
        except Exception as e:
            print(
                f"[NAYOA] Slash removal failed: "
                f"{type(e).__name__}: {e}"
            )

        loaded = len(cogs) - len(failed)

        print(
            f"[NAYOA] Extension check: "
            f"{loaded}/{len(cogs)} loaded"
        )

        if failed:
            print("[NAYOA] Failed extensions:")
            for cog, exc in failed:
                print(
                    f"  - {cog}: {type(exc).__name__}: {exc}"
                )


bot = Nayoa()


@bot.event
async def on_ready():
    bot._nayoa_ready = True

    try:
        await bot.change_presence(
            activity=discord.Game(
                name=f"$help | ?help • {BOT_NAME}"
            )
        )
    except Exception as e:
        print(
            f"[NAYOA] Presence error: "
            f"{type(e).__name__}: {e}"
        )

    print("=" * 50)
    print(f" {BOT_NAME} {VERSION}")
    print(f" Logged in as: {bot.user}")
    print(f" User ID: {bot.user.id}")
    print(f" Servers: {len(bot.guilds)}")
    print(f" Prefixes: {', '.join(PREFIXES)}")
    print(f" Latency: {round(bot.latency * 1000)}ms")
    print("=" * 50)


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.MissingPermissions):
        await ctx.send(
            "❌ You don't have permission to use this command."
        )
        return

    if isinstance(error, commands.BotMissingPermissions):
        await ctx.send(
            "❌ I don't have the required Discord permissions."
        )
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(
            f"❌ Missing argument: `{error.param.name}`"
        )
        return

    if isinstance(error, commands.BadArgument):
        await ctx.send("❌ Invalid argument.")
        return

    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(
            f"⏳ Try again in `{error.retry_after:.1f}s`."
        )
        return

    if isinstance(error, commands.CheckFailure):
        await ctx.send(
            "❌ You don't have permission to use this command."
        )
        return

    if isinstance(error, commands.CommandInvokeError):
        original = error.original
        print(
            f"[COMMAND ERROR] "
            f"{type(original).__name__}: {original}"
        )
    else:
        print(
            f"[COMMAND ERROR] "
            f"{type(error).__name__}: {error}"
        )

    try:
        await ctx.send(
            "❌ Something went wrong while running that command."
        )
    except discord.HTTPException:
        pass


async def main():
    if not TOKEN:
        raise RuntimeError(
            "DISCORD_TOKEN is missing. "
            "Set it as an environment variable."
        )

    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
