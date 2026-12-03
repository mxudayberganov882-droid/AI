import os
import io
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64
import logging
from collections import defaultdict

from openai import AsyncOpenAI
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    ContextTypes, filters,
)

logging.basicConfig(level=logging.INFO)

TG_TOKEN = "9123915523:AAFAVcgkHsEs2O8TgCmoSYhZUkX1ZiY5NR4"
OPENAI_API_KEY = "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"
client = AsyncOpenAI(api_key=OPENAI_API_KEY)

MODEL = os.getenv("MODEL", "gpt-4o")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gpt-image-1")
STT_MODEL = os.getenv("STT_MODEL", "whisper-1")
MAX_HISTORY = 20

SYSTEM_PROMPT = (
    "Sen aqlli va foydali yordamchisan. Foydalanuvchi qaysi tilda yozsa, "
    "o'sha tilda javob ber. Kod, tarjima, matn yozish, tahlil, "
    "o'qitish va boshqa hamma narsada yordam ber."
)

history = defaultdict(list)


async def send_long(update: Update, text: str):
    for i in range(0, len(text), 4000):
        await update.message.reply_text(text[i:i + 4000])


async def ask_ai(chat_id: int, content) -> str:
    history[chat_id].append({"role": "user", "content": content})
    history[chat_id] = history[chat_id][-MAX_HISTORY:]
    resp = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + history[chat_id],
    )
    answer = resp.choices[0].message.content or ""
    history[chat_id].append({"role": "assistant", "content": answer})
    return answer


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! Men AI botman.\n\n"
        "• Istalgan savol yozing\n"
        "• Rasm yuboring — tahlil qilaman\n"
        "• Ovozli xabar yuboring — tushunaman\n"
        "• /img <tavsif> — rasm yarataman\n"
        "• /reset — suhbatni tozalash"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    history[update.effective_chat.id].clear()
    await update.message.reply_text("Suhbat tozalandi.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    try:
        answer = await ask_ai(chat_id, update.message.text)
        await send_long(update, answer)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text("Xatolik yuz berdi, qayta urinib ko'ring.")


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    try:
        file = await update.message.photo[-1].get_file()
        data = bytes(await file.download_as_bytearray())
        b64 = base64.b64encode(data).decode()
        caption = update.message.caption or "Bu rasmda nima bor? Batafsil tushuntir."
        content = [
            {"type": "text", "text": caption},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]
        answer = await ask_ai(chat_id, content)
        await send_long(update, answer)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text("Rasmni tahlil qilib bo'lmadi.")


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    try:
        file = await update.message.voice.get_file()
        data = bytes(await file.download_as_bytearray())
        buf = io.BytesIO(data)
        buf.name = "voice.ogg"
        tr = await client.audio.transcriptions.create(model=STT_MODEL, file=buf)
        await update.message.reply_text(f"🎤 {tr.text}")
        answer = await ask_ai(chat_id, tr.text)
        await send_long(update, answer)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text("Ovozni tushunib bo'lmadi.")


async def img(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prompt = " ".join(context.args)
    if not prompt:
        await update.message.reply_text("Misol: /img tog'lar ustida quyosh botishi")
        return
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_PHOTO)
    try:
        r = await client.images.generate(model=IMAGE_MODEL, prompt=prompt)
        pic = base64.b64decode(r.data[0].b64_json)
        await update.message.reply_photo(io.BytesIO(pic))
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text("Rasm yaratib bo'lmadi.")


class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, *args):
        pass


def run_web():
    port = int(os.getenv("PORT", "10000"))
    HTTPServer(("0.0.0.0", port), Ping).serve_forever()


def main():
    threading.Thread(target=run_web, daemon=True).start()
    asyncio.set_event_loop(asyncio.new_event_loop())
    app = ApplicationBuilder().token(TG_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("img", img))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.VOICE, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling()


if __name__ == "__main__":
    main()
