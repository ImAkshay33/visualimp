# Cognitive Intelligence Engine (Groq)

| | |
|---|---|
| **Phase** | 5 |
| **Branch** | `phase/5-cognitive-intelligence` |
| **Depends on** | scene_manager, core |
| **Provides to** | audio |

## Responsibility
Interprets user commands and gives grounded answers using only Scene Manager data. The API key stays on the backend. Never fabricates objects or distances.

## Files
- `groq_client.py`: Groq API wrapper: timeouts, retries, offline fallback.
- `intent_parser.py`: Stage A: command to structured intent and query.
- `context_retriever.py`: Fetches the relevant scene objects and events for an intent.
- `context_builder.py`: Builds a compact, freshness-annotated payload for the LLM.
- `response_generator.py`: Stage B: grounded natural-language answer.
- `conversation.py`: Last 5 to 10 turns plus an optional summary, kept apart from scene history.
- `local_commands.py`: Handled without the LLM: repeat, switch language.
