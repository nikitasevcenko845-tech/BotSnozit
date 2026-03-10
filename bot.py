import asyncio
import os
import sqlite3
import time
from datetime import datetime
from telethon import TelegramClient, functions, types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import logging

# ========== НАСТРОЙКИ ==========
BOT_TOKEN = "8707732504:AAFo57Wgjd7d1Gap37Cht0951c69pkSkmPs"
API_ID = 33437140
API_HASH = "0bf22b651d26f3ce5de389c08161fab1"
ADMIN_ID = 5437842780  # Твой ID
SESSIONS_PATH = "/storage/emulated/0/BotSnos/session"
SUPPORT_LINK = "https://t.me/yswkm"
# ===============================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# База данных
conn = sqlite3.connect('users.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS users
                  (user_id INTEGER PRIMARY KEY, 
                   username TEXT,
                   subscription_end INTEGER,
                   frozen_count INTEGER DEFAULT 0)''')
conn.commit()

class Database:
    @staticmethod
    def check_sub(user_id):
        cursor.execute("SELECT subscription_end FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        return res and res[0] and res[0] > int(time.time())
    
    @staticmethod
    def set_sub(user_id, days):
        cursor.execute("UPDATE users SET subscription_end=? WHERE user_id=?", 
                      (int(time.time()) + days*86400, user_id))
        conn.commit()
    
    @staticmethod
    def add_user(user_id, username):
        cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
        conn.commit()
    
    @staticmethod
    def get_stats(user_id):
        cursor.execute("SELECT subscription_end, frozen_count FROM users WHERE user_id=?", (user_id,))
        return cursor.fetchone()
    
    @staticmethod
    def inc_frozen(user_id):
        cursor.execute("UPDATE users SET frozen_count = frozen_count + 1 WHERE user_id=?", (user_id,))
        conn.commit()

# Загрузка сессий
def load_sessions():
    sessions = []
    if os.path.exists(SESSIONS_PATH):
        for f in os.listdir(SESSIONS_PATH):
            if f.endswith('.session'):
                sessions.append(f.replace('.session', ''))
    print(f"Загружено сессий: {len(sessions)}")
    return sessions

SESSIONS = load_sessions()

# Функция заморозки
async def freeze_target(target, user_id, message):
    if not SESSIONS:
        await message.reply_text("❌ Нет сессий")
        return
    
    msg = await message.reply_text(f"❄️ Морожу @{target}\n0/{len(SESSIONS)}")
    success = 0
    
    for i, session in enumerate(SESSIONS):
        try:
            client = TelegramClient(os.path.join(SESSIONS_PATH, session), API_ID, API_HASH)
            await client.connect()
            
            if await client.is_user_authorized():
                try:
                    entity = await client.get_input_entity(target)
                    await client(functions.messages.ReportRequest(
                        peer=entity,
                        id=[],
                        reason=types.InputReportReasonSpam()
                    ))
                    success += 1
                except:
                    pass
            await client.disconnect()
            
            if (i+1) % 5 == 0:
                await msg.edit_text(f"❄️ Морожу @{target}\n{i+1}/{len(SESSIONS)}\n✅ {success}")
            await asyncio.sleep(1.5)
        except:
            continue
    
    await msg.edit_text(f"✅ Готово!\nЦель: @{target}\nУспешно: {success}/{len(SESSIONS)}")
    Database.inc_frozen(user_id)

# Команда старт
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    Database.add_user(user.id, user.username)
    
    keyboard = [
        [InlineKeyboardButton("❄️ Морозить", callback_data='freeze')],
        [InlineKeyboardButton("👤 Профиль", callback_data='profile')],
        [InlineKeyboardButton("📩 Поддержка", callback_data='support')]
    ]
    await update.message.reply_text(
        f"❄️ Выбери действие:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# Обработка кнопок
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == 'freeze':
        if not Database.check_sub(query.from_user.id) and query.from_user.id != ADMIN_ID:
            await query.edit_message_text("❌ Нет подписки\nОбратись к @yswkm")
            return
        context.user_data['waiting'] = True
        await query.edit_message_text("❄️ Введи юзернейм:")
    
    elif query.data == 'profile':
        stats = Database.get_stats(query.from_user.id)
        if stats:
            sub_end, frozen = stats
            sub = "✅ Есть" if sub_end and sub_end > int(time.time()) else "❌ Нет"
            await query.edit_message_text(
                f"👤 Профиль\n\n"
                f"Подписка: {sub}\n"
                f"Заморожено: {frozen}",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data='back')]])
            )
        else:
            await query.edit_message_text("❌ Ошибка")
    
    elif query.data == 'support':
        await query.edit_message_text(
            "📩 Поддержка:",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Написать", url=SUPPORT_LINK)]])
        )
    
    elif query.data == 'back':
        keyboard = [
            [InlineKeyboardButton("❄️ Морозить", callback_data='freeze')],
            [InlineKeyboardButton("👤 Профиль", callback_data='profile')],
            [InlineKeyboardButton("📩 Поддержка", callback_data='support')]
        ]
        await query.edit_message_text("❄️ Меню:", reply_markup=InlineKeyboardMarkup(keyboard))

# Ввод цели
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('waiting'):
        context.user_data['waiting'] = False
        target = update.message.text.strip().replace('@', '')
        if target:
            await freeze_target(target, update.effective_user.id, update.message)
        else:
            await update.message.reply_text("❌ Неверный юзернейм")

# Админ команда
async def give(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(context.args[0])
        days = int(context.args[1])
        Database.set_sub(uid, days)
        await update.message.reply_text(f"✅ Выдано {days} дней")
        try:
            await context.bot.send_message(uid, f"✅ Подписка выдана на {days} дней")
        except:
            pass
    except:
        await update.message.reply_text("❌ /give ID дни")

# Запуск
def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("give", give))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("Бот запущен...")
    app.run_polling()

if __name__ == '__main__':
    main()