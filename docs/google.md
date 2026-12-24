# Connect Gmail and Google Calendar

DOIT can send email from your Gmail and use your Google Calendar. Google first needs to know about your copy of DOIT. That
is free and takes about ten minutes, once.

## Set up

1. Open Google's [Personal mode page](https://console.cloud.google.com/auth/overview/personal) and sign in with the Google
   account whose email and calendar DOIT should use. Only that account will be able to connect.
2. Keep **Create a new project**. As **Application type** choose **Web application**.
3. Under **Authorized redirect URIs** add exactly this address:

   ```
   http://localhost:3000/api/v1/google/callback
   ```

4. Tick **Use this client for an AI-powered agent**, accept the terms and press **Continue**.
5. Press **Download JSON**. Google shows the secret only this once.
6. Turn on the two services: open [this page](https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,calendar-json.googleapis.com),
   choose the project you just made (`personal-mode-app` unless you renamed it), and enable the **Gmail API** and the
   **Google Calendar API**.
7. In the project folder run:

   ```sh
   make google
   ```

   It copies the client from the newest `client_secret….json` in Downloads into `.env` and restarts the server. For a file
   elsewhere use `make google FILE=/path/to/file.json`. Then delete the JSON file. Never commit it or paste it in a chat.
8. Open <http://localhost:3000/settings> (`localhost`, not `127.0.0.1`), press **Connect Google** and **tick both boxes**: send
   email, and see and edit events.

Or connect in the Android app: **Settings**, **Connect Google**. It opens Google in the phone's browser and returns to DOIT. The
emulator, or a phone on USB, must have been set up with `make mobile`, because Google sends the browser back to
`localhost:3000`. Connecting once, in either place, is enough for both.

## What DOIT can do with it

- It asks for two permissions: `gmail.send` and `calendar.events`. It cannot read your email.
- It sends an email or adds a meeting only when you tap the button on the card. Guests with an email address get Google's
  invitation.
- It reads today and the next two weeks of your main calendar. Titles, times and places go to Sarvam AI with each message.
- The lasting token is encrypted in the database. **Disconnect** in Settings deletes it and withdraws the permission.

## If something goes wrong

| You see | Do this |
|---|---|
| `redirect_uri_mismatch` | The address in step 3 is different. Google can take from five minutes to a few hours to apply a change |
| `client_user_mismatch` | You signed in with another Google account than the one in step 1 |
| "Turn on the Gmail API" | Repeat step 6 for the right project |
| "Your Google connection has ended" | Connect again in Settings |

## For other people too

Personal mode works for one Google account and cannot be changed later. For a DOIT that others use, create a separate project
in the [Google Auth Platform](https://console.cloud.google.com/auth/overview) with the audience **External**, and a redirect
address on your own `https` domain. While it is in **Testing**, each user must be on the test list, and Google ends each
connection after seven days. **Publish app** removes that limit, but until Google has verified the app, people see a warning and
at most 100 can connect.
