# Intelligence Layer

Two independent paths that both read from `scene_manager.query`:

- `reactive/`: deterministic hazard engine. Continuous, local, **no LLM**. (Phase 4)
- `cognitive/`: Groq LLM for user commands. On demand. (Phase 5)

`reactive` must never import from `cognitive`. See ADR 0001.
