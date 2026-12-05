import asyncio
import logging
import shutil
import uuid
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, Message

from config import Config
from downloader import DownloadError, VideoDownloader
from media import MediaProcessingError, prepare_mp4_and_mp3
from utils.validators import URLValidationError, extract_and_validate_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

START_MESSAGE = (
    "Привет! 👋\n\n"
    "Я — ULTRA DOWNLOADER.\n\n"
    "Отправь ссылку на видео из YouTube, Instagram или TikTok.\n\n"
    "Я подготовлю для тебя:\n"
    "🎬 Видео в формате MP4\n"
    "🎵 Аудио в формате MP3\n\n"
    "Просто отправь ссылку!"
)
MEDIA_CAPTION = (
    "@Juklep24_bot\n\n"
    "✨ Скачивай легко — наслаждайся без границ!"
)


def cleanup_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


async def safe_edit(message: Message, text: str) -> None:
    try:
        await message.edit_text(text)
    except TelegramAPIError:
        pass


async def handle_video_link(
    message: Message, config: Config, downloader: VideoDownloader
) -> None:
    raw_text = message.text or message.caption or ""
    try:
        url, platform = extract_and_validate_url(raw_text)
    except URLValidationError as exc:
        await message.answer(exc.ru_message)
        return

    user_id = message.from_user.id if message.from_user else 0
    config.temp_dir.mkdir(parents=True, exist_ok=True)
    work_dir = config.temp_dir / f"user_{user_id}_{uuid.uuid4().hex[:10]}"
    work_dir.mkdir(parents=True, exist_ok=True)
    status = await message.answer("⏳ Скачивание началось…")

    async def progress(percent: int) -> None:
        await safe_edit(status, f"📥 Загрузка: {percent}%")

    try:
        downloaded = await downloader.download(
            url=url, platform=platform, user_dir=work_dir, on_progress=progress
        )
        await safe_edit(status, "⚙️ Обработка видео…")
        async def audio_stage() -> None:
            await safe_edit(status, "🎵 Подготовка MP3…")

        async with downloader.semaphore:
            prepared = await prepare_mp4_and_mp3(
                downloaded.video_path,
                work_dir,
                downloaded.title,
                on_audio_start=audio_stage,
            )

        files = [prepared.mp4_path]
        if prepared.mp3_path:
            files.append(prepared.mp3_path)
        if any(file.stat().st_size > config.max_file_size_bytes for file in files):
            limit = config.max_file_size_bytes // (1024 * 1024)
            await safe_edit(
                status,
                f"📦 Файл превышает лимит {limit} МБ. Попробуйте более короткое видео."
            )
            return

        caption = MEDIA_CAPTION
        if not prepared.has_audio:
            caption = "🔇 Видео без звука\n\n" + MEDIA_CAPTION

        try:
            await message.answer_video(
                video=FSInputFile(prepared.mp4_path),
                caption=caption,
                supports_streaming=True,
            )
            if prepared.mp3_path:
                await message.answer_audio(
                    audio=FSInputFile(prepared.mp3_path),
                    title=prepared.safe_title,
                    caption=MEDIA_CAPTION,
                )
        except TelegramAPIError as exc:
            logger.warning("Telegram upload error: %s", exc)
            await safe_edit(
                status,
                "📤 Не удалось отправить файл в Telegram. Проверьте размер файла и попробуйте позже."
            )
            return

        await safe_edit(status, "✅ Готово! Твои файлы ниже.")
    except (DownloadError, MediaProcessingError) as exc:
        await safe_edit(status, exc.ru_message)
    except Exception:
        logger.exception("Unexpected processing error")
        await safe_edit(status, "⚠️ Произошла непредвиденная ошибка. Попробуйте позже.")
    finally:
        cleanup_dir(work_dir)


async def main() -> None:
    config = Config.from_env()
    config.temp_dir.mkdir(parents=True, exist_ok=True)
    bot = Bot(token=config.bot_token)
    dp = Dispatcher()
    downloader = VideoDownloader(config)

    @dp.message(CommandStart())
    async def start_handler(message: Message) -> None:
        await message.answer(START_MESSAGE)

    @dp.message(F.text | F.caption)
    async def link_handler(message: Message) -> None:
        if message.text and message.text.startswith("/"):
            return
        await handle_video_link(message, config, downloader)

    logger.info("ULTRA DOWNLOADER starting")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
