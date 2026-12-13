# Scheduling validation failed

Alert: a plan was still invalid after the repair round and was rejected. This is not an outage: the user saw a
friendly message and the calendar did not change.

1. See why (reason codes only, no user text is stored):

```sql
SELECT created_at, outcome, reasons FROM ai.plan_outcomes ORDER BY created_at DESC LIMIT 20;
```

2. One-off, or an impossible request (a week that is already full, a deadline that cannot be met)? Note it and move on.
3. Repeated, or the "Planner quality dropped" WARNING fired too? Suspect a prompt or model regression. Check the
   latest deploy and `model_version`, and roll back the prompt. Codes: `fixed_event`, `overlap`, `break_too_short`,
   `outside_hours`, `deadline`, `past`, `unknown_reference`, `bad_json`.
4. Reproduce in development with synthetic data. Production never stores prompts, by design.
