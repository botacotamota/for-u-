
import os
import asyncio
import random

import discord
import wavelink
from discord.ext import commands

from config import OWNER_ID
from utils.embeds import base_embed, success, error, premium


class MusicPlayer:
    def __init__(self, guild_id: int):
        self.guild_id = guild_id
        self.queue = []
        self.current = None
        self.loop = False
        self.volume = 100
        self.twenty_four_seven = False
        self.voice_client = None
        self.text_channel = None
        self.lock = asyncio.Lock()


class MusicControlView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def check_player(self, interaction):
        if not interaction.guild:
            await interaction.response.send_message(
                "This control only works inside a server.",
                ephemeral=True
            )
            return None

        if not await self.cog.interaction_premium_check(interaction):
            return None

        player = self.cog.get_player(interaction.guild.id)

        if not player.voice_client:
            await interaction.response.send_message(
                "❌ Music player is not connected.",
                ephemeral=True
            )
            return None

        return player

    @discord.ui.button(
        label="Pause / Resume",
        emoji="⏯️",
        style=discord.ButtonStyle.primary,
        custom_id="nayoa_music_pause"
    )
    async def pause(self, interaction, button):
        state = await self.check_player(interaction)
        if not state:
            return

        voice = state.voice_client

        if not voice.current:
            await interaction.response.send_message(
                "Nothing is playing.",
                ephemeral=True
            )
            return

        await voice.pause(not voice.paused)

        await interaction.response.send_message(
            "▶️ Resumed." if voice.paused is False else "⏸️ Paused.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Skip",
        emoji="⏭️",
        style=discord.ButtonStyle.success,
        custom_id="nayoa_music_skip"
    )
    async def skip(self, interaction, button):
        state = await self.check_player(interaction)
        if not state:
            return

        if not state.voice_client.current:
            await interaction.response.send_message(
                "Nothing is playing.",
                ephemeral=True
            )
            return

        await state.voice_client.skip()

        await interaction.response.send_message(
            "⏭️ Track skipped.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Loop",
        emoji="🔁",
        style=discord.ButtonStyle.secondary,
        custom_id="nayoa_music_loop"
    )
    async def loop(self, interaction, button):
        state = await self.check_player(interaction)
        if not state:
            return

        state.loop = not state.loop

        await interaction.response.send_message(
            f"🔁 Loop: **{'ON' if state.loop else 'OFF'}**",
            ephemeral=True
        )

    @discord.ui.button(
        label="Shuffle",
        emoji="🔀",
        style=discord.ButtonStyle.secondary,
        custom_id="nayoa_music_shuffle"
    )
    async def shuffle(self, interaction, button):
        state = await self.check_player(interaction)
        if not state:
            return

        if len(state.queue) < 2:
            await interaction.response.send_message(
                "Not enough tracks in the queue.",
                ephemeral=True
            )
            return

        random.shuffle(state.queue)

        await interaction.response.send_message(
            "🔀 Queue shuffled.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Stop",
        emoji="⏹️",
        style=discord.ButtonStyle.danger,
        custom_id="nayoa_music_stop"
    )
    async def stop(self, interaction, button):
        state = await self.check_player(interaction)
        if not state:
            return

        state.queue.clear()
        state.current = None

        await state.voice_client.stop()

        await interaction.response.send_message(
            "⏹️ Music stopped and queue cleared.",
            ephemeral=True
        )


class MusicCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.players = {}
        self.node_ready = False

    async def cog_load(self):
        uri = os.getenv("LAVALINK_URI")
        password = os.getenv("LAVALINK_PASSWORD")

        if not uri or not password:
            print(
                "[Nayoa Music] Lavalink environment variables "
                "are missing."
            )
            return

        try:
            node = wavelink.Node(
                identifier="NayoaNode",
                uri=uri,
                password=password
            )

            await wavelink.Pool.connect(
                nodes=[node],
                client=self.bot
            )

            self.node_ready = True
            print("[Nayoa Music] Lavalink connected.")

        except Exception as exc:
            print(f"[Nayoa Music] Lavalink connection failed: {exc}")

        self.bot.add_view(MusicControlView(self))

    def get_player(self, guild_id: int):
        if guild_id not in self.players:
            self.players[guild_id] = MusicPlayer(guild_id)

        return self.players[guild_id]

    async def premium_check(self, ctx):
        if ctx.author.id == OWNER_ID:
            return True

        if not ctx.guild:
            return False

        premium_cog = self.bot.get_cog("PremiumCog")

        if not premium_cog:
            await ctx.send(
                embed=error(
                    "Premium Unavailable",
                    "The Premium system is not loaded."
                )
            )
            return False

        if not await premium_cog.is_premium(ctx.guild.id):
            await ctx.send(
                embed=premium(
                    "💎 Premium Required",
                    "Music is a **Nayoa 2.0 Premium** feature."
                )
            )
            return False

        return True

    async def interaction_premium_check(self, interaction):
        if interaction.user.id == OWNER_ID:
            return True

        premium_cog = self.bot.get_cog("PremiumCog")

        if not premium_cog:
            await interaction.response.send_message(
                "Premium system is unavailable.",
                ephemeral=True
            )
            return False

        if not await premium_cog.is_premium(interaction.guild.id):
            await interaction.response.send_message(
                "💎 This server needs Nayoa Premium.",
                ephemeral=True
            )
            return False

        return True

    async def connect_to_voice(self, ctx):
        if not ctx.author.voice:
            await ctx.send(
                embed=error(
                    "Voice Channel Required",
                    "Join a voice channel first."
                )
            )
            return None

        if not self.node_ready:
            await ctx.send(
                embed=error(
                    "Music Backend Offline",
                    "Lavalink is not connected. Check the hosting settings."
                )
            )
            return None

        channel = ctx.author.voice.channel
        voice = ctx.guild.voice_client

        try:
            if voice:
                if not isinstance(voice, wavelink.Player):
                    await voice.disconnect()
                    voice = None

            if voice:
                if voice.channel.id != channel.id:
                    await voice.move_to(channel)
            else:
                voice = await channel.connect(
                    cls=wavelink.Player,
                    self_deaf=True
                )

            state = self.get_player(ctx.guild.id)
            state.voice_client = voice
            state.text_channel = ctx.channel

            await voice.set_volume(state.volume)

            return voice

        except discord.Forbidden:
            await ctx.send(
                embed=error(
                    "Voice Permission Missing",
                    "I need Connect and Speak permissions."
                )
            )

        except Exception as exc:
            await ctx.send(
                embed=error(
                    "Voice Error",
                    f"Could not connect: `{type(exc).__name__}`"
                )
            )

        return None

    async def play_next(self, guild_id):
        state = self.get_player(guild_id)

        async with state.lock:
            voice = state.voice_client

            if not voice or not voice.connected:
                return

            if voice.current:
                return

            if not state.queue:
                state.current = None
                return

            track = state.queue.pop(0)
            state.current = track

            try:
                await voice.play(
                    track,
                    volume=state.volume
                )

                if state.text_channel:
                    await state.text_channel.send(
                        embed=success(
                            "🎵 Now Playing",
                            (
                                f"**{track.title}**\n"
                                f"🔊 Volume: `{state.volume}%`\n"
                                f"🔁 Loop: "
                                f"`{'ON' if state.loop else 'OFF'}`"
                            )
                        ),
                        view=MusicControlView(self)
                    )

            except Exception as exc:
                state.current = None
                print(f"[Nayoa Music] Playback error: {exc}")

                if state.queue:
                    asyncio.create_task(
                        self.play_next(guild_id)
                    )

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload):
        voice = payload.player

        if not voice or not voice.guild:
            return

        state = self.get_player(voice.guild.id)

        if state.voice_client != voice:
            return

        reason = str(payload.reason).lower()

        if reason == "finished" and state.loop and state.current:
            try:
                await voice.play(
                    state.current,
                    volume=state.volume
                )
                return
            except Exception as exc:
                print(f"[Nayoa Music] Loop error: {exc}")

        state.current = None

        if state.queue:
            await self.play_next(voice.guild.id)

    @commands.Cog.listener()
    async def on_wavelink_track_exception(self, payload):
        voice = payload.player

        if not voice or not voice.guild:
            return

        state = self.get_player(voice.guild.id)
        state.current = None

        if state.queue:
            await asyncio.sleep(1)
            await self.play_next(voice.guild.id)

    @commands.command(name="play", aliases=["p"])
    @commands.guild_only()
    async def play_command(self, ctx, *, query: str):
        if not await self.premium_check(ctx):
            return

        voice = await self.connect_to_voice(ctx)
        if not voice:
            return

        try:
            tracks = await wavelink.Playable.search(query)

            if not tracks:
                await ctx.send(
                    embed=error(
                        "No Results",
                        "No playable tracks were found."
                    )
                )
                return

            if isinstance(tracks, wavelink.Playlist):
                selected_tracks = list(tracks.tracks)
            else:
                selected_tracks = list(tracks)

            if not selected_tracks:
                await ctx.send(
                    embed=error(
                        "No Results",
                        "The search returned no tracks."
                    )
                )
                return

            state = self.get_player(ctx.guild.id)

            for track in selected_tracks:
                state.queue.append(track)

            if not voice.current:
                await self.play_next(ctx.guild.id)

                await ctx.send(
                    embed=success(
                        "Music Added",
                        f"Added **{len(selected_tracks)}** track(s)."
                    )
                )
            else:
                await ctx.send(
                    embed=success(
                        "Added to Queue",
                        (
                            f"🎵 **{selected_tracks[0].title}**\n"
                            f"Added `{len(selected_tracks)}` track(s)."
                        )
                    )
                )

        except Exception as exc:
            await ctx.send(
                embed=error(
                    "Music Error",
                    f"Could not load music: `{type(exc).__name__}`"
                )
            )

    @commands.command(name="search")
    @commands.guild_only()
    async def search(self, ctx, *, query: str):
        if not await self.premium_check(ctx):
            return

        if not self.node_ready:
            await ctx.send(
                embed=error("Backend Offline", "Lavalink is not connected.")
            )
            return

        try:
            tracks = await wavelink.Playable.search(query)

            if not tracks:
                await ctx.send(
                    embed=error("No Results", "No tracks found.")
                )
                return

            if isinstance(tracks, wavelink.Playlist):
                tracks = tracks.tracks

            lines = []

            for index, track in enumerate(list(tracks)[:5], start=1):
                lines.append(
                    f"`{index}.` **{track.title}**"
                )

            await ctx.send(
                embed=base_embed(
                    "🔎 Music Search",
                    "\n".join(lines)
                )
            )

        except Exception as exc:
            await ctx.send(
                embed=error(
                    "Search Error",
                    f"`{type(exc).__name__}`"
                )
            )

    @commands.command(name="pause")
    @commands.guild_only()
    async def pause(self, ctx):
        if not await self.premium_check(ctx):
            return

        voice = ctx.guild.voice_client

        if not isinstance(voice, wavelink.Player) or not voice.current:
            await ctx.send(embed=error("Nothing Playing", "No track is playing."))
            return

        await voice.pause(True)
        await ctx.send(embed=success("Paused", "⏸️ Music paused."))

    @commands.command(name="resume")
    @commands.guild_only()
    async def resume(self, ctx):
        if not await self.premium_check(ctx):
            return

        voice = ctx.guild.voice_client

        if not isinstance(voice, wavelink.Player) or not voice.paused:
            await ctx.send(embed=error("Nothing Paused", "No paused track found."))
            return

        await voice.pause(False)
        await ctx.send(embed=success("Resumed", "▶️ Music resumed."))

    @commands.command(name="skip")
    @commands.guild_only()
    async def skip(self, ctx):
        if not await self.premium_check(ctx):
            return

        voice = ctx.guild.voice_client

        if not isinstance(voice, wavelink.Player) or not voice.current:
            await ctx.send(embed=error("Nothing Playing", "No track is playing."))
            return

        await voice.skip()
        await ctx.send(embed=success("Skipped", "⏭️ Track skipped."))

    @commands.command(name="stop")
    @commands.guild_only()
    async def stop(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)
        state.queue.clear()
        state.current = None

        voice = state.voice_client

        if voice and voice.connected:
            await voice.stop()

        await ctx.send(
            embed=success(
                "Music Stopped",
                "⏹️ Music stopped and queue cleared."
            )
        )

    @commands.command(name="leave")
    @commands.guild_only()
    async def leave(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)
        voice = state.voice_client

        if not voice:
            await ctx.send("I'm not connected to voice.")
            return

        state.queue.clear()
        state.current = None
        state.voice_client = None

        await voice.disconnect()

        await ctx.send(
            embed=success(
                "Disconnected",
                "👋 Left the voice channel."
            )
        )

    @commands.command(name="join")
    @commands.guild_only()
    async def join(self, ctx):
        if not await self.premium_check(ctx):
            return

        voice = await self.connect_to_voice(ctx)

        if voice:
            await ctx.send(
                embed=success(
                    "Connected",
                    f"🔊 Joined **{voice.channel.name}**."
                )
            )

    @commands.command(name="queue", aliases=["q"])
    @commands.guild_only()
    async def queue(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)

        if not state.current and not state.queue:
            await ctx.send(
                embed=error("Queue Empty", "There are no tracks queued.")
            )
            return

        lines = []

        if state.current:
            lines.append(f"🎵 **Now:** {state.current.title}")

        for index, track in enumerate(state.queue[:20], start=1):
            lines.append(f"`{index}.` {track.title}")

        await ctx.send(
            embed=base_embed(
                "📜 Music Queue",
                "\n".join(lines)
            )
        )

    @commands.command(name="nowplaying", aliases=["np"])
    @commands.guild_only()
    async def nowplaying(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)

        if not state.current:
            await ctx.send(
                embed=error("Nothing Playing", "There is no current track.")
            )
            return

        await ctx.send(
            embed=base_embed(
                "🎵 Now Playing",
                (
                    f"**{state.current.title}**\n\n"
                    f"🔊 Volume: `{state.volume}%`\n"
                    f"🔁 Loop: `{'ON' if state.loop else 'OFF'}`"
                )
            ),
            view=MusicControlView(self)
        )

    @commands.command(name="shuffle")
    @commands.guild_only()
    async def shuffle(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)

        if len(state.queue) < 2:
            await ctx.send("You need at least 2 queued tracks.")
            return

        random.shuffle(state.queue)

        await ctx.send(
            embed=success("Queue Shuffled", "🔀 Queue shuffled.")
        )

    @commands.command(name="loop")
    @commands.guild_only()
    async def loop(self, ctx):
        if not await self.premium_check(ctx):
            return

        state = self.get_player(ctx.guild.id)
        state.loop = not state.loop

        await ctx.send(
            embed=success(
                "Loop Updated",
                f"🔁 Loop is now **{'ON' if s
