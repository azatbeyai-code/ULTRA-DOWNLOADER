import asyncio
import logging
from pathlib import Path
import shutil
import uuid

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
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

MEDIA_CAPTION = "@Juklep24_bot\n\n✨ Скачивай легко — наслаждайся без границ!"
FINAL_MESSAGE = "✅ Готово! Твои файлы ниже."


def cleanup_dir(path: Path) -> None:
    try:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    except Exception as exc:
        logger.warning("Vaqtinchalik papkani tozalashda xato (%s): %s", path, exc)


async def safe_edit_text(message: Message, text: str) -> None:
    try:
        if message.text != text:
            await message.edit_text(text)
    except TelegramAPIError:
        pass


async def handle_start(message: Message) -> None:
    await message.answer(START_MESSAGE)


async def handle_video_link(message: Message, config: Config, downloader: VideoDownloader) -> None:
    user_id = message.from_user.id if message.from_user else 0
    raw_text = message.text or message.caption or ""

    try:
        url, platform = extract_and_validate_url(raw_text)
    except URLValidationError as err:
        await message.answer(err.ru_message)
        return

    config.temp_dir.mkdir(parents=True, exist_ok=True)
    session_dir = config.temp_dir / f"u_{user_id}_{uuid.uuid4().hex[:10]}"
    session_dir.mkdir(parents=True, exist_ok=True)

    status_msg = await message.answer("⏳ Скачивание началось…")

    async def on_download_progress(pct: int) -> None:
        await safe_edit_text(status_msg, f"📥 Загрузка: {pct}%")

    try:
        downloaded = await downloader.download(
            url=url,
            platform=platform,
            user_dir=session_dir,
            on_progress=on_download_progress,
        )

        await safe_edit_text(status_msg, "⚙️ Обработка видео…")
        prepared = await prepare_mp4_and_mp3(
            source_path=downloaded.video_path,
            work_dir=session_dir,
            raw_title=downloaded.title,
        )

        await safe_edit_text(status_msg, "🎵 Подготовка MP3…")

        mp4_size = prepared.mp4_path.stat().st_size
        mp3_size = prepared.mp3_path.stat().st_size
        if mp4_size > config.max_file_size_bytes or mp3_size > config.max_file_size_bytes:
            limit_mb = config.max_file_size_bytes // (1024 * 1024)
            await safe_edit_text(
                status_msg,
                f"📦 Файл слишком большой (лимит Telegram бота: {limit_mb} МБ). Попробуйте более короткое видео.",
            )
            return

        mp4_caption = MEDIA_CAPTION
        if not prepared.has_audio:
            mp4_caption = f"🔇 Без звука\n\n{MEDIA_CAPTION}"

        try:
            await message.answer_video(
                video=FSInputFile(prepared.mp4_path),
                caption=mp4_caption,
                supports_streaming=True,
            )
            await message.answer_audio(
                audio=FSInputFile(prepared.mp3_path),
                title=prepared.safe_title,
                caption=MEDIA_CAPTION,
            )
        except TelegramAPIError as tg_err:
            logger.error("Telegram fayl yuborish xatosi: %s", tg_err)
            await safe_edit_text(
                status_msg,
                "📤 Не удалось отправить файлы в Telegram. Возможно, размер превышает лимит или произошёл сбой сети.",
            )
            return

        await safe_edit_text(status_msg, FINAL_MESSAGE)

    except DownloadError as dl_err:
        await safe_edit_text(status_msg, dl_err.ru_message)
    except MediaProcessingError as mp_err:
        await safe_edit_text(status_msg, mp_err.ru_message)
    except Exception as exc:
        logger.exception("Kutilmagan xato (user_id=%s): %s", user_id, exc)
        await safe_edit_text(
            status_msg,
            "⚠️ Произошла непредвиденная ошибка при обработке запроса. Попробуйте позже.",
        )
    finally:
        cleanup_dir(session_dir)


async def main() -> None:
    config = Config.from_env()
    config.temp_dir.mkdir(parents=True, exist_ok=True)

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    downloader = VideoDownloader(config=config)

    dp.message.register(handle_start, CommandStart())
    dp.message.register(
        lambda msg: handle_video_link(msg, config, downloader),
        F.text | F.caption,
    )

    logger.info("ULTRA DOWNLOADER (@Juklep24_bot) ishga tushmoqda...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
