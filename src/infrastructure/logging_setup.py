"""Настройка логирования: консоль + файл с ротацией."""
import logging
import logging.handlers
import sys
from pathlib import Path

LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "bot.log"

# 10 MB на файл, храним 5 последних
MAX_BYTES = 10 * 1024 * 1024
BACKUP_COUNT = 5

CONSOLE_FORMAT = "%(asctime)s | %(name)s | %(levelname)s | %(message)s"
FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(level: int = logging.INFO) -> None:
    """Настраивает root logger: console + rotating file."""
    root = logging.getLogger()
    root.setLevel(level)

    # Убираем дубли, если setup_logging вызвали дважды
    for h in list(root.handlers):
        root.removeHandler(h)

    # Консоль
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    root.addHandler(console)

    # Файл с ротацией
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(FILE_FORMAT))
    root.addHandler(file_handler)

    logging.getLogger(__name__).info(
        "Логирование настроено: консоль + %s (ротация при %d MB)",
        LOG_FILE, MAX_BYTES // (1024 * 1024),
    )
