import json
from pathlib import Path
from datetime import datetime
from ollama_client import OllamaClient
from vector_store import VectorStore
from intent_classifier import IntentClassifier


class RAGEngine:
    def __init__(self, jsonl_path: str, ollama_url: str = "http://localhost:11434", db=None, web_search=None):
        self.jsonl_path = Path(jsonl_path)
        self.ollama = OllamaClient(ollama_url)
        self.db = db
        self.web_search = web_search
        self.leads = []
        self.vector_store = VectorStore()
        self.intent = IntentClassifier(ollama=self.ollama)
        self._load()

    def _load(self):
        if self.db and self.db.count() > 0:
            self.leads = self.db.get_all_leads()
            print(f"Loaded {len(self.leads)} leads from SQLite database.")
        elif self.jsonl_path.exists():
            with open(self.jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            self.leads.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
            print(f"Loaded {len(self.leads)} leads from {self.jsonl_path}")
        else:
            print("Warning: No data source found. Starting empty.")
            return

        if self.leads:
            self._build_vector_store()

    def _build_vector_store(self):
        # Only (re-)embed leads that are new or whose embedding_text changed
        # since the last run — avoids recomputing embeddings for the whole
        # dataset on every app startup. `reload()`/vector_store.rebuild()
        # still does a full rebuild for the explicit /reload command.
        existing = self.vector_store.get_existing_texts()

        ids, texts, metadatas = [], [], []
        for lead in self.leads:
            lead_id = lead.get("id", "")
            text = lead.get("embedding_text", "")
            if not lead_id or existing.get(lead_id) == text:
                continue
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            ids.append(lead_id)
            texts.append(text)
            metadatas.append({
                "lead_id": lead_id,
                "company": l.get("company", ""),
                "industry": cp.get("industry", ""),
                "name": l.get("name", ""),
            })

        if ids:
            self.vector_store.add_batch(ids, texts, metadatas)
        print(f"Vector store: {len(ids)} new/changed of {len(self.leads)} leads embedded "
              f"(total {self.vector_store.count()} documents).")

    def reload(self):
        self.leads = []
        if self.db and self.db.count() > 0:
            self.leads = self.db.get_all_leads()
        elif self.jsonl_path.exists():
            with open(self.jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            self.leads.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
        if self.leads:
            self.vector_store.rebuild(self.leads)

    def search(self, query: str, top_k: int = 5) -> list:
        if not self.leads:
            return []

        results = self.vector_store.search(query, top_k)
        if not results:
            return self._text_search(query, top_k)

        lead_map = {lead.get("id", ""): lead for lead in self.leads}
        output = []
        for r in results:
            lead = lead_map.get(r["lead_id"], {})
            if lead:
                lead_copy = lead.copy()
                lead_copy["_score"] = round(r["score"], 4)
                output.append(lead_copy)
        return output

    def _text_search(self, query: str, top_k: int) -> list:
        query_lower = query.lower()
        scored = []
        for i, lead in enumerate(self.leads):
            text = lead.get("embedding_text", "").lower()
            score = sum(1 for word in query_lower.split() if word in text)
            if score > 0:
                scored.append((i, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        results = []
        for idx, score in scored[:top_k]:
            lead = self.leads[idx].copy()
            lead["_score"] = round(score / max(len(query_lower.split()), 1), 4)
            results.append(lead)
        return results

    def _build_lead_context(self, context_leads: list) -> str:
        context_parts = []
        for lead in context_leads:
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            rec = lead.get("recommendation", {})
            parts = [
                f"Company: {l.get('company', 'Unknown')}",
                f"Industry: {cp.get('industry', 'Unknown')}",
                f"Services: {', '.join(cp.get('services', [])[:5])}",
                f"Turnover: {l.get('turnover', 'Unknown')}",
                f"Location: {cp.get('location', 'Unknown')}",
                f"Recommendation: {rec.get('primary_vertical', 'Unknown')} ({rec.get('confidence', 'Unknown')} confidence)",
            ]
            analysis = lead.get("analysis", {})
            pain = analysis.get("pain_points", [])
            if pain:
                parts.append(f"Pain points: {', '.join(p['title'] for p in pain[:3])}")
            context_parts.append(" | ".join(parts))
        return "\n".join(context_parts)

    def _build_stats_context(self) -> str:
        stats = self.db.get_stats() if self.db else {}
        total = stats.get("total", 0)
        industries = stats.get("industries", {})
        stages = stats.get("stages", {})
        confidences = stats.get("confidences", {})

        lines = [f"Total leads in database: {total}"]
        if industries:
            lines.append("Industries breakdown:")
            for ind, count in sorted(industries.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"  - {ind or 'Unclassified'}: {count} leads")
        if stages:
            lines.append("Pipeline stages:")
            for stage, count in stages.items():
                lines.append(f"  - {stage}: {count}")
        if confidences:
            lines.append("Confidence levels:")
            for conf, count in confidences.items():
                lines.append(f"  - {conf}: {count}")
        return "\n".join(lines)

    def _build_industry_context(self, industry: str) -> str:
        matched = [
            lead for lead in self.leads
            if industry.lower() in lead.get("company_profile", {}).get("industry", "").lower()
        ]
        if not matched:
            return f"No leads found in the '{industry}' industry."

        lines = [f"Found {len(matched)} leads in '{industry}' industry:"]
        for i, lead in enumerate(matched, 1):
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            rec = lead.get("recommendation", {})
            lines.append(
                f"{i}. {l.get('company', 'Unknown')} | "
                f"Contact: {l.get('name', 'Unknown')} | "
                f"Turnover: {l.get('turnover', 'N/A')} | "
                f"Stage: {lead.get('stage', 'New')} | "
                f"Recommended: {rec.get('primary_vertical', 'N/A')}"
            )
        return "\n".join(lines)

    def _build_stage_context(self, stage: str) -> str:
        matched = [
            lead for lead in self.leads
            if lead.get("stage", "").lower() == stage.lower()
        ]
        if not matched:
            return f"No leads found in '{stage}' stage."

        lines = [f"Found {len(matched)} leads in '{stage}' stage:"]
        for i, lead in enumerate(matched, 1):
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            lines.append(
                f"{i}. {l.get('company', 'Unknown')} | "
                f"Contact: {l.get('name', 'Unknown')} | "
                f"Industry: {cp.get('industry', 'N/A')} | "
                f"Turnover: {l.get('turnover', 'N/A')}"
            )
        return "\n".join(lines)

    def _build_lookup_context(self, name: str) -> str:
        name_lower = name.lower()
        matched = []
        for lead in self.leads:
            lead_name = lead.get("lead", {}).get("name", "").lower()
            company = lead.get("lead", {}).get("company", "").lower()
            if name_lower in lead_name or name_lower in company:
                matched.append(lead)

        if not matched:
            return f"No lead found matching '{name}'."

        lines = []
        for lead in matched:
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            analysis = lead.get("analysis", {})
            rec = lead.get("recommendation", {})
            prep = lead.get("meeting_prep", {})

            lines.append(f"Company: {l.get('company', 'Unknown')}")
            lines.append(f"Contact: {l.get('name', 'Unknown')}")
            lines.append(f"Phone: {l.get('phone', 'N/A')}")
            lines.append(f"Email: {l.get('email', 'N/A')}")
            lines.append(f"Website: {l.get('website', 'N/A')}")
            lines.append(f"Industry: {cp.get('industry', 'N/A')}")
            lines.append(f"Location: {cp.get('location', 'N/A')}")
            lines.append(f"Turnover: {l.get('turnover', 'N/A')}")
            lines.append(f"Business Model: {l.get('business_model', 'N/A')}")
            lines.append(f"Stage: {lead.get('stage', 'New')}")
            lines.append(f"Source: {lead.get('source', 'N/A')}")

            services = cp.get("services", [])
            if services:
                lines.append(f"Services: {', '.join(services[:8])}")

            about = cp.get("about_us", "")
            if about:
                lines.append(f"About: {about[:300]}")

            pain = analysis.get("pain_points", [])
            if pain:
                lines.append("Pain Points:")
                for p in pain[:5]:
                    lines.append(f"  - {p.get('title', '')}: {p.get('description', '')[:100]}")

            opps = analysis.get("growth_opportunities", [])
            if opps:
                lines.append("Growth Opportunities:")
                for o in opps[:5]:
                    lines.append(f"  - {o.get('title', '')}: {o.get('description', '')[:100]}")

            competitors = analysis.get("competitor_context", [])
            if competitors:
                lines.append(f"Competitors: {', '.join(competitors[:5])}")

            if rec:
                lines.append(f"Recommendation: {rec.get('primary_vertical', 'N/A')} ({rec.get('confidence', 'N/A')} confidence)")
                reasons = rec.get("reasons", [])
                if reasons:
                    lines.append("Reasons:")
                    for r in reasons[:3]:
                        lines.append(f"  - {r}")

            positioning = prep.get("positioning", "")
            if positioning:
                lines.append(f"Positioning: {positioning[:200]}")

            strategy = prep.get("meeting_strategy", "")
            if strategy:
                lines.append(f"Meeting Strategy: {strategy[:200]}")

        return "\n".join(lines)

    def _build_compare_context(self, names: list) -> str:
        lines = []
        for name in names:
            name_lower = name.lower()
            found = False
            for lead in self.leads:
                lead_name = lead.get("lead", {}).get("name", "").lower()
                company = lead.get("lead", {}).get("company", "").lower()
                if name_lower in lead_name or name_lower in company:
                    l = lead.get("lead", {})
                    cp = lead.get("company_profile", {})
                    rec = lead.get("recommendation", {})
                    analysis = lead.get("analysis", {})

                    lines.append(f"--- {l.get('company', 'Unknown')} ---")
                    lines.append(f"  Contact: {l.get('name', 'Unknown')}")
                    lines.append(f"  Industry: {cp.get('industry', 'N/A')}")
                    lines.append(f"  Turnover: {l.get('turnover', 'N/A')}")
                    lines.append(f"  Business Model: {l.get('business_model', 'N/A')}")
                    lines.append(f"  Location: {cp.get('location', 'N/A')}")
                    lines.append(f"  Stage: {lead.get('stage', 'New')}")
                    lines.append(f"  Recommended: {rec.get('primary_vertical', 'N/A')} ({rec.get('confidence', 'N/A')})")
                    pain = analysis.get("pain_points", [])
                    if pain:
                        lines.append(f"  Pain Points: {', '.join(p['title'] for p in pain[:3])}")
                    lines.append("")
                    found = True
                    break
            if not found:
                lines.append(f"--- {name}: NOT FOUND ---")
                lines.append("")

        return "\n".join(lines) if lines else "No matching leads found for comparison."

    def _build_recommend_context(self) -> str:
        high_conf = [
            lead for lead in self.leads
            if lead.get("recommendation", {}).get("confidence", "") == "High"
        ]
        if not high_conf:
            high_conf = self.leads[:10]

        lines = [f"Top opportunities (sorted by confidence, showing {len(high_conf)}):"]
        for i, lead in enumerate(high_conf[:10], 1):
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            rec = lead.get("recommendation", {})
            lines.append(
                f"{i}. {l.get('company', 'Unknown')} | "
                f"Industry: {cp.get('industry', 'N/A')} | "
                f"Turnover: {l.get('turnover', 'N/A')} | "
                f"Recommended: {rec.get('primary_vertical', 'N/A')} | "
                f"Confidence: {rec.get('confidence', 'N/A')} ({rec.get('confidence_score', 0)} pts)"
            )
        return "\n".join(lines)

    def _build_meetings_context(self, when: str = "upcoming") -> str:
        if not self.db:
            return "No meeting data available."

        def _parse(m):
            try:
                return datetime.fromisoformat(m["scheduled_at"])
            except (ValueError, KeyError, TypeError):
                return None

        now = datetime.now()
        meetings = self.db.get_all_meetings()
        if when == "today":
            filtered = [m for m in meetings if m.get("status") == "scheduled" and (dt := _parse(m)) and dt.date() == now.date()]
        else:
            filtered = [m for m in meetings if m.get("status") == "scheduled" and (dt := _parse(m)) and dt >= now]
        filtered.sort(key=lambda m: m["scheduled_at"])

        label = "Meetings today" if when == "today" else "Upcoming meetings"
        if not filtered:
            return f"No {label.lower()}."

        lines = [f"{label} ({len(filtered)}):"]
        for m in filtered[:15]:
            lead = self.db.get_lead(m["lead_id"])
            l = lead.get("lead", {})
            dt = _parse(m)
            time_str = dt.strftime("%Y-%m-%d %H:%M") if dt else m["scheduled_at"]
            entry = f"- {l.get('company', 'Unknown')} ({l.get('name', 'Unknown')}) at {time_str}, {m.get('duration_minutes', 30)}min"
            if m.get("meet_link"):
                entry += f" — {m['meet_link']}"
            lines.append(entry)
        return "\n".join(lines)

    def _build_campaign_context(self, campaign_name: str = "") -> str:
        if not self.db:
            return "No campaign data available."

        campaigns = self.db.get_all_campaigns()
        if campaign_name:
            name_lower = campaign_name.lower()
            campaigns = [c for c in campaigns if name_lower in c.get("name", "").lower()]
            if not campaigns:
                return f"No campaign found matching '{campaign_name}'."
        elif not campaigns:
            return "No campaigns found."

        lines = []
        for c in campaigns[:10]:
            stats = self.db.get_campaign_stats(c["id"])
            lines.append(
                f"{c.get('name', 'Unknown')} ({c.get('platform', 'meta')}, {c.get('status', 'active')}): "
                f"{stats.get('total_leads', 0)} leads (FB: {stats.get('fb_leads', 0)}, IG: {stats.get('ig_leads', 0)})"
            )
            turnover_dist = stats.get("turnover_distribution", {})
            if turnover_dist:
                lines.append(f"  Turnover tiers: {turnover_dist}")
        return "\n".join(lines)

    def _build_hot_leads_context(self, limit: int = 10) -> str:
        hot = [lead for lead in self.leads if lead.get("meta", {}).get("lead_freshness", "") == "hot"]
        source, label = (hot, "Hot leads (last 24h)") if hot else (
            sorted(self.leads, key=lambda l: l.get("created_at", ""), reverse=True)[:limit],
            "Most recent leads",
        )

        if not source:
            return "No leads found."

        lines = [f"{label} ({len(source)}):"]
        for i, lead in enumerate(source[:limit], 1):
            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            lines.append(
                f"{i}. {l.get('company', 'Unknown')} | Contact: {l.get('name', 'Unknown')} | "
                f"Industry: {cp.get('industry', 'N/A')} | Created: {lead.get('created_at', 'N/A')}"
            )
        return "\n".join(lines)

    # Intents with a dedicated context builder below. Anything else ("general")
    # falls through to semantic search — see _build_context_and_sources().
    STRUCTURED_INTENTS = {
        "stats", "filter_industry", "filter_stage", "list_all", "lookup",
        "compare", "recommend", "meetings", "campaign_performance", "hot_leads",
    }

    def _build_context_and_sources(self, query: str, intent: str, params: dict, top_k: int) -> tuple:
        """Shared by generate() and generate_stream() so intent-routing
        logic can't drift between the blocking and streaming code paths."""
        if intent == "stats":
            data_context = self._build_stats_context()
        elif intent == "filter_industry":
            data_context = self._build_industry_context(params.get("industry", ""))
        elif intent == "filter_stage":
            data_context = self._build_stage_context(params.get("stage", ""))
        elif intent == "list_all":
            data_context = self._build_lead_context(self.leads[:20])
        elif intent == "lookup":
            data_context = self._build_lookup_context(params.get("name", ""))
        elif intent == "compare":
            data_context = self._build_compare_context(params.get("names", []))
        elif intent == "recommend":
            data_context = self._build_recommend_context()
        elif intent == "meetings":
            data_context = self._build_meetings_context(params.get("when", "upcoming"))
        elif intent == "campaign_performance":
            data_context = self._build_campaign_context(params.get("campaign", ""))
        elif intent == "hot_leads":
            data_context = self._build_hot_leads_context()
        else:
            context_leads = self.search(query, top_k=top_k)
            data_context = self._build_lead_context(context_leads) if context_leads else "No relevant leads found."

        sources = []
        if intent == "filter_industry":
            for lead in self.leads:
                if params.get("industry", "").lower() in lead.get("company_profile", {}).get("industry", "").lower():
                    sources.append({
                        "company": lead.get("lead", {}).get("company", ""),
                        "industry": lead.get("company_profile", {}).get("industry", ""),
                        "type": "internal",
                    })
        elif intent == "lookup":
            name_lower = params.get("name", "").lower()
            for lead in self.leads:
                if name_lower in lead.get("lead", {}).get("name", "").lower() or name_lower in lead.get("lead", {}).get("company", "").lower():
                    sources.append({
                        "company": lead.get("lead", {}).get("company", ""),
                        "industry": lead.get("company_profile", {}).get("industry", ""),
                        "type": "internal",
                    })
        elif intent in ("stats", "list_all", "recommend", "meetings", "campaign_performance", "hot_leads"):
            sources.append({"company": "System", "industry": "database", "type": "internal"})

        return data_context, sources

    def _build_full_context(self, data_context: str, view_context: str) -> str:
        full_context = ""
        if view_context:
            full_context += f"System Info:\n{view_context}\n\n"
        full_context += f"Data:\n{data_context}"
        return full_context

    def generate(self, query: str, top_k: int = 3, model: str = "qwen2.5:7b", mode: str = "internal", view_context: str = "") -> dict:
        classified = self.intent.classify(query)
        intent = classified["intent"]
        params = classified["params"]

        if intent not in self.STRUCTURED_INTENTS and mode == "web":
            return self.generate_web(query, top_k=top_k, model=model, view_context=view_context)

        data_context, sources = self._build_context_and_sources(query, intent, params, top_k)
        full_context = self._build_full_context(data_context, view_context)
        response = self.ollama.generate(query, model=model, context=full_context)

        return {"response": response, "sources": sources}

    def generate_stream(self, query: str, top_k: int = 3, model: str = "qwen2.5:7b", mode: str = "internal", view_context: str = ""):
        """Token-by-token generator counterpart of generate(). Web-search
        mode isn't streamed (it needs a completed web search first) — it
        falls back to a single blocking call yielded as one chunk, so the
        caller's streaming loop still works either way."""
        classified = self.intent.classify(query)
        intent = classified["intent"]
        params = classified["params"]

        if intent not in self.STRUCTURED_INTENTS and mode == "web":
            result = self.generate_web(query, top_k=top_k, model=model, view_context=view_context)
            yield result["response"]
            return

        data_context, _sources = self._build_context_and_sources(query, intent, params, top_k)
        full_context = self._build_full_context(data_context, view_context)

        yield from self.ollama.generate_stream(query, model=model, context=full_context)

    def generate_web(self, query: str, top_k: int = 3, model: str = "qwen2.5:7b", view_context: str = "") -> dict:
        if not self.web_search:
            return self.generate(query, top_k=top_k, model=model, mode="internal", view_context=view_context)

        web_results = self.web_search.search(query, max_results=5)
        context_leads = self.search(query, top_k=top_k)

        web_context = ""
        if web_results:
            web_parts = []
            for r in web_results:
                web_parts.append(f"[{r['title']}] {r['snippet']}")
            web_context = "Web Search Results:\n" + "\n".join(web_parts)

        lead_context = ""
        if context_leads:
            lead_context = "Internal Lead Data:\n" + self._build_lead_context(context_leads)

        full_context = ""
        if view_context:
            full_context += f"System Info:\n{view_context}\n\n"
        if web_context:
            full_context += web_context + "\n\n"
        if lead_context:
            full_context += lead_context

        if not full_context.strip():
            return {"response": "No results found from web search or internal data.", "sources": []}

        response = self.ollama.generate(query, model=model, context=full_context)

        sources = []
        for lead in (context_leads or []):
            sources.append({
                "company": lead.get("lead", {}).get("company", ""),
                "industry": lead.get("company_profile", {}).get("industry", ""),
                "score": lead.get("_score", 0),
                "type": "internal",
            })
        for r in web_results[:3]:
            sources.append({
                "company": r["title"],
                "industry": "",
                "score": 0,
                "type": "web",
                "url": r["url"],
            })

        return {"response": response, "sources": sources}

    def get_lead_by_name(self, name: str) -> dict:
        name_lower = name.lower()
        for lead in self.leads:
            lead_name = lead.get("lead", {}).get("name", "").lower()
            company = lead.get("lead", {}).get("company", "").lower()
            if name_lower in lead_name or name_lower in company:
                return lead
        return {}

    def get_leads_by_industry(self, industry: str) -> list:
        industry_lower = industry.lower()
        return [
            lead for lead in self.leads
            if industry_lower in lead.get("company_profile", {}).get("industry", "").lower()
        ]

    def get_stats(self) -> dict:
        if not self.leads:
            return {"total": 0, "industries": {}, "turnovers": {}}

        industries = {}
        turnovers = {}
        for lead in self.leads:
            ind = lead.get("company_profile", {}).get("industry", "unknown")
            industries[ind] = industries.get(ind, 0) + 1
            turn = lead.get("lead", {}).get("turnover", "unknown")
            if turn:
                turnovers[turn] = turnovers.get(turn, 0) + 1

        return {
            "total": len(self.leads),
            "industries": industries,
            "turnovers": turnovers,
        }

    def format_lead_table(self, leads: list) -> str:
        if not leads:
            return "No leads found."

        lines = []
        lines.append(f"{'#':<4} {'Name':<20} {'Company':<35} {'Industry':<20} {'Turnover':<10} {'Conf':<8}")
        lines.append("-" * 103)

        for i, lead in enumerate(leads, 1):
            name = lead.get("lead", {}).get("name", "")[:18]
            company = lead.get("lead", {}).get("company", "")[:33]
            industry = lead.get("company_profile", {}).get("industry", "")[:18]
            turnover = lead.get("lead", {}).get("turnover", "")[:8]
            conf = lead.get("recommendation", {}).get("confidence", "")[:6]
            lines.append(f"{i:<4} {name:<20} {company:<35} {industry:<20} {turnover:<10} {conf:<8}")

        return "\n".join(lines)

    def format_lead_detail(self, lead: dict) -> str:
        if not lead:
            return "Lead not found."

        l = lead.get("lead", {})
        cp = lead.get("company_profile", {})
        analysis = lead.get("analysis", {})
        prep = lead.get("meeting_prep", {})

        lines = []
        lines.append(f"  Name:          {l.get('name', '')}")
        lines.append(f"  Company:       {l.get('company', '')}")
        lines.append(f"  Phone:         {l.get('phone', '')}")
        lines.append(f"  Email:         {l.get('email', '')}")
        lines.append(f"  Website:       {l.get('website', '')}")
        lines.append(f"  Business:      {l.get('business_model', '')}")
        lines.append(f"  Turnover:      {l.get('turnover', '')}")
        lines.append(f"  Meeting:       {l.get('meeting_time', '')}")
        lines.append(f"  Stage:         {lead.get('stage', 'New')}")
        lines.append(f"  Source:        {lead.get('source', 'unknown')}")
        lines.append("")
        lines.append(f"  Industry:      {cp.get('industry', '')}")
        lines.append(f"  Location:      {cp.get('location', '')}")
        lines.append(f"  About:         {cp.get('about_us', '')[:120]}...")
        lines.append(f"  Services:      {', '.join(cp.get('services', [])[:5])}")
        lines.append(f"  Social:        {len(cp.get('social_links', []))} links")
        lines.append("")

        pain = analysis.get("pain_points", [])
        if pain:
            lines.append("  Pain Points:")
            for p in pain[:3]:
                lines.append(f"    - {p['title']}")

        opps = analysis.get("growth_opportunities", [])
        if opps:
            lines.append("  Growth Opportunities:")
            for o in opps[:3]:
                lines.append(f"    - {o['title']}")

        competitors = analysis.get("competitor_context", [])
        if competitors:
            lines.append(f"  Competitors:   {', '.join(competitors[:5])}")

        sw = analysis.get("software_opportunity", {})
        if sw:
            lines.append(f"  Software Est:  {sw.get('total_estimate', '')}")

        rec = lead.get("recommendation", {})
        if rec:
            lines.append("")
            lines.append(f"  === RECOMMENDATION ===")
            lines.append(f"  Primary:       {rec.get('primary_vertical', 'Unknown')}")
            secondary = rec.get("secondary_verticals", [])
            if secondary:
                lines.append(f"  Secondary:     {', '.join(secondary)}")
            lines.append(f"  Confidence:    {rec.get('confidence', 'Unknown')} ({rec.get('confidence_score', 0)} pts)")
            reasons = rec.get("reasons", [])
            if reasons:
                lines.append(f"  Reasons:")
                for r in reasons[:4]:
                    lines.append(f"    - {r}")

        return "\n".join(lines)
