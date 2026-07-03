import sys

from loguru import logger


def setup_logging(debug: bool = False) -> None:
    """统一日志配置：控制台 + 文件双输出。

    生产思维要点：
    - 文件日志带轮转（rotation）和保留期（retention），防止日志把磁盘吃满；
    - 格式里带时间/级别/模块位置，排查问题时这些就是救命信息。
    """
    logger.remove()  # 移除 loguru 默认的 handler，完全自己接管
    level = "DEBUG" if debug else "INFO"

    logger.add(
        sys.stderr,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}:{function}:{line}</cyan> - {message}",
    )
    logger.add(
        "logs/app_{time:YYYY-MM-DD}.log",
        level=level,
        rotation="00:00",
        retention="14 days",
        encoding="utf-8",
    )
