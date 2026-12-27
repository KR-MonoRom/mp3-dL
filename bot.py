import os
import glob
import threading
from urllib.parse import urlparse, parse_qs
from http.server import HTTPServer, BaseHTTPRequestHandler
import telebot
import yt_dlp

# Dummy web server for Render
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive")

def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()

threading.Thread(target=start_web_server, daemon=True).start()

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = telebot.TeleBot(BOT_TOKEN)

def clean_url(url):
    # Strip radio/playlist parameters from YouTube links
    parsed = urlparse(url)
    if "youtube.com" in parsed.netloc and parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v")
        if video_id:
            return f"https://www.youtube.com/watch?v={video_id[0]}"
    return url

@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "Send me a YouTube or TikTok link, and I will send back the MP3.")

@bot.message_handler(func=lambda message: True)
def handle_url(message):
    raw_url = message.text.strip()
    if not ("youtube.com" in raw_url or "youtu.be" in raw_url or "tiktok.com" in raw_url):
        bot.reply_to(message, "Please send a valid YouTube or TikTok link.")
        return

    url = clean_url(raw_url)
    status_msg = bot.reply_to(message, "Downloading and converting to MP3...")
    output_template = f"audio_{message.chat.id}_%(id)s.%(ext)s"

    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': output_template,
        'noplaylist': True,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'ios', 'web'],
            }
        },
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }

    # Automatically use cookies.txt if you add it to Render Secret Files
    if os.path.exists("/etc/secrets/cookies.txt"):
        ydl_opts['cookiefile'] = "/etc/secrets/cookies.txt"
    elif os.path.exists("cookies.txt"):
        ydl_opts['cookiefile'] = "cookies.txt"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        downloaded_files = glob.glob(f"audio_{message.chat.id}_*.mp3")
        if downloaded_files:
            mp3_file = downloaded_files[0]
            with open(mp3_file, 'rb') as audio:
                bot.send_audio(message.chat.id, audio)
            os.remove(mp3_file)
            bot.delete_message(message.chat.id, status_msg.message_id)
        else:
            bot.edit_message_text("Failed to convert audio.", message.chat.id, status_msg.message_id)

    except Exception as e:
        bot.edit_message_text(f"Error: {str(e)[:200]}", message.chat.id, status_msg.message_id)
        for f in glob.glob(f"audio_{message.chat.id}_*"):
            os.remove(f)

if __name__ == "__main__":
    print("Bot is running...")
    bot.infinity_polling()
