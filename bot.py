import asyncio
import logging
import os
import shutil
import tempfile
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from dotenv import load_dotenv

from config import BOT_TOKEN, MAX_FILE_SIZE
from downloader import download_media
from utils.validators import is_supported_public_url
from media import has_audio_stream

load_dotenv()
logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer("Привет! Отправьте публичную ссылку на видео.")

@dp.message(F.text)
async def handle_url(message: Message):
    url = message.text.strip()
    if not is_supported_public_url(url):
        await message.answer("Ошибка загрузки: отправьте публичную ссылку YouTube, Instagram или TikTok.")
        return

    status = await message.answer("Ссылка получена\nСкачивание…")
    workdir = Path(tempfile.mkdtemp(prefix="ultra_dl_"))
    try:
        video_path, audio_path = await asyncio.to_thread(download_media, url, workdir, status)
        await status.edit_text("Отправка видео…")
        if not has_audio_stream(video_path):
            raise RuntimeError("Видеофайл не содержит аудиодорожку.")
        if video_path.stat().st_size > MAX_FILE_SIZE or audio_path.stat().st_size > MAX_FILE_SIZE:
            raise RuntimeError("Файл превышает допустимый размер Telegram.")
        await message.answer_document(FSInputFile(video_path), caption="Видео MP4")
        await status.edit_text("Отправка аудио…")
        await message.answer_document(FSInputFile(audio_path), caption="Аудио MP3")
        await status.edit_text("Готово!")
    except Exception:
        logging.exception("Download failed")
        await status.edit_text("Ошибка загрузки")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не задан в переменных окружения.")
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
