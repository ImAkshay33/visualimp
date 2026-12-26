# Storage (optional)

| | |
|---|---|
| **Phase** | 3 / 7 |
| **Branch** | `feat/storage-diagnostics` |
| **Depends on** | core |
| **Provides to** | evaluation |

## Responsibility
Optional SQLite for diagnostics, events and metrics. Not the live context store.

## Files
- `database.py`: SQLite connection and tables.
- `diagnostics.py`: Event-based writes of events and metrics.
