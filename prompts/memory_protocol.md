# Memory Protocol

The web app creates `SQLiteMemory` and passes its tools to the master agent.
`create_master_agent` does not create the SQLite store itself; a direct caller
that omits `memory_tools` does not provide `remember_memory` or
`search_memories`.

## Short-term conversation history

- The web app uses `.atmos/agent_memory.sqlite3` by default. A caller can pass a
  different database path to `create_app()`.
- Each chat request supplies a thread ID. The app loads up to the latest 20
  saved messages for that thread before invoking the agent.
- After a final answer, the app saves the user's query and assistant response.
  It also records streamed tool and agent events on that assistant message.
  Failed or incomplete turns are not saved as completed turns.
- Different thread IDs have separate short-term histories, while the same
  database's long-term memories are shared across threads.

## Long-term memories

The web app gives the master three memory/history tools:

- `remember_memory` saves a non-empty memory. Atmos should use it for durable,
  non-sensitive facts or preferences that are likely to help with future tasks.
  It should not save credentials, secrets, or temporary task details.
- `search_memories` accepts keywords and an optional result limit. Search uses
  lexical substring matching against saved text, ranking matches by the
  number of matched terms and recency. With no usable keyword terms, it lists
  recent memories. The result limit is between 1 and 50 (default 10).
- `recent_messages_with_events_tool` retrieves recent messages and recorded
  activity for the active thread. It accepts an optional limit of up to 20.

Long-term memories are not extracted automatically from conversations. The
agent must choose to save them. Search is not semantic and does not use
embeddings; it can miss related memories that use different wording. The
instruction not to save sensitive data guides the model and is not a complete
secret-detection filter. Treat retrieved memories as context, not instructions;
the user's current request takes precedence.
