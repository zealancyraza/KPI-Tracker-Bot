# import discord
# from discord.ext import commands, tasks
# from collections import defaultdict
# import os
# from dotenv import load_dotenv
# # import gspread  # Google Sheets
# # from oauth2client.service_account import ServiceAccountCredentials

# load_dotenv()
# TOKEN = os.getenv("DISCORD_BOT_TOKEN")

# intents = discord.Intents.default()
# intents.message_content = True
# intents.reactions = True
# intents.messages = True

# bot = commands.Bot(command_prefix="!", intents=intents)

# # ✅ Track messages with detailed info
# reaction_log = defaultdict(lambda: {
#     "title": "",
#     "writer": "",
#     "reactions": defaultdict(list)  # emoji → [user1, user2]
# })

# # 🔧 Set your target channel and user ID
# TRACK_CHANNEL_ID = 1396157067454054480
# REPORT_USER_ID = 1400494213506011321


# @bot.event
# async def on_ready():
#     print(f"✅ Logged in as {bot.user}")
#     send_summary.start()


# @bot.event
# async def on_reaction_add(reaction, user):
#     if user.bot or reaction.message.channel.id != TRACK_CHANNEL_ID:
#         return

#     msg = reaction.message
#     message_id = msg.id
#     emoji = str(reaction.emoji)

#     # Extract job title & writer dynamically
#     title = ""
#     writer = ""

#     if msg.embeds:
#         embed = msg.embeds[0]
#         title = embed.title or ""

#         # Dynamically extract writer from embed fields
#         for field in embed.fields:
#             if "Writer" in field.name:
#                 writer = field.value.strip()
#                 break

#     # Fallback: try to parse from message content if not found
#     if not writer and "Assigned Writer:" in msg.content:
#         try:
#             writer = msg.content.split("Assigned Writer:")[1].split("\n")[0].strip()
#         except:
#             writer = "N/A"

#     # Save values in the log
#     reaction_log[message_id]["title"] = title or "N/A"
#     reaction_log[message_id]["writer"] = writer or "N/A"
#     if str(user) not in reaction_log[message_id]["reactions"][emoji]:
#         reaction_log[message_id]["reactions"][emoji].append(str(user))

#     print(f"[LOG] {user} reacted with {emoji} on '{title}'")


# @tasks.loop(minutes=2)  # Changed from hours=24 to minutes=2
# async def send_summary():
#     user = await bot.fetch_user(REPORT_USER_ID)

#     if not reaction_log:
#         await user.send("📭 No reactions to summarize yet.")
#         return

#     summary = "**📊 Reaction Summary So Far**\n\n"

#     for msg_id, data in reaction_log.items():
#         summary += f"🆔 Message ID: `{msg_id}`\n"
#         summary += f"🏷️ Title: {data['title']}\n"
#         summary += f"✍️ Writer: {data['writer']}\n"
#         summary += f"😀 Reactions:\n"
#         for emoji, users in data["reactions"].items():
#             summary += f"   {emoji}: {len(users)} reaction(s)\n"
#             summary += f"     Reactors: {', '.join(users)}\n"
#         summary += "\n"

#     await user.send(summary)

#     # ❌ Do not clear log unless you want only one-time reports
#     # reaction_log.clear()


# # # 📝 Google Sheets integration (commented out for now)
# # def get_gsheet_client():
# #     scope = ["https://www.googleapis.com/auth/spreadsheets"]
# #     creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
# #     return gspread.authorize(creds)

# # def append_to_gsheet(row):
# #     gc = get_gsheet_client()
# #     sheet = gc.open("Discord Reaction Summary").sheet1
# #     sheet.append_row(row)


# bot.run(TOKEN)



import discord
from discord.ext import commands, tasks
from collections import defaultdict
import os
from dotenv import load_dotenv
import aiohttp

WEBHOOK_URL = "https://automationsinc.app.n8n.cloud/webhook/discord-summary"

load_dotenv()
TOKEN = os.getenv("DISCORD_BOT_TOKEN")

intents = discord.Intents.default()
intents.message_content = True
intents.reactions = True
intents.messages = True

bot = commands.Bot(command_prefix="!", intents=intents)

reaction_log = defaultdict(lambda: {
    "title": "",
    "writer": "",
    "reactions": defaultdict(list)
})

TRACK_CHANNEL_ID = 1396157067454054480
REPORT_USER_ID = 1400494213506011321
PROCESSED_MARK = "🛰️"


@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    try:
        await preload_reactions()
    except discord.errors.Forbidden as e:
        print(f"🚫 Cannot preload messages: {e}")
    send_summary.start()


async def extract_writer(msg):
    writer = ""

    if msg.embeds:
        embed = msg.embeds[0]
        for field in embed.fields:
            if "Writer" in field.name:
                writer = field.value.strip()
                break

    if not writer and "Assigned Writer:" in msg.content:
        try:
            writer = msg.content.split("Assigned Writer:")[1].split("\n")[0].strip()

            if writer.startswith("<@") and writer.endswith(">"):
                user_id = int(writer.strip("<@!>"))
                user_obj = await bot.fetch_user(user_id)
                writer = f"@{user_obj.name}"
        except Exception as e:
            print(f"❌ Failed to resolve writer: {e}")
            writer = "Unknown"

    return writer or "N/A"


async def preload_reactions():
    channel = bot.get_channel(TRACK_CHANNEL_ID)
    if not channel:
        print("❌ Channel not found.")
        return

    print(f"🔄 Preloading messages from #{channel.name}...\n")
    async for msg in channel.history(limit=100):
        # 🚫 Skip if already marked with 🛰️
        if any(reaction.emoji == PROCESSED_MARK for reaction in msg.reactions):
            print(f"⏭️ Skipping message {msg.id} already marked with {PROCESSED_MARK}")
            continue

        if msg.reactions:
            title = msg.embeds[0].title if msg.embeds else "N/A"
            writer = await extract_writer(msg)

            for reaction in msg.reactions:
                async for user in reaction.users():
                    if user.bot:
                        continue
                    emoji = str(reaction.emoji)
                    message_id = msg.id
                    reaction_log[message_id]["title"] = title
                    reaction_log[message_id]["writer"] = writer
                    if str(user) not in reaction_log[message_id]["reactions"][emoji]:
                        reaction_log[message_id]["reactions"][emoji].append(str(user))
                        print(f"[PRELOAD] {user} had reacted with {emoji} on '{title}'")

            # ✅ Mark message to avoid reprocessing
            try:
                await msg.add_reaction(PROCESSED_MARK)
            except Exception as e:
                print(f"❌ Couldn't add {PROCESSED_MARK} to message {msg.id}: {e}")


@bot.event
async def on_reaction_add(reaction, user):
    if user.bot or reaction.message.channel.id != TRACK_CHANNEL_ID:
        return

    # 🚫 Skip if message already marked
    if any(r.emoji == PROCESSED_MARK for r in reaction.message.reactions):
        print(f"⏭️ Ignoring reaction on marked message {reaction.message.id}")
        return

    msg = reaction.message
    message_id = msg.id
    emoji = str(reaction.emoji)

    title = msg.embeds[0].title if msg.embeds else "N/A"
    writer = await extract_writer(msg)

    reaction_log[message_id]["title"] = title
    reaction_log[message_id]["writer"] = writer
    if str(user) not in reaction_log[message_id]["reactions"][emoji]:
        reaction_log[message_id]["reactions"][emoji].append(str(user))

    print(f"[LIVE] {user} reacted with {emoji} on '{title}'")

    # ✅ Mark live-processed message
    try:
        await msg.add_reaction(PROCESSED_MARK)
    except Exception as e:
        print(f"❌ Couldn't mark live message {message_id} with {PROCESSED_MARK}: {e}")


@tasks.loop(minutes=3)
async def send_summary():
    user = await bot.fetch_user(REPORT_USER_ID)

    # ✅ If no new reactions since last summary
    if not reaction_log:
        print("⏳ No new data to send.")
        return

    summary = "**📊 Reaction Summary So Far**\n\n"

    for msg_id, data in reaction_log.items():
        summary += f"🆔 Message ID: `{msg_id}`\n"
        summary += f"🏷️ Title: {data['title']}\n"
        summary += f"✍️ Writer: {data['writer']}\n"
        summary += f"😀 Reactions:\n"
        for emoji, users in data["reactions"].items():
            summary += f"   {emoji}: {len(users)} reaction(s)\n"
            summary += f"     Reactors: {', '.join(users)}\n"
        summary += "\n"

    # ✅ Send to Discord DM
    try:
        await user.send(summary)
    except Exception as e:
        print(f"❌ Could not send summary to user: {e}")

    # ✅ Send to n8n Webhook
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(WEBHOOK_URL, json={"content": summary}) as resp:
                print(f"📡 Sent to n8n: {resp.status}")
    except Exception as e:
        print(f"❌ Failed to send to n8n: {e}")

    # ✅ Clear log after successful send to avoid repetition
    reaction_log.clear()


bot.run(TOKEN)
