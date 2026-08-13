# Lead Terminal — Architecture & Developer Guide

## System Overview

Lead Terminal is an AI-powered sales intelligence CRM that:
1. Extracts lead data from WhatsApp screenshots (OCR)
2. Scrapes company websites for deep intelligence
3. Generates meeting briefs using Ollama LLMs
4. Provides a terminal-style chat interface for querying leads
5. Imports leads from Meta Lead Ads CSV exports

---

## Directory Structure

```
meta campaign automation/
├── app.py                          # Flask server — API endpoints + CLI commands
├── csv_to_json.py                  # CSV → JSON transformer with feature engineering
├── output.json                     # Enriched CSV leads (24 fields each)
├── requirements.txt                # Python dependencies
│
├── src/                            # Core modules
│   ├── database.py                 # SQLite CRUD, schema, migrations
│   ├── ingestion.py                # Lead ingestion pipeline (validate → dedup → scrape → store)
│   ├── dataset_builder.py          # founders/ → JSONL + CSV + recommendation engine
│   ├── rag_engine.py               # RAG pipeline (embeddings + cosine search + generation)
│   ├── ollama_client.py            # Ollama API wrapper (embed, generate, list_models)
│   ├── website_scraper.py          # Multi-page website crawler with page classification
│   ├── web_crawler.py              # URL discovery (sitemap + nav link crawl)
│   ├── ocr_engine.py               # EasyOCR with post-processing fixes
│   ├── data_parser.py              # WhatsApp screenshot field extraction
│   ├── doc_generator.py            # Meeting brief DOCX generation
│   ├── main.py                     # CLI entry point (5-step workflow)
│   ├── linkedin_scraper.py         # LinkedIn scraping (deprecated)
│   ├── people_search.py            # People search API
│   ├── web_researcher.py           # Web research module
│   ├── browser_automation.py       # Browser automation utilities
│   ├── cache_manager.py            # Caching layer
│   ├── folder_monitor.py           # File system monitoring
│   └── add_cache_entry.py          # Cache entry utility
│
├── scripts/                        # Utility scripts
│   ├── csv_import.py               # CSV pipeline → SQLite importer
│   └── migrate_to_sqlite.py        # JSONL → SQLite migration
│
├── templates/                      # HTML templates
│   ├── terminal.html               # CRM dashboard + chat interface
│   └── Meeting Brief.docx          # DOCX template
│
├── static/                         # Frontend assets
│   ├── terminal.css                # Dark theme UI styles
│   └── terminal.js                 # CRM views, chat, stage management
│
├── data/                           # Runtime data (gitignored)
│   └── leads.db                    # SQLite database (primary data store)
│
├── datasets/                       # Exported datasets
│   ├── leads_rag.jsonl             # RAG backup dataset
│   └── leads_crm.csv               # Flat CRM export
│
├── founders/                       # Per-founder data folders
│   └── {name}/
│       ├── ocr_extracted.json      # Raw OCR data
│       ├── website_data.json       # Scraped website intelligence
│       ├── founder_linkedin.json   # Founder LinkedIn data
│       └── company_linkedin.json   # Company LinkedIn data
│
├── input/                          # WhatsApp screenshots
├── output/                         # Processed output files
├── processed/                      # Already-processed screenshots
│
├── Modelfile-lead-terminal         # Ollama base model system prompt
├── Modelfile-sales-assistant       # Ollama sales assistant system prompt
└── Modelfile-brief-generator       # Ollama brief generator system prompt
```

---

## Data Flow

### Flow 1: Manual Lead Ingestion (WhatsApp Screenshot)

```
WhatsApp Screenshot
    ↓
ocr_engine.py (EasyOCR)
    ↓
data_parser.py (field extraction)
    ↓
main.py (5-step workflow)
    ↓
    ├── website_scraper.py (multi-page crawl)
    ├── dataset_builder.py (analysis + recommendation)
    └── doc_generator.py (meeting brief)
    ↓
founders/{name}/ (data folders)
    ↓
ingestion.py → database.py → SQLite
    ↓
dataset_builder.py → datasets/leads_rag.jsonl (backup)
```

### Flow 2: CSV Pipeline (Meta Lead Ads)

```
Meta Lead Ads CSV Export
    ↓
csv_to_json.py (feature engineering)
    ↓
output.json (24 fields per lead)
    ↓
scripts/csv_import.py (clean + map + dedup)
    ↓
database.py → SQLite
    ↓
app.py (/import-csv command)
    ↓
rag_engine.py → UI refresh
```

### Flow 3: API/Webhook Ingestion

```
External System (n8n, Zapier, custom)
    ↓ POST /api/ingest
app.py
    ↓
ingestion.py
    ↓
    ├── website_scraper.py (if website provided)
    └── database.py → SQLite
```

---

## Database Schema (SQLite)

### Table: `leads` (43 columns)

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT PK | Lead ID (name_company format) |
| `created_at` | TEXT | ISO timestamp |
| `name` | TEXT | Contact name |
| `phone` | TEXT UNIQUE | Phone number (10-digit) |
| `email` | TEXT | Email address |
| `company` | TEXT | Company name |
| `website` | TEXT | Website URL |
| `business_model` | TEXT | B2B/B2C/Service Based |
| `turnover` | TEXT | Annual turnover (₹1CR-5CR format) |
| `lead_gen_methods` | TEXT | Lead generation method |
| `meeting_time` | TEXT | Meeting time string |
| `industry` | TEXT | Industry classification |
| `location` | TEXT | City/region |
| `about_us` | TEXT | Company description |
| `services` | TEXT | JSON array of services |
| `target_customers` | TEXT | JSON array |
| `social_links` | TEXT | JSON array of URLs |
| `team` | TEXT | JSON array of team members |
| `pain_points` | TEXT | JSON array of pain points |
| `growth_opps` | TEXT | JSON array of opportunities |
| `competitors` | TEXT | JSON array of competitors |
| `discovery_questions` | TEXT | JSON object |
| `software_opportunity` | TEXT | JSON object |
| `recommendation` | TEXT | JSON object (verticals + confidence) |
| `positioning` | TEXT | Meeting positioning strategy |
| `meeting_strategy` | TEXT | Meeting strategy |
| `key_talking_points` | TEXT | JSON array |
| `stage` | TEXT | Pipeline stage |
| `confidence` | TEXT | High/Medium/Low |
| `confidence_score` | INTEGER | 0-6 score |
| `source` | TEXT | Ingestion source |
| `embedding_text` | TEXT | Text for RAG embeddings |
| **CSV Pipeline Fields** | | |
| `lead_source` | TEXT | "Meta FB" / "Meta IG" |
| `platform` | TEXT | "fb" / "ig" |
| `turnover_tier` | TEXT | "A" / "B" / "C" |
| `turnover_range` | TEXT | JSON [min, max] in CR |
| `lead_freshness` | TEXT | "hot" / "warm" / "cold" |
| `lead_age_hours` | REAL | Hours since creation |
| `meeting_date` | TEXT | ISO date string |
| `meeting_status` | TEXT | "scheduled" / "missed" / "unknown" |
| `is_corporate_email` | INTEGER | 0/1 boolean |
| `linkedin_score` | INTEGER | 0-3 score |
| `company_linkedin` | TEXT | LinkedIn company URL |
| `personal_linkedin` | TEXT | LinkedIn personal URL |

### Table: `interactions`
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `lead_id` | TEXT FK | References leads.id |
| `action` | TEXT | Action type |
| `details` | TEXT | Action details |
| `created_at` | TEXT | ISO timestamp |

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | CRM dashboard |
| POST | `/api/chat` | Chat with AI (message, view, model) |
| POST | `/api/ingest` | Ingest lead(s) via webhook |
| POST | `/api/upload-json` | Upload JSON file |
| GET | `/api/leads` | List all leads |
| GET | `/api/leads/<id>` | Get lead detail |
| PUT | `/api/leads/<id>/stage` | Update pipeline stage |
| GET | `/api/stats` | Dashboard statistics |
| GET | `/api/ollama-status` | Ollama connection status |
| GET | `/api/download/<path>` | Download file |

---

## Slash Commands (Chat)

| Command | Description |
|---------|-------------|
| `/help` | Show help |
| `/leads` | List all leads |
| `/lead <name>` | Show lead details |
| `/industry <type>` | Filter by industry |
| `/search <query>` | Natural language search |
| `/brief <company>` | Generate meeting brief |
| `/compare <A> vs <B>` | Compare companies |
| `/stats` | Dashboard statistics |
| `/ingest <json>` | Ingest lead from JSON |
| `/import-csv` | Import from output.json |
| `/stage <name> <stage>` | Update pipeline stage |
| `/reload` | Reload dataset |
| `/export` | Download CRM CSV |

---

## AI/Ollama Integration

### Models

| Model | Purpose | Modelfile |
|-------|---------|-----------|
| `qwen2.5:7b` | Base generation | — |
| `nomic-embed-text` | Embeddings | — |
| `lead-terminal` | Base lead assistant | `Modelfile-lead-terminal` |
| `lead-terminal-sales` | Sales qualification | `Modelfile-sales-assistant` |
| `lead-terminal-brief` | Meeting briefs | `Modelfile-brief-generator` |

### RAG Pipeline

```
Query → Embed (nomic-embed-text) → Cosine Similarity → Top-K Context → Generate (qwen2.5:7b)
```

---

## CSV Pipeline Feature Engineering

### Input Fields (from Meta Lead Ads CSV)
- `full_name`, `email`, `Phone Number`, `Company Name`, `Website`
- `Company LinkedIn`, `LinkedIn`, `platform`, `created_time`
- `pick_a_time_that_works_best_for_you!`, `what's_your_company's_turnover?`
- `Meeting Brief`, `Linkedin Req sent`, `is_organic`

### Engineered Fields (output.json)
| Field | Logic |
|-------|-------|
| `turnover_range` | Numeric [min, max] from range string |
| `turnover_tier` | A (>5CR), B (1-5CR), C (<1CR) |
| `lead_age_hours` | Hours since creation |
| `lead_freshness` | hot (<24h), warm (<72h), cold (>72h) |
| `meeting_date` | Parsed date string |
| `meeting_status` | scheduled/missed/unknown |
| `email_domain` | Domain extraction |
| `is_corporate_email` | Non-personal domain |
| `linkedin_score` | 0-3 (company + personal + req_sent) |
| `lead_source` | "Meta FB" / "Meta IG" |

---

## Frontend Architecture

### Views
1. **Dashboard** — Stats, industry chart, recent leads, ingestion tools
2. **Leads** — Table with sorting, filtering, stage management
3. **Companies** — Card grid of companies
4. **Pipeline** — Kanban board (New → Contacted → Meeting → Closed)
5. **Analytics** — Industry/stage/confidence charts

### Chat Panel
- Slide-out panel on right
- Model selector (4 options)
- Command history (arrow keys)
- Real-time responses

---

## Running the System

### Start Server
```bash
python app.py
# Server runs at http://localhost:5000
```

### Import CSV Leads
```bash
# 1. Run CSV transformer
python csv_to_json.py

# 2. Import via chat command
/import-csv

# Or run directly
python scripts/csv_import.py --json output.json --db data/leads.db
```

### Rebuild Ollama Models
```bash
ollama create lead-terminal -f Modelfile-lead-terminal
ollama create lead-terminal-sales -f Modelfile-sales-assistant
ollama create lead-terminal-brief -f Modelfile-brief-generator
```

---

## Key Design Decisions

1. **SQLite over JSONL** — SQLite provides ACID compliance, deduplication, and fast queries. JSONL is kept as backup.

2. **Fallback ingestion** — CSV imports skip website scraping (30+ min for 100 leads) and use `_build_fallback_lead()` for instant import.

3. **Idempotent imports** — Re-running `/import-csv` skips existing leads (dedup by phone/email).

4. **Scoring-based industry detection** — Prevents false positives by weighing keyword matches instead of first-match-wins.

5. **Modular Ollama models** — Separate models for sales qualification, brief generation, and base queries.
