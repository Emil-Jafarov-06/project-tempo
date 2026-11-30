"""Run the Planner + Validator against realistic scenarios with the real model.

Run from the ai-service folder (Ollama must be up):  python scripts/eval_planner.py
Each scenario starts from tests/fixtures/base_request.json and changes the message
(and optionally adds tasks or events). Prints one line per scenario and a summary.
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
from app.llm import OllamaClient  # noqa: E402
from app.pipeline import make_plan  # noqa: E402
from app.schemas import MessageRequest  # noqa: E402


def build_request(base: dict, scenario: dict) -> MessageRequest:
    data = copy.deepcopy(base)
    data["message"] = scenario["message"]
    data["tasks"] += scenario.get("add_tasks", [])
    data["calendar"]["events"] += scenario.get("add_events", [])
    return MessageRequest.model_validate(data)


async def main() -> None:
    settings = get_settings()
    base = json.loads((ROOT / "tests/fixtures/base_request.json").read_text(encoding="utf-8"))
    scenarios = json.loads((ROOT / "evals/planning.json").read_text(encoding="utf-8"))
    llm = OllamaClient(
        settings.ollama_url,
        settings.chat_model,
        settings.embed_model,
        timeout_seconds=settings.llm_timeout_seconds,
        context_tokens=settings.llm_context_tokens,
    )

    passed, seconds = 0, []
    for scenario in scenarios:
        started = time.perf_counter()
        result = await make_plan(build_request(base, scenario), llm)
        took = time.perf_counter() - started
        seconds.append(took)

        outcome = "plan" if result.plan else "no_plan"
        ok = outcome == scenario["expect"]
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  {scenario['name']}  (got {outcome})")
        print(f"      reply: {result.reply}")
        for op in result.plan.operations if result.plan else []:
            when = f" {op.start:%a %H:%M}-{op.end:%H:%M}" if hasattr(op, "start") else ""
            print(f"      - {op.op}{when}: {op.reason}")

    await llm.close()
    print(
        f"\n{passed}/{len(scenarios)} passed ({passed / len(scenarios):.0%}), "
        f"average {sum(seconds) / len(seconds):.1f}s, slowest {max(seconds):.1f}s"
    )


asyncio.run(main())
