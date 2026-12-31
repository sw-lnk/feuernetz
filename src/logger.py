import logging
import os
from logging.handlers import RotatingFileHandler

from src.settings import settings


def setup_logger(name):
    """
    Erstellen und einrichten eines Loggers mit entsrechendem Namen.
    """
    # Create a logger with the provided name
    logger = logging.getLogger(name)

    log_level = logging.DEBUG if settings.DEBUG else logging.INFO

    # Avoid adding duplicate handlers if the logger already exists
    if not logger.handlers:
        logger.setLevel(log_level)
        logger.propagate = False

        # Create formatter
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # Create console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(log_level)
        console_handler.setFormatter(formatter)

        # Create file handler (optional)
        os.makedirs("logging", exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join("logging", settings.LOG_FILE),
            maxBytes=1_000_000,
            backupCount=3,
            mode="a",
            encoding="utf-8",
        )
        file_handler.setLevel(log_level)
        file_handler.setFormatter(formatter)

        # Add handlers to the logger
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger
