# DOIT: your AI execution assistant

> Stop planning. Start getting things done.

Say what you want to achieve. DOIT breaks it down with **Sarvam 105B**, builds a schedule that fits the time you
have, creates the tasks once you approve, keeps you focused, and re-plans when you fall behind. Speak to it with
**Saaras**; it answers with **Bulbul**.

## From a meeting to finished work

Record a meeting, read the minutes, then tap **Get it done**. DOIT works out who the speakers are from how they address
each other and finds every promise:

- **Yours** become tasks with deadlines, planned around your other work. Each one quotes the sentence where you agreed to it.
- **Other people's** become a WhatsApp message to each of them, written for you.
- **Nobody's** ("somebody has to test this") are pointed out, so that they are not forgotten.

Nothing is saved or sent until you approve it. [docs/demo.md](docs/demo.md) shows it in three minutes.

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

An emulator hears only silence until you run `make mic`, which connects your computer's microphone to it. Run it again
after restarting the emulator; `make mic-off` disconnects it.

To use a hosted backend, build with `./gradlew assembleDebug -PdoitServer=https://your-server`. Plain `http` works
only in debug builds. There is no iPhone app; the web app fits phone screens.

## What it does for you

Say or type it, check the card, tap the button:

| You say | DOIT does |
|---|---|
| "Do I have meetings today?" | Reads your calendar and answers |
| "Text Mum I'll be home by eight" | Finds Mum in your contacts and sends the text from your phone |
| "Email Sam that I'll be late" | Writes the email. **Send email** sends it from your Gmail, or it opens filled in, in your email app |
| "Plan 30 minutes with Sam tomorrow about the launch" | Finds free time, warns about clashes, adds it to your calendar with an agenda, writes the invitation |
| "Plan my work for the next 3 days" | Spreads your open tasks over three days; approve once and each day shows its own plan |
| "Tell Kudez on WhatsApp I'm running late" | Opens the chat with Kudez with the message filled in; you tap Send in WhatsApp |
| "Open YouTube" | Opens any app on your phone |
| "Take minutes of this meeting" | Records it, tells the speakers apart, writes the summary, decisions and to-dos |
| "Send the minutes to the WhatsApp group officeworkers" | Opens WhatsApp with the minutes; you pick the group and tap Send |
| "Write interview questions for a Python job" | Writes them and saves them on the task (also the **Do it for me** button) |
| "I have three hours: CV, interview, Python" | Breaks it down and schedules it around your meetings |

Nothing is sent or added until you tap the button. "Do it for me" on a task writes the finished text, using your real tasks and plan. If it lacks something important, it asks you
up to three short questions first.

WhatsApp lets other apps fill in a message, but not send it or choose a group. For minutes, the phone records a meeting in the room
or on a laptop next to it (Android gives no app the sound of a call on the same phone). The website records an online meeting from
its browser tab, in Chrome or Edge on a computer. Tell everyone that you are recording. Sarvam AI gets the audio; DOIT stores only
the text. Recordings can be up to two hours, in English and the Indian languages Sarvam supports.

Contacts and texting are part of the Android app, which can also use the phone's
calendar. **Connect Google** in Settings, on the website or in the app, to send email from Gmail and use Google Calendar in both apps; the
server needs a [one-time setup](docs/google.md) first. Without it, emails and meetings open filled in, in your own apps. When a
calendar is connected, the titles, times and places of your next two weeks go to the AI with each message. Contacts stay on the phone.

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
| `docs/` | [Architecture](docs/architecture/README.md), [API](docs/api/README.md), [Google setup](docs/google.md), [deployment](docs/deployment.md) |

## Contributors

- [@Fleur41](https://github.com/Fleur41)
- [@malise5](https://github.com/malise5)
