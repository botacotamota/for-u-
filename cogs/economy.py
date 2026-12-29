
import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
import random

from config import OWNER_ID, BOT_NAME


class Economy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    # ================= HELPERS =================

    async def get_user(self, user_id):
        return await self.db.get_user(user_id)

    async def ensure_user(self, user_id):
        await self.db.ensure_user(user_id)
        return await self.db.get_user(user_id)

    async def log_transaction(
        self, user_id, transaction_type, amount, description=""
    ):
        await self.db.log_transaction(
            user_id, transaction_type, amount, description
        )

    async def owner_check(self, ctx):
        if ctx.author.id != OWNER_ID:
            await ctx.send("❌ Creator-only command.")
            return False
        return True

    async def owner_log(
        self, ctx, action, target_id=None, details=""
    ):
        await self.db.log_owner_action(
            ctx.author.id, action, target_id, details
        )

    # ================= BALANCE =================

    @commands.hybrid_command(
        name="balance",
        aliases=["bal"],
        description="Check wallet and bank balance."
    )
    async def balance(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user = await self.ensure_user(member.id)

        wallet = user["balance"]
        bank = user["bank"]

        embed = discord.Embed(
            title=f"💰 {member.display_name}'s Balance",
            color=discord.Color.gold()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Wallet", value=f"🪙 `{wallet:,}`")
        embed.add_field(name="Bank", value=f"🏦 `{bank:,}`")
        embed.add_field(name="Total", value=f"💎 `{wallet + bank:,}`")

        await ctx.send(embed=embed)

    # ================= DAILY =================

    @commands.hybrid_command(
        name="daily",
        description="Claim your daily coins."
    )
    async def daily(self, ctx):
        user = await self.ensure_user(ctx.author.id)
        now = datetime.utcnow()
        last_daily = user["last_daily"]

        if last_daily:
            try:
                last = datetime.fromisoformat(last_daily)
                cooldown = timedelta(hours=24)

                if now - last < cooldown:
                    remaining = cooldown - (now - last)
                    hours = int(remaining.total_seconds() // 3600)
                    minutes = int(
                        remaining.total_seconds() % 3600 // 60
                    )
                    return await ctx.send(
                        f"⏳ Daily available in **{hours}h {minutes}m**."
                    )
            except (ValueError, TypeError):
                pass

        reward = random.randint(100, 250)

        await self.db.add_balance(ctx.author.id, reward)
        await self.db.execute(
            "UPDATE users SET last_daily = ? WHERE user_id = ?",
            (now.isoformat(), ctx.author.id)
        )
        await self.log_transaction(
            ctx.author.id, "daily", reward, "Daily reward"
        )

        await ctx.send(
            f"🎁 You claimed **🪙 {reward:,} coins**!"
        )

    # ================= WORK =================

    @commands.hybrid_command(
        name="work",
        description="Work and earn coins."
    )
    async def work(self, ctx):
        user = await self.ensure_user(ctx.author.id)
        now = datetime.utcnow()
        last_work = user["last_work"]

        if last_work:
            try:
                last = datetime.fromisoformat(last_work)
                cooldown = timedelta(minutes=5)

                if now - last < cooldown:
                    remaining = cooldown - (now - last)
                    seconds = int(remaining.total_seconds())
                    return await ctx.send(
                        f"⏳ Try working again in **{seconds}s**."
                    )
            except (ValueError, TypeError):
                pass

        jobs = [
            "worked at a restaurant",
            "completed a delivery",
            "fixed a computer",
            "finished a freelance job",
            "helped a merchant",
            "completed a bounty"
        ]

        job = random.choice(jobs)
        reward = random.randint(50, 250)

        await self.db.add_balance(ctx.author.id, reward)
        await self.db.execute(
            "UPDATE users SET last_work = ? WHERE user_id = ?",
            (now.isoformat(), ctx.author.id)
        )
        await self.log_transaction(
            ctx.author.id, "work", reward, job
        )

        await ctx.send(
            f"💼 You **{job}** and earned **🪙 {reward:,} coins**!"
        )

    # ================= PAY =================

    @commands.hybrid_command(
        name="pay",
        description="Pay another member."
    )
    @app_commands.describe(member="Member to pay", amount="Coins to send")
    async def pay(self, ctx, member: discord.Member, amount: int):
        if member.bot or member.id == ctx.author.id:
            return await ctx.send("❌ Invalid recipient.")

        if amount <= 0:
            return await ctx.send("❌ Amount must be greater than zero.")

        await self.ensure_user(ctx.author.id)
        await self.ensure_user(member.id)

        success = await self.db.remove_balance(ctx.author.id, amount)
        if not success:
            return await ctx.send("❌ Insufficient wallet balance.")

        await self.db.add_balance(member.id, amount)
        await self.log_transaction(
            ctx.author.id, "pay", -amount, f"Paid {member.id}"
        )
        await self.log_transaction(
            member.id, "pay", amount, f"Received from {ctx.author.id}"
        )

        await ctx.send(
            f"💸 {ctx.author.mention} paid **🪙 {amount:,}** "
            f"to {member.mention}."
        )

    # ================= DEPOSIT =================

    @commands.hybrid_command(
        name="deposit",
        aliases=["dep"],
        description="Deposit coins into your bank."
    )
    async def deposit(self, ctx, amount: str):
        user = await self.ensure_user(ctx.author.id)

        if amount.lower() == "all":
            amount = user["balance"]
        else:
            try:
                amount = int(amount)
            except ValueError:
                return await ctx.send("❌ Enter a valid amount or `all`.")

        if amount <= 0 or amount > user["balance"]:
            return await ctx.send("❌ Invalid amount or insufficient balance.")

        await self.db.remove_balance(ctx.author.id, amount)
        await self.db.add_bank(ctx.author.id, amount)
        await self.log_transaction(
            ctx.author.id, "deposit", amount, "Bank deposit"
        )

        await ctx.send(f"🏦 Deposited **🪙 {amount:,}**.")

    # ================= WITHDRAW =================

    @commands.hybrid_command(
        name="withdraw",
        aliases=["with"],
        description="Withdraw coins from your bank."
    )
    async def withdraw(self, ctx, amount: str):
        user = await self.ensure_user(ctx.author.id)

        if amount.lower() == "all":
            amount = user["bank"]
        else:
            try:
                amount = int(amount)
            except ValueError:
                return await ctx.send("❌ Enter a valid amount or `all`.")

        if amount <= 0 or amount > user["bank"]:
            return await ctx.send("❌ Invalid amount or insufficient bank balance.")

        await self.db.remove_bank(ctx.author.id, amount)
        await self.db.add_balance(ctx.author.id, amount)
        await self.log_transaction(
            ctx.author.id, "withdraw", amount, "Bank withdrawal"
        )

        await ctx.send(f"💵 Withdrew **🪙 {amount:,}**.")

    # ================= SHOP =================

    @commands.hybrid_command(
        name="shop",
        description="View the Nayoa economy shop."
    )
    async def shop(self, ctx):
        embed = discord.Embed(
            title=f"🛒 {BOT_NAME} Shop",
            description=(
                "Use `$buy <item> [amount]` or `?buy <item> [amount]`.\n\n"
                "🍀 **Lucky Charm** — `lucky_charm` — 🪙 1,000\n"
                "💎 **Gem** — `gem` — 🪙 5,000\n"
                "🎟️ **Premium Ticket** — `premium_ticket` — 🪙 10,000"
            ),
            color=discord.Color.blurple()
        )
        await ctx.send(embed=embed)

    # ================= BUY =================

    @commands.hybrid_command(
        name="buy",
        description="Buy an item from the shop."
    )
    async def buy(self, ctx, item: str, amount: int = 1):
        prices = {
            "lucky_charm": 1000,
            "gem": 5000,
            "premium_ticket": 10000
        }

        item = item.lower()

        if item not in prices:
            return await ctx.send("❌ That item doesn't exist.")

        if amount <= 0:
            return await ctx.send("❌ Amount must be greater than zero.")

        total = prices[item] * amount
        await self.ensure_user(ctx.author.id)

        success = await self.db.remove_balance(ctx.author.id, total)
        if not success:
            return await ctx.send(
                f"❌ You need **🪙 {total:,} coins**."
            )

        await self.db.add_item(ctx.author.id, item, amount)
        await self.log_transaction(
            ctx.author.id, "purchase", -total,
            f"Bought {amount}x {item}"
        )

        await ctx.send(
            f"🛒 Purchased **{amount}x {item}** for **🪙 {total:,}**."
        )

    # ================= INVENTORY =================

    @commands.hybrid_command(
        name="inventory",
        aliases=["inv"],
        description="View your inventory."
    )
    async def inventory(self, ctx):
        items = await self.db.get_inventory(ctx.author.id)

        if not items:
            return await ctx.send("🎒 Your inventory is empty.")

        lines = [
            f"• `{item['item_id']}` × **{item['amount']:,}**"
            for item in items
        ]

        embed = discord.Embed(
            title=f"🎒 {ctx.author.display_name}'s Inventory",
            description="\n".join(lines),
            color=discord.Color.blurple()
        )
        await ctx.send(embed=embed)

    # ================= LEADERBOARD =================

    @commands.hybrid_command(
        name="rich",
        aliases=["leaderboard", "lb"],
        description="View the richest members."
    )
    async def rich(self, ctx):
        rows = await self.db.fetchall(
            """
            SELECT user_id, balance, bank,
                   (balance + bank) AS total
            FROM users
            ORDER BY total DESC
            LIMIT 10
            """
        )

        if not rows:
            return await ctx.send("📭 No economy data yet.")

        lines = []
        for index, row in enumerate(rows, start=1):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"User {row['user_id']}"
            lines.append(
                f"**{index}.** {name} — 🪙 `{row['total']:,}`"
            )

        embed = discord.Embed(
            title="🏆 Richest Members",
            description="\n".join(lines),
            color=discord.Color.gold()
        )
        await ctx.send(embed=embed)

    # ================= REP =================

    @commands.hybrid_command(
        name="rep",
        description="Give reputation to a member."
    )
    async def rep(self, ctx, member: discord.Member):
        if member.bot or member.id == ctx.author.id:
            return await ctx.send("❌ Invalid member.")

        await self.db.ensure_user(member.id)
        await self.db.execute(
            """
            UPDATE users
            SET reputation = reputation + 1
            WHERE user_id = ?
            """,
            (member.id,)
        )
        await ctx.send(
            f"⭐ {ctx.author.mention} gave reputation to {member.mention}!"
        )

    # ================= REPUTATION =================

    @commands.hybrid_command(
        name="reputation",
        aliases=["reps"],
        description="Check reputation."
    )
    async def reputation(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user = await self.ensure_user(member.id)

        await ctx.send(
            f"⭐ **{member.display_name}** has "
            f"**{user['reputation']:,} reputation**."
        )

    # ================= OWNER CONTROLS =================

    @commands.hybrid_command(name="addmoney")
    async def addmoney(self, ctx, member: discord.Member, amount: int):
        if not await self.owner_check(ctx):
            return
        if amount <= 0:
            return await ctx.send("❌ Invalid amount.")

        await self.db.add_balance(member.id, amount)
        await self.owner_log(ctx, "addmoney", member.id, f"Added {amount}")
        await ctx.send(f"✅ Added **🪙 {amount:,}** to {member.mention}.")

    @commands.hybrid_command(name="removemoney")
    async def removemoney(self, ctx, member: discord.Member, amount: int):
        if not await self.owner_check(ctx):
            return
        if amount <= 0:
            return await ctx.send("❌ Invalid amount.")

        success = await self.db.remove_balance(member.id, amount)
        if not success:
            return await ctx.send("❌ Insufficient balance.")

        await self.owner_log(ctx, "removemoney", member.id, f"Removed {amount}")
        await ctx.send(f"✅ Removed **🪙 {amount:,}** from {member.mention}.")

    @commands.hybrid_command(name="setmoney")
    async def setmoney(self, ctx, member: discord.Member, amount: int):
        if not await self.owner_check(ctx):
            return
        if amount < 0:
            return await ctx.send("❌ Amount cannot be negative.")

        await self.db.set_balance(member.id, amount)
        await self.owner_log(ctx, "setmoney", member.id, f"Set to {amount}")
        await ctx.send(f"✅ Set {member.mention}'s wallet to **🪙 {amount:,}**.")

    @commands.hybrid_command(name="resetmoney")
    async def resetmoney(self, ctx, member: discord.Member):
        if not await self.owner_check(ctx):
            return

        await self.db.set_balance(member.id, 0)
        await self.db.set_bank(member.id, 0)
        await self.owner_log(ctx, "resetmoney", member.id, "Reset wallet and bank")
        await ctx.send(f"♻️ Reset {member.mention}'s economy.")

    @commands.hybrid_command(name="giveitem")
    async def giveitem(
        self, ctx, member: discord.Member, item: str, amount: int = 1
    ):
        if not await self.owner_check(ctx):
            return
        if amount <= 0:
            return await ctx.send("❌ Amount must be greater than zero.")

        await self.db.ensure_user(member.id)
        await self.db.add_item(member.id, item.lower(), amount)
        await self.owner_log(
            ctx, "giveitem", member.id, f"Gave {amount}x {item}"
        )
        await ctx.send(
            f"✅ Gave **{amount}x {item.lower()}** to {member.mention}."
        )


async def setup(bot):
    await bot.add_cog(Economy(bot))
