
import random
import re
from datetime import datetime, timezone

import discord
from discord.ext import commands, tasks

from database.database import db
from utils.checks import guild_only
from utils.embeds import success, error, info


# =========================================================
# GIVEAWAY VIEW
# =========================================================

class GiveawayView(discord.ui.View):

    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Enter Giveaway",
        emoji="🎉",
        style=discord.ButtonStyle.success,
        custom_id="kyoka_giveaway_enter"
    )
    async def enter(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "This button only works inside a server.",
                ephemeral=True
            )

        message_id = interaction.message.id
        giveaway = await self.cog.get_giveaway(message_id)

        if not giveaway or giveaway["ended"]:
            return await interaction.response.send_message(
                "This giveaway has ended or doesn't exist.",
                ephemeral=True
            )

        if interaction.user.bot:
            return await interaction.response.send_message(
                "Bots cannot enter giveaways.",
                ephemeral=True
            )

        existing = await db.fetchone(
            """
            SELECT user_id
            FROM giveaway_entries
            WHERE message_id = ? AND user_id = ?
            """,
            (message_id, interaction.user.id)
        )

        if existing:
            return await interaction.response.send_message(
                "You have already entered this giveaway!",
                ephemeral=True
            )

        await db.execute(
            """
            INSERT INTO giveaway_entries (message_id, user_id)
            VALUES (?, ?)
            """,
            (message_id, interaction.user.id),
            commit=True
        )

        await self.cog.update_giveaway_message(message_id)

        await interaction.response.send_message(
            "🎉 You successfully entered the giveaway!",
            ephemeral=True
        )

    @discord.ui.button(
        label="Leave Giveaway",
        emoji="🚪",
        style=discord.ButtonStyle.danger,
        custom_id="kyoka_giveaway_leave"
    )
    async def leave(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        message_id = interaction.message.id
        giveaway = await self.cog.get_giveaway(message_id)

        if not giveaway or giveaway["ended"]:
            return await interaction.response.send_message(
                "This giveaway has ended or doesn't exist.",
                ephemeral=True
            )

        existing = await db.fetchone(
            """
            SELECT user_id
            FROM giveaway_entries
            WHERE message_id = ? AND user_id = ?
            """,
            (message_id, interaction.user.id)
        )

        if not existing:
            return await interaction.response.send_message(
                "You haven't entered this giveaway.",
                ephemeral=True
            )

        await db.execute(
            """
            DELETE FROM giveaway_entries
            WHERE message_id = ? AND user_id = ?
            """,
            (message_id, interaction.user.id),
            commit=True
        )

        await self.cog.update_giveaway_message(message_id)

        await interaction.response.send_message(
            "You have left the giveaway.",
            ephemeral=True
        )


# =========================================================
# GIVEAWAYS COG
# =========================================================

class Giveaways(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.giveaway_loop.start()

    async def cog_load(self):
        self.bot.add_view(GiveawayView(self))

    def cog_unload(self):
        self.giveaway_loop.cancel()

    # =====================================================
    # DATABASE HELPERS
    # =====================================================

    async def get_giveaway(self, message_id: int):
        return await db.fetchone(
            """
            SELECT *
            FROM giveaways
            WHERE message_id = ?
            """,
            (message_id,)
        )

    async def get_entries(self, message_id: int):
        rows = await db.fetchall(
            """
            SELECT user_id
            FROM giveaway_entries
            WHERE message_id = ?
            """,
            (message_id,)
        )

        return [row["user_id"] for row in rows]

    # =====================================================
    # DURATION PARSER
    # =====================================================

    def parse_duration(self, duration: str):

        match = re.fullmatch(
            r"(\d+)(s|m|h|d|w)",
            duration.lower()
        )

        if not match:
            return None

        amount = int(match.group(1))
        unit = match.group(2)

        multipliers = {
            "s": 1,
            "m": 60,
            "h": 3600,
            "d": 86400,
            "w": 604800
        }

        seconds = amount * multipliers[unit]

        if seconds < 10 or seconds > 2592000:
            return None

        return seconds

    # =====================================================
    # GIVEAWAY EMBED
    # =====================================================

    async def giveaway_embed(self, giveaway):

        entries = await self.get_entries(
            giveaway["message_id"]
        )

        end_time = int(giveaway["end_time"])

        embed = discord.Embed(
            title="🎉 NAYOA GIVEAWAY",
            description=(
                f"**Prize:** {giveaway['prize']}\n\n"
                f"{giveaway['description'] or 'Good luck everyone!'}"
            ),
            color=discord.Color.gold(),
            timestamp=datetime.now(timezone.utc)
        )

        embed.add_field(
            name="Hosted By",
            value=f"<@{giveaway['host_id']}>",
            inline=True
        )

        embed.add_field(
            name="Winners",
            value=str(giveaway["winners"]),
            inline=True
        )

        embed.add_field(
            name="Entries",
            value=str(len(entries)),
            inline=True
        )

        if giveaway["ended"]:
            embed.add_field(
                name="Status",
                value="Ended",
                inline=False
            )
        else:
            embed.add_field(
                name="Ends",
                value=f"<t:{end_time}:R>",
                inline=False
            )

        if giveaway["image_url"]:
            embed.set_image(url=giveaway["image_url"])

        embed.set_footer(
            text="Nayoa 2.0 Premium • Good luck!"
        )

        return embed

    # =====================================================
    # UPDATE GIVEAWAY MESSAGE
    # =====================================================

    async def update_giveaway_message(self, message_id: int):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway:
            return

        channel = self.bot.get_channel(giveaway["channel_id"])

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(
                    giveaway["channel_id"]
                )
            except (discord.NotFound, discord.Forbidden):
                return

        try:
            message = await channel.fetch_message(message_id)

            view = None

            if not giveaway["ended"]:
                view = GiveawayView(self)

            await message.edit(
                embed=await self.giveaway_embed(giveaway),
                view=view
            )

        except (discord.NotFound, discord.Forbidden):
            pass

    # =====================================================
    # FINISH GIVEAWAY
    # =====================================================

    async def finish_giveaway(self, message_id: int):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway or giveaway["ended"]:
            return

        await db.execute(
            """
            UPDATE giveaways
            SET ended = 1
            WHERE message_id = ?
            """,
            (message_id,),
            commit=True
        )

        entries = await self.get_entries(message_id)

        winners = random.sample(
            entries,
            min(len(entries), giveaway["winners"])
        ) if entries else []

        await self.update_giveaway_message(message_id)

        channel = self.bot.get_channel(giveaway["channel_id"])

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(
                    giveaway["channel_id"]
                )
            except (discord.NotFound, discord.Forbidden):
                return

        if winners:
            winner_text = ", ".join(
                f"<@{user_id}>" for user_id in winners
            )

            embed = success(
                "🎉 Giveaway Finished!",
                f"**Prize:** {giveaway['prize']}\n"
                f"**Winner(s):** {winner_text}"
            )

        else:
            embed = info(
                "Giveaway Finished",
                f"**Prize:** {giveaway['prize']}\n"
                "Nobody entered this giveaway."
            )

        try:
            await channel.send(embed=embed)
        except discord.Forbidden:
            pass

    # =====================================================
    # AUTOMATIC GIVEAWAY ENDING
    # =====================================================

    @tasks.loop(seconds=20)
    async def giveaway_loop(self):

        now = int(datetime.now(timezone.utc).timestamp())

        giveaways = await db.fetchall(
            """
            SELECT message_id
            FROM giveaways
            WHERE ended = 0 AND end_time <= ?
            """,
            (now,)
        )

        for giveaway in giveaways:
            try:
                await self.finish_giveaway(
                    giveaway["message_id"]
                )
            except Exception as exc:
                print(
                    f"[Nayoa Giveaway Error] {exc}"
                )

    @giveaway_loop.before_loop
    async def before_giveaway_loop(self):
        await self.bot.wait_until_ready()

    # =====================================================
    # GIVEAWAY GROUP
    # =====================================================

    @commands.group(
        name="giveaway",
        invoke_without_command=True
    )
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def giveaway(self, ctx):

        embed = info(
            "Giveaway Commands",
            """
**Start**
`$giveaway start 10m 1 Nitro`

**End**
`$giveaway end MESSAGE_ID`

**Cancel**
`$giveaway cancel MESSAGE_ID`

**Reroll**
`$giveaway reroll MESSAGE_ID`

**List**
`$giveaway list`

**Select Winner**
`$swinner MESSAGE_ID @Member`
"""
        )

        await ctx.send(embed=embed)

    # =====================================================
    # START GIVEAWAY
    # =====================================================

    @giveaway.command(name="start")
    async def giveaway_start(
        self,
        ctx,
        duration: str,
        winners: int,
        *,
        prize: str
    ):

        seconds = self.parse_duration(duration)

        if seconds is None:
            return await ctx.send(
                embed=error(
                    "Invalid Duration",
                    "Use `10s`, `5m`, `2h`, `1d` or `1w`.\n"
                    "Minimum: 10 seconds. Maximum: 30 days."
                )
            )

        if winners < 1 or winners > 20:
            return await ctx.send(
                embed=error(
                    "Invalid Winners",
                    "Winner count must be between 1 and 20."
                )
            )

        end_time = int(
            datetime.now(timezone.utc).timestamp()
        ) + seconds

        giveaway_data = {
            "message_id": 0,
            "prize": prize,
            "description": "Good luck everyone!",
            "image_url": None,
            "host_id": ctx.author.id,
            "winners": winners,
            "end_time": end_time,
            "ended": 0
        }

        embed = await self.giveaway_embed(
            giveaway_data
        )

        message = await ctx.send(
            embed=embed,
            view=GiveawayView(self)
        )

        try:
            await db.execute(
                """
                INSERT INTO giveaways (
                    message_id,
                    guild_id,
                    channel_id,
                    host_id,
                    prize,
                    winners,
                    end_time,
                    ended,
                    created_at,
                    description,
                    image_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    message.id,
                    ctx.guild.id,
                    ctx.channel.id,
                    ctx.author.id,
                    prize,
                    winners,
                    end_time,
                    int(datetime.now(timezone.utc).timestamp()),
                    "Good luck everyone!",
                    None
                ),
                commit=True
            )

        except Exception:
            try:
                await message.delete()
            except discord.HTTPException:
                pass

            raise

        await self.update_giveaway_message(message.id)

        await ctx.send(
            embed=success(
                "Giveaway Created",
                f"Giveaway for **{prize}** has started!"
            )
        )

    # =====================================================
    # END GIVEAWAY
    # =====================================================

    @giveaway.command(name="end")
    async def giveaway_end(
        self,
        ctx,
        message_id: int
    ):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway or giveaway["guild_id"] != ctx.guild.id:
            return await ctx.send(
                embed=error(
                    "Not Found",
                    "Giveaway not found in this server."
                )
            )

        if giveaway["ended"]:
            return await ctx.send(
                embed=error(
                    "Already Ended",
                    "This giveaway has already ended."
                )
            )

        await self.finish_giveaway(message_id)

        await ctx.send(
            embed=success(
                "Giveaway Ended",
                "The giveaway has been ended."
            )
        )

    # =====================================================
    # CANCEL GIVEAWAY
    # =====================================================

    @giveaway.command(name="cancel")
    async def giveaway_cancel(
        self,
        ctx,
        message_id: int
    ):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway or giveaway["guild_id"] != ctx.guild.id:
            return await ctx.send(
                embed=error(
                    "Not Found",
                    "Giveaway not found in this server."
                )
            )

        if giveaway["ended"]:
            return await ctx.send(
                embed=error(
                    "Already Ended",
                    "This giveaway has already ended."
                )
            )

        await db.execute(
            """
            UPDATE giveaways
            SET ended = 1
            WHERE message_id = ?
            """,
            (message_id,),
            commit=True
        )

        await db.execute(
            """
            DELETE FROM giveaway_entries
            WHERE message_id = ?
            """,
            (message_id,),
            commit=True
        )

        await self.update_giveaway_message(message_id)

        await ctx.send(
            embed=success(
                "Giveaway Cancelled",
                "The giveaway has been cancelled."
            )
        )

    # =====================================================
    # REROLL GIVEAWAY
    # =====================================================

    @giveaway.command(name="reroll")
    async def giveaway_reroll(
        self,
        ctx,
        message_id: int
    ):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway or giveaway["guild_id"] != ctx.guild.id:
            return await ctx.send(
                embed=error(
                    "Not Found",
                    "Giveaway not found in this server."
                )
            )

        if not giveaway["ended"]:
            return await ctx.send(
                embed=error(
                    "Still Running",
                    "End the giveaway before rerolling."
                )
            )

        entries = await self.get_entries(message_id)

        if not entries:
            return await ctx.send(
                embed=error(
                    "No Entries",
                    "Nobody entered this giveaway."
                )
            )

        winners = random.sample(
            entries,
            min(len(entries), giveaway["winners"])
        )

        winner_text = ", ".join(
            f"<@{user_id}>" for user_id in winners
        )

        await ctx.send(
            embed=success(
                "🎉 Giveaway Rerolled!",
                f"**Prize:** {giveaway['prize']}\n"
                f"**New Winner(s):** {winner_text}"
            )
        )

    # =====================================================
    # LIST GIVEAWAYS
    # =====================================================

    @giveaway.command(name="list")
    async def giveaway_list(self, ctx):

        giveaways = await db.fetchall(
            """
            SELECT *
            FROM giveaways
            WHERE guild_id = ?
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (ctx.guild.id,)
        )

        if not giveaways:
            return await ctx.send(
                embed=info(
                    "Giveaways",
                    "No giveaways found in this server."
                )
            )

        lines = []

        for item in giveaways:
            status = (
                "Ended" if item["ended"] else "Running"
            )

            lines.append(
                f"**{item['prize']}**\n"
                f"Message ID: `{item['message_id']}`\n"
                f"Status: `{status}`"
            )

        embed = info(
            "Recent Giveaways",
            "\n\n".join(lines)
        )

        await ctx.send(embed=embed)

    # =====================================================
    # MANUAL WINNER SELECTION
    # =====================================================

    @commands.command(name="swinner")
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def select_winner(
        self,
        ctx,
        message_id: int,
        member: discord.Member
    ):

        giveaway = await self.get_giveaway(message_id)

        if not giveaway or giveaway["guild_id"] != ctx.guild.id:
            return await ctx.send(
                embed=error(
                    "Giveaway Not Found",
                    "That giveaway doesn't exist in this server."
                )
            )

