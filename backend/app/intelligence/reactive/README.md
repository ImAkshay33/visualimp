# Reactive Intelligence Engine

| | |
|---|---|
| **Phase** | 4 |
| **Branch** | `phase/4-reactive-intelligence` |
| **Depends on** | scene_manager |
| **Provides to** | audio |

## Responsibility
Rule-based hazard assessment: corridor overlap, proximity, class and motion give a priority. Per-track suppression and cooldown, with escalation and re-alerting. Safety alerts are never held back by cooldown.

## Files
- `hazard_engine.py`: Evaluates the scene each update and emits Alerts.
- `hazard_scoring.py`: Score and priority calculation.
- `alert_rules.py`: Class-specific rules (for example, a staircase ahead is high priority).
- `alert_suppression.py`: Per-track alert state, cooldown and escalation logic.
