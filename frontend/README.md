# AI Personal Assistant frontend

React + TypeScript + Vite UI for the FastAPI backend.

## Local development

1. Start the backend from the `backend` directory:

   ```bash
   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. Start the frontend from this directory:

   ```bash
   npm ci
   npm run dev
   ```

3. Open the Vite URL (normally `http://localhost:5173`).

Vite proxies `/api/*` to `http://127.0.0.1:8000`. Override the target with
`VITE_BACKEND_URL` if your backend runs elsewhere.

For a separately hosted API, set `VITE_API_BASE_URL`, for example:

```env
VITE_API_BASE_URL=http://localhost:8000/api
```

Do not set both variables unless you understand the distinction:
`VITE_BACKEND_URL` changes the development proxy target; `VITE_API_BASE_URL`
changes the browser's API base URL directly.

## Docker

The Docker image serves the built frontend with nginx. `nginx.conf` proxies
`/api/*` to the Docker service named `backend` on port `8000`. Ensure your
Docker Compose backend service is named `backend`, or update `nginx.conf` to
match your service name.

## Backend API contract

The frontend calls these backend routes:

- `POST /api/chat`
- `POST /api/chat/{conversation_id}/message`
- `GET /api/chat/{conversation_id}/history`
- `POST /api/chat/{conversation_id}/feedback`
- `GET|POST /api/tasks`, `PUT|DELETE /api/tasks/{task_id}`
- `GET /api/documents`, `POST /api/documents/upload`, `POST /api/documents/search`,
  `DELETE /api/documents/{document_id}`
- `GET|POST /api/calendar`, `GET|DELETE /api/calendar/{event_id}`
- `GET /api/workflow/{run_id}/status`

The current backend uses `user_id=1` as the MVP default. The client sends that
value explicitly so it can be replaced by a real authenticated user ID later.

## Notes

- Calendar data is currently held in backend memory; it is not persistent and
  is not a Google Calendar integration.
- The UI checks workflow status to detect paused approval requests. The backend
  must include a valid `run_id` in the assistant message metadata for this
  status check to work.
- Run `npm run build` to type-check and build the production bundle.
