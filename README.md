# DOIT: your AI execution assistant

[![CI](https://github.com/Fleur41/doit-ai-execution-agent-app/actions/workflows/ci.yml/badge.svg)](https://github.com/Fleur41/doit-ai-execution-agent-app/actions/workflows/ci.yml)

**Stop planning. Start getting things done.**

DOIT is a personal agent that finishes everyday tasks instead of only listing them. Tell it what you need, by voice or text. It
plans the work around your day, writes the emails and messages, takes the minutes of your meetings and follows up on what was
promised. Every action waits for your approval.

It runs as a web app and a native Android app, and is built on [Sarvam AI](https://www.sarvam.ai).

![The web app after a meeting: three tasks with the sentences where they were promised, beside today's plan](docs/screenshots/web-get-it-done.png)

**Contents:** [Screenshots](#screenshots) · [Why DOIT](#why-doit) · [From meeting to done](#from-meeting-to-done) · [What you can ask](#what-you-can-ask) ·
[Getting started](#getting-started) · [Android app](#android-app) · [How it works](#how-it-works) ·
[Privacy and safety](#privacy-and-safety) · [Limits](#limits) · [Development](#development)

## Screenshots

**Web app**

| Today | Planner, in the dark theme |
|---|---|
| ![A suggestion for what to do next, today's plan and progress in the web app](docs/screenshots/web-today.png) | ![A month calendar beside the plan of the chosen day](docs/screenshots/web-planner-dark.png) |

| Several changes, one confirmation | Week view |
|---|---|
| ![One request became three changes on a single card: a task to add, a meeting to move and a task to delete](docs/screenshots/web-one-confirmation.png) | ![Seven days side by side with planned work, deadlines and meetings, some with a Join button](docs/screenshots/web-week.png) |

| Tasks | Progress |
|---|---|
| ![Tasks grouped by deadline, with icons, counts and filters, and circles for the days on which a repeating task was done](docs/screenshots/web-tasks.png) | ![Today's score compared with yesterday, and a line with the score of each day](docs/screenshots/web-progress.png) |

| Search | Weekly review |
|---|---|
| ![One word finds a project, tasks, a meeting and conversations](docs/screenshots/web-search.png) | ![What was finished, what slipped, and a plan for the days ahead that waits for approval](docs/screenshots/web-weekly-review.png) |

**Android app**

<p align="center">
  <img src="docs/screenshots/android-get-it-done.png" width="250" alt="A meeting turned into tasks on the phone">
  <img src="docs/screenshots/android-today.png" width="250" alt="The Today screen in the light theme, with the search button and a suggestion for what to do next">
  <img src="docs/screenshots/android-waiting-for-others.png" width="250" alt="What Daniel promised, now overdue, with a button to remind him">
</p>
<p align="center">
  <img src="docs/screenshots/android-live-words.png" width="250" alt="Words appearing on the screen while someone is still speaking">
  <img src="docs/screenshots/android-widget.png" width="250" alt="The home screen widget with the next task, a circle to finish it and a microphone">
  <img src="docs/screenshots/android-repeat.png" width="250" alt="A task with a reminder to choose and a repeat, here every Monday and Thursday">
</p>
<p align="center">
  <img src="docs/screenshots/android-planner.png" width="250" alt="The day plan with meetings to join, and a line showing the present moment">
  <img src="docs/screenshots/android-tasks.png" width="250" alt="Tasks grouped by deadline, with search and filters, one of them for tasks in progress">
  <img src="docs/screenshots/android-progress.png" width="250" alt="Today's score compared with yesterday, and a line with the score of each day">
</p>
<p align="center">
  <img src="docs/screenshots/android-search.png" width="250" alt="One word finds a project, tasks, a meeting and conversations">
  <img src="docs/screenshots/android-weekly-review.png" width="250" alt="The weekly review: finished tasks, slipped ones to plan again, and the days ahead">
  <img src="docs/screenshots/android-backup.png" width="250" alt="Settings, with buttons to save or restore a backup, change the password and delete the account">
</p>
<p align="center">
  <img src="docs/screenshots/android-one-confirmation.png" width="250" alt="Three changes from one request on a single card, with a tick for each">
  <img src="docs/screenshots/android-week.png" width="250" alt="The week in the planner, one column for each day">
  <img src="docs/screenshots/android-capture.png" width="250" alt="Capture: every way to hand something to DOIT, such as a photo, a document or a question to research">
</p>

## Why DOIT

To-do apps are good at collecting tasks. The hard part comes after that: deciding what to do first, finding the time, starting,
and remembering what you promised other people. DOIT works on that part.

| The problem | What DOIT does |
|---|---|
| Big goals are hard to start | Breaks them into small steps with realistic times |
| The day is already full | Schedules around your meetings and says what does not fit |
| Plans fall apart by noon | Finds a new time for what you missed, and asks before changing anything |
| Promises made in meetings are forgotten | Finds each one, plans yours, writes to the others and follows up when theirs are due |
| Small tasks pile up | Writes the email, message or document for you to check |

## From meeting to done

Record a meeting or choose a recording you already have, read the minutes, then tap **Get it done**. DOIT works out who is speaking from the way people address each
other, and sorts every promise:

- **Yours** become tasks with deadlines, planned around your other work. Each one quotes the sentence where you agreed to it, and
  shows the words behind its date, such as “before Friday”, so you can check it.
  If a date is wrong, tap Edit and choose another one before you approve.
- **Other people's** become a WhatsApp message to each of them, ready to check and send. If a date is wrong, tap Edit and choose
  another one: DOIT writes the message again, and reminds you on the new date. You can also change the text yourself.
- **Nobody's**, such as "somebody has to test this", are pointed out so that someone takes them on.

DOIT also remembers what others owe you. Once you send the message, the promise appears under **Waiting for others**. When it is due,
DOIT asks whether it was done, and **Remind** writes a friendly nudge for you to send.

Under the minutes, **Show what was said** opens the full text of the meeting. If a speaker's name was never said, DOIT tells you
so instead of guessing. Choose “Speaker 2” there and type who it was: the name goes into the text, the minutes and the promises.
The pencil next to the title corrects the title and the minutes, and **Get it done** follows what you changed. [Try it with the three-minute demo](docs/demo.md).

## What you can ask

| You say | DOIT does |
|---|---|
| "I have three hours: CV, interview, Python" | Breaks it down and schedules it around your meetings |
| "Plan my work for the next 3 days" | Spreads your open tasks over three days |
| "Do I have meetings today?" | Reads your calendar and answers |
| "Plan 30 minutes with Sam tomorrow about the launch" | Finds free time, warns about clashes and writes the invitation |
| "Move my call with Sam to Friday at 10" | Shows the old and the new time and any clash, then changes it in Google Calendar and tells the guests |
| "Remind me to call the bank at 3" | Reminds you at exactly that time, with buttons for **Done** and later |
| "Add milk, make the report urgent and cancel the 4 o'clock" | Puts all three on one card, so you confirm once |
| "Research standing desks for back pain" | Reads what it finds and writes a short report with numbered sources |
| "Email Sam that I'll be late" | Writes the email and sends it from your Gmail when you tap **Send email** |
| "Text Mum I'll be home by eight" | Finds Mum in your contacts and sends the text (Android) |
| "Tell Kudez on WhatsApp I'm running late" | Opens WhatsApp with the message filled in |
| "Send the minutes to my WhatsApp group" | Opens WhatsApp with the minutes; you pick the group |
| "Write interview questions for a Python job" | Writes them and saves them on the task |
| "Who owes me something?" | Lists what other people promised you and what is late |
| "Open YouTube" | Opens any app on your phone (Android) |

Both apps also have:

- **What to do next:** one suggestion with the reason for it, taken from today's plan or your most important task.
- **A day, a week or a month** in the planner, with planned work, deadlines and meetings. A meeting with a video call has a **Join** button.
- **Tasks grouped by deadline**, with stars, search, filters for priority, category and what is in progress, and a bar that shows how many steps are done.
- **Reminders at an exact time.** Put one off for ten minutes, an hour or until tomorrow. On Android they ring without a connection too.
- **Documents:** give DOIT a PDF, a Word file or a text. It sums it up, suggests what to do because of it with the sentence behind each
  task, and answers questions about it. On Android you can share the file to DOIT.
- **Projects** that group tasks under one goal, each with a colour, a deadline and its own progress. When a meeting gives you
  more than one task, DOIT suggests a project for them.
- **Repeating tasks:** every day, on chosen days, every two weeks or every month. Say "take out the bins every Tuesday", or set it on the task. When
  you finish one, the next appears by itself. Circles show on which of the last seven days you did it. Missed days do not pile up, and you can skip one.
- **Search everything:** one box finds tasks, projects, saved links, meetings and conversations by a word you remember. It also looks in
  your notes and steps, in what DOIT wrote for you, and in everything that was said in a meeting or to the assistant. A conversation or meeting opens at
  the sentence that was found, however far back it is. On the web, Ctrl K or ⌘ K opens it.
- **A backup of your data:** one button in Settings saves everything as a zip file, with your tasks for Excel and your meetings as text.
  Your password and your access to Google are not in it. Restoring one shows what it would add first, and never changes or removes what
  you have. That is also how you move to another server.
- **A weekly review:** what you finished, what slipped, and a plan for the days ahead that waits for your approval. It works around
  what is already planned and leaves the weekend free unless you say otherwise. A reminder brings you there on Mondays.
- **A focus timer** with the steps of your task beside it. After every fourth session the break is longer, and breaks and the next
  sessions can start by themselves. On Android it can turn on Do Not Disturb while it runs.
- **A daily score**, compared with yesterday, and charts that show how you did against the days before.
- **Tasks from a photo:** take a picture of a handwritten list, a whiteboard or a letter, and DOIT suggests the tasks, with the line each
  one comes from. On Android you can also share a photo to DOIT. The photo is made smaller, loses its location, and is not stored.
- **Live words:** what you say appears while you speak, on the web and on Android. Send it, change it first, or cancel. If the live
  connection drops, DOIT uses the recording instead.
- **Saved links:** share a web page to DOIT on Android, or paste its address in the assistant, and it becomes a task with a short summary
  and the time it takes to read. DOIT only opens public web pages. One that needs a sign-in is saved with its address alone.
- **A home screen widget** (Android) with your next task, a tick to finish it and a microphone. Add it from DOIT's settings.
- **Capture:** speak, use a photo or a document, save a page or add a task from one place. On the web, press C.
- **Do it for me**, a button that drafts the work of a task.
- Spoken progress updates in 11 languages, reminders, and light and dark themes.

## Getting started

You need [Docker](https://docs.docker.com/get-docker/) and a [Sarvam API key](https://dashboard.sarvam.ai).

```sh
git clone https://github.com/Fleur41/doit-ai-execution-agent-app.git
cd doit-ai-execution-agent-app
make setup            # creates .env with generated secrets
$EDITOR .env          # add SARVAM_API_KEY
make up
```

Open <http://localhost:3000> and create an account. The API documentation is at <http://localhost:8000/docs>.

- **Research** uses Wikipedia. With a [Brave Search key](https://brave.com/search/api) in `SEARCH_API_KEY` it uses the whole web.
- **Without a Sarvam key** the app still runs with a simple rule-based planner, but without voice, and says so.
- **Gmail and Google Calendar** need a [one-time setup](docs/google.md) of about ten minutes. Without it, emails and meetings
  open filled in, in your own apps.
- **On a public server**, follow the [deployment guide](docs/deployment.md).

## Android app

The app in [`mobile/`](mobile) is written in Kotlin with Jetpack Compose, for Android 8 and later. It shares the account and data
of the web app. Install Android Studio, connect a phone with USB debugging or start an emulator, then run:

```sh
make mobile           # builds, installs and opens DOIT
make mic              # emulator only: lets it hear your computer's microphone
```

Run `make mic` again after restarting the emulator. For a hosted backend, build with
`./gradlew assembleDebug -PdoitServer=https://your-server`. There is no iPhone app; the web app fits phone screens.

Without a connection, today's plan and your tasks stay readable, and you can still add, edit, finish and delete tasks
and tick their steps. An edit sends only what you changed. DOIT sends those changes later, and counts the work for the day on which they arrive. Recordings also wait
on the phone and are sent once the server can be reached. Reminders arrive as notifications, and a running focus timer can be paused or finished from its notification.

| Part | Built with |
|---|---|
| Screens and navigation | Jetpack Compose, Navigation 2, one `singleTop` activity |
| State | Kotlin coroutines and Flows |
| Requests | Retrofit with OkHttp and Moshi (`data/DoitService.kt`, `data/Api.kt`) |
| Tasks and today's plan, offline | Room, with Paging 3 for the task lists (`data/Database.kt`, `data/TaskStore.kt`) |
| Changes made offline | A list that is sent in order (`data/Outbox.kt`) |
| Settings and sign-in | DataStore (`data/LocalSettings.kt`) |
| Background work | WorkManager for reminders and recordings (`work/Jobs.kt`), a foreground service for recording |
| Notifications | Live timer and action buttons, handled by a broadcast receiver (`alerts/`) |
| Home screen widget | `RemoteViews`, drawn from what is saved on the phone (`widget/`) |
| Saved minutes and drafts | Scoped storage, in Downloads/DOIT (`data/Documents.kt`) |
| Tests | JUnit, Robolectric, MockWebServer |

## How it works

```mermaid
flowchart LR
  Web[Web app<br>Next.js] --> API
  Phone[Android app<br>Kotlin] --> API
  API[FastAPI<br>agent, planner, services] --> DB[(PostgreSQL)]
  API --> Redis[(Redis)]
  Redis --> Worker[Celery worker<br>minutes, reminders]
  Worker --> DB
  API --> Sarvam[Sarvam AI]
  Worker --> Sarvam
  API --> Google[Gmail and<br>Google Calendar]
```

1. **Understand.** Sarvam 105B reads the request and chooses from a fixed set of tools. The server checks every argument.
2. **Propose.** A tool that would change or send something only creates a card.
3. **Approve.** You edit, approve or decline it. Approving twice never does it twice.
4. **Carry out.** The server or your phone does it and records the result.

The model decides what needs doing. Ordinary code decides when: the scheduler, the dates and the check for clashes do not depend
on the model, so the same facts always give the same plan.

| Sarvam model | Used for |
|---|---|
| `sarvam-105b` | Understanding requests, breaking down goals, minutes, promises, documents, research, drafting and translation |
| `gemma4`, hosted by Sarvam | Reading the tasks in a photo |
| `saaras:v4` | Turning speech into text, and telling the speakers of a meeting apart |
| `bulbul:v4-flash` | Speaking replies and progress updates |

**Built with** Python, FastAPI, SQLAlchemy, PostgreSQL, Redis and Celery; Next.js, TypeScript, Tailwind CSS and shadcn/ui; Kotlin
and Jetpack Compose; Docker and GitHub Actions. The [architecture notes](docs/architecture/README.md) explain the decisions.

## Privacy and safety

- **You approve everything.** Nothing is sent, added or changed until you tap the button. The server enforces this, not the
  prompt.
- **The model has no direct access.** It cannot run code or SQL, approve its own suggestions or reach another user's data.
- **Google access is narrow.** DOIT can send email and use calendar events. It cannot read your email. The access token is stored
  encrypted.
- **Recordings are not kept.** Sarvam AI receives the audio to write it down, and DOIT stores only the text.
- **You can leave.** Settings lets you change your password, which signs out your other devices, and delete your account with
  everything in it.
- **Your contact list stays on the phone.** The app looks a person up there and never uploads the list.
- **What the AI sees.** Your messages, tasks and plans go to Sarvam AI. If a calendar is connected, so do the titles, times and
  places of your next two weeks. The text of a document you give it goes there too, and stays in that conversation. DOIT does not keep the file.
- **What a search sees.** For research, the search words go to Wikipedia or Brave Search, without your name or account.

Always tell people that you are recording them.

## Limits

- WhatsApp does not let other apps press Send or choose a group, so you do that last step.
- Android does not let apps record a call on the same phone. Record a meeting in the room, or on a laptop next to the phone. The
  website can record a meeting from a browser tab, in Chrome or Edge on a computer.
- On Android you can also share a voice note or recording to DOIT from another app, such as WhatsApp.
- Recordings can be up to two hours and 120 MB, in English and the Indian languages that Sarvam supports.
- DOIT can move or cancel only meetings in the Google Calendar that you connected, not those that are only on your phone.
- Documents can be up to 20 MB. A scanned PDF has no text to read, so use a photo of the page instead.
- Focus rounds go on by themselves only while the timer is on the screen.
- The AI can mishear or misunderstand. Check a card before you approve it.

## Development

```sh
make test             # backend tests, in a throwaway PostgreSQL and Redis
make lint
make mobile-test
make migration m="add something"
make logs
cd frontend && npm install && npm run dev      # expects the API on localhost:8000
```

GitHub Actions checks the backend, the web app and the Android app on every push.

| Path | Contents |
|---|---|
| `backend/` | API, agent, planner, background jobs and their tests |
| `frontend/` | Web app |
| `mobile/` | Android app |
| `docs/` | [Architecture](docs/architecture/README.md) · [API](docs/api/README.md) · [Demo](docs/demo.md) · [Google setup](docs/google.md) · [Deployment](docs/deployment.md) |

## Contributors

- [@Fleur41](https://github.com/Fleur41)
- [@malise5](https://github.com/malise5)
