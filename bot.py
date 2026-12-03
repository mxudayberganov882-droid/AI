import os
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64
import logging
from collections import defaultdict

import httpx
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    ContextTypes, filters,
)

logging.basicConfig(level=logging.INFO)

TG_TOKEN = "9123915523:AAFAVcgkHsEs2O8TgCmoSYhZUkX1ZiY5NR4"
GROQ_API_KEY = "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"

MODEL = "llama-3.3-70b-versatile"
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"
API_URL = "https://api.groq.com/openai/v1/chat/completions"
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


async def ask_ai(chat_id: int, content, saved_text: str, model: str) -> str:
    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT}]
        + history[chat_id]
        + [{"role": "user", "content": content}]
    )
    async with httpx.AsyncClient(timeout=120) as http:
        r = await http.post(
            API_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={"model": model, "messages": messages},
        )
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    answer = r.json()["choices"][0]["message"]["content"] or ""
    history[chat_id].append({"role": "user", "content": saved_text})
    history[chat_id].append({"role": "assistant", "content": answer})
    history[chat_id] = history[chat_id][-MAX_HISTORY:]
    return answer


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! Men AI botman.\n\n"
        "• Istalgan savol yozing\n"
        "• Rasm yuboring — tahlil qilaman\n"
        "• /reset — suhbatni tozalash"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    history[update.effective_chat.id].clear()
    await update.message.reply_text("Suhbat tozalandi.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    try:
        text = update.message.text
        answer = await ask_ai(chat_id, text, text, MODEL)
        await send_long(update, answer)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text(f"Xatolik: {type(e).__name__}: {str(e)[:400]}")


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
        answer = await ask_ai(chat_id, content, f"[rasm yuborildi] {caption}", VISION_MODEL)
        await send_long(update, answer)
    except Exception as e:
        logging.exception(e)
        await update.message.reply_text(f"Xatolik: {type(e).__name__}: {str(e)[:400]}")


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
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling()


if __name__ == "__main__":
    main()
