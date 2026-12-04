import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile

from config import BOT_TOKEN, MAX_FILE_SIZE
from downloader import download_media
from utils.validators import is_supported_public_url
from media import has_audio_stream

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

BOT_TAG = "@Juklep24_bot"
SLOGAN = "✨ Скачивай легко — наслаждайся без границ!"
FILE_CAPTION = f"{BOT_TAG}\n{SLOGAN}"


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "Привет! Отправьте публичную ссылку на видео YouTube, Instagram или TikTok."
    )


@dp.message(F.text)
async def handle_url(message: Message):
    url = message.text.strip()
    if not is_supported_public_url(url):
        await message.answer(
            "Отправьте публичную ссылку YouTube, Instagram или TikTok."
        )
        return

    status = await message.answer("⏳ Подготовка загрузки…")
    workdir = Path(tempfile.mkdtemp(prefix="ultra_dl_"))
    loop = asyncio.get_running_loop()
    last_percent = {"value": -1}

    def report_progress(percent: float):
        value = int(percent)
        # Редактируем статус только при изменении на 5% — без спама в чат.
        if value >= 100 or value // 5 > last_percent["value"] // 5:
            last_percent["value"] = value
            text = "📥 Загрузка: 100%" if value >= 100 else f"📥 Загрузка: {value}%"
            asyncio.run_coroutine_threadsafe(status.edit_text(text), loop)

    try:
        video_path, audio_path = await asyncio.to_thread(
            download_media, url, workdir, report_progress
        )

        if not has_audio_stream(video_path):
            raise RuntimeError("В видео отсутствует аудиодорожка.")

        if (
            video_path.stat().st_size > MAX_FILE_SIZE
            or audio_path.stat().st_size > MAX_FILE_SIZE
        ):
            raise RuntimeError("Файл превышает допустимый размер Telegram.")

        await status.edit_text("📤 Отправляю видео…")
        await message.answer_document(
            FSInputFile(video_path, filename=f"{video_path.stem}.mp4"),
            caption=FILE_CAPTION,
        )

        await status.edit_text("🎵 Отправляю аудио…")
        await message.answer_document(
            FSInputFile(audio_path, filename=f"{audio_path.stem}.mp3"),
            caption=FILE_CAPTION,
        )

        await status.edit_text("✅ Готово!")
    except Exception as exc:
        logging.exception("Download failed")
        detail = str(exc).strip() or "Неизвестная ошибка"
        await status.edit_text(f"❌ Ошибка загрузки: {detail[:450]}")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не задан в переменных окружения.")
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
