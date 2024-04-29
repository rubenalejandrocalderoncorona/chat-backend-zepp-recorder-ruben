import logging
from logging.handlers import RotatingFileHandler

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')


def create_logger(tag: str):
    handler = RotatingFileHandler(f"data/{tag}.log",
                                  maxBytes=1048576,
                                  backupCount=10)
    handler.setFormatter(formatter)

    logger = logging.getLogger(tag)
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)

    return logger
