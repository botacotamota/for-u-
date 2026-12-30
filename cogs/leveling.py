
import random
import time

import discord
from discord.ext import commands

from database.database import db
from utils.checks import guild_only
from utils.embeds import success, error, info


class Leveling(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.xp_cooldowns = {}

    # =====================================================
    # DATABASE
    # =====================================================

    async def get_settings(self, guild_id: int):
        row = await db.fetchone(
            """
            SELECT *
            FROM leveling_settings
            WHERE guild_id = ?
            """,
            (guild_id,)
        )

        if row:
            return row

        await db.execute(
            """
            INSERT OR IGNORE INTO leveling_settings
            (
                guild_id,
                enabled,
                xp_min,
                xp_max,
                cooldown,
                levelup_channel_id,
                levelup_message
            )
            VALUES (?, 1, 10, 20, 60, NULL, ?)
            """,
            (
                guild_id,
                "🎉 {user} reached Level {level}!"
            ),
            commit=True
        )

        return await db.fetchone(
            """
            SELECT *
            FROM leveling_settings
            WHERE guild_id = ?
            """,
            (guild_id,)
        )

    async def get_user(self, guild_id: int, user_id: int):
        return await db.ensure_user(guild_id, user_id)

    # =====================================================
    # XP CALCULATIONS
    # =====================================================

    def xp_required(self, level: int):
        return 100 + ((level - 1) * 50)

    def total_xp_for_level(self, level: int):
        total = 0

        for current in range(1, level):
            total += self.xp_required(current)

        return total

    def level_from_xp(self, xp: int):
        level = 1

        while level < 1000:
            required = self.total_xp_for_level(level + 1)

            if xp < required:
                break

            level += 1

        return level

    def progress_for_level(self, xp: int):
        level = self.level_from_xp(xp)

        current_level_xp = self.total_xp_for_level(level)
        next_level_xp = self.total_xp_for_level(level + 1)

        current = max(0, xp - current_level_xp)
        required = next_level_xp - current_level_xp

        return level, current, required

    # =====================================================
    # VARIABLES
    # =====================================================

    def replace_variables(
        self,
        message: str,
        member: discord.Member,
        level: int
    ):
        replacements = {
            "{user}": member.mention,
            "{username}": member.name,
            "{displayname}": member.display_name,
            "{level}": str(level),
            "{server}": member.guild.name,
            "{membercount}": str(member.guild.member_count or 0)
        }

        for key, value in replacements.items():
            message = message.replace(key, value)

        return message

    # =====================================================
    # MESSAGE XP
    # =====================================================

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):

        if message.author.bot or not message.guild:
            return

        if not message.content.strip():
            return

        settings = await self.get_settings(message.guild.id)

        if not settings["enabled"]:
            return

        guild_id = message.guild.id
        user_id = message.author.id

        cooldown_key = (guild_id, user_id)
        now = time.time()

        last_xp = self.xp_cooldowns.get(cooldown_key, 0)
        cooldown = max(1, int(settings["cooldown"]))

        if now - last_xp < cooldown:
            return

        self.xp_cooldowns[cooldown_key] = now

        xp_min = max(1, int(settings["xp_min"]))
        xp_max = max(xp_min, int(settings["xp_max"]))

        gained = random.randint(xp_min, xp_max)

        user = await self.get_user(guild_id, user_id)

        old_xp = int(user["xp"] or 0)
        old_level = self.level_from_xp(old_xp)

        new_xp = old_xp + gained
        new_level = self.level_from_xp(new_xp)

        await db.execute(
            """
            UPDATE users
            SET xp = ?,
                level = ?
            WHERE guild_id = ?
            AND user_id = ?
            """,
            (new_xp, new_level, guild_id, user_id),
            commit=True
        )

        if new_level <= old_level:
            return

        channel_id = settings["levelup_channel_id"]

        channel = (
            message.guild.get_channel(int(channel_id))
            if channel_id
            else message.channel
        )

        if not channel:
            return

        level_message = (
            settings["levelup_message"]
            or "🎉 {user} reached Level {level}!"
        )

        level_message = self.replace_variables(
            level_message,
            message.author,
            new_level
        )

        embed = discord.Embed(
            title="🎉 Level Up!",
            description=level_message,
            color=discord.Color.gold()
        )

        embed.set_thumbnail(
            url=message.author.display_avatar.url
        )

        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(
                    users=True,
                    roles=False,
                    everyone=False
                )
            )
        except discord.HTTPException:
            pass

        await self.apply_level_roles(
            message.author,
            new_level
        )

    # =====================================================
    # LEVEL ROLE REWARDS
    # =====================================================

    async def apply_level_roles(
        self,
        member: discord.Member,
        level: int
    ):

        rows = await db.fetchall(
            """
            SELECT *
            FROM level_roles
            WHERE guild_id = ?
            AND level <= ?
            ORDER BY level DESC
            """,
            (member.guild.id, level)
        )

        if not rows:
            return

        selected_role = None

        for row in rows:
            role = member.guild.get_role(int(row["role_id"]))

            if role:
                selected_role = role
                break

        if not selected_role:
            return

        if selected_role in member.roles:
            return

        try:
            await member.add_roles(
                selected_role,
                reason=f"Nayoa 2.0 Premium level {level} reward"
            )
        except discord.HTTPException:
            pass

    # =====================================================
    # LEVEL GROUP
    # =====================================================

    @commands.group(
        name="level",
        invoke_without_command=True
    )
    @guild_only()
    async def level(self, ctx):

        embed = info(
            "⭐ Nayoa Leveling",
            """
`$level rank [member]`
`$level level [member]`
`$level leaderboard`
`$level settings`
`$level enable`
`$level disable`
"""
        )

        await ctx.send(embed=embed)

    # =====================================================
    # RANK
    # =====================================================

    @level.command(name="rank")
    async def level_rank(
        self,
        ctx,
        member: discord.Member = None
    ):

        member = member or ctx.author

        user = await self.get_user(ctx.guild.id, member.id)
        xp = int(user["xp"] or 0)

        level, current, required = self.progress_for_level(xp)

        rows = await db.fetchall(
            """
            SELECT user_id, xp
            FROM users
            WHERE guild_id = ?
            ORDER BY xp DESC
            """,
            (ctx.guild.id,)
        )

        rank = 1

        for index, row in enumerate(rows, 1):
            if int(row["user_id"]) == member.id:
                rank = index
                break

        percentage = current / required * 100 if required else 0

        filled = min(10, int(percentage / 10))
        progress_bar = "█" * filled + "░" * (10 - filled)

        embed = discord.Embed(
            title=f"⭐ {member.display_name}'s Rank",
            color=discord.Color.blurple()
        )

        embed.set_thumbnail(url=member.display_avatar.url)

        embed.add_field(
            name="🏆 Level",
            value=f"`{level}`",
            inline=True
        )

        embed.add_field(
            name="📊 Server Rank",
            value=f"`#{rank}`",
            inline=True
        )

        embed.add_field(
            name="✨ Total XP",
            value=f"`{xp}`",
            inline=True
        )

        embed.add_field(
            name="Progress",
            value=(
                f"`{progress_bar}`\n"
                f"`{current}/{required} XP` "
                f"({percentage:.1f}%)"
            ),
            inline=False
        )

        await ctx.send(embed=embed)

    # =====================================================
    # LEVEL
    # =====================================================

    @level.command(name="level")
    async def level_level(
        self,
        ctx,
        member: discord.Member = None
    ):

        member = member or ctx.author

        user = await self.get_user(ctx.guild.id, member.id)
        xp = int(user["xp"] or 0)
        level = self.level_from_xp(xp)

        await ctx.send(
            embed=info(
                "⭐ Member Level",
                f"{member.mention} is **Level {level}**."
            )
        )

    # =====================================================
    # LEADERBOARD
    # =====================================================

    @level.command(
        name="leaderboard",
        aliases=["lb", "top"]
    )
    async def level_leaderboard(self, ctx):

        rows = await db.fetchall(
            """
            SELECT user_id, xp, level
            FROM users
            WHERE guild_id = ?
            ORDER BY xp DESC
            LIMIT 10
            """,
            (ctx.guild.id,)
        )

        if not rows:
            return await ctx.send(
                embed=info(
                    "🏆 Leaderboard",
                    "No XP data exists yet."
                )
            )

        lines = []
        medals = ["🥇", "🥈", "🥉"]

        for index, row in enumerate(rows, 1):

            member = ctx.guild.get_member(int(row["user_id"]))

            name = (
                member.display_name
                if member
                else f"User {row['user_id']}"
            )

            prefix = medals[index - 1] if index <= 3 else f"#{index}"

            lines.append(
                f"{prefix} **{name}** — "
                f"Level `{row['level']}` • `{row['xp']} XP`"
            )

        await ctx.send(
            embed=info(
                "🏆 XP Leaderboard",
                "\n".join(lines)
            )
        )

    # =====================================================
    # SETTINGS
    # =====================================================

    @level.command(name="settings")
    @commands.has_permissions(manage_guild=True)
    async def level_settings(self, ctx):

        settings = await self.get_settings(ctx.guild.id)

        channel = (
            f"<#{settings['levelup_channel_id']}>"
            if settings["levelup_channel_id"]
            else "Current channel"
        )

        embed = discord.Embed(
            title="⚙️ Leveling Settings",
            color=discord.Color.blurple()
        )

        embed.add_field(
            name="Enabled",
            value="Yes" if settings["enabled"] else "No",
            inline=True
        )

        embed.add_field(
            name="XP Range",
            value=f"{settings['xp_min']}-{settings['xp_max']}",
            inline=True
        )

        embed.add_field(
            name="Cooldown",
            value=f"{settings['cooldown']} seconds",
            inline=True
        )

        embed.add_field(
            name="Level-up Channel",
            value=channel,
            inline=False
        )

        await ctx.send(embed=embed)

    # =====================================================
    # ENABLE
    # =====================================================

    @level.command(name="enable")
    @commands.has_permissions(manage_guild=True)
    async def level_enable(self, ctx):

        await self.get_settings(ctx.guild.id)

        await db.execute(
            """
            UPDATE leveling_settings
            SET enabled = 1
            WHERE guild_id = ?
            """,
            (ctx.guild.id,),
            commit=True
        )

        await ctx.send(
            embed=success("⭐ Leveling has been enabled!")
        )

    # =====================================================
    # DISABLE
    # =====================================================

    @level.command(name="disable")
    @commands.has_permissions(manage_guild=True)
    async def level_disable(self, ctx):

        await self.get_settings(ctx.guild.id)

        await db.execute(
            """
            UPDATE leveling_settings
            SET enabled = 0
            WHERE guild_id = ?
            """,
            (ctx.guild.id,),
            commit=True
        )

        await ctx.send(
            embed=success("⭐ Leveling has been disabled!")
        )

    # =====================================================
    # XP ADMIN GROUP
    # =====================================================

    @commands.group(
        name="xp",
        invoke_without_command=True
    )
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def xp(self, ctx):

        await ctx.send(
            embed=info(
                "✨ XP Management",
                """
`$xp add @user 100`
`$xp remove @user 100`
`$xp set @user 1000`
"""
            )
        )

    # =====================================================
    # ADD XP
    # =====================================================

    @xp.command(name="add")
    async def xp_add(
        self,
        ctx,
        member: discord.Member,
        amount: int
    ):

        if amount <= 0 or amount > 1_000_000:
            return await ctx.send(
                embed=error(
                    "XP amount must be between 1 and 1,000,000."
                )
            )

        user = await self.get_user(ctx.guild.id, member.id)

        new_xp = int(user["xp"] or 0) + amount
        new_level = self.level_from_xp(new_xp)

        await db.execute(
            """
            UPDATE users
            SET xp = ?, level = ?
            WHERE guild_id = ? AND user_id = ?
            """,
            (new_xp, new_level, ctx.guild.id, member.id),
            commit=True
        )

        await self.apply_level_roles(member, new_level)

        await ctx.send(
            embed=success(
                "XP Added",
                f"Added **{amount} XP** to {member.mention}."
            )
        )

    # =====================================================
    # REMOVE XP
    # =====================================================

    @xp.command(name="remove")
    async def xp_remove(
        self,
        ctx,
        member: discord.Member,
        amount: int
    ):

        if amount <= 0 or amount > 1_000_000:
            return await ctx.send(
                embed=error(
                    "XP amount must be between 1 and 1,000,000."
                )
            )

        user = await self.get_user(ctx.guild.id, member.id)

        new_xp = max(0, int(user["xp"] or 0) - amount)
        new_level = self.level_from_xp(new_xp)

        await db.execute(
            """
            UPDATE users
            SET xp = ?, level = ?
            WHERE guild_id = ? AND user_id = ?
            """,
            (new_xp, new_level, ctx.guild.id, member.id),
            commit=True
        )

        await ctx.send(
            embed=success(
                "XP Removed",
                f"Removed **{amount} XP** from {member.mention}."
            )
        )

    # =====================================================
    # SET XP
    # =====================================================

    @xp.command(name="set")
    async def xp_set(
        self,
        ctx,
        member: discord.Member,
        amount: int
    ):

        if amount < 0 or amount > 10_000_000:
            return await ctx.send(
                embed=error(
                    "XP must be between 0 and 10,000,000."
                )
            )

        user = await self.get_user(ctx.guild.id, member.id)

        new_level = self.level_from_xp(amount)

        await db.execute(
            """
            UPDATE users
            SET xp = ?, level = ?
            WHERE guild_id = ? AND user_id = ?
            """,
            (amount, new_level, ctx.guild.id, member.id),
            commit=True
        )

        await ctx.send(
            embed=success(
                "XP Updated",
                f"Set {member.mention}'s XP to **{amount}**.\n"
                f"New level: **{new_level}**"
            )
        )


async def setup(bot):
    await bot.add_cog(Leveling(bot))
