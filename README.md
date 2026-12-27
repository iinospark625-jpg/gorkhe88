# GORKHE Backend (Python / FastAPI)

Lightweight Python backend built strictly for the existing GORKHE UI/UX (Dashboard, Report a Scam, Message Scanner, Link Scanner, Notifications, and Settings).

## Structure

- `config.py` — Paths, 5MB upload limits, allowed file types, and UI option constants.
- `database.py` — SQLite (WAL mode) schema, parameterized queries, and initial seed data matching the UI.
- `schemas.py` — Pydantic request/response models matching the frontend fields.
- `scanner.py` — Message Scanner and Link Scanner threat scoring engines.
- `security.py` — `scrypt` password hashing (stdlib) and validated file upload/path handling.
- `main.py` — FastAPI server, REST/SSE endpoints, and static serving for the existing frontend.
- `test_api.py` — Automated API tests.

## Quick Start

Requires Python 3.11+. From the project root (`gorkhe/`):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

- App UI: `http://127.0.0.1:8000/`
- Interactive API docs: `http://127.0.0.1:8000/docs`
- Run tests: `pip install httpx` then `python -m unittest backend/test_api.py`

## Environment Variables (Optional)

| Variable | Default | Purpose |
| --- | --- | --- |
| `GORKHE_DB_PATH` | `backend/data/gorkhe.db` | SQLite database file path |
| `GORKHE_CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins for desktop/mobile/web clients |
| `GORKHE_DEFAULT_PASSWORD` | `Gorkhe@12345` | Initial password hashed into the seeded local profile on first run |

## API Endpoints

| Screen | Method | Path | Description |
| --- | --- | --- | --- |
| Health | `GET` | `/api/health` | Service health check |
| Dashboard | `GET` | `/api/dashboard` | `totalScamsReported`, `totalReportedToday`, `unreadNotificationsCount` |
| Dashboard | `GET` | `/api/reports` | Live feed with `?category=&q=&page=&limit=` |
| Dashboard | `GET` | `/api/reports/stream` | SSE stream for real-time `LIVE` updates |
| Dashboard | `GET` | `/api/reports/{report_id}` | Report details for the View Details modal |
| Dashboard | `PATCH` | `/api/reports/{report_id}/block` | Toggle or set `blocked` status |
| Report Scam | `POST` | `/api/reports` | Submit scam report (`multipart/form-data`, optional 5MB `evidence` file) |
| Report Scam | `GET` | `/api/reports/{report_id}/evidence` | Download uploaded evidence file |
| Message Scanner | `POST` | `/api/scan/message` | Scan message text with optional `autoReport` |
| Link Scanner | `POST` | `/api/scan/link` | Scan URL/domain with optional `autoReport` |
| Notifications | `GET` | `/api/notifications` | List alert popover notifications |
| Notifications | `DELETE` | `/api/notifications` | Clear all notifications |
| Settings | `GET` | `/api/settings` | Get user profile & preferences |
| Settings | `PUT` | `/api/settings` | Save profile changes |
| Settings | `POST` | `/api/settings/avatar` | Upload new profile photo (max 5MB) |
| Settings | `GET` | `/api/uploads/avatars/{filename}` | Serve uploaded profile photo |
| Settings | `POST` | `/api/settings/password` | Verify current password and update hash |
