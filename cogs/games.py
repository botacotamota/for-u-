
import random
import discord

from discord.ext import commands
from utils.checks import guild_only
from utils.embeds import success, error, info


class Games(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.scores = {}

        self.questions = [
            ("What is the capital of India?", ["delhi", "new delhi"]),
            ("Which planet is known as the Red Planet?", ["mars"]),
            ("How many days are in a leap year?", ["366"]),
            ("Which animal is called the King of the Jungle?", ["lion"]),
            ("What is 12 x 12?", ["144"]),
            ("Which ocean is the largest?", ["pacific", "pacific ocean"]),
        ]

    def add_score(self, user_id, points=1):
        self.scores[user_id] = self.scores.get(user_id, 0) + points

    @commands.command(name="games")
    @guild_only()
    async def games_list(self, ctx):
        embed = discord.Embed(
            title="🎮 Nayoa Games",
            description=(
                "`$dice` / `?dice` - Roll a dice\n"
                "`$rps` / `?rps` - Rock Paper Scissors\n"
                "`$quiz` / `?quiz` - Trivia quiz\n"
                "`$guess` / `?guess` - Number guessing\n"
                "`$gamescore` / `?gamescore` - Your score\n"
                "`$gamesleaderboard` / `?gamesleaderboard` - Top players"
            ),
            color=discord.Color.blurple()
        )
        embed.set_footer(text="Nayoa 2.0 Premium")
        await ctx.send(embed=embed)

    @commands.command(name="dice")
    @guild_only()
    async def dice(self, ctx):
        result = random.randint(1, 6)
        self.add_score(ctx.author.id)

        embed = discord.Embed(
            title="🎲 Dice Roll",
            description=f"You rolled **{result}**!",
            color=discord.Color.blurple()
        )
        await ctx.send(embed=embed)

    @commands.command(name="rps")
    @guild_only()
    async def rps(self, ctx, choice: str = None):
        choices = ["rock", "paper", "scissors"]

        if choice is None or choice.lower() not in choices:
            return await ctx.send(
                embed=info(
                    "Rock Paper Scissors",
                    "Use `$rps rock`, `$rps paper`, or `$rps scissors`."
                )
            )

        choice = choice.lower()
        bot_choice = random.choice(choices)

        if choice == bot_choice:
            result = "🤝 It's a tie!"
        elif (
            (choice == "rock" and bot_choice == "scissors")
            or (choice == "paper" and bot_choice == "rock")
            or (choice == "scissors" and bot_choice == "paper")
        ):
            result = "🎉 You win!"
            self.add_score(ctx.author.id, 2)
        else:
            result = "The bot wins!"

        embed = discord.Embed(
            title="✊ Rock Paper Scissors",
            description=(
                f"Your choice: **{choice.title()}**\n"
                f"Bot choice: **{bot_choice.title()}**\n\n"
                f"{result}"
            ),
            color=discord.Color.blurple()
        )
        await ctx.send(embed=embed)

    @commands.command(name="quiz")
    @guild_only()
    async def quiz(self, ctx):
        question, answers = random.choice(self.questions)

        await ctx.send(
            embed=info(
                "🧠 Nayoa Quiz",
                f"**Question:** {question}\n\n"
                "Reply with your answer within 20 seconds!"
            )
        )

        def check(message):
            return (
                message.author.id == ctx.author.id
                and message.channel.id == ctx.channel.id
            )

        try:
            message = await self.bot.wait_for(
                "message",
                timeout=20,
                check=check
            )

            if message.content.lower().strip() in answers:
                self.add_score(ctx.author.id, 3)
                await ctx.send(
                    embed=success("Correct!", "You earned 3 game points!")
                )
            else:
                await ctx.send(
                    embed=error(
                        "Incorrect!",
                        f"The correct answer was **{answers[0]}**."
                    )
                )

        except Exception as exc:
            import asyncio
            if isinstance(exc, asyncio.TimeoutError):
                await ctx.send("⏰ Time's up! Try another question.")
            else:
                raise

    @commands.command(name="guess")
    @guild_only()
    async def guess(self, ctx, number: int = None):
        if number is None:
            return await ctx.send(
                embed=info(
                    "🔢 Number Guess",
                    "Choose a number from 1 to 10.\n"
                    "Example: `$guess 7`"
                )
            )

        if number < 1 or number > 10:
            return await ctx.send("Choose a number between 1 and 10.")

        answer = random.randint(1, 10)

        if number == answer:
            self.add_score(ctx.author.id, 5)
            await ctx.send(
                embed=success(
                    "🎉 Correct!",
                    f"The number was **{answer}**. You earned 5 points!"
                )
            )
        else:
            await ctx.send(
                embed=info(
                    "Not quite!",
                    f"The number was **{answer}**. Try again!"
                )
            )

    @commands.command(name="gamescore")
    @guild_only()
    async def gamescore(self, ctx):
        score = self.scores.get(ctx.author.id, 0)

        await ctx.send(
            embed=info(
                "🏆 Your Games Score",
                f"{ctx.author.mention}, your score is **{score} points**."
            )
        )

    @commands.command(name="gamesleaderboard")
    @guild_only()
    async def gamesleaderboard(self, ctx):
        if not self.scores:
            return await ctx.send("No scores yet. Play a game first!")

        top = sorted(
            self.scores.items(),
            key=lambda item: item[1],
            reverse=True
        )[:10]

        lines = []
        for position, (user_id, score) in enumerate(top, start=1):
            lines.append(
                f"**{position}.** <@{user_id}> — {score} points"
            )

        embed = discord.Embed(
            title="🏆 Games Leaderboard",
            description="\n".join(lines),
            color=discord.Color.gold()
        )
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Games(bot))
