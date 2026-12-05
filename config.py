import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    temp_dir: Path
    max_file_size_bytes: int
    max_concurrent: int
    public_base_url: str
    port: int

    @classmethod
    def from_env(cls) -> "Config":
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN environment variable is required")
        max_file_mb = int(os.getenv("MAX_FILE_MB", "49"))
        max_concurrent = int(os.getenv("MAX_CONCURRENT", "1"))
        port = int(os.getenv("PORT", "8080"))
        public_base_url = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        if not 1 <= max_file_mb <= 49:
            raise RuntimeError("MAX_FILE_MB must be between 1 and 49")
        if not 1 <= max_concurrent <= 5:
            raise RuntimeError("MAX_CONCURRENT must be between 1 and 5")
        if not 1 <= port <= 65535:
            raise RuntimeError("PORT must be between 1 and 65535")
        return cls(
            bot_token=token,
            temp_dir=Path(os.getenv("TEMP_DIR", "temp")),
            max_file_size_bytes=max_file_mb * 1024 * 1024,
            max_concurrent=max_concurrent,
            public_base_url=public_base_url,
            port=port,
        )
