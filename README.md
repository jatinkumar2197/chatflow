# ChatFlow

One-to-one chat with a React interface, FastAPI, SQLAlchemy and WebSockets.
Messages are stored in SQLite locally or MySQL on a hosted server. The server
can read messages. This app does not implement end-to-end encryption.

## Run on Windows

1. Install Python 3.12 with the Python launcher. From a Git checkout, also install Node.js 22 with npm. The prebuilt Windows ZIP already includes the compiled web app.
2. Extract the entire ZIP to a writable folder. Double-click **Start-ChatFlow.bat** inside it. The first launch needs internet to install packages.
3. Keep the terminal open. Visit [ChatFlow](http://localhost:8000) if the browser does not open automatically.
4. Select **Sign up** and create an account. Open a private window at the same address, create another account with a different email address, and choose the first user. Send a message in each direction.
5. Press Ctrl+C in the terminal to stop the server. Use the same launcher to return later.

From PowerShell run `py -3 run.py` or from macOS/Linux run `python3 run.py`.
Use `--no-browser` to skip automatic browser launch and `--build` to rebuild the UI after source edits.
The launcher creates a project-local virtual environment and uses npm.cmd on Windows.
No PowerShell execution policy change or MySQL install is needed.

## How to use it

- The sidebar lists all registered users. It also shows online status, recent messages and unread counts. Open a conversation to mark messages read.
- Use the three-dot menu on your messages to edit or delete them. Deleted messages become placeholders. Use **Load earlier messages** for older history.
- Select your avatar to update your profile or get your QR code. The other account can open the copied invite link and sign in to reach your chat. A localhost invite only works on the same computer. A phone needs a publicly reachable HTTPS frontend for camera scanning.
- If the connection drops, ChatFlow retries the live channel and reloads the active conversation. Sending waits for the server to store the message. After an uncertain network error, check history before resending.

## Local data and development

Accounts and messages live in backend/chatflow.sqlite3. The local token key lives in backend/.local-key. Profile images and QR codes live in backend/app/static. These files are private to your installation. Back them up before moving the project. Never commit them or .env files.

For Vite hot reload, run the backend from backend/ using `python -m uvicorn app.main:app --reload --port 8000` in the project environment. In frontend/ run `npm ci`, then `npm run dev`. The Vite proxy forwards /api, /api/ws and /static. Set FRONTEND_ORIGIN=http://localhost:5173 in backend/.env for Vite invite links. Remove the override for the bundled app.

Run the automated integration test from the project root after setup:

- Windows: `.venv\Scripts\python.exe backend\test_chatflow.py`
- macOS/Linux: `.venv/bin/python backend/test_chatflow.py`
- Frontend: run `npm run lint` and `npm run build` inside frontend/.

The test starts a temporary server and isolated database. It checks sign-up, authentication, self-chat rejection, QR resolution, WebSocket messaging, typing, unread counts, read receipts, ownership checks, edits, deletion, offline delivery and pagination.

## Render API, Railway MySQL and Vercel UI

Deploy both components from the **same revision**. The live protocol changed. Existing deployments should rotate any database password or signing key that was ever checked into Git before deployment. Put secrets only in server-side environment variables.

| Setting | Value |
| --- | --- |
| Render root directory | backend |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check | /health/db |
| DATABASE_URL | Railway MySQL public connection URL with the public TCP port and database name. Either mysql:// or mysql+pymysql:// works. |
| SECRET_KEY | A fresh random key. Generate locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| FRONTEND_ORIGIN | Exact HTTPS address of your frontend without a path or trailing slash |
| Vercel root | frontend (Vite, npm run build, output dist) |
| VITE_API_BASE_URL | Render HTTPS service origin without /api or a trailing slash |

Remove old VITE_WS_BASE_URL overrides unless using a separate WebSocket endpoint. The app derives wss:// from the HTTPS API origin. Keep the Render service at one process and one instance because active WebSocket connections live in memory. For durable uploaded avatars, mount persistent storage at the profile directory or integrate object storage. QR images are regenerated when requested.

### Verification

Check the API's /health/db endpoint for a connected database. Open the Vercel frontend in two isolated browser sessions and repeat the local send/receive test. If startup fails, check the public Railway hostname and port, the database name, the rotated password, and Render build logs. The app deliberately stops on hosted database failure to avoid storing messages in a temporary database.
