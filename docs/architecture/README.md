# Architecture

DOIT turns a sentence into finished work: intention → plan → approval → execution → recovery.

```
Browser ──► Next.js (UI + /api proxy) ──► FastAPI ──► PostgreSQL
                                             │  └────► Sarvam AI (105B · Saaras · Bulbul)
                              Celery worker ─┤
                              Celery beat ───┴──► Redis (broker, rate limits)
```

The browser only talks to Next.js, which forwards `/api/*` to FastAPI. This keeps everything on one origin, so the
refresh token can be an `HttpOnly; SameSite=Strict` cookie, and the Sarvam key never leaves the backend.

## Backend layers

| Layer | Responsibility |
|---|---|
| `api/v1` | HTTP only: parse, authenticate, call a service, serialise |
| `services/*` | Business rules and transactions |
| `services/planner/engine.py` | Pure scheduling algorithm: no database, clock or network |
| `services/sarvam` | The only code that imports the Sarvam SDK |
| `services/ai` | Goal decomposition through structured output, and the basic planner fallback |
| `agents` | Tool definitions, approval policy and the tool-calling loop |
| `repositories` | Ownership-scoped queries |
| `workers` | Celery tasks: thin wrappers around services |

## Agent cycle

1. The user's message is stored with a client-generated id. Retrying the same send cannot run the agent twice.
2. Sarvam 105B receives the conversation, the current time and the tool schemas.
3. Tool arguments are validated with Pydantic. Errors go back to the model so it can correct itself.
4. **Policy is enforced in code, not in the prompt.** Tools that only read run immediately. Tools that change
   tasks or plans are stored as `proposed` executions and wait for the user.
5. Approving locks the row, runs the tool once and stores the result. Approving again returns that same result.
6. The loop stops at `AGENT_MAX_TOOL_CALLS`.

Without a Google connection, texts, emails and meetings are carried out **on the user's device**. The agent only proposes them; the phone app finds
the contact, sends the text or adds the event after the tap, and then records it through the same approve endpoint. The
phone remembers finished actions, so a lost connection cannot send a text twice. A corrected message retires the earlier
one. Calendar events arrive with each chat message and are not stored as a calendar. Free time and clashes are computed
in code.

With Google connected (`services/google/client.py`), the approve request can carry `google: true`. Only the button that says
so sends it. The server then sends the email or adds the event inside the same row lock, and the event's id is derived from the
suggestion, so a repeat changes nothing. If Gmail does not answer, the card asks the user to check their Sent folder rather
than trying again by itself. The sign-in uses PKCE and a state value tied to the browser by an `HttpOnly` cookie, and the
refresh token is stored encrypted.

**Plans over several days** (`plan_days`, or `plan_goals` with `days`): `engine.spread` shares the work out by the time each day has,
keeps dependencies in order and pulls deadlines forward. What does not fit moves to the next day. Approval saves one plan per day,
and a task that moves to another day leaves its old one.

**Meeting minutes** (`services/recordings`): the upload goes to Sarvam's batch transcription, which tells speakers apart, and only
the job's id is stored. Every ten seconds the worker collects finished transcripts and writes the minutes. A row is claimed before
work starts, so two workers cannot do it twice, and trouble at Sarvam is retried for three hours. The phone keeps its recording
until the server has accepted it, and a repeated upload is recognised by its `client_id`.

**From minutes to finished work** (`services/ai/promises.py`): the model only answers small questions, each asked twice at once. First,
where is somebody spoken to by name? The server works out from the lines before and after who that must be. Then, which numbered
sentences hold a promise, who made it and which day was said? The server looks up the quote, computes the deadline and decides what
belongs to the user. The result is ordinary proposals in a new conversation. Speech recognition guesses punctuation, so two known
names with only a space between them ("Thank you, Daniel Asha. Can you…") are read as two people. Names are put into the transcript
before the minutes are written, so the minutes and the tasks agree.

**Promises of others** (`services/commitments`): the message to a person carries what they promised. Approving that message stores it, in the
same transaction, so declining it stores nothing. Its dates can be corrected first: the message is then written again from the new dates,
unless the user changed the text, and what is stored gets the same dates. The accountability job reminds the user once when it is due.

**One confirmation for several changes** (`POST /agent/executions/decide`): each suggestion stays its own row and is carried out in its own
transaction, so one that fails does not undo the others and can be tried again alone.

**Moving and cancelling meetings**: the model may only name an event id that arrived with the calendar of the same message, and only
Google events have one. The new time is checked for clashes in code. Google writes to the guests.

**Reminders at a time**: `tasks.remind_at` is checked by the worker every minute. The phone sets its own exact alarm for the same moment, so that it
rings without a connection, and then leaves out the server's copy.

**Documents** (`services/documents`): the text is taken out on the server, the file is not stored, and the text is kept with the
conversation. Later questions read the parts that fit through a tool, so a long document is not sent with every message.

**Research** (`services/research`): the server searches, reads the pages and gives the model numbered extracts. A number in the answer that
belongs to no source is removed. When a page cannot be opened, the search engine's own summary of it is used.

Tool results, documents, web pages and task titles are untrusted text. The worst a prompt injection can do is *propose* something, because
the model has no way to approve, no `user_id` parameter, and no tool that runs code or SQL.

## Scheduling

The LLM decides **what** needs doing and roughly how long it takes. A deterministic engine decides **when**.
The engine orders by priority and deadline (dependencies inherit urgency from what they unblock), splits work into
focus-length blocks with breaks, avoids existing commitments, and reports what does not fit instead of hiding it.

A plan is `proposed` until approved. Approval supersedes the previous plan rather than editing it, and a partial
unique index guarantees one active plan per user per day.

Models overshoot time limits, so if the goals do not fit, every estimate is trimmed (to no less than about half)
before anything is dropped, and the plan says so.

### Notes from running sarvam-105b

- Strict JSON output (`response_format`) needs reasoning switched off. With it on, 19 of 24 sample calls returned
  broken or empty plans; with it off, 12 of 12 were good. Tool calling works well with reasoning on.
- Timestamps are converted to the user's timezone before the model sees them, because it quotes them literally.

## When Sarvam is unavailable

Decomposition falls back to a rule-based "basic planner", labelled as such in the UI. Voice endpoints return
`503 voice_unavailable` and the UI keeps the typed equivalent available.

## Branching

`main` always runs. Work happens on `feat/<topic>` branches, fast-forwarded into `main` once tests pass.
