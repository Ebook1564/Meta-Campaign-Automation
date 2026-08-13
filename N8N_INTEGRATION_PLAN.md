# n8n Orchestration Layer — Integration Plan

## Architecture Overview

```
Meta Lead Ads Webhook
        │
        ▼
┌─────────────────────┐
│   n8n (Docker)       │
│   localhost:5678     │
└────────┬────────────┘
         │ HTTP Request
         ▼
┌─────────────────────┐     ┌──────────────────┐
│   Lead Terminal App  │────▶│  SQLite + ChromaDB │
│   localhost:5000     │     └──────────────────┘
└────────┬────────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌────────┐ ┌────────┐
│Google  │ │WhatsApp│
│Calendar│ │Business│
│  API   │ │ Cloud  │
└────────┘ └────────┘
```

**Network:** n8n (Docker) and your app are on the same machine. Internal calls go to `http://host.docker.internal:5000` or your machine's local IP.

**External access:** Only n8n's webhook endpoint needs public access (for Meta webhooks). Use **Cloudflare Tunnel** (free, stable).

---

## WhatsApp Business API: Meta Cloud API (Direct)

### Why Cloud API over BSP

| Factor | Meta Cloud API (Direct) | BSP (Twilio/Wati/Gupshup) |
|--------|------------------------|---------------------------|
| **Setup cost** | Free | ₹500-5000/mo subscription |
| **Per-message fee** | Meta's rate only (~₹2-3/conversation in India) | Meta's rate + BSP markup |
| **n8n support** | Native `WhatsApp Business Cloud` node | Usually HTTP Request node |
| **Feature access** | First to get new features | Weeks/months behind |
| **Future-proof** | Meta's official direction | On-Premise API being deprecated |

### Setup Requirements

1. **Meta Business Manager** — Verify your business
2. **Meta Developer Account** — Create app, add WhatsApp product
3. **Permanent Access Token** — Generate from System User (not temporary token)
4. **Phone Number ID** — Your WhatsApp Business number
5. **Business Account ID** — Your WABA ID
6. **Message Templates** — Pre-approved templates for outbound messages

### n8n WhatsApp Node Operations

- **Send** — Text, media, location, contacts
- **Send Template** — Pre-approved templates (for outbound messages)
- **Send and Wait for Response** — Pause workflow until user replies (great for reschedule flow)

---

## Phase 1: App Foundation

### 1.1 API Key Authentication

Current auth is session/cookie-based — n8n can't use that. Add API key auth alongside session auth.

**New file: `src/api_auth.py`**
- Generate and store API keys in `settings` table
- Middleware: check `X-API-Key` header OR session cookie
- One API key per integration (n8n, external tools)

**Changes to `app.py`:**
- Add `@api_key_required` decorator (alternative to `@login_required`)
- Apply to webhook endpoints only
- Session auth remains for web UI

### 1.2 New Endpoints

| Endpoint | Method | Auth | Purpose |
|----------|--------|------|---------|
| `/api/webhook/leads/ingest` | POST | API Key | Receive leads from n8n (Meta webhook data) |
| `/api/meetings/schedule` | POST | API Key | Create Google Calendar event + store in DB |
| `/api/meetings/upcoming` | GET | API Key | Query meetings in next N hours (for reminders) |
| `/api/meetings/update` | POST | API Key | Update rescheduled meetings |
| `/api/meetings/<id>/cancel` | POST | API Key | Cancel meetings |
| `/api/integrations/status` | GET | Login | Show n8n/Google/WhatsApp connection status |

### 1.3 Database Changes

**New table: `meetings`**
```sql
CREATE TABLE IF NOT EXISTS meetings (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    calendar_event_id TEXT,
    meet_link TEXT,
    scheduled_at TEXT NOT NULL,
    duration_minutes INTEGER DEFAULT 30,
    status TEXT DEFAULT 'scheduled',  -- scheduled/completed/cancelled/rescheduled
    attendees TEXT DEFAULT '[]',  -- JSON array of emails
    reminder_sent INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT,
    FOREIGN KEY (lead_id) REFERENCES leads(id)
);
```

**Add columns to `leads` table:**
- `calendar_event_id` TEXT
- `meet_link` TEXT
- `meeting_scheduled_at` TEXT

### 1.4 Google Calendar Integration

**New file: `src/calendar_service.py`**
- OAuth2 authentication with Google Calendar API
- Create events with Google Meet links (`conferenceDataVersion=1`)
- Update/cancel events
- Query upcoming events

**Setup requirements:**
1. Google Cloud project with Calendar API enabled
2. OAuth2 credentials (Desktop app type)
3. `credentials.json` → `token.json` on first auth

**Key code pattern for Meet links:**
```python
event = {
    'summary': summary,
    'start': {'dateTime': start_dt.isoformat(), 'timeZone': timezone},
    'end': {'dateTime': end_dt.isoformat(), 'timeZone': timezone},
    'attendees': [{'email': e} for e in attendees],
    'conferenceData': {
        'createRequest': {
            'requestId': str(uuid.uuid4()),
            'conferenceSolutionKey': {'type': 'hangoutsMeet'}
        }
    },
    'reminders': {'useDefault': True}
}

# conferenceDataVersion=1 as QUERY PARAMETER is required!
result = service.events().insert(
    calendarId='primary',
    body=event,
    conferenceDataVersion=1,  # <-- THIS is the key
    sendUpdates='all'
).execute()
```

---

## Phase 2: n8n Workflows

### Workflow 1: Meta Lead Ads Trigger

```
[Meta Lead Ads Webhook] → [HTTP Request: POST /api/webhook/leads/ingest] → [IF success] → [Trigger Workflow 2]
```

**Nodes:**
1. **Webhook** — Receives Meta lead data (name, company, website, phone, email, meeting time)
2. **HTTP Request** — POST to `http://host.docker.internal:5000/api/webhook/leads/ingest`
3. **IF** — Check response status
4. **Execute Workflow** — Trigger enrichment workflow

**Meta setup:**
- Create Meta App with `leads_retrieval` permission
- Connect Facebook Page
- Subscribe to Lead Ads webhook
- Webhook URL: Your n8n public URL (via Cloudflare Tunnel)

### Workflow 2: Enrichment + Brief Generation

```
[Trigger from WF1] → [HTTP: GET /api/leads/<id>] → [HTTP: POST /api/enrich/<id>] → [Wait] → [HTTP: POST /api/brief/<id>] → [Execute WF3]
```

**Nodes:**
1. **Execute Workflow Trigger** — Receives lead_id from Workflow 1
2. **HTTP Request** — GET lead details from app
3. **HTTP Request** — POST `/api/enrich/<lead_id>` (triggers website scraping + AI analysis)
4. **Wait** — Wait 30 seconds for enrichment to complete
5. **HTTP Request** — POST `/api/brief/<lead_id>` (generates meeting brief)
6. **Execute Workflow** — Trigger calendar + notification workflow

### Workflow 3: Calendar + Notify

```
[Trigger from WF2] → [Google Calendar: Create Event] → [HTTP: POST /api/meetings/schedule] → [WhatsApp: Send Confirmation]
```

**Nodes:**
1. **Execute Workflow Trigger** — Receives lead data + brief
2. **Google Calendar** — Create event with Google Meet link
   - Title: "Meeting: {name} - {company}"
   - Time: From lead's `meeting_time` field
   - Duration: 30 minutes
   - Attendees: Lead email + internal team email
   - Conference Data: Google Meet (auto-generated link)
3. **HTTP Request** — POST `/api/meetings/schedule` to store event ID + Meet link in DB
4. **WhatsApp Business** — Send confirmation to client
   - Template: Meeting confirmation with Meet link
5. **WhatsApp Business** — Send notification to internal team

### Workflow 4: Pre-meeting Reminder

```
[Schedule Trigger: Every 30 min] → [HTTP: GET /api/meetings/upcoming?hours=2] → [Split] → [WhatsApp: Send Reminder]
```

**Nodes:**
1. **Schedule Trigger** — Cron: every 30 minutes
2. **HTTP Request** — GET `/api/meetings/upcoming?hours=2&reminder_sent=0`
3. **Split In Batches** — Process each meeting
4. **IF** — Check if meeting is within reminder window
5. **WhatsApp Business** — Send reminder to client
6. **WhatsApp Business** — Send reminder to internal team
7. **HTTP Request** — Mark `reminder_sent=1` in DB

### Workflow 5: Reschedule Handler

```
[Form Trigger] → [Google Calendar: Update Event] → [HTTP: POST /api/meetings/update] → [WhatsApp: Send Updated Confirmation]
```

**Nodes:**
1. **Form Trigger** — Reschedule form link (embedded in confirmation email)
   - Fields: Meeting ID, New Date, New Time, Reason
2. **Google Calendar** — Update event with new time
3. **HTTP Request** — POST `/api/meetings/update` to update DB
4. **WhatsApp Business** — Send updated confirmation to client
5. **WhatsApp Business** — Send update notification to internal team

---

## Phase 3: Error Handling & Monitoring

### Error Trigger Workflow
```
[Error Trigger] → [WhatsApp: Send Alert to Admin]
```

Catches failures in any workflow and sends WhatsApp notification to admin.

### Dashboard Integration
Add to the admin page:
- n8n workflow status (last run, success/fail)
- Google Calendar connection status
- WhatsApp Business connection status
- Upcoming meetings list
- Recent Meta leads received

---

## Implementation Order

| Step | What | Files | Est. Time |
|------|------|-------|-----------|
| 1 | API key auth system | `src/api_auth.py`, `app.py` | 30 min |
| 2 | Database migrations (meetings table + lead columns) | `src/database.py`, `scripts/migrate_meetings.py` | 20 min |
| 3 | Google Calendar service | `src/calendar_service.py` | 45 min |
| 4 | Meeting API endpoints | `app.py` | 30 min |
| 5 | Webhook ingestion endpoint | `app.py` | 20 min |
| 6 | Integration status endpoint | `app.py` | 15 min |
| 7 | n8n Workflow 1: Meta trigger | n8n UI | 30 min |
| 8 | n8n Workflow 2: Enrichment | n8n UI | 30 min |
| 9 | n8n Workflow 3: Calendar + Notify | n8n UI | 45 min |
| 10 | n8n Workflow 4: Reminders | n8n UI | 30 min |
| 11 | n8n Workflow 5: Reschedule | n8n UI | 30 min |
| 12 | Error handling workflow | n8n UI | 15 min |
| 13 | Cloudflare Tunnel setup | Config | 20 min |
| 14 | Dashboard integration status | `templates/terminal.html`, `static/terminal.js` | 30 min |

**Total: ~6 hours**

---

## Pre-requisites (User Setup)

Before implementation, you need to set up:

### 1. Google Cloud Project
- Enable Calendar API
- Create OAuth2 credentials (Desktop app type)
- Download `credentials.json`

### 2. Meta Developer Account
- Create App with `leads_retrieval` permission
- Connect Facebook Page
- Get Lead Ads webhook URL

### 3. WhatsApp Business Cloud API
- Meta Business Manager → WhatsApp → Get Phone Number ID, Business Account ID
- Generate Permanent Access Token
- Create message templates (meeting confirmation, reminder, reschedule)

### 4. Cloudflare Tunnel (for Meta webhooks)
- Install `cloudflared`
- Create tunnel pointing to `http://localhost:5678` (n8n)

---

## Message Templates (WhatsApp)

### Meeting Confirmation
```
Hi {name},

Your meeting with DevShop has been scheduled:

📅 Date: {date}
🕐 Time: {time}
📹 Meet Link: {meet_link}

Meeting Brief: {brief_summary}

See you there!
```

### Pre-meeting Reminder
```
Hi {name},

Reminder: You have a meeting in {hours} hour(s).

📅 Date: {date}
🕐 Time: {time}
📹 Meet Link: {meet_link}

See you soon!
```

### Reschedule Confirmation
```
Hi {name},

Your meeting has been rescheduled:

📅 New Date: {new_date}
🕐 New Time: {new_time}
📹 Meet Link: {new_meet_link}

Reason: {reason}

See you at the new time!
```

---

## Environment Variables

```env
# Google Calendar
GOOGLE_CREDENTIALS_PATH=credentials.json
GOOGLE_TOKEN_PATH=token.json
GOOGLE_CALENDAR_ID=primary

# WhatsApp Business Cloud API
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
WHATSAPP_BUSINESS_ACCOUNT_ID=your_waba_id
WHATSAPP_ACCESS_TOKEN=your_permanent_access_token
WHATSAPP_API_VERSION=v18.0

# n8n
N8N_BASE_URL=http://localhost:5678
N8N_API_KEY=your_n8n_api_key

# App API Key for n8n
APP_API_KEY=generate_a_secure_random_key

# Cloudflare Tunnel (for Meta webhooks)
TUNNEL_HOSTNAME=your-tunnel.trycloudflare.com
```

---

## Summary

This plan integrates:
- **Meta Lead Ads** → Automatic lead ingestion via n8n webhook
- **Google Calendar** → Meeting scheduling with Google Meet links
- **WhatsApp Business** → Client notifications and reminders
- **Your existing app** → Enrichment, brief generation, RAG pipeline

All orchestrated through n8n, with your app as the single source of truth.
