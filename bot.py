"""Minimal Telegram Chat Automation (Business API) demo bot.

Saves incoming text messages from connected private chats in SQLite and sends
copies when a message is edited or deleted. For a full hosted version with
media, one-time photos, AES-256-GCM encryption, and per-contact topics, see
@dialog_memory_bot (https://dialog-memory.ru/).
"""
import asyncio
import os
import sqlite3

from aiogram import Bot, Dispatcher
from aiogram.types import BusinessMessagesDeleted, Message

BOT_TOKEN = os.environ["BOT_TOKEN"]
DB_PATH = os.environ.get("DB_PATH", "messages.db")

db = sqlite3.connect(DB_PATH)
db.execute(
    """
    CREATE TABLE IF NOT EXISTS messages (
        conn_id TEXT,
        chat_id INTEGER,
        message_id INTEGER,
        sender TEXT,
        text TEXT,
        PRIMARY KEY (conn_id, chat_id, message_id)
    )
    """
)
db.commit()

bot = Bot(BOT_TOKEN)
dp = Dispatcher()


async def owner_chat_id(conn_id: str) -> int:
    conn = await bot.get_business_connection(conn_id)
    return conn.user_chat_id


@dp.business_message()
async def on_business_message(m: Message):
    if not m.text or not m.business_connection_id:
        return
    sender = m.from_user.full_name if m.from_user else "Unknown"
    db.execute(
        "INSERT OR REPLACE INTO messages VALUES (?, ?, ?, ?, ?)",
        (m.business_connection_id, m.chat.id, m.message_id, sender, m.text),
    )
    db.commit()


@dp.edited_business_message()
async def on_edited_business_message(m: Message):
    if not m.text or not m.business_connection_id:
        return
    row = db.execute(
        "SELECT sender, text FROM messages WHERE conn_id=? AND chat_id=? AND message_id=?",
        (m.business_connection_id, m.chat.id, m.message_id),
    ).fetchone()
    sender = m.from_user.full_name if m.from_user else "Unknown"
    db.execute(
        "INSERT OR REPLACE INTO messages VALUES (?, ?, ?, ?, ?)",
        (m.business_connection_id, m.chat.id, m.message_id, sender, m.text),
    )
    db.commit()
    if row and row[1] != m.text:
        target = await owner_chat_id(m.business_connection_id)
        await bot.send_message(target, f"Изменено ({row[0]}):\nБыло: {row[1]}\nСтало: {m.text}")


@dp.deleted_business_messages()
async def on_deleted_business_messages(event: BusinessMessagesDeleted):
    conn_id, chat_id = event.business_connection_id, event.chat.id
    marks = ",".join("?" for _ in event.message_ids)
    rows = db.execute(
        f"SELECT sender, text FROM messages WHERE conn_id=? AND chat_id=? AND message_id IN ({marks})",
        (conn_id, chat_id, *event.message_ids),
    ).fetchall()
    if not rows:
        return
    target = await owner_chat_id(conn_id)
    for sender, text in rows:
        await bot.send_message(target, f"Удалено ({sender}):\n{text}")
    db.execute(
        f"DELETE FROM messages WHERE conn_id=? AND chat_id=? AND message_id IN ({marks})",
        (conn_id, chat_id, *event.message_ids),
    )
    db.commit()


async def main():
    await dp.start_polling(
        bot,
        allowed_updates=[
            "business_connection",
            "business_message",
            "edited_business_message",
            "deleted_business_messages",
        ],
    )


if __name__ == "__main__":
    asyncio.run(main())
