#!/usr/bin/env python3
# Discord Backup Tool (Python / Termux)
# Developer: Team SpaceX : Nitcha
# Discord: younes_nitchaaaa

import os
import json
import asyncio
import pathlib
from datetime import datetime
from getpass import getpass

import aiohttp
import aiofiles
import discord
from discord.ext import commands

# ====== إعداد المجلد ======
BASE_DIR = pathlib.Path(__file__).parent.resolve()
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

# ====== طلب التوكن ======
token = getpass("🔐 أدخل توكن البوت: ").strip()
if not token:
    print("❌ لم يتم إدخال التوكن، تم الإنهاء.")
    exit()

# ====== إعداد البوت ======
intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.emojis = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ====== حدث التشغيل ======
@bot.event
async def on_ready():
    print(f"✅ تم تسجيل الدخول كبوت: {bot.user}")
    print("🛰️ الأوامر:")
    print("   !backup <name>  ← إنشاء نسخة احتياطية")
    print("   !restore <name> ← استرجاع نسخة احتياطية")
    print("   !listbackups    ← عرض النسخ المحفوظة")

# ====== أمر عرض النسخ ======
@bot.command(name="listbackups")
async def listbackups(ctx):
    backups = [p.name for p in BACKUP_DIR.iterdir() if p.is_dir()]
    if not backups:
        await ctx.reply("⚠️ لا توجد نسخ محفوظة.")
        return
    await ctx.reply("📁 النسخ الموجودة:\n" + "\n".join(backups))

# ====== أمر إنشاء النسخة ======
@bot.command(name="backup")
async def backup(ctx, name: str = None):
    guild = ctx.guild
    if not guild:
        await ctx.reply("❌ هذا الأمر لا يعمل في الخاص.")
        return

    name = name or f"backup-{int(datetime.utcnow().timestamp())}"
    folder = BACKUP_DIR / name
    if folder.exists():
        await ctx.reply("⚠️ يوجد باك-أب بنفس الاسم.")
        return

    await ctx.reply(f"📦 بدأ إنشاء النسخة الاحتياطية `{name}` ...")
    folder.mkdir(parents=True, exist_ok=True)

    data = {
        "guild_name": guild.name,
        "guild_id": str(guild.id),
        "roles": [],
        "channels": [],
        "emojis": []
    }

    # Roles
    for r in guild.roles:
        if r.is_default() or r.managed:
            continue
        data["roles"].append({
            "name": r.name,
            "color": r.color.value,
            "permissions": r.permissions.value,
            "hoist": r.hoist,
            "mentionable": r.mentionable,
            "position": r.position
        })

    # Channels
    for c in guild.channels:
        overwrites = []
        for target, ov in c.overwrites.items():
            typ = "role" if isinstance(target, discord.Role) else "member"
            allow = ov.pair()[0]
            deny = ov.pair()[1]
            overwrites.append({
                "id": str(target.id),
                "type": typ,
                "allow": int(allow),
                "deny": int(deny)
            })
        data["channels"].append({
            "name": c.name,
            "type": int(c.type.value),
            "position": c.position,
            "parent_id": str(c.category_id) if c.category_id else None,
            "topic": getattr(c, "topic", None),
            "bitrate": getattr(c, "bitrate", None),
            "user_limit": getattr(c, "user_limit", None),
            "overwrites": overwrites
        })

    # Emojis
    emoji_dir = folder / "emojis"
    emoji_dir.mkdir(exist_ok=True)
    async with aiohttp.ClientSession() as session:
        for e in guild.emojis:
            url = str(e.url)
            filename = f"{e.name}-{e.id}.png"
            filepath = emoji_dir / filename
            try:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        f = await aiofiles.open(filepath, "wb")
                        await f.write(await resp.read())
                        await f.close()
                        data["emojis"].append({
                            "name": e.name,
                            "file": filename
                        })
            except Exception as ex:
                print("❌ فشل تحميل الإيموجي:", ex)
            await asyncio.sleep(0.3)

    async with aiofiles.open(folder / "backup.json", "w", encoding="utf-8") as f:
        await f.write(json.dumps(data, ensure_ascii=False, indent=2))

    await ctx.reply(f"✅ تم إنشاء النسخة `{name}` بنجاح!")

# ====== أمر الاسترجاع ======
@bot.command(name="restore")
async def restore(ctx, name: str):
    guild = ctx.guild
    if not guild:
        await ctx.reply("❌ لا يمكن الاسترجاع في الخاص.")
        return

    folder = BACKUP_DIR / name
    if not folder.exists():
        await ctx.reply("⚠️ لم يتم العثور على هذا الباك-أب.")
        return

    await ctx.reply(f"🔄 جاري استرجاع النسخة `{name}` ...")

    async with aiofiles.open(folder / "backup.json", "r", encoding="utf-8") as f:
        content = await f.read()
        data = json.loads(content)

    # Roles
    created_roles = {}
    for r in data.get("roles", []):
        try:
            new_role = await guild.create_role(
                name=r["name"],
                colour=discord.Colour(r["color"]),
                permissions=discord.Permissions(r["permissions"]),
                hoist=r["hoist"],
                mentionable=r["mentionable"]
            )
            created_roles[r["name"]] = new_role
        except Exception as ex:
            print("❌ خطأ في إنشاء الرول:", ex)
        await asyncio.sleep(0.5)

    # Categories
    categories = {}
    for c in data.get("channels", []):
        if c["type"] == discord.ChannelType.category.value:
            cat = await guild.create_category(name=c["name"])
            categories[c["name"]] = cat
            await asyncio.sleep(0.3)

    # Channels
    for c in data.get("channels", []):
        if c["type"] == discord.ChannelType.category.value:
            continue
        parent = None
        for cat_name, cat_obj in categories.items():
            if cat_name == c.get("parent_id"):
                parent = cat_obj
        if c["type"] == discord.ChannelType.text.value:
            await guild.create_text_channel(name=c["name"], category=parent)
        elif c["type"] == discord.ChannelType.voice.value:
            await guild.create_voice_channel(name=c["name"], category=parent)
        await asyncio.sleep(0.5)

    # Emojis
    emoji_dir = folder / "emojis"
    if emoji_dir.exists():
        for e in data.get("emojis", []):
            file_path = emoji_dir / e["file"]
            if file_path.exists():
                async with aiofiles.open(file_path, "rb") as f:
                    img = await f.read()
                try:
                    await guild.create_custom_emoji(name=e["name"], image=img)
                except Exception as ex:
                    print("❌ فشل رفع الإيموجي:", ex)
                await asyncio.sleep(1)

    await ctx.reply(f"✅ تم استرجاع النسخة `{name}` بنجاح!")

# ====== تشغيل البوت ======
try:
    bot.run(token)
except Exception as e:
    print("❌ خطأ أثناء تسجيل الدخول:", e)
