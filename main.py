import os
import threading
import subprocess
import uuid
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from http.server import BaseHTTPRequestHandler, HTTPServer

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Не задана переменная BOT_TOKEN")

bot = telebot.TeleBot(BOT_TOKEN)

os.makedirs("temp", exist_ok=True)
pending_jobs = {}

MODE_LABELS = {
    "speedup_lq": "speedup + lq",
    "slowed_lq": "slowed + lq",
    "lq": "lq",
}

LQ_CHAIN = (
    "highpass=f=240,lowpass=f=3400,"
    "equalizer=f=1200:t=q:w=1.2:g=6,"
    "acompressor=threshold=-18dB:ratio=8:attack=5:release=60,"
    "volume=4dB"
)

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        pass

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

threading.Thread(target=run_health_server, daemon=True).start()

def extract_base_title(message) -> tuple[str, str | None]:
    """Возвращает (базовое_название, исполнитель)."""
    if message.audio:
        performer = message.audio.performer
        raw_title = message.audio.title
        if not raw_title and message.audio.file_name:
            raw_title = os.path.splitext(message.audio.file_name)[0]
        title = (raw_title or "audio").strip()
        return title, performer

    if message.document and message.document.file_name:
        title = os.path.splitext(message.document.file_name)[0].strip()
        return (title or "audio"), None

    return "voice", None


def extract_thumb_id(message) -> str | None:
    """Достаёт file_id обложки, если она есть у аудио."""
    if not message.audio:
        return None
    if message.audio.thumbnail:
        return message.audio.thumbnail.file_id
    if getattr(message.audio, "thumbs", None):
        return message.audio.thumbs[-1].file_id
    return None


def process_audio(
    input_path: str,
    output_path: str,
    mode: str = "lq",
    title: str = "",
    performer: str | None = None,
    cover_path: str | None = None,
):
    presets = {
        "speedup_lq": {
            "af": f"asetrate=44100*1.12,aresample=44100,{LQ_CHAIN}",
            "ar": "11025",
            "bitrate": "20k",
        },
        "slowed_lq": {
            "af": f"asetrate=44100*0.86,aresample=44100,{LQ_CHAIN}",
            "ar": "11025",
            "bitrate": "20k",
        },
        "lq": {
            "af": LQ_CHAIN,
            "ar": "11025",
            "bitrate": "20k",
        },
    }

    cfg = presets.get(mode, presets["lq"])
    has_cover = bool(cover_path and os.path.exists(cover_path))

    cmd = ["ffmpeg", "-y", "-i", input_path]
    if has_cover:
        cmd += ["-i", cover_path]

    cmd += [
        "-af",
        cfg["af"],
        "-ar",
        cfg["ar"],
        "-ac",
        "1",
        "-c:a",
        "libmp3lame",
        "-b:a",
        cfg["bitrate"],
    ]

    if has_cover:
        cmd += [
            "-map",
            "0:a:0",
            "-map",
            "1:v:0",
            "-c:v",
            "mjpeg",
            "-disposition:v:0",
            "attached_pic",
        ]
    else:
        cmd += ["-map", "0:a:0"]

    if title:
        cmd += ["-metadata", f"title={title}"]
    if performer:
        cmd += ["-metadata", f"artist={performer}"]

    cmd.append(output_path)

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def get_keyboard(job_id: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(
        InlineKeyboardButton("SpeedUp + LQ", callback_data=f"lq:speedup_lq:{job_id}"),
        InlineKeyboardButton("Slowed + LQ", callback_data=f"lq:slowed_lq:{job_id}"),
        InlineKeyboardButton("LQ", callback_data=f"lq:lq:{job_id}"),
    )
    return kb


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(message, "Кидай аудиофайл или голосовое — выбери режим: SpeedUp + LQ, Slowed + LQ или LQ.")


@bot.message_handler(content_types=["audio", "voice", "document"])
def handle_media(message):
    if message.audio:
        fid = message.audio.file_id
    elif message.voice:
        fid = message.voice.file_id
    elif message.document and message.document.mime_type and message.document.mime_type.startswith("audio/"):
        fid = message.document.file_id
    else:
        return

    base_title, performer = extract_base_title(message)
    thumb_id = extract_thumb_id(message)

    job_id = uuid.uuid4().hex[:8]
    pending_jobs[job_id] = {
        "file_id": fid,
        "title": base_title,
        "performer": performer,
        "thumb_id": thumb_id,
    }

    bot.reply_to(
        message,
        "Выбери режим обработки:",
        reply_markup=get_keyboard(job_id),
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("lq:"))
def handle_callback(call):
    _, mode, job_id = call.data.split(":", 2)
    job = pending_jobs.get(job_id)

    if not job:
        bot.answer_callback_query(call.id, "Файл устарел, кинь трек заново.", show_alert=True)
        return

    bot.answer_callback_query(call.id, "Обрабатываю...")

    label = MODE_LABELS.get(mode, mode)
    final_title = f"{job['title']}({label})"
    safe_filename = final_title.replace("/", "_").replace("\\", "_") + ".mp3"

    uid = str(uuid.uuid4())
    in_path = f"temp/{uid}_in"
    cover_path = f"temp/{uid}_cover.jpg"
    out_path = f"temp/{uid}_out.mp3"

    try:
        file_info = bot.get_file(job["file_id"])
        downloaded = bot.download_file(file_info.file_path)
        with open(in_path, "wb") as f:
            f.write(downloaded)

        actual_cover = None
        if job.get("thumb_id"):
            try:
                thumb_info = bot.get_file(job["thumb_id"])
                thumb_bytes = bot.download_file(thumb_info.file_path)
                with open(cover_path, "wb") as cf:
                    cf.write(thumb_bytes)
                actual_cover = cover_path
            except Exception:
                actual_cover = None

        process_audio(
            in_path,
            out_path,
            mode=mode,
            title=final_title,
            performer=job.get("performer"),
            cover_path=actual_cover,
        )

        with open(out_path, "rb") as audio_out:
            thumb_arg = open(actual_cover, "rb") if actual_cover else None
            try:
                bot.send_audio(
                    call.message.chat.id,
                    audio_out,
                    title=final_title,
                    performer=job.get("performer"),
                    thumbnail=thumb_arg,
                    caption=f"Готово ({label})",
                )
            finally:
                if thumb_arg:
                    thumb_arg.close()
    except Exception as e:
        bot.send_message(call.message.chat.id, f"Ошибка: {e}")
    finally:
        for p in (in_path, cover_path, out_path):
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    bot.infinity_polling()