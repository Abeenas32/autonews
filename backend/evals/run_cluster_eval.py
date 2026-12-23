"""Finds the similarity threshold that separates duplicate from different stories.

Uses embedding quota for remote providers. The pairs were written by hand for this eval.

Usage: python -m evals.run_cluster_eval [--provider nvidia|gemini|local]
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.services.embeddings.factory import open_embedder
from evals.run_summary_eval import CollectCalls

PAIRS = Path(__file__).with_name("duplicate_pairs.json")


class Pair(BaseModel):
    a: str
    b: str
    same: bool


def measure(scored: list[tuple[Pair, float]], threshold: float) -> tuple[float, float]:
    """Precision and recall of calling every pair at or above the threshold a duplicate."""
    found = [pair.same for pair, similarity in scored if similarity >= threshold]
    total = sum(pair.same for pair, _ in scored)
    return (sum(found) / len(found) if found else 1.0), sum(found) / total


def load_pairs(path: Path) -> list[Pair]:
    return [Pair.model_validate(raw) for raw in json.loads(path.read_text(encoding="utf-8"))]


async def report(path: Path, settings: Settings, configured: float, label: str) -> int:
    """Precision and recall per threshold for the labelled pairs in `path`.

    `label` names what a positive pair is, e.g. "the same event".
    """
    pairs = load_pairs(path)
    async with open_embedder(settings, CollectCalls()) as embedder:
        vectors = await embedder.documents([text for pair in pairs for text in (pair.a, pair.b)])
        print(f"{embedder.model}, {len(pairs)} pairs")
    similarities = [
        sum(x * y for x, y in zip(a, b, strict=True))
        for a, b in zip(vectors[::2], vectors[1::2], strict=True)
    ]
    scored = list(zip(pairs, similarities, strict=True))

    print("threshold  precision  recall")
    for step in range(50, 96, 2):
        precision, recall = measure(scored, step / 100)
        print(f"     {step / 100:.2f}       {precision:.2f}    {recall:.2f}")

    print(f"\nMost similar pairs that are not {label}:")
    different = sorted((s, p.a + " / " + p.b) for p, s in scored if not p.same)
    for similarity, text in different[-5:][::-1]:
        print(f"  {similarity:.3f}  {' '.join(text.split())[:150]}")
    print(f"Least similar pairs that are {label}:")
    same = sorted((s, p.a + " / " + p.b) for p, s in scored if p.same)
    for similarity, text in same[:5]:
        print(f"  {similarity:.3f}  {' '.join(text.split())[:150]}")
    print(f"\nConfigured threshold: {configured}")
    return 0


async def main(settings: Settings) -> int:
    return await report(PAIRS, settings, settings.story_threshold, "the same event")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["nvidia", "gemini", "local"])
    args = parser.parse_args()
    chosen = get_settings()
    if args.provider:
        chosen = chosen.model_copy(update={"embedding_provider": args.provider})
    sys.exit(asyncio.run(main(chosen)))
