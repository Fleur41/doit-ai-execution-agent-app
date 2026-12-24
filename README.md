# DOIT: your AI execution assistant

> Stop planning. Start getting things done.

Say what you want to achieve. DOIT breaks it down with **Sarvam 105B**, builds a schedule that fits the time you
have, creates the tasks once you approve, keeps you focused, and re-plans when you fall behind. Speak to it with
**Saaras**; it answers with **Bulbul**.

## Quick start

Requires Docker.

```sh
make setup            # creates .env with generated secrets
$EDITOR .env          # add SARVAM_API_KEY (https://dashboard.sarvam.ai)
make up               # http://localhost:3000, API docs at http://localhost:8000/docs
```

Without a Sarvam key the app still runs, with a rule-based planner and no voice. The UI says so.

## Android app

A native Kotlin app (Jetpack Compose) in [`mobile/`](mobile), for Android 8 and later. It uses the same backend and
accounts as the web app. Install Android Studio, connect a phone with USB debugging on or start an emulator, then:

```sh
make up
make mobile           # installs and opens DOIT; the phone reaches the backend through the USB connection
```

To use a hosted backend, build with `./gradlew assembleDebug -PdoitServer=https://your-server`. Plain `http` works
only in debug builds. There is no iPhone app; the web app fits phone screens.

## The demo

1. **Assistant:** tap the orb and say *"I have three hours today. I need to prepare for an interview, update my CV
   and learn Python."* Saaras transcribes it; Sarvam 105B breaks it down.
2. Review the tasks and the schedule. Edit anything, then **Approve**: the tasks are now in PostgreSQL.
3. Press play on the first block to start a **focus session**. Log an interruption, then finish the task.
4. In **Planner**, press **Can't do it** on a block (or let its time pass), then **Find a new time**, and approve.
5. On **Today**, press **How am I doing?** to hear a progress update from Bulbul.

## Sarvam AI

| Model | Used for |
|---|---|
| `sarvam-105b` | Tool-calling agent, goal decomposition with a JSON schema, translating spoken updates |
| `saaras:v4` | Speech to text with language detection |
| `bulbul:v4-flash` | Spoken replies and progress updates in 11 languages |

All calls go through [`services/sarvam/client.py`](backend/app/services/sarvam/client.py).

## Development

```sh
make test             # backend tests in an isolated, throwaway PostgreSQL + Redis
make lint
make mobile-test
make migration m="add something"
cd frontend && npm install && npm run dev      # expects the API on localhost:8000
```

## Layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI, SQLAlchemy, Celery, agent and Sarvam services |
| `frontend/` | Next.js App Router, TypeScript, Tailwind, shadcn/ui |
| `mobile/` | Android app: Kotlin, Jetpack Compose |
| `docs/` | [Architecture](docs/architecture/README.md), [API](docs/api/README.md), [deployment](docs/deployment.md) |

## Contributors

- [@Fleur41](https://github.com/Fleur41)
- [@malise5](https://github.com/malise5)
