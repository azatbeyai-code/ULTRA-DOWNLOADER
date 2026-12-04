import asyncio
import logging
import os
import shutil
import uuid

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, Message

import config
import downloader
import media
from utils.validators import detect_platform, extract_url

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ultra")

dp = Dispatcher()
sem = asyncio.Semaphore(config.MAX_CONCURRENT)
busy_users: set[int] = set()


def err(key: str) -> str:
    return config.ERRORS[key].format(mb=config.MAX_FILE_MB)


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(config.START_TEXT)


@dp.message(F.text)
async def handle(m: Message):
    url = extract_url(m.text)
    if not url:
        return await m.answer(err("invalid_url"))
    platform = detect_platform(url)
    if not platform:
        return await m.answer(err("unsupported"))
    uid = m.from_user.id
    if uid in busy_users:
        return await m.answer("⏳ Подожди, я ещё обрабатываю предыдущую ссылку.")
    busy_users.add(uid)
    workdir = os.path.join(config.DOWNLOAD_DIR, f"{uid}_{uuid.uuid4().hex[:8]}")
    os.makedirs(workdir, exist_ok=True)
    status = await m.answer("⏳ Скачивание началось…")
    try:
        async with sem:
            await process(m, status, url, platform, workdir)
    except downloader.DownloadFailed as e:
        await safe_edit(status, err(e.key))
    except media.FFmpegError:
        await safe_edit(status, err("ffmpeg"))
    except TooBig:
        await safe_edit(status, err("too_big"))
    except Exception:
        log.exception("unexpected")
        await safe_edit(status, err("send"))
    finally:
        busy_users.discard(uid)
        shutil.rmtree(workdir, ignore_errors=True)


class TooBig(Exception):
    pass


async def safe_edit(msg: Message, text: str):
    try:
        await msg.edit_text(text)
    except Exception:
        pass


async def process(m: Message, status: Message, url: str, platform: str, workdir: str):
    state = {"last": -1}

    def on_progress(p: int):
        # throttle: update every 10%
        if p // 10 > state["last"] // 10:
            state["last"] = p
            asyncio.create_task(safe_edit(status, f"📥 Загрузка: {p}%"))

    src = await downloader.download(url, workdir, platform, on_progress)
    await safe_edit(status, "⚙️ Обработка видео…")
    mp4 = os.path.join(workdir, "video.mp4")
    info = await media.ensure_mp4(src, mp4)

    if os.path.getsize(mp4) > config.MAX_FILE_BYTES:
        raise TooBig()

    mp3 = None
    if info["has_audio"]:
        await safe_edit(status, "🎵 Подготовка MP3…")
        mp3 = os.path.join(workdir, "audio.mp3")
        await media.extract_mp3(mp4, mp3)
        if os.path.getsize(mp3) > config.MAX_FILE_BYTES:
            mp3 = None

    await m.answer_video(
        FSInputFile(mp4), caption=config.CAPTION, supports_streaming=True,
        width=info["width"], height=info["height"], duration=info["duration"],
    )
    if mp3:
        await m.answer_audio(FSInputFile(mp3), caption=config.CAPTION)
    await safe_edit(status, "✅ Готово! Твои файлы ниже.")


async def main():
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN is not set (use Environment Variables)")
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
    bot = Bot(config.BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
