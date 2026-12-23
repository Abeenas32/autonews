"""Send today's digest to Telegram.

Usage: python -m app.pipeline.run_digest [--force]
"""

import argparse
import asyncio
import logging
import sys

from app.core.config import get_settings
from app.core.db import get_engine, get_session_factory
from app.core.logging import setup_logging
from app.services.digest import send_digest
from app.services.telegram import open_telegram

logger = logging.getLogger(__name__)


async def main(force: bool) -> int:
    settings = get_settings()
    try:
        async with open_telegram(settings) as telegram:
            if telegram is None:
                logger.error("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID first")
                return 1
            sent = await send_digest(get_session_factory(), telegram, settings, force=force)
    finally:
        await get_engine().dispose()
    logger.info("Digest sent" if sent else "Today's digest was already sent")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="send even if already sent today")
    args = parser.parse_args()
    setup_logging()
    sys.exit(asyncio.run(main(args.force)))
