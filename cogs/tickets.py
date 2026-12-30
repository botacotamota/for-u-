
import io
import re
from datetime import datetime, timezone

import discord
from discord.ext import commands, tasks

from database.database import db
from utils.checks import guild_only
from utils.embeds import success, error, info


TICKET_CATEGORIES = {
    "support": ("General Support", "🎫", "Get help from the support team."),
    "report": ("Report", "🚨", "Report a member or problem."),
    "giveaway": ("Giveaway", "🎁", "Get help with a giveaway."),
    "other": ("Other", "📩", "Open another type of ticket."),
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def safe_channel_name(name: str):
    name = name.lower()
    name = re.sub(r"[^a-z0-9-]", "-", name)
    name = re.sub(r"-+", "-", name).strip("-")
    return name[:70] or "user"


class TicketCategorySelect(discord.ui.Select):
    def __init__(self, cog):
        self.cog = cog

        options = [
            discord.SelectOption(
                label=label,
                value=key,
                emoji=emoji,
                description=description
            )
            for key, (label, emoji, description)
            in TICKET_CATEGORIES.items()
        ]

        super().__init__(
            placeholder="Select a ticket category...",
            options=options,
            custom_id="kyoka_ticket_category"
        )

    async def callback(self, interaction: discord.Interaction):
        await self.cog.create_ticket(
            interaction,
            self.values[0]
        )


class TicketPanelView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.add_item(TicketCategorySelect(cog))


class TicketControlView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Claim",
        emoji="🙋",
        style=discord.ButtonStyle.primary,
        custom_id="kyoka_ticket_claim"
    )
    async def claim(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await self.cog.claim_ticket(interaction)

    @discord.ui.button(
        label="Close",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="kyoka_ticket_close"
    )
    async def close(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await self.cog.close_ticket(interaction)

    @discord.ui.button(
        label="Reopen",
        emoji="🔓",
        style=discord.ButtonStyle.success,
        custom_id="kyoka_ticket_reopen"
    )
    async def reopen(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await self.cog.reopen_ticket(interaction)

    @discord.ui.button(
        label="Transcript",
        emoji="📄",
        style=discord.ButtonStyle.secondary,
        custom_id="kyoka_ticket_transcript"
    )
    async def transcript(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await self.cog.send_transcript(interaction)


class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.auto_close_loop.start()

    def cog_unload(self):
        self.auto_close_loop.cancel()

    # =====================================================
    # DATABASE HELPERS
    # =====================================================

    async def get_ticket_settings(self, guild_id: int, category: str):
        return await db.fetchone(
            """
            SELECT *
            FROM ticket_settings
            WHERE guild_id = ? AND category = ?
            """,
            (guild_id, category)
        )

    async def get_staff_role(self, guild_id: int, category: str):
        row = await self.get_ticket_settings(guild_id, category)

        if not row or not row["staff_role_id"]:
            return None

        guild = self.bot.get_guild(guild_id)

        if not guild:
            return None

        return guild.get_role(int(row["staff_role_id"]))

    async def get_log_channel(self, guild_id: int):
        row = await db.fetchone(
            """
            SELECT log_channel_id
            FROM ticket_settings
            WHERE guild_id = ?
              AND log_channel_id IS NOT NULL
            LIMIT 1
            """,
            (guild_id,)
        )

        if not row or not row["log_channel_id"]:
            return None

        guild = self.bot.get_guild(guild_id)

        if not guild:
            return None

        channel = guild.get_channel(int(row["log_channel_id"]))

        return channel if isinstance(channel, discord.TextChannel) else None

    async def get_ticket(self, channel_id: int, status=None):
        query = """
            SELECT *
            FROM tickets
            WHERE channel_id = ?
        """
        params = [channel_id]

        if status:
            query += " AND status = ?"
            params.append(status)

        return await db.fetchone(query, tuple(params))

    async def is_ticket_staff(self, member, ticket):
        if member.guild_permissions.manage_guild:
            return True

        role = await self.get_staff_role(
            member.guild.id,
            ticket["category"]
        )

        return bool(role and role in member.roles)

    async def can_manage_ticket(self, member, ticket):
        if await self.is_ticket_staff(member, ticket):
            return True

        return member.id == int(ticket["user_id"])

    # =====================================================
    # TICKET SETUP
    # =====================================================

    @commands.command(name="ticketsetup")
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def ticketsetup(self, ctx, category: str, staff_role: discord.Role):
        category = category.lower()

        if category not in TICKET_CATEGORIES:
            await ctx.send(
                embed=error(
                    "Invalid Category",
                    "Use: `support`, `report`, `giveaway`, or `other`."
                )
            )
            return

        existing = await self.get_ticket_settings(
            ctx.guild.id,
            category
        )

        if existing:
            await db.execute(
                """
                UPDATE ticket_settings
                SET staff_role_id = ?
                WHERE guild_id = ? AND category = ?
                """,
                (staff_role.id, ctx.guild.id, category),
                commit=True
            )
        else:
            await db.execute(
                """
                INSERT INTO ticket_settings
                (guild_id, category, staff_role_id)
                VALUES (?, ?, ?)
                """,
                (ctx.guild.id, category, staff_role.id),
                commit=True
            )

        await ctx.send(
            embed=success(
                "Ticket Setup Updated",
                f"**{category.title()}** tickets will use {staff_role.mention}."
            )
        )

    # =====================================================
    # TICKET LOG CHANNEL
    # =====================================================

    @commands.command(name="ticketlogs")
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def ticketlogs(self, ctx, channel: discord.TextChannel):
        for category in TICKET_CATEGORIES:
            existing = await self.get_ticket_settings(
                ctx.guild.id,
                category
            )

            if existing:
                await db.execute(
                    """
                    UPDATE ticket_settings
                    SET log_channel_id = ?
                    WHERE guild_id = ? AND category = ?
                    """,
                    (channel.id, ctx.guild.id, category),
                    commit=True
                )
            else:
                await db.execute(
                    """
                    INSERT INTO ticket_settings
                    (guild_id, category, log_channel_id)
                    VALUES (?, ?, ?)
                    """,
                    (ctx.guild.id, category, channel.id),
                    commit=True
                )

        await ctx.send(
            embed=success(
                "Ticket Logs Configured",
                f"Transcripts will be sent to {channel.mention}."
            )
        )

    # =====================================================
    # TICKET PANEL
    # =====================================================

    @commands.command(name="ticketpanel")
    @commands.has_permissions(manage_guild=True)
    @guild_only()
    async def ticketpanel(self, ctx):
        embed = discord.Embed(
            title="🎫 Nayoa 2.0 Premium Support",
            description=(
                "Need help? Open a ticket using the menu below.\n\n"
                "🎫 **General Support**\n"
                "Get help from the support team.\n\n"
                "🚨 **Report**\n"
                "Report a member or problem.\n\n"
                "🎁 **Giveaway**\n"
                "Get help with a giveaway.\n\n"
                "📩 **Other**\n"
                "For anything else."
            ),
            color=discord.Color.blurple()
        )

        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.url)

        embed.set_footer(
            text="Nayoa 2.0 Premium • Support System"
        )

        await ctx.send(
            embed=embed,
            view=TicketPanelView(self)
        )

    # =====================================================
    # CREATE TICKET
    # =====================================================

    async def create_ticket(self, interaction, category: str):
        guild = interaction.guild
        user = interaction.user

        if not guild or not isinstance(user, discord.Member):
            await interaction.response.send_message(
                "This panel can only be used inside a server.",
                ephemeral=True
            )
            return

        if category not in TICKET_CATEGORIES:
            await interaction.response.send_message(
                "Invalid ticket category.",
                ephemeral=True
            )
            return

        existing = await db.fetchone(
            """
            SELECT *
            FROM tickets
            WHERE guild_id = ?
              AND user_id = ?
              AND status = 'open'
            """,
            (guild.id, user.id)
        )

        if existing:
            old_channel = guild.get_channel(
                int(existing["channel_id"])
            )

            if old_channel:
                await interaction.response.send_message(
                    f"You already have an open ticket: {old_channel.mention}",
                    ephemeral=True
                )
                return

            await db.execute(
                """
                UPDATE tickets
                SET status = 'closed'
                WHERE id = ?
                """,
                (existing["id"],),
                commit=True
            )

        staff_role = await self.get_staff_role(guild.id, category)

        if not staff_role:
            await interaction.response.send_message(
                "This ticket category hasn't been configured yet.",
                ephemeral=True
            )
            return

        bot_member = guild.me

        if not bot_member:
            bot_member = guild.get_member(self.bot.user.id)

        if not bot_member or not bot_member.guild_permissions.manage_channels:
            await interaction.response.send_message(
                "I need the **Manage Channels** permission to create tickets.",
                ephemeral=True
            )
            return

        category_channel = discord.utils.get(
            guild.categories,
            name="Tickets"
        )

        if not category_channel:
            category_channel = await guild.create_category("Tickets")

        channel_name = (
            f"{category}-"
            f"{safe_channel_name(user.name)}"
        )

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=False
            ),
            user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True
            ),
            staff_role: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True
            ),
            bot_member: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_channels=True,
                manage_messages=True
            )
        }

        channel = await guild.create_text_channel(
            channel_name,
            category=category_channel,
            overwrites=overwrites,
            topic=(
                f"Nayoa ticket | User: {user.id} | "
                f"Category: {category}"
            )
        )

        now = utc_now()

        try:
            await db.execute(
                """
                INSERT INTO tickets
                (
                    guild_id,
                    channel_id,
                    user_id,
                    category,
                    status,
                    created_at,
                    last_activity
                )
                VALUES (?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    guild.id,
                    channel.id,
                    user.id,
                    category,
                    now,
                    now
                ),
                commit=True
            )
        except Exception:
            try:
                await channel.delete(
                    reason="Ticket database entry failed"
                )
            except discord.HTTPException:
                pass
            raise

        label = TICKET_CATEGORIES[category][0]

        embed = discord.Embed(
            title=f"🎫 {label} Ticket",
            description=(
                f"Welcome {user.mention}!\n\n"
                f"Our support team ({staff_role.mention}) will assist you.\n\n"
                "Please explain your issue clearly."
            ),
            color=discord.Color.blurple()
        )

        embed.set_footer(text="Nayoa 2.0 Premium Tickets")

        await channel.send(
            content=f"{user.mention} {staff_role.mention}",
            embed=embed,
            view=TicketControlView(self),
            allowed_mentions=discord.AllowedMentions(
                users=True,
                roles=True
            )
        )

        await interaction.response.send_message(
            f"Your ticket has been created: {channel.mention}",
            ephemeral=True
        )

    # =====================================================
    # CLAIM TICKET
    # =====================================================

    async def claim_ticket(self, interaction):
        ticket = await self.get_ticket(
            interaction.channel.id,
            "open"
        )

        if not ticket:
            await interaction.response.send_message(
                "This isn't an active ticket.",
                ephemeral=True
            )
            return

        if not await self.is_ticket_staff(interaction.user, ticket):
            await interaction.response.send_message(
                "Only ticket staff can claim this ticket.",
                ephemeral=True
            )
            return

        await db.execute(
            """
            UPDATE tickets
            SET claimed_by = ?, last_activity = ?
            WHERE channel_id = ?
            """,
            (
                interaction.user.id,
                utc_now(),
                interaction.channel.id
            ),
            commit=True
        )

        await interaction.response.send_message(
            embed=success(
                "Ticket Claimed",
                f"This ticket has been claimed by {interaction.user.mention}."
            )
        )

    # =====================================================
    # CLOSE TICKET
    # =====================================================

    async def close_ticket(self, interaction):
        ticket = await self.get_ticket(
            interaction.channel.id,
            "open"
        )

        if not ticket:
            await interaction.response.send_message(
                "This ticket is already closed or doesn't exist.",
                ephemeral=True
            )
            return

        if not await self.can_manage_ticket(interaction.user, ticket):
            await interaction.response.send_message(
                "You don't have permission to close this ticket.",
                ephemeral=True
            )
            return

        now = utc_now()

        await db.execute(
            """
            UPDATE tickets
            SET status = 'closed',
                closed_by = ?,
                closed_at = ?,
                last_activity = ?
            WHERE channel_id = ?
            """,
            (
                interaction.user.id,
                now,
                now,
                interaction.channel.id
            ),
            commit=True
        )

        await interaction.channel.set_permissions(
            interaction.guild.default_role,
            view_channel=False
        )

        member = interaction.guild.get_member(
            int(ticket["user_id"])
        )

        if member:
            await interaction.channel.set_permissions(
                member,
                view_channel=False
            )

        await interaction.response.send_message(
            embed=success(
                "Ticket Closed",
                "This ticket has been closed. Staff can reopen it if needed."
            )
        )

    # =====================================================
    # REOPEN TICKET
    # =====================================================

    async def reopen_ticket(self, interaction):
        ticket = await self.get_ticket(interaction.channel.id)

        if not ticket:
            await interaction.response.send_message(
                "Ticket information wasn't found.",
                ephemeral=True
            )
            return

        if not await self.can_manage_ticket(interaction.user, ticket):
            await interaction.response.send_message(
                "You don't have permission to reopen this ticket.",
                ephemeral=True
            )
            return

        staff_role = await self.get_staff_role(
            interaction.guild.id,
            ticket["category"]
        )

        member = interaction.guild.get_member(
            int(ticket["user_id"])
        )

        if member:
            await interaction.channel.set_permissions(
                member,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True
            )

        if staff_role:
            await interaction.channel.set_permissions(
                staff_role,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True
            )

        await db.execute(
            """
            UPDATE tickets
            SET status = 'open',
                closed_by = NULL,
                closed_at = NULL,
                last_activity = ?
            WHERE channel_id = ?
            """,
