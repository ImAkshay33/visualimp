# Audio Arbitration Manager

| | |
|---|---|
| **Phase** | 6 |
| **Branch** | `phase/6-audio-arbitration` |
| **Depends on** | intelligence.reactive, intelligence.cognitive |
| **Provides to** | communication (to the phone) |

## Responsibility
One priority queue for all speech. P0 interrupts immediately, P1 pre-empts, P2 and P3 are normal. Drops stale descriptions and caches the last response for repeat.

## Files
- `audio_manager.py`: Priority queue, interruption and dispatch to the client.
- `priority.py`: Priority rules and stale-message expiry.
- `language.py`: Per-session language (ta / en) and message templates.
