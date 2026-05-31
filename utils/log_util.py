"""
日志工具 — 每次运行独立日志文件，按天归档清理
"""
import sys
import os
from datetime import datetime
from loguru import logger

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_PATH = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_PATH, exist_ok=True)

# 每次运行生成独立日志文件，精确到秒
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
LOG_FILE = os.path.join(LOG_PATH, f"run_{RUN_ID}.log")

logger.remove()

CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{module}</cyan> | "
    "{message}"
)
FILE_FORMAT = "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {module} | {message}"

logger.add(sys.stdout, format=CONSOLE_FORMAT, level="INFO", enqueue=True)
logger.add(
    LOG_FILE, format=FILE_FORMAT, level="DEBUG",
    retention="7 days", enqueue=True, encoding="utf-8",
)

log = logger
