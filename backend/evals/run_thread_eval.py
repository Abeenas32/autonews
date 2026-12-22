"""Finds the similarity threshold that separates chapters of one saga from unrelated news.

Each positive pair is two different events of one developing story (a firing, then the
return); negatives share a topic but not the saga. Only the embedding part of the
thread rule is measured here: shared tags come on top in the pipeline.

Uses embedding quota for remote providers.

Usage: python -m evals.run_thread_eval [--provider nvidia|gemini|local]
"""

import argparse
import asyncio
import sys
from pathlib import Path

from app.core.config import Settings, get_settings
from evals.run_cluster_eval import report

PAIRS = Path(__file__).with_name("thread_pairs.json")


async def main(settings: Settings) -> int:
    return await report(PAIRS, settings, settings.thread_threshold, "one saga")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["nvidia", "gemini", "local"])
    args = parser.parse_args()
    chosen = get_settings()
    if args.provider:
        chosen = chosen.model_copy(update={"embedding_provider": args.provider})
    sys.exit(asyncio.run(main(chosen)))
