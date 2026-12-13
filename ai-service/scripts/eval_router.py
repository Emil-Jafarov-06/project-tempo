"""Measure the Router with the real model on labelled messages.

Run from the ai-service folder (Ollama must be up):  python scripts/eval_router.py

For each message in evals/routing.json it checks:
- intents: every labelled intent must be predicted; the only extra allowed is "chitchat".
  "also_ok" lists other intent sets that are acceptable for genuinely ambiguous messages.
- event: if labelled, an event with that outcome must be found.
- facts: if labelled true/false, facts must / must not be extracted.
"""

import asyncio
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.context import build_router_context  # noqa: E402
from app.llm import OllamaClient  # noqa: E402
from app.router import route, to_result  # noqa: E402
from app.schemas import MessageRequest  # noqa: E402

# Intents that are acceptable extras: a polite "thanks" inside feedback is still feedback.
HARMLESS_EXTRAS = {"chitchat"}


def check(case: dict, result) -> list[str]:
    problems = []
    got = set(result.intents)
    options = [set(case["intents"])] + [set(o) for o in case.get("also_ok", [])]
    if not any(want <= got and got - want <= HARMLESS_EXTRAS for want in options):
        problems.append(f"intents {sorted(got)} != {sorted(options[0])}")
    if "event" in case and case["event"] not in {e.outcome for e in result.events}:
        problems.append(f"no '{case['event']}' event (got {[e.outcome for e in result.events]})")
    if case.get("facts") is True and not result.facts:
        problems.append("expected a fact, got none")
    if case.get("facts") is False and result.facts:
        problems.append(f"unexpected facts {[f.text for f in result.facts]}")
    return problems


async def main() -> None:
    settings = get_settings()
    base = json.loads((ROOT / "tests/fixtures/base_request.json").read_text(encoding="utf-8"))
    cases = json.loads((ROOT / "evals/routing.json").read_text(encoding="utf-8"))
    llm = OllamaClient(
        settings.ollama_url,
        settings.chat_model,
        settings.embed_model,
        timeout_seconds=settings.llm_timeout_seconds,
        context_tokens=settings.llm_context_tokens,
        max_output_tokens=settings.llm_max_output_tokens,
    )

    passed, seconds = 0, []
    for case in cases:
        data = copy.deepcopy(base)
        data["message"] = case["message"]
        req = MessageRequest.model_validate(data)
        ctx = build_router_context(req)

        started = time.perf_counter()
        result = to_result(await route(llm, ctx, req.message), ctx)
        seconds.append(time.perf_counter() - started)

        problems = check(case, result)
        passed += not problems
        print(f"{'PASS' if not problems else 'FAIL'}  {seconds[-1]:4.1f}s  {case['message']}")
        for p in problems:
            print(f"      {p}")
        for f in result.facts:
            print(f"      fact: {f.text} ({f.type}, {f.importance})")

    await llm.close()
    print(
        f"\n{passed}/{len(cases)} passed ({passed / len(cases):.0%}), "
        f"average {sum(seconds) / len(seconds):.1f}s, slowest {max(seconds):.1f}s"
    )


asyncio.run(main())
