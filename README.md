# CBS Tracker — Backend

Backend for **The Parbhani Zilha Sahakari Bank Ltd.** CBS bug/requirement
tracker. Replaces the manual "update Excel → forward on WhatsApp" workflow
with a live shared tracker that auto-notifies the vendor team on WhatsApp.

## Stack
- **API:** Python 3.11+, FastAPI
- **Database:** MySQL 8
- **Notifications:** WhatsApp Business Platform (Meta Cloud API)
- **Auth:** JWT with bcrypt-hashed passwords, role-based access
  (`CBS_ADMIN`, `CBS_USER`, `VENDOR_ADMIN`, `VENDOR_DEVELOPER`)

## 1. Set up the database
```bash
mysql -u root -p < schema.sql
```
This creates the `cbs_tracker` database and all tables (`users`, `tickets`,
`ticket_history`, `notification_log`, `notification_recipients`).

After creating tables, add at least one CBS user and one vendor user so
notifications have somewhere to go (via a signup script, or manually):
```sql
INSERT INTO users (full_name, phone_number, email, password_hash, role)
VALUES ('Rahul Deshmukh', '+919822011223', 'rahul@pzbank.in', '<bcrypt-hash>', 'CBS_ADMIN');
```

## 2. Install dependencies
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Configure environment variables
```bash
cp .env.example .env
# then edit .env with your real MySQL credentials and WhatsApp API keys
```

## 4. Set up WhatsApp Business Platform access (required for real notifications)
The app runs and stores data fine without this, but WhatsApp messages will
be logged as `FAILED` (credentials not configured) until you:
1. Create a Meta Business account at business.facebook.com.
2. Create a WhatsApp Business app at developers.facebook.com.
3. Add a phone number to it and generate a permanent access token.
4. Put the token and phone number ID into `.env` as `WHATSAPP_ACCESS_TOKEN`
   and `WHATSAPP_PHONE_NUMBER_ID`.
5. Note: WhatsApp requires an approved **message template** to start a new
   24-hour conversation window with a user. `whatsapp_service.py` currently
   sends free-form text (works only inside an already-open session, e.g.
   right after the recipient messages your business number). For fully
   automatic outbound alerts, create and get Meta's approval for a template
   (e.g. "New ticket {{1}} added: {{2}}") and switch to
   `send_template_message()` — swap this in once your template is approved.

## 5. Run the server
```bash
uvicorn app.main:app --reload
```
API docs (interactive): http://localhost:8000/docs

## Key endpoints
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Login, returns JWT |
| GET | `/api/tickets?view=recent` | List tickets (`recent`, `prev2`, `all`, `solved`, `unsolved`, `progress`) |
| POST | `/api/tickets` | Add new bug/requirement (CBS side) — triggers WhatsApp notify |
| PATCH | `/api/tickets/{id}` | Update status/developer/ETA/remarks (vendor side) — triggers WhatsApp notify |
| POST | `/api/tickets/check-overdue` | Run on a schedule to alert on overdue tickets |
| GET | `/api/dashboard/summary` | Counts for the dashboard stat cards |

## Authentication
All endpoints except `POST /api/auth/login` and `GET /api/health` require a
valid JWT in the `Authorization: Bearer <token>` header. Roles are enforced:
creating tickets requires a CBS role; updating tickets requires a vendor role.
The acting user is taken from the token — never from request parameters.
Set a strong `JWT_SECRET` (see `.env.example`); the app refuses to start
without one.

## Suggested next steps for production
- Put the overdue check on a daily cron job or APScheduler task.
- Host the API (e.g. a small VPS or cloud VM) and MySQL, and point the
  React frontend's API base URL to it.
