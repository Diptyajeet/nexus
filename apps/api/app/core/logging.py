import logging

from app.core.config import get_settings


def setup_logging() -> None:
    """Log ids, timings and errors only. Never pass document text or prompts to a logger."""
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
