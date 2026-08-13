# n8n Automation Workflow Ideas for Lead Terminal

A collection of automation workflows to extend Lead Terminal's capabilities via n8n.

---

## Table of Contents

1. [Lead Source Automations](#1-lead-source-automations)
2. [Lead Processing Automations](#2-lead-processing-automations)
3. [Follow-up Automations](#3-follow-up-automations)
4. [Data Enrichment Automations](#4-data-enrichment-automations)
5. [Reporting Automations](#5-reporting-automations)
6. [Internal Ops Automations](#6-internal-ops-automations)

---

## 1. Lead Source Automations

Automations that bring leads into the system from external sources.

### 1.1 Meta Lead Ads → Lead Terminal

**Trigger:** Meta Lead Ads webhook (Graph API)
**Flow:**
```
Meta Form Submission
  → n8n: Receive webhook
  → n8n: Flatten nested lead_data
  → n8n: Map fields (full_name→name, Phone Number→phone, etc.)
  → n8n: Clean phone (strip p:+91 prefix)
  → n8n: Parse turnover to tier (1cr-5cr→B, 5cr-10cr→A)
  → n8n: Compute lead_freshness from created_time
  → n8n: POST /api/ingest
  → Lead Terminal: validate → dedup → scrape → store
```

**Why:** Eliminates manual CSV download. Leads appear in CRM within seconds.

### 1.2 Google Forms → Lead Terminal

**Trigger:** Google Forms webhook (new submission)
**Flow:**
```
Google Form Submit
  → n8n: Receive form data
  → n8n: Map form fields to lead schema
  → n8n: Validate phone/email
  → n8n: POST /api/ingest
  → n8n: Send confirmation email to submitter
```

**Why:** Works for demo requests, webinar sign-ups, contact forms. Simplest integration.

### 1.3 WhatsApp Business → Lead Terminal

**Trigger:** WhatsApp Business API webhook (incoming message)
**Flow:**
```
WhatsApp Message
  → n8n: Receive message
  → Branch A (structured template): Parse fields → POST /api/ingest
  → Branch B (screenshot/image): Save image → Call OCR endpoint → POST /api/ingest
  → n8n: Send confirmation WhatsApp reply
```

**Why:** Sales team can forward WhatsApp leads directly into CRM.

### 1.4 Email → Lead Terminal

**Trigger:** Email received (IMAP/Gmail trigger)
**Flow:**
```
Email Received
  → n8n: Check if subject contains "lead" or "inquiry"
  → n8n: Parse sender name, email
  → n8n: Extract company from email domain
  → n8n: POST /api/ingest
  → n8n: Reply with acknowledgment
```

**Why:** Auto-captures leads from email inquiries.

### 1.5 LinkedIn Lead Gen Forms → Lead Terminal

**Trigger:** LinkedIn Lead Gen Form webhook (if using LinkedIn Ads)
**Flow:**
```
LinkedIn Form Submission
  → n8n: Receive webhook
  → n8n: Map LinkedIn fields (First Name + Last Name → name)
  → n8n: Set lead_source = "LinkedIn"
  → n8n: POST /api/ingest
```

**Why:** Captures LinkedIn ad leads directly.

### 1.6 Calendly/Meeting Links → Lead Terminal

**Trigger:** Calendly webhook (new event)
**Flow:**
```
Calendly Event Booked
  → n8n: Receive event data
  → n8n: Extract invitee name, email, company (from domain)
  → n8n: Set meeting_time from event start time
  → n8n: Set stage = "Meeting Scheduled"
  → n8n: POST /api/ingest
  → n8n: Notify sales team with meeting details
```

**Why:** Auto-creates lead when someone books a meeting.

---

## 2. Lead Processing Automations

Automations that process and enrich leads after ingestion.

### 2.1 Auto-Scrape Website (Async)

**Trigger:** Poll every 5 minutes
**Flow:**
```
Schedule Trigger (5 min)
  → n8n: GET /api/leads?enrichment_status=pending
  → n8n: Filter leads where website != "" AND about_us == ""
  → n8n: For each lead (batch of 5):
      → n8n: POST /api/enrich/<lead_id>
      → Lead Terminal: scrape website → update industry, services, about_us
  → n8n: Update enrichment_status = "completed"
```

**Why:** CSV-imported leads lack website data. This fills the gap async.

### 2.2 Auto-Qualify Lead

**Trigger:** Poll every 10 minutes
**Flow:**
```
Schedule Trigger (10 min)
  → n8n: GET /api/leads where confidence = ""
  → n8n: For each lead:
      → n8n: Build qualification context (turnover, business_model, industry)
      → n8n: POST /api/chat { message: "Qualify this lead: ...", model: "lead-terminal-sales" }
      → n8n: Parse qualification result (verticals, confidence, score)
      → n8n: PUT /api/leads/<id> { confidence, confidence_score, recommendation }
```

**Why:** Every lead gets qualified automatically. No manual scoring needed.

### 2.3 Auto-Detect Industry

**Trigger:** Poll every 15 minutes
**Flow:**
```
Schedule Trigger (15 min)
  → n8n: GET /api/leads where industry = ""
  → n8n: For each lead with about_us or services:
      → n8n: POST /api/chat { message: "Classify industry for: {about_us}", model: "lead-terminal" }
      → n8n: Parse industry keyword
      → n8n: PUT /api/leads/<id> { industry: "interior_design" }
  → n8n: Re-run recommendation engine
```

**Why:** Industry is critical for qualification. This fills it from available data.

### 2.4 Auto-Generate Meeting Brief

**Trigger:** Stage changes to "Meeting Scheduled"
**Flow:**
```
Stage Updated → "Meeting Scheduled"
  → n8n: GET /api/leads/<id>
  → n8n: POST /api/brief/<id>
  → n8n: Receive brief (markdown)
  → n8n: Send brief to sales team (email/Slack/WhatsApp)
  → n8n: Store brief in lead record
```

**Why:** Sales team always has a prepared brief before meetings.

### 2.5 Auto-Find LinkedIn Profiles

**Trigger:** Poll daily
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where personal_linkedin = ""
  → n8n: For each lead:
      → n8n: Google Search: "{name}" "{company}" site:linkedin.com
      → n8n: Parse results, extract best-match LinkedIn URL
      → n8n: PUT /api/leads/<id> { personal_linkedin: "url", linkedin_score: +1 }
```

**Why:** LinkedIn data improves B2B outreach. Enriches linkedin_score field.

### 2.6 Auto-Enrich Company Data

**Trigger:** Poll daily
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where about_us = "" AND website != ""
  → n8n: For each lead:
      → n8n: Call company info API (Clearbit, Apollo, or similar)
      → n8n: Extract: industry, company_size, founded, location
      → n8n: PUT /api/leads/<id> with enriched data
```

**Why:** Third-party APIs provide data when website scraping fails.

---

## 3. Follow-up Automations

Automations that trigger actions based on pipeline changes.

### 3.1 Auto-Email New Leads

**Trigger:** Poll every 15 minutes
**Flow:**
```
Schedule Trigger (15 min)
  → n8n: GET /api/leads where stage = "New"
  → n8n: Check interactions for "email_sent" action
  → n8n: For leads without email_sent:
      → n8n: Build personalized email (use positioning, company, industry)
      → n8n: Send via Gmail/SMTP
      → n8n: Log interaction { action: "email_sent" }
```

**Why:** Respond within 5 minutes = 9x higher conversion.

### 3.2 Auto-Send WhatsApp on Contact

**Trigger:** Stage changes to "Contacted"
**Flow:**
```
Stage Updated → "Contacted"
  → n8n: GET /api/leads/<id>
  → n8n: Build WhatsApp message (use positioning, key_talking_points)
  → n8n: Send via WhatsApp Business API
  → n8n: Log interaction { action: "whatsapp_sent" }
```

**Why:** Immediate outreach when sales rep marks lead as contacted.

### 3.3 Auto-Notify on Meeting Scheduled

**Trigger:** Stage changes to "Meeting Scheduled"
**Flow:**
```
Stage Updated → "Meeting Scheduled"
  → n8n: GET /api/leads/<id> (full detail)
  → n8n: Build notification:
      - Lead name, company, phone
      - Meeting time, meeting_status
      - Recommended verticals, confidence
      - Key talking points
      - Discovery questions
  → n8n: Send to sales team (Slack/Email/WhatsApp)
```

**Why:** Sales team is always prepared for meetings.

### 3.4 Auto-Follow-up on No Response

**Trigger:** Poll every 24 hours
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where stage = "Contacted"
  → n8n: Check interactions for last contact date
  → n8n: For leads not contacted in 3+ days:
      → n8n: Send follow-up email/WhatsApp
      → n8n: Log interaction { action: "follow_up_sent" }
      → n8n: If no response in 7 days, flag as "stale"
```

**Why:** Ensures no lead falls through the cracks.

### 3.5 Auto-Update Meeting Status

**Trigger:** Poll meeting dates
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where meeting_date < today AND meeting_status = "scheduled"
  → n8n: For each lead:
      → n8n: Check if meeting happened (CRM update or calendar check)
      → n8n: If no update → set meeting_status = "missed"
      → n8n: If meeting happened → set meeting_status = "completed"
```

**Why:** Keeps meeting tracking accurate.

---

## 4. Data Enrichment Automations

Automations that improve data quality.

### 4.1 Auto-Validate Phone Numbers

**Trigger:** Poll daily
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where phone is malformed
  → n8n: For each lead:
      → n8n: Validate phone format (10-digit or +91XXXXXXXXXX)
      → n8n: If invalid, flag for manual review
      → n8n: If valid, normalize to standard format
```

**Why:** Clean phone data for WhatsApp/call outreach.

### 4.2 Auto-Validate Email Addresses

**Trigger:** Poll daily
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET /api/leads where email != ""
  → n8n: For each lead:
      → n8n: Verify email format (regex)
      → n8n: Check MX record (optional)
      → n8n: If invalid, flag for manual review
```

**Why:** Clean email data for outreach campaigns.

### 4.3 Auto-Enrich Turnover Data

**Trigger:** Poll daily
**Flow:**
```
Schedule Request (daily)
  → n8n: GET /api/leads where turnover_tier = ""
  → n8n: For each lead with company name:
      → n8n: Search company + "annual revenue" or "turnover"
      → n8n: Parse estimated turnover range
      → n8n: PUT /api/leads/<id> { turnover: "₹5CR-10CR", turnover_tier: "A" }
```

**Why:** Turnover is critical for tier classification.

### 4.4 Auto-Deduplicate Leads

**Trigger:** After each ingestion
**Flow:**
```
Lead Ingested
  → n8n: GET /api/leads with same phone or email
  → n8n: If duplicates found:
      → n8n: Compare data completeness
      → n8n: Merge into most complete record
      → n8n: Delete duplicate
      → n8n: Log interaction { action: "deduplicated" }
```

**Why:** Keeps database clean. System already dedupes on phone/email but this handles edge cases.

### 4.5 Auto-Update Lead Freshness

**Trigger:** Every hour
**Flow:**
```
Schedule Trigger (hourly)
  → n8n: GET /api/leads
  → n8n: For each lead:
      → n8n: Compute lead_age_hours from created_at
      → n8n: If < 24h → lead_freshness = "hot"
      → n8n: If < 72h → lead_freshness = "warm"
      → n8n: Else → lead_freshness = "cold"
      → n8n: PUT /api/leads/<id> with updated freshness
```

**Why:** Real-time freshness tracking for prioritization.

---

## 5. Reporting Automations

Automations that generate insights.

### 5.1 Daily Lead Summary

**Trigger:** Schedule (daily 8 AM)
**Flow:**
```
Schedule Trigger (8 AM)
  → n8n: GET /api/stats
  → n8n: GET /api/leads created in last 24h
  → n8n: Query interactions for stage changes
  → n8n: Compile summary:
      - New leads today
      - Pipeline distribution
      - Hot leads (freshness = hot)
      - Overdue follow-ups
      - Industry breakdown
  → n8n: Send via email/Slack
```

**Why:** Sales team starts day with clear picture.

### 5.2 Weekly Pipeline Report

**Trigger:** Schedule (Monday 9 AM)
**Flow:**
```
Schedule Trigger (Monday 9 AM)
  → n8n: GET all leads
  → n8n: Compute:
      - Conversion funnel (New→Contacted→Meeting→Closed)
      - Time in each stage
      - Source performance (Meta FB vs IG vs CSV)
      - Industry breakdown
      - Confidence distribution
  → n8n: Compare with previous week
  → n8n: Generate insights
  → n8n: Send report with charts
```

**Why:** Identifies pipeline bottlenecks and source ROI.

### 5.3 Monthly Revenue Report

**Trigger:** Schedule (1st of month)
**Flow:**
```
Schedule Trigger (1st, 9 AM)
  → n8n: GET all leads created last month
  → n8n: Compute:
      - Total leads ingested
      - Conversion rates
      - Pipeline value (from software_opportunity estimates)
      - Weighted pipeline (value × confidence_score)
      - Source ROI
      - Industry trends
  → n8n: Generate executive report
  → n8n: Send to leadership
```

**Why:** Executive visibility into sales performance.

### 5.4 Real-Time Lead Alert

**Trigger:** New lead ingested
**Flow:**
```
Lead Ingested (POST /api/ingest success)
  → n8n: Check confidence_score
  → n8n: If score >= 5 (HIGH):
      → n8n: Send immediate alert to sales team
      → n8n: Include: name, company, turnover, recommended vertical
  → n8n: If score < 3 (LOW):
      → n8n: Add to "needs qualification" queue
```

**Why:** High-priority leads get immediate attention.

### 5.5 Stale Lead Report

**Trigger:** Schedule (daily)
**Flow:**
```
Schedule Trigger (daily)
  → n8n: GET leads where:
      - stage = "New" AND lead_age_hours > 48
      - stage = "Contacted" AND last interaction > 7 days ago
  → n8n: Compile stale leads list
  → n8n: Send alert to sales team
  → n8n: Suggest actions (follow up, mark as cold, close)
```

**Why:** Prevents leads from going cold without follow-up.

---

## 6. Internal Ops Automations

Automations for team productivity.

### 6.1 Auto-Assign Leads

**Trigger:** New lead ingested
**Flow:**
```
Lead Ingested
  → n8n: Check lead industry/location
  → n8n: Match to sales rep specialization:
      - Interior/Construction → Rep A
      - Technology/SaaS → Rep B
      - E-commerce/Retail → Rep C
  → n8n: Assign lead to matched rep
  → n8n: Notify rep with lead summary
```

**Why:** Round-robin or skill-based assignment.

### 6.2 Auto-Update CRM from Calendar

**Trigger:** Calendar event created/updated
**Flow:**
```
Calendar Event (Google Calendar/Outlook)
  → n8n: Check if event is a lead meeting
  → n8n: If yes:
      → n8n: Find lead by company name
      → n8n: Update meeting_time, meeting_date
      → n8n: Set stage = "Meeting Scheduled"
```

**Why:** Keeps CRM synced with calendar.

### 6.3 Auto-Log Calls/Meetings

**Trigger:** After meeting ends (calendar event ends)
**Flow:**
```
Calendar Event Ends
  → n8n: Find lead by company name
  → n8n: Log interaction { action: "meeting_completed", details: "Meeting held" }
  → n8n: Prompt sales rep for notes (via Slack/email)
  → n8n: Update stage if needed
```

**Why:** Automatic activity logging.

### 6.4 Auto-Generate Sales Scripts

**Trigger:** New lead with HIGH confidence
**Flow:**
```
Lead Ingested with confidence = "High"
  → n8n: Fetch full lead data
  → n8n: POST /api/chat with brief generator model
  → n8n: Generate sales script:
      - Opening line
      - Key pain points to address
      - Value proposition per vertical
      - Objection handling
      - Closing questions
  → n8n: Send script to assigned sales rep
```

**Why:** Sales reps are always prepared for high-value leads.

### 6.5 Auto-Update Lead Score

**Trigger:** Any field updated on lead
**Flow:**
```
Lead Updated (PUT /api/leads/<id>)
  → n8n: Recompute lead score based on:
      - Turnover tier (A=3, B=2, C=1)
      - Industry match (known=+2)
      - Data completeness (each field filled=+0.5)
      - LinkedIn score (0-3)
      - Freshness (hot=+2, warm=+1, cold=0)
  → n8n: Update confidence_score
  → n8n: Update confidence level (High/Medium/Low)
```

**Why:** Dynamic scoring that updates as data improves.

---

## Quick Reference: Workflow Complexity

| Complexity | Workflows |
|------------|-----------|
| **Low** | Google Forms, Email, Daily Summary, Phone/Email Validation, Lead Freshness |
| **Medium** | Meta Ads, Auto-Scrape, Auto-Qualify, Auto-Brief, Auto-Email, Auto-Notify |
| **High** | WhatsApp, LinkedIn, Auto-Find LinkedIn, Auto-Enrich Turnover |

---

## Quick Reference: Workflow Impact

| Impact | Workflows |
|--------|-----------|
| **High** | Meta Ads, Auto-Scrape, Auto-Qualify, Auto-Brief, Auto-Email, Real-Time Alert |
| **Medium** | Google Forms, WhatsApp, Auto-Industry, Daily Summary, Weekly Report |
| **Low** | LinkedIn, Phone Validation, Email Validation, Monthly Report |

---

## Implementation Tips

1. **Start with webhooks** — The simplest n8n workflow is `Webhook → HTTP Request → Lead Terminal`. Test with Postman first.

2. **Use n8n's data transformation** — The `Function` node in n8n can run the same field mapping logic as `csv_to_json.py`.

3. **Error handling** — Add `IF` nodes to check API responses. Log failures to a spreadsheet for review.

4. **Rate limiting** — Add `Wait` nodes between batch operations to avoid overloading the server.

5. **Testing** — Use n8n's "Test Workflow" feature with mock data before connecting to live sources.

6. **Monitoring** — Enable n8n's execution logging to track workflow runs and failures.
