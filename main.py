import telebot
from telebot import types
import sqlite3
import datetime
import threading
import time
from flask import Flask # اضافه شده برای سرور رایگان

# ----------------- تنظیمات اولیه -----------------
# ⚠️ حتماً توکن جدید و امن خود را اینجا بگذارید
BOT_TOKEN = "7360521318:AAHPBTVFxRDLqCh5zm2RAS07YS3BCVCFNLc"
bot = telebot.TeleBot(BOT_TOKEN)

CHANNELS = ['@TheLastCornerForMe', '@SUTbooks', '@SUTbookChannel']

# ساخت سایت صوری برای زنده نگه داشتن ربات در سرور رایگان
app = Flask('')

@app.route('/')
def home():
    return "Bot is alive!"

def run_flask():
    app.run(host='0.0.0.0', port=8080)

# اتصال به دیتابیس
def init_db():
    conn = sqlite3.connect('letters.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            last_activity TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS letters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER,
            receiver_id TEXT,
            letter_text TEXT,
            delay_months INTEGER,
            is_sent INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

init_db()

def check_membership(user_id):
    for channel in CHANNELS:
        try:
            member = bot.get_chat_member(channel, user_id)
            if member.status in ['left', 'kicked']:
                return False
        except Exception:
            return False
    return True

def update_activity(user_id):
    conn = sqlite3.connect('letters.db')
    cursor = conn.cursor()
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute('INSERT OR REPLACE INTO users (user_id, last_activity) VALUES (?, ?)', (user_id, now))
    conn.commit()
    conn.close()

# ----------------- هندلرهای ربات -----------------

@bot.message_handler(commands=['start'])
def start_command(message):
    user_id = message.from_user.id
    update_activity(user_id)
    
    if not check_membership(user_id):
        markup = types.InlineKeyboardMarkup()
        for i, ch in enumerate(CHANNELS, 1):
            link = f"https://t.me/{ch.replace('@', '')}"
            markup.add(types.InlineKeyboardButton(text=f"عضویت در کانال {i}", url=link))
        
        markup.add(types.InlineKeyboardButton(text="عضو شدم! تایید بررسی", callback_data="check_join"))
        bot.send_message(user_id, "سلام! برای استفاده از ربات «به تو نامه می‌نویسم»، ابتدا باید در ۳ کانال زیر عضو شوی:", reply_markup=markup)
    else:
        show_main_menu(user_id)

@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def check_join_callback(call):
    user_id = call.from_user.id
    if check_membership(user_id):
        bot.answer_callback_query(call.id, "عضویت شما تایید شد! 🎉")
        show_main_menu(user_id)
    else:
        bot.answer_callback_query(call.id, "شما هنوز در تمام کانال‌ها عضو نشده‌اید! ❌", show_alert=True)

def show_main_menu(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("✍️ نوشتن نامه جدید", "🌱 اعلام زنده بودن (تایمر صفر شود)")
    bot.send_message(user_id, "به ربات «به تو نامه می‌نویسم» خوش آمدی. چه کاری می‌خواهی انجام دهی؟", reply_markup=markup)

@bot.message_handler(func=lambda message: True)
def handle_menu(message):
    user_id = message.from_user.id
    update_activity(user_id)
    
    if not check_membership(user_id):
        bot.send_message(user_id, "لطفاً ابتدا با دستور /start عضویت خود را فعال کنید.")
        return

    if message.text == "🌱 اعلام زنده بودن (تایمر صفر شود)":
        bot.send_message(user_id, "فعالیت شما ثبت شد و تایمر نامه‌های شما بازنشانی (صفر) گردید! 👍")
    elif message.text == "✍️ نوشتن نامه جدید":
        msg = bot.send_message(user_id, "لطفاً آیدی عددی یا یوزرنیم فرد گیرنده (فرد B) را ارسال کنید:")
        bot.register_next_step_handler(msg, get_receiver)

def get_receiver(message):
    receiver = message.text
    msg = bot.send_message(message.from_user.id, "حالا متن نامه خود را بنویسید:")
    bot.register_next_step_handler(msg, get_letter_text, receiver)

def get_letter_text(message, receiver):
    letter_text = message.text
    msg = bot.send_message(message.from_user.id, "بعد از چند ماه آفلاین بودن نامه ارسال شود؟ (مثلاً: 8)")
    bot.register_next_step_handler(msg, save_letter, receiver, letter_text)

def save_letter(message, receiver, letter_text):
    try:
        months = int(message.text)
        sender_id = message.from_user.id
        
        conn = sqlite3.connect('letters.db')
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO letters (sender_id, receiver_id, letter_text, delay_months) 
            VALUES (?, ?, ?, ?)
        ''', (sender_id, receiver, letter_text, months))
        conn.commit()
        conn.close()
        
        bot.send_message(sender_id, f"✅ نامه شما ثبت شد.\nاگر به مدت {months} ماه به این ربات سر نزنید، این نامه برای {receiver} ارسال خواهد شد.")
    except ValueError:
        bot.send_message(message.from_user.id, "❌ خطا! لطفاً فقط عدد وارد کنید.")

# ----------------- بررسی خودکار نامه‌ها -----------------
def check_and_send_letters():
    while True:
        try:
            conn = sqlite3.connect('letters.db')
            cursor = conn.cursor()
            cursor.execute('SELECT id, sender_id, receiver_id, letter_text, delay_months FROM letters WHERE is_sent = 0')
            letters = cursor.fetchall()
            
            for letter in letters:
                l_id, sender_id, receiver_id, text, delay_months = letter
                cursor.execute('SELECT last_activity FROM users WHERE user_id = ?', (sender_id,))
                res = cursor.fetchone()
                
                if res:
                    last_act_str = res[0]
                    last_activity = datetime.datetime.strptime(last_act_str, '%Y-%m-%d %H:%M:%S')
                    check_date = last_activity + datetime.timedelta(days=delay_months * 30)
                    
                    if datetime.datetime.now() > check_date:
                        try:
                            message_to_send = f"✉️ شما یک نامه از طرف کاربر {sender_id} دارید:\n\n{text}"
                            bot.send_message(receiver_id, message_to_send)
                            cursor.execute('UPDATE letters SET is_sent = 1 WHERE id = ?', (l_id,))
                            conn.commit()
                        except Exception as e:
                            print(f"Error sending: {e}")
            conn.close()
        except Exception as e:
            print(f"Database error: {e}")
        time.sleep(3600)

# راه‌اندازی تردها
threading.Thread(target=check_and_send_letters, daemon=True).start()
threading.Thread(target=run_flask, daemon=True).start() # اجرای سایت صوری

print("Bot is running...")
bot.infinity_polling()
