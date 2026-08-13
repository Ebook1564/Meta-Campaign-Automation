# UI Generation Prompt — Neomorphism + Glassmorphism Tech CRM

Use this as a design brief / prompt for an AI UI generator, designer, or frontend build.

---

## Prompt

Design a **Neomorphism + Glassmorphism hybrid interface** for a lead-generation and CRM web application. The aesthetic should feel premium, soft, and futuristic — combining the tactile, extruded depth of neomorphism (soft shadows, raised/inset surfaces) with the frosted, translucent layering of glassmorphism (blurred glass panels, light borders, floating cards over a gradient backdrop). This should read as a modern SaaS product for a design-conscious tech team — calm and physical rather than harsh or "hacker terminal."

### Genre & Mood
- Soft, light-diffused surfaces that appear molded from the same material as the background (neomorphism)
- Frosted-glass panels with backdrop-blur, subtle transparency, and thin luminous borders floating above a soft gradient canvas (glassmorphism)
- Ambient, breathable, low-contrast base with color used sparingly as accents and glows rather than saturating whole surfaces
- Rounded geometry throughout — pill buttons, large corner radii (16–28px), no sharp edges
- Light source implied from the top-left, consistent across all shadow pairs
- Optional light/dark theme toggle: light mode uses warm off-white neomorphic base (#e6e7ee); dark mode uses deep frosted navy/charcoal glass (#1b1e2b) with glowing accents

### Layout Structure
```
┌─────────────┬──────────────────────────────┬──────────────┐
│  Sidebar    │  Main Content Area            │  Chat Panel  │
│  (240px,    │  (flex: 1, gradient canvas)   │  (420px,     │
│  floating   │                               │   glass      │
│  glass rail)│  • Header w/ glass search bar │   slide-in)  │
│             │  • Stat cards (4-col, neo-    │              │
│  • Brand    │    morphic raised tiles)      │  • Model     │
│  • Nav      │  • Industry chart (glass card)│    selector  │
│    - Dash   │  • Recent leads (glass list)  │    (glass    │
│    - Leads  │  • Ingestion section (JSON    │    dropdown) │
│    - Co's   │    upload + webhook, neo-     │  • Message   │
│    - Pipe   │    morphic drop zone)         │    bubbles   │
│    - Ana's  │  • OR Leads table (glass rows)│    (neo-     │
│             │  • OR Companies grid (neo-    │    morphic   │
│  Footer:    │    morphic floating cards)    │    pill      │
│  connection │  • OR Pipeline board (glass   │    shape)    │
│  status pill│    columns, neomorphic cards) │  • Input w/  │
│             │  • OR Analytics (glass bars   │    soft inset│
│             │    w/ glow fill)              │    field     │
│             │  • Modal overlay (frosted     │              │
│             │    glass, blurred backdrop)   │              │
└─────────────┴──────────────────────────────┴──────────────┘
```

### 5 Views
| View | Description |
|---|---|
| **Dashboard** | 4 neomorphic stat tiles (Total Leads, Industries, Top Turnover, AI Status) with soft dual shadows; glass card housing the industry distribution chart; recent-leads glass list with hover-lift; ingestion section with a neomorphic inset drop zone for JSON upload and a glass pill showing the webhook endpoint |
| **Leads** | 9-column data table on a glass surface with soft-blurred row dividers, neomorphic status/tier badges (raised pill shape), and a floating CSV export button with hover glow |
| **Companies** | Card grid of frosted-glass company cards, each with a soft neomorphic icon badge for industry, turnover shown as an embossed numeral, and a glowing recommendation badge |
| **Pipeline** | 4-column Kanban on glass column backgrounds; each lead card is a small neomorphic tile that lifts and gains a glass highlight on drag/hover; count badges as glowing soft-shadow circles |
| **Analytics** | 2-column grid of glass panels containing horizontal bar charts; bar fills use a soft gradient glow, track backgrounds are inset neomorphic grooves |

### Key UI Components
| Component | Description |
|---|---|
| Sidebar | Floating frosted-glass rail with rounded outer edge, neomorphic active-nav pill (inset when active, raised on hover), brand mark, and a soft glowing status dot in the footer |
| Search Box | Glass pill input with backdrop blur, soft inset shadow, and a subtle icon glow on focus |
| AI Assistant Toggle | Circular neomorphic button, raised by default, inverts to inset "pressed" state when the chat panel is open |
| Chat Panel | Glass slide-in panel with blurred backdrop over the main content; model-selector as a glass dropdown; message bubbles alternate between neomorphic (assistant, raised) and glass (user, translucent) shapes; animated soft-glow typing dots |
| Lead Modal | Centered frosted-glass overlay (600px) over a blurred/dimmed backdrop; editable fields as neomorphic inset inputs; primary actions (Save/Enrich/Generate Brief/Close) as raised pill buttons with glow-on-hover |
| Stat Cards | Neomorphic raised tiles, large embossed numerals, soft uppercase micro-labels, accent glow ring around the AI-status tile |
| Data Table | Glass surface, alternating soft-transparent row tints, neomorphic pill badges for source/tier/meeting/stage/confidence |
| Pipeline Board | Glass column backgrounds with neomorphic lead cards; subtle lift + glass sheen on drag |
| Ingestion Cards | 3-column grid (collapses to 1-col) — neomorphic inset drop zone for upload, glass card for webhook URL with copy-button glow |

### Color System
| Token | Hex | Usage |
|---|---|---|
| `--primary` | `#f72fa7` | Accent glows, active states, chat bubbles, primary CTAs |
| `--secondary` | `#7faef2` | Secondary tags, links, chart accents |
| `--green` | `#00e676` | Positive status, online indicators |
| `--amber` | `#ffc107` | Warnings, medium-confidence badges |
| `--red` | `#ff5252` | Errors, low-confidence badges |
| `--purple` | `#b388ff` | Closed-stage tags, alt source badges |
| `--bg-base` (light) | `#e6e7ee` | Neomorphic canvas base |
| `--bg-base` (dark) | `#1b1e2b` | Dark-mode canvas base |
| `--glass-fill` | `rgba(255,255,255,0.08–0.15)` | Glass panel fill over backdrop-blur |
| `--glass-border` | `rgba(255,255,255,0.2)` | 1px luminous glass edge |
| `--shadow-light` | `rgba(255,255,255,0.7)` (light mode) | Neomorphic raised highlight |
| `--shadow-dark` | `rgba(163,177,198,0.6)` (light) / `rgba(0,0,0,0.5)` (dark) | Neomorphic recessed shadow |

### Effects & Interactions
| Effect | Implementation |
|---|---|
| Neomorphic raised surface | Dual box-shadow: light source top-left highlight + bottom-right dark shadow, same-hue background |
| Neomorphic inset/pressed | Shadow pair inverted (inset) for active/selected/pressed states |
| Glass panel | `backdrop-filter: blur(16–24px)`, low-opacity fill, 1px translucent border, faint drop shadow for depth |
| View transitions | fadeIn + slight scale (0.98→1) over 0.25s |
| Chat messages | msgIn keyframe — translateY(8px)→0 with opacity fade, 0.2s |
| Typing indicator | 3 soft-glow dots, staggered pulse animation, 1.2s infinite |
| Chat panel slide | cubic-bezier(0.4,0,0.2,1) transition with glass blur fading in |
| Hover states | Card lifts 2–4px, shadow softens/expands, optional accent glow ring |
| Button press | Raised → inset transition (~0.15s) to simulate physical press |
| Scrollbar | Thin (4–6px), rounded, low-opacity glass thumb |

### Tech Stack (unchanged from source system)
| Layer | Technology |
|---|---|
| Backend | Python 3, Flask, Flask-CORS |
| Database | SQLite (via Python sqlite3) |
| Frontend | Vanilla HTML5, CSS3 (CSS Variables, backdrop-filter), Vanilla JavaScript (no framework) |
| Fonts | Inter (UI), JetBrains Mono (code/data values only, used sparingly) |
| Icons | Inline SVG, softly rounded stroke style to match the tactile aesthetic |
| AI Backend | Ollama (local), 4 custom Modelfiles: qwen2.5:7b, lead-terminal, lead-terminal-sales, lead-terminal-brief |
| OCR | EasyOCR |
| Web Scraping | requests + BeautifulSoup (Fetchr), custom WebCrawler + WebsiteScraper |
| RAG | Custom engine — SQLite (primary) + JSONL (backup), cosine similarity + Ollama generation |
| Data Pipeline | csv_to_json.py, csv_import.py, dataset_builder.py |
| N8N Integration | Documented in N8N_WORKFLOWS.md |

---

**One-line summary for quick reuse in a generator:** *"A soft neomorphic + glassmorphic CRM dashboard — frosted glass panels floating over a muted gradient canvas, raised/inset tactile cards for stats and pipeline stages, pink/blue accent glows, rounded geometry throughout, light-source-consistent dual shadows, with a glass slide-in AI chat panel."*
