# Lead Terminal — Project Document

## Project Overview

**Lead Terminal** is an AI-powered sales intelligence CRM built for a tech agency that offers three service verticals:

| Vertical | Service | Pricing |
|----------|---------|---------|
| **DevShop** | Website/Product/App Development, CRM, Inventory Management, tailored solutions | ₹5-25L one-time |
| **Cold** | Bulk email marketing via in-house ESP infrastructure | ₹2L setup + ₹1.8L/month |
| **Hot** | Social media lead gen (Meta, LinkedIn Sales Navigator) | ₹2L setup + ₹1.8L/month |

The system automates the entire lead lifecycle — from capturing leads via WhatsApp screenshots or Meta Lead Ads, to enriching them with company intelligence, generating AI-powered meeting briefs, and tracking them through the sales pipeline.

---

## Aims & Objectives

### Primary Goals
1. **Automate lead ingestion** — Capture leads from WhatsApp screenshots (OCR) and Meta Lead Ads (CSV) automatically
2. **Deep company intelligence** — Scrape company websites, analyze business models, and identify pain points
3. **AI-powered recommendations** — Use Ollama LLMs to recommend which vertical (DevShop/Cold/Hot) fits each lead
4. **Meeting preparation** — Generate comprehensive meeting briefs with talking points, discovery questions, and strategy
5. **Sales pipeline management** — Track leads from New → Contacted → Meeting Scheduled → Closed
6. **RAG-powered search** — Natural language querying of lead data using vector embeddings
7. **Automated outreach** — Integrate with n8n for Meta webhooks, calendar scheduling, and WhatsApp notifications

### Business Objectives
- Reduce manual lead processing time from hours to seconds
- Increase lead qualification accuracy with AI scoring
- Improve meeting preparation quality with auto-generated briefs
- Automate repetitive tasks (scheduling, reminders, follow-ups)
- Single source of truth for all lead data

---

## What Has Been Done

### Core CRM System ✓

| Feature | Status | Details |
|---------|--------|---------|
| Flask web server | ✅ Complete | `app.py` — REST API + web UI |
| SQLite database | ✅ Complete | 44+ columns on leads, 5 tables |
| Terminal-style UI | ✅ Complete | Neomorphism + Glassmorphism hybrid |
| Dark/Light mode | ✅ Complete | Theme toggle with localStorage persistence |

### Lead Ingestion ✓

| Feature | Status | Details |
|---------|--------|---------|
| OCR from screenshots | ✅ Complete | EasyOCR with post-processing (`SCR`→`5CR`, `ICR`→`₹`) |
| Website scraping | ✅ Complete | Multi-page crawl via `WebCrawler` + `WebsiteScraper` |
| Industry detection | ✅ Complete | Scoring-based (not first-match-wins) |
| CSV pipeline | ✅ Complete | Meta Lead Ads CSV → `csv_to_json.py` → `output.json` → SQLite |
| JSON upload | ✅ Complete | `POST /api/upload-json` |
| API ingestion | ✅ Complete | `POST /api/ingest` (single + bulk) |
| Deduplication | ✅ Complete | Phone + email dedup on all ingestion paths |
| 109 leads imported | ✅ Complete | All with embedding_text populated |

### AI & RAG Pipeline ✓

| Feature | Status | Details |
|---------|--------|---------|
| Ollama integration | ✅ Complete | 5 custom models (base, sales, brief, embeddings) |
| ChromaDB vector store | ✅ Complete | `all-MiniLM-L6-v2` embeddings, persistent storage |
| DuckDuckGo web search | ✅ Complete | Real-time web data for queries |
| Intent classifier | ✅ Complete | 8 intents, 9/9 test cases passing |
| Dual chat modes | ✅ Complete | Internal (leads only) + Web (leads + internet) |
| Context-aware queries | ✅ Complete | Dedicated context builders for stats, industry, stage, lookup, compare |

### Meeting Briefs ✓

| Feature | Status | Details |
|---------|--------|---------|
| AI brief generation | ✅ Complete | `POST /api/brief/<lead_id>` |
| FTS5 full-text search | ✅ Complete | Search across all brief content |
| Version tracking | ✅ Complete | Auto-increment on updates |
| Post-meeting editing | ✅ Complete | Add post-meeting notes |
| 1 brief migrated | ✅ Complete | Somya → Kalidioscope (from DOCX) |

### Authentication & Admin ✓

| Feature | Status | Details |
|---------|--------|---------|
| 4-digit PIN login | ✅ Complete | bcrypt hashing, session-based |
| Default admin user | ✅ Complete | PIN: `0000` |
| Role-based access | ✅ Complete | admin + user roles |
| Audit logging | ✅ Complete | All mutations tracked with user_id + IP |
| Admin page | ✅ Complete | User management, system health, audit log |

### UI Features ✓

| Feature | Status | Details |
|---------|--------|---------|
| Dashboard | ✅ Complete | Stats, industry chart, recent leads |
| Leads table | ✅ Complete | Sorting, filtering, stage management |
| Pipeline view | ✅ Complete | Kanban board (New → Contacted → Meeting → Closed) |
| Global search | ✅ Complete | Filters leads table directly (no chat routing) |
| Generate Brief button | ✅ Complete | Direct API call, no chat panel required |
| Import CSV button | ✅ Complete | Direct API call from dashboard |
| Reload Dataset button | ✅ Complete | Direct API call from dashboard |

---

## What Is Remaining

### High Priority

| Feature | Status | Priority | Est. Time |
|---------|--------|----------|-----------|
| n8n orchestration layer | 🔲 Planned | High | 6 hours |
| Meta Lead Ads webhook | 🔲 Planned | High | 30 min |
| Google Calendar integration | 🔲 Planned | High | 2 hours |
| WhatsApp Business API | 🔲 Planned | High | 1 hour |
| API key authentication | 🔲 Planned | High | 30 min |
| Meetings table + endpoints | 🔲 Planned | High | 1 hour |

### Medium Priority

| Feature | Status | Priority | Est. Time |
|---------|--------|----------|-----------|
| Pre-meeting reminder workflow | 🔲 Planned | Medium | 30 min |
| Reschedule handler | 🔲 Planned | Medium | 30 min |
| Error handling workflow | 🔲 Planned | Medium | 15 min |
| Cloudflare Tunnel setup | 🔲 Planned | Medium | 20 min |
| Dashboard integration status | 🔲 Planned | Medium | 30 min |

### Low Priority / Future

| Feature | Status | Priority | Est. Time |
|---------|--------|----------|-----------|
| LinkedIn enrichment API | 🔲 Planned | Low | 2 hours |
| Email notification support | 🔲 Planned | Low | 1 hour |
| Advanced analytics dashboard | 🔲 Planned | Low | 3 hours |
| Multi-user collaboration | 🔲 Planned | Low | 4 hours |
| Mobile-responsive UI | 🔲 Planned | Low | 2 hours |
| Export to CRM (HubSpot/Salesforce) | 🔲 Planned | Low | 3 hours |

---

## What Has Been Planned: n8n Integration

### Architecture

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

### 5 n8n Workflows Planned

| # | Workflow | Trigger | Action |
|---|----------|---------|--------|
| 1 | Meta Lead Ads Trigger | Webhook from Meta | POST to app ingestion endpoint |
| 2 | Enrichment + Brief | After WF1 | Scrape website → AI analysis → Generate brief |
| 3 | Calendar + Notify | After WF2 | Create Google Meet event → Send WhatsApp confirmation |
| 4 | Pre-meeting Reminder | Cron (every 30 min) | Query upcoming meetings → Send WhatsApp reminders |
| 5 | Reschedule Handler | Form trigger | Update calendar event → Update DB → Send notifications |

### WhatsApp: Meta Cloud API (Recommended)

| Factor | Meta Cloud API | BSP (Twilio/Wati) |
|--------|---------------|-------------------|
| Setup cost | Free | ₹500-5000/mo |
| Per-message | ~₹2-3/conversation | Meta rate + markup |
| n8n support | Native node | HTTP Request |
| Future-proof | Meta's direction | Being deprecated |

### New Endpoints Planned

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/webhook/leads/ingest` | POST | Receive leads from n8n |
| `/api/meetings/schedule` | POST | Create calendar event + store in DB |
| `/api/meetings/upcoming` | GET | Query meetings for reminders |
| `/api/meetings/update` | POST | Update rescheduled meetings |
| `/api/meetings/<id>/cancel` | POST | Cancel meetings |
| `/api/integrations/status` | GET | Show connection status |

### Database Changes Planned

**New table: `meetings`**
```sql
CREATE TABLE meetings (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    calendar_event_id TEXT,
    meet_link TEXT,
    scheduled_at TEXT NOT NULL,
    duration_minutes INTEGER DEFAULT 30,
    status TEXT DEFAULT 'scheduled',
    attendees TEXT DEFAULT '[]',
    reminder_sent INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
```

**New columns on `leads` table:**
- `calendar_event_id` TEXT
- `meet_link` TEXT
- `meeting_scheduled_at` TEXT

---

## Tech Stack

### Backend
- **Python 3.x** — Core language
- **Flask** — Web framework
- **SQLite** — Primary database
- **ChromaDB** — Vector database for RAG
- **Ollama** — Local LLM inference (qwen2.5:7b, nomic-embed-text)

### Frontend
- **HTML/CSS/JS** — Single-page application
- **Neomorphism + Glassmorphism** — UI design system
- **Chart.js** — Data visualization

### AI/ML
- **EasyOCR** — Screenshot text extraction
- **BeautifulSoup4** — HTML parsing
- **Scrapling** — Advanced web scraping
- **Playwright** — Browser automation

### Infrastructure (Planned)
- **n8n (Docker)** — Workflow orchestration
- **Google Calendar API** — Meeting scheduling
- **WhatsApp Business Cloud API** — Client notifications
- **Cloudflare Tunnel** — Public webhook endpoint

---

## Key Files Reference

| File | Purpose |
|------|---------|
| `app.py` | Flask server — API endpoints + web UI |
| `src/database.py` | SQLite CRUD, schema, migrations |
| `src/ingestion.py` | Lead ingestion pipeline |
| `src/rag_engine.py` | RAG pipeline with intent routing |
| `src/vector_store.py` | ChromaDB vector store |
| `src/web_search.py` | DuckDuckGo search wrapper |
| `src/intent_classifier.py` | Query intent detection |
| `src/dataset_builder.py` | LLM-powered lead analysis |
| `src/website_scraper.py` | Multi-page website crawler |
| `src/ocr_engine.py` | EasyOCR with post-processing |
| `src/auth.py` | PIN-based authentication |
| `src/calendar_service.py` | Google Calendar (planned) |
| `src/api_auth.py` | API key auth for n8n (planned) |
| `scripts/csv_import.py` | CSV pipeline importer |
| `scripts/enrich_leads.py` | Batch web enrichment |
| `scripts/regenerate_analysis.py` | Batch AI re-analysis |
| `templates/terminal.html` | CRM dashboard UI |
| `static/terminal.js` | Frontend JavaScript |
| `static/terminal.css` | UI styles |
| `N8N_INTEGRATION_PLAN.md` | n8n integration detailed plan |

---

## Current Database Stats

| Metric | Value |
|--------|-------|
| Total leads | 109 |
| CSV leads | 108 |
| Manual leads | 1 (Kalidioscope) |
| Meeting briefs | 1 |
| Users | 1 (admin) |
| Audit entries | 333+ |
| ChromaDB documents | 109 |
| Industries detected | 10+ |

---

## Timeline

| Phase | Status | Duration |
|-------|--------|----------|
| Phase 1: Core CRM | ✅ Complete | Week 1-2 |
| Phase 2: RAG Pipeline | ✅ Complete | Week 3-4 |
| Phase 3: Meeting Briefs | ✅ Complete | Week 5 |
| Phase 4: Auth & Admin | ✅ Complete | Week 6 |
| Phase 5: UI Redesign | ✅ Complete | Week 7 |
| Phase 6: n8n Integration | 🔲 Planned | Week 8-9 |
| Phase 7: Calendar & WhatsApp | 🔲 Planned | Week 10 |
| Phase 8: Polish & Testing | 🔲 Planned | Week 11 |

---

*Last updated: 1st August 2026*
