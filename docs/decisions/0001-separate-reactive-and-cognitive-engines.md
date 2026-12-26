# 0001: Separate the reactive and cognitive engines

**Status:** Accepted

## Context
Hazard warnings must be immediate. Groq calls add network latency and can fail.

## Decision
Hazard detection is deterministic, local and rule-based (`intelligence/reactive`).
The LLM (`intelligence/cognitive`) is invoked only on user commands and never
decides on or blocks a warning.

## Consequences
Safety alerts keep working offline. The two engines share only the Scene Manager's read API.
