# API

Base path `/api/v1`. Interactive reference: <http://localhost:8000/docs> (disabled when `ENVIRONMENT=production`).

- **Auth:** `Authorization: Bearer <access token>`. The refresh token is an HttpOnly cookie used only by `/auth/*`.
- **Errors:** `{"error": {"code", "message", "details", "request_id"}}`. `request_id` matches the `X-Request-ID`
  header and the server logs.
- **Lists:** `limit` and `offset` in; `items`, `total`, `limit`, `offset` out.
- **Times:** ISO 8601. Responses are in UTC.

| Area | Endpoints |
|---|---|
| Account | `POST /auth/register` `login` `refresh` `logout`; `GET·PATCH /users/me`; `PATCH /users/me/preferences` |
| Tasks | `GET·POST /tasks` (filter with `status`, `priority`, `category`, `starred` and `q`); `GET /tasks/categories`; `GET /tasks/counts`; `GET·PATCH·DELETE /tasks/{id}`; `PATCH /tasks/{id}/steps/{step}`; `GET /tasks/prioritized` |
| Planner | `GET /planner/day`; `GET /planner/days?start=&end=` (which days have something on them); `GET /planner/week?start=` (plans and deadlines of seven days); `POST /planner/proposals`; `POST /planner/recover`; `POST /planner/plans/{id}/approve` or `reject`; `POST /planner/blocks/{id}/missed` |
| Focus | `GET /focus/active`; `GET·POST /focus/sessions`; `POST /focus/sessions/{id}/pause` `resume` `interruptions` `restart` `finish` `break` (how long the break was) |
| Agent | `POST /agent/messages`; `GET /agent/conversations[/{id}/messages]`; `PATCH /agent/executions/{id}`; `PATCH /agent/executions/{id}/message` (other dates or text for a message about promises); `POST /agent/executions/{id}/approve` or `reject`; `POST /agent/executions/decide` (several at once); `POST /agent/document` (PDF, Word or text, up to 20 MB) |
| Voice | `POST /voice/transcribe` (Saaras); `POST /voice/speak` (Bulbul, returns MP3); `GET /voice/briefing` |
| Insights | `GET /analytics/summary?days=7`; `GET /reminders`; `POST /reminders/read`; `POST /reminders/{id}/snooze`; `DELETE /reminders/{id}` |
| Promises of others | `GET /commitments`; `PATCH·DELETE /commitments/{id}`; `POST /commitments/{id}/nudge` |
| Meeting minutes | `POST /recordings` (audio upload); `GET /recordings[/{id}]`; `DELETE /recordings/{id}`; `POST /recordings/{id}/follow-up` |
| Google | `GET /google`; `GET /google/events`; `POST /google/connect`; `GET /google/callback`; `POST /google/finish` (Android app); `DELETE /google` |
| System | `GET /system/status`; `GET /health/ready` |

`POST /agent/messages` takes a `client_id` (UUID). Sending the same id again returns the first reply instead of
running the agent twice. Approving a suggestion is idempotent too.
