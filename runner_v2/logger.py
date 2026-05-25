# -*- coding: utf-8 -*-
import logging
from pathlib import Path

from .log_util import log_exception_module

from .log_util import log_exception_module


def build_logger(root: Path, truncate: bool = False) -> logging.Logger:
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("runner_v2")
    logger.setLevel(logging.INFO)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception as exc:
            log_exception_module("[V2_LOG] handler.close", exc, key="log_hdl_close")
    fmt = logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(log_dir / "runner_v2.log", mode="w" if truncate else "a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger
