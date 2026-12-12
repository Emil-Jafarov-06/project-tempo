"""Run the Planner + Validator against realistic scenarios with the real model.

Run from the ai-service folder (Ollama must be up):  python scripts/eval_planner.py
Each scenario starts from tests/fixtures/base_request.json and changes the message
(and optionally adds tasks or events). Prints one line per scenario and a summary.

Checks per scenario (in evals/planning.json):
- expect:    "plan" or "no_plan"
- day:       every created/moved block is on this date (YYYY-MM-DD)
- hours:     [from, to]: every created/moved block lies within these local hours
- count:     exactly this many operations; count_min: at least this many
- total_minutes: {"task_id", "minutes"}: blocks created for that task add up to at least this long
"""

import asyncio
import copy
import json
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.llm import OllamaClient  # noqa: E402
from app.pipeline import make_plan  # noqa: E402
from app.schemas import MessageRequest  # noqa: E402

TZ = "Asia/Baku"


# Checks the plan's content, not only plan vs no plan: a wrong plan (evening request placed at noon) must
# fail.
def check(scenario: dict, result) -> list[str]:
    outcome = "plan" if result.plan else "no_plan"
    if outcome != scenario["expect"]:
        return [f"expected {scenario['expect']}, got {outcome}"]
    if result.plan is None:
        return []
    problems = []
    ops = result.plan.operations
    timed = [op for op in ops if hasattr(op, "start")]
    if "count" in scenario and len(ops) != scenario["count"]:
        problems.append(f"expected {scenario['count']} operations, got {len(ops)}")
    if "count_min" in scenario and len(ops) < scenario["count_min"]:
        problems.append(f"expected at least {scenario['count_min']} operations, got {len(ops)}")
    if "total_minutes" in scenario:
        task_id, need = scenario["total_minutes"]["task_id"], scenario["total_minutes"]["minutes"]
        blocks = [op for op in timed if str(getattr(op, "task_id", "")) == task_id]
        got = sum((op.end - op.start).total_seconds() // 60 for op in blocks)
        if got < need:
            problems.append(f"the task got {got:.0f} min in total, needs {need}")
    for op in timed:
        start, end = op.start.astimezone(ZoneInfo(TZ)), op.end.astimezone(ZoneInfo(TZ))
        if "day" in scenario and start.date().isoformat() != scenario["day"]:
            problems.append(f"{op.op} on {start:%a %d %b}, expected {scenario['day']}")
        if "hours" in scenario:
            low, high = scenario["hours"]
            if start.hour < low or (end.hour, end.minute) > (high, 0):
                problems.append(
                    f"{op.op} at {start:%H:%M}-{end:%H:%M}, expected within {low:02d}-{high:02d}h"
                )
    return problems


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
        max_output_tokens=settings.llm_max_output_tokens,
    )

    passed, seconds = 0, []
    for scenario in scenarios:
        started = time.perf_counter()
        result = await make_plan(build_request(base, scenario), llm)
        took = time.perf_counter() - started
        seconds.append(took)

        problems = check(scenario, result)
        passed += not problems
        print(f"{'PASS' if not problems else 'FAIL'}  {took:5.1f}s  {scenario['name']}")
        for problem in problems:
            print(f"      ! {problem}")
        for rejection in result.rejections:
            print(f"      validator: {rejection}")
        print(f"      reply: {result.reply}")
        for op in result.plan.operations if result.plan else []:
            when = (
                f" {op.start.astimezone(ZoneInfo(TZ)):%a %d %b %H:%M}-{op.end.astimezone(ZoneInfo(TZ)):%H:%M}"
                if hasattr(op, "start")
                else ""
            )
            print(f"      - {op.op}{when}: {op.reason}")

    await llm.close()
    print(
        f"\n{passed}/{len(scenarios)} passed ({passed / len(scenarios):.0%}), "
        f"average {sum(seconds) / len(seconds):.1f}s, slowest {max(seconds):.1f}s"
    )


asyncio.run(main())
