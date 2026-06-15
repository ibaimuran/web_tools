"""日志工具 — Loguru 控制台输出"""
import sys
from loguru import logger

logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{module}</cyan> | {message}",
    level="INFO", enqueue=True,
)

log = logger
