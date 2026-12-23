"""Deterministic SQL/Python Analyzer computing AnalyzerSummary & Insights (FR-07..09, 12, 15)."""

from collections import defaultdict
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.chat.models import AnalyzerReport, TaskOutcomeLog
from apps.planner.models import CalendarEvent

MIN_AI_SAMPLE_SIZE = 20
SLOT_THRESHOLD_DELTA = 0.15
OFTEN_MISSED_THRESHOLD = 0.40


def _user_zone(user) -> ZoneInfo:
    profile = UserProfile.objects.filter(user=user).first()
    try:
        return ZoneInfo(profile.timezone if profile else "UTC")
    except Exception:
        return ZoneInfo("UTC")


def _hour_window(hour: int) -> str:
    bucket = (hour // 3) * 3
    end = bucket + 3
    return f"{bucket:02d}-{end:02d}"


def _weekday_group(d: date) -> str:
    return "mon-fri" if d.weekday() < 5 else "sat-sun"


def _compute_streaks(done_dates: set[date], today: date) -> tuple[int, int]:
    if not done_dates:
        return 0, 0

    sorted_dates = sorted(done_dates)
    best = 1
    run = 1
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i] - sorted_dates[i - 1]).days == 1:
            run += 1
            best = max(best, run)
        else:
            run = 1

    # Current streak counts backwards from today (or yesterday if nothing logged yet today)
    anchor = today if today in done_dates else (today - timedelta(days=1))
    current = 0
    cursor = anchor
    while cursor in done_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, best


def compute_user_insights(user) -> dict:
    """Compute both the strict AI `analyzer_summary` and full Insights Dashboard payload."""
    tz = _user_zone(user)
    today = timezone.now().astimezone(tz).date()

    logs = list(
        TaskOutcomeLog.objects.filter(user=user)
        .select_related("task")
        .order_by("-date", "-created_at")
    )
    sample_size = len(logs)

    counts = {"done": 0, "missed": 0, "partial": 0, "rescheduled": 0}
    done_dates: set[date] = set()
    slot_stats: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"done": 0, "total": 0}
    )
    cat_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"done": 0, "missed": 0, "partial": 0, "rescheduled": 0, "total": 0}
    )
    cat_ratios: dict[str, list[float]] = defaultdict(list)

    for entry in logs:
        outcome = entry.outcome
        if outcome in counts:
            counts[outcome] += 1
        if outcome == TaskOutcomeLog.Outcome.DONE:
            done_dates.add(entry.date)

        category = (entry.category or "General").strip() or "General"
        cat_stats[category]["total"] += 1
        if outcome in cat_stats[category]:
            cat_stats[category][outcome] += 1

        # Duration factor (actual / estimated)
        est = entry.estimated_minutes or (entry.task.est_minutes if entry.task else None)
        if entry.actual_minutes and est and est > 0:
            ratio = entry.actual_minutes / est
            if 0.1 <= ratio <= 5.0:
                cat_ratios[category].append(ratio)

        # Time slot stats (use scheduled_start if present, else created_at in user tz)
        ts = entry.scheduled_start or entry.created_at
        local_ts = ts.astimezone(tz)
        slot_key = (_weekday_group(entry.date), _hour_window(local_ts.hour))
        slot_stats[slot_key]["total"] += 1
        if outcome == TaskOutcomeLog.Outcome.DONE:
            slot_stats[slot_key]["done"] += 1

    overall_rate = round(counts["done"] / sample_size, 3) if sample_size > 0 else 0.0
    current_streak, best_streak = _compute_streaks(done_dates, today)

    # Slot breakdown + best / worst slots
    min_slot_samples = 3 if sample_size < MIN_AI_SAMPLE_SIZE else 4
    slot_breakdown = []
    best_slots = []
    worst_slots = []
    for (weekday, hours), st in sorted(slot_stats.items()):
        rate = round(st["done"] / st["total"], 2)
        slot_entry = {
            "weekday": weekday,
            "hours": hours,
            "completion_rate": rate,
            "sample_size": st["total"],
        }
        slot_breakdown.append(slot_entry)
        if st["total"] >= min_slot_samples:
            ai_slot = {"weekday": weekday, "hours": hours, "completion_rate": rate}
            if rate >= overall_rate + SLOT_THRESHOLD_DELTA:
                best_slots.append(ai_slot)
            elif rate <= overall_rate - SLOT_THRESHOLD_DELTA:
                worst_slots.append(ai_slot)

    best_slots.sort(key=lambda s: s["completion_rate"], reverse=True)
    worst_slots.sort(key=lambda s: s["completion_rate"])

    # Duration factor per category
    duration_factor = {
        cat: round(sum(ratios) / len(ratios), 2)
        for cat, ratios in sorted(cat_ratios.items())
        if ratios
    }

    # Often missed categories & category breakdown
    often_missed = []
    category_breakdown = []
    for cat, st in sorted(cat_stats.items(), key=lambda kv: kv[1]["total"], reverse=True):
        miss_rate = round((st["missed"] + st["rescheduled"]) / st["total"], 2)
        comp_rate = round(st["done"] / st["total"], 2)
        category_breakdown.append(
            {
                "category": cat,
                "total": st["total"],
                "done": st["done"],
                "missed": st["missed"],
                "rescheduled": st["rescheduled"],
                "completion_rate": comp_rate,
                "miss_rate": miss_rate,
                "duration_factor": duration_factor.get(cat),
            }
        )
        if st["total"] >= 2 and miss_rate >= OFTEN_MISSED_THRESHOLD:
            often_missed.append({"category": cat, "miss_rate": miss_rate})

    often_missed.sort(key=lambda item: item["miss_rate"], reverse=True)

    # Past 4 weeks breakdown (FR-15)
    current_monday = today - timedelta(days=today.weekday())
    weekly_history = []
    for offset in range(3, -1, -1):
        w_start = current_monday - timedelta(days=7 * offset)
        w_end = w_start + timedelta(days=6)
        w_logs = [entry for entry in logs if w_start <= entry.date <= w_end]
        w_done = sum(1 for e in w_logs if e.outcome == TaskOutcomeLog.Outcome.DONE)
        w_missed = sum(1 for e in w_logs if e.outcome == TaskOutcomeLog.Outcome.MISSED)
        w_partial = sum(1 for e in w_logs if e.outcome == TaskOutcomeLog.Outcome.PARTIAL)
        w_resched = sum(1 for e in w_logs if e.outcome == TaskOutcomeLog.Outcome.RESCHEDULED)
        w_total = len(w_logs)
        ev_count = CalendarEvent.objects.filter(
            user=user,
            start__date__gte=w_start,
            start__date__lte=w_end,
        ).count()
        weekly_history.append(
            {
                "week_start": w_start.isoformat(),
                "done": w_done,
                "missed": w_missed,
                "partial": w_partial,
                "rescheduled": w_resched,
                "total": w_total,
                "completion_rate": round(w_done / w_total, 2) if w_total > 0 else 0.0,
                "scheduled_events": ev_count,
            }
        )

    # Strict AnalyzerSummary for ai-service (None until sample_size >= 20)
    ai_summary = (
        {
            "period_end": today.isoformat(),
            "sample_size": sample_size,
            "best_slots": best_slots[:5],
            "worst_slots": worst_slots[:5],
            "duration_factor": duration_factor,
            "often_missed": often_missed[:5],
        }
        if sample_size >= MIN_AI_SAMPLE_SIZE
        else None
    )

    avg_duration_factor = (
        round(sum(duration_factor.values()) / len(duration_factor), 2)
        if duration_factor
        else None
    )

    recent_outcomes = [
        {
            "id": str(e.id),
            "task_id": str(e.task_id) if e.task_id else None,
            "task_ref": e.task_ref,
            "category": e.category,
            "outcome": e.outcome,
            "date": e.date.isoformat(),
            "estimated_minutes": e.estimated_minutes,
            "actual_minutes": e.actual_minutes,
            "note": e.note,
            "source": e.source,
        }
        for e in logs[:15]
    ]

    return {
        "period_end": today.isoformat(),
        "sample_size": sample_size,
        "min_ai_samples": MIN_AI_SAMPLE_SIZE,
        "ai_ready": ai_summary is not None,
        "overall_completion_rate": overall_rate,
        "current_streak": current_streak,
        "best_streak": best_streak,
        "avg_duration_factor": avg_duration_factor,
        "counts": counts,
        "best_slots": best_slots[:5],
        "worst_slots": worst_slots[:5],
        "slot_breakdown": slot_breakdown,
        "duration_factor": duration_factor,
        "often_missed": often_missed[:5],
        "category_breakdown": category_breakdown,
        "weekly_history": weekly_history,
        "recent_outcomes": recent_outcomes,
        "analyzer_summary": ai_summary,
    }


def save_analyzer_report(user) -> AnalyzerReport:
    """Compute and persist an AnalyzerReport snapshot for `user`."""
    data = compute_user_insights(user)
    return AnalyzerReport.objects.create(
        user=user,
        period_end=date.fromisoformat(data["period_end"]),
        sample_size=data["sample_size"],
        summary=data["analyzer_summary"],
    )


def get_ai_analyzer_summary(user) -> dict | None:
    """Return strict AnalyzerSummary for ai-service (or None if < MIN_AI_SAMPLE_SIZE)."""
    return compute_user_insights(user)["analyzer_summary"]
