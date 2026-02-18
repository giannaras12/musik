import discord
from discord import app_commands
from discord.ext import commands
import yt_dlp
import asyncio
import json
import os

# --- Configuration & Database ---
DB_FILE = "database.json"
YDL_OPTIONS = {'format': 'bestaudio/best', 'noplaylist': 'True', 'quiet': True}
FFMPEG_OPTIONS = {'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5', 'options': '-vn'}

def load_db():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f: json.dump({}, f)
    with open(DB_FILE, "r") as f: return json.load(f)

def save_db(data):
    with open(DB_FILE, "w") as f: json.dump(data, f, indent=4)

# --- Bot Class ---
class MusicBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.queues = {} # Stores song queues per guild

    async def setup_hook(self):
        await self.tree.sync()
        print(f"Slash commands synced for {self.user}")

bot = MusicBot()

# --- Helper Functions ---
async def play_next(interaction, guild_id):
    if guild_id in bot.queues and bot.queues[guild_id]:
        url = bot.queues[guild_id].pop(0)
        vc = interaction.guild.voice_client
        
        with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False)
            url2 = info['url']
            source = await discord.FFmpegOpusAudio.from_probe(url2, **FFMPEG_OPTIONS)
            
            def after_playing(error):
                coro = play_next(interaction, guild_id)
                fut = asyncio.run_coroutine_threadsafe(coro, bot.loop)
                try: fut.result()
                except: pass

            vc.play(source, after=after_playing)
            await interaction.channel.send(f" Now playing: **{info['title']}**")
    else:
        await interaction.channel.send("Queue finished.")

# --- General Music Commands ---

@bot.tree.command(name="join", description="Joins your voice channel")
async def join(interaction: discord.Interaction):
    if interaction.user.voice:
        channel = interaction.user.voice.channel
        await channel.connect()
        await interaction.response.send_message(f" Joined {channel.name}")
    else:
        await interaction.response.send_message(" Join a voice channel first!")

@bot.tree.command(name="play", description="Play a URL or a saved playlist")
async def play(interaction: discord.Interaction, url: str = None, playlist_name: str = None):
    await interaction.response.defer()
    vc = interaction.guild.voice_client
    if not vc:
        if interaction.user.voice: vc = await interaction.user.voice.channel.connect()
        else: return await interaction.followup.send("Join a VC first!")

    gid = interaction.guild.id
    if gid not in bot.queues: bot.queues[gid] = []

    # Handle Playlist playing
    if playlist_name:
        db = load_db()
        uid = str(interaction.user.id)
        if uid in db and playlist_name in db[uid]:
            bot.queues[gid].extend(db[uid][playlist_name])
            await interaction.followup.send(f"Added playlist `{playlist_name}` to queue.")
        else:
            return await interaction.followup.send("Playlist not found.")
    elif url:
        bot.queues[gid].append(url)
        await interaction.followup.send(f"Added song to queue.")

    if not vc.is_playing():
        await play_next(interaction, gid)

@bot.tree.command(name="skip", description="Skips the current song")
async def skip(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.stop()
        await interaction.response.send_message("Skipped!")
    else:
        await interaction.response.send_message("Nothing is playing.")

@bot.tree.command(name="pause", description="Pauses the music")
async def pause(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await interaction.response.send_message("Paused.")

@bot.tree.command(name="continue", description="Resumes the music")
async def resume(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await interaction.response.send_message("Resumed.")

@bot.tree.command(name="leave", description="Stops music and leaves")
async def leave(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc:
        bot.queues[interaction.guild.id] = []
        await vc.disconnect()
        await interaction.response.send_message("Left the channel.")

# --- Playlist Management Commands ---

@bot.tree.command(name="playlist_create", description="Create a new empty playlist")
async def pl_create(interaction: discord.Interaction, name: str):
    db = load_db()
    uid = str(interaction.user.id)
    if uid not in db: db[uid] = {}
    db[uid][name] = []
    save_db(db)
    await interaction.response.send_message(f"Playlist `{name}` created!")

@bot.tree.command(name="playlist_add", description="Add a song to a playlist")
async def pl_add(interaction: discord.Interaction, playlist_name: str, url: str):
    db = load_db()
    uid = str(interaction.user.id)
    if uid in db and playlist_name in db[uid]:
        db[uid][playlist_name].append(url)
        save_db(db)
        await interaction.response.send_message(f"Added to `{playlist_name}`")
    else:
        await interaction.response.send_message("Playlist doesn't exist.")

@bot.tree.command(name="playlist_remove", description="Remove a song from a playlist by URL")
async def pl_remove(interaction: discord.Interaction, playlist_name: str, url: str):
    db = load_db()
    uid = str(interaction.user.id)
    if uid in db and playlist_name in db[uid]:
        if url in db[uid][playlist_name]:
            db[uid][playlist_name].remove(url)
            save_db(db)
            await interaction.response.send_message(f"Removed from `{playlist_name}`")
        else:
            await interaction.response.send_message("Song not found in playlist.")
    else:
        await interaction.response.send_message("Playlist not found.")

# --- Logic for Auto-Leave (1 Minute) ---
@bot.event
async def on_voice_state_update(member, before, after):
    if not member.bot and before.channel is not None:
        vc = member.guild.voice_client
        if vc and len(before.channel.members) == 1:
            await asyncio.sleep(60)
            if len(before.channel.members) == 1:
                await vc.disconnect()

bot.run('YOUR_BOT_TOKEN_HERE')
