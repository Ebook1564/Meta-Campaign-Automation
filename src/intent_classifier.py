import re


class IntentClassifier:
    VALID_INTENTS = {
        "stats", "filter_industry", "filter_stage", "list_all",
        "lookup", "compare", "recommend", "general",
        "meetings", "campaign_performance", "hot_leads",
    }
    VALID_STAGES = {"New", "Contacted", "Meeting Scheduled", "Closed"}

    LLM_MODEL = "qwen2.5:7b"

    SYSTEM_PROMPT = (
        "You are an intent parser for a sales CRM chatbot. Read the user's message and "
        "output ONLY a single JSON object (no markdown, no explanation) with these fields:\n"
        '  "intent": one of stats | filter_industry | filter_stage | list_all | lookup | compare | recommend | '
        'meetings | campaign_performance | hot_leads | general\n'
        '  "industry": free-text industry or business type mentioned, or "" if none\n'
        '  "stage": one of "New" | "Contacted" | "Meeting Scheduled" | "Closed", or "" if none\n'
        '  "name": a company or person name mentioned for a lookup, or "" if none\n'
        '  "names": array of the two company/person names being compared, or [] if not a comparison\n'
        '  "when": for meetings intent, "today" or "upcoming", or "" if unspecified\n'
        '  "campaign": free-text campaign name mentioned, or "" if none\n\n'
        "Guidance:\n"
        "- stats: counts, totals, \"how many\", dashboard summaries\n"
        "- filter_industry: user wants leads filtered/listed by an industry or business type\n"
        "- filter_stage: user wants leads filtered by pipeline stage\n"
        "- list_all: user wants every lead listed\n"
        "- lookup: user wants details on one specific company or person\n"
        "- compare: user wants two companies/people compared side by side\n"
        "- recommend: user wants the best/top/highest-priority leads\n"
        "- meetings: user is asking about scheduled meetings/calendar (e.g. \"what meetings do I have today\", \"upcoming meetings\")\n"
        "- campaign_performance: user is asking how a Meta/ad campaign is performing, or wants campaign stats\n"
        "- hot_leads: user wants recently added or \"hot\"/fresh leads\n"
        "- general: anything else, including open-ended questions that need a search\n\n"
        "Respond with JSON only, matching the schema above exactly."
    )

    INDUSTRY_KEYWORDS = {
        "interior": "interior",
        "design": "interior",
        "travel": "travel",
        "holiday": "travel",
        "resort": "travel",
        "technology": "technology",
        "tech": "technology",
        "it ": "technology",
        "solar": "solar",
        "energy": "solar",
        "hotel": "hotel",
        "hospitality": "hotel",
        "catering": "catering",
        "food": "catering",
        "housing": "housing",
        "real estate": "housing",
        "construction": "construction",
        "electrical": "electrical",
        "retail": "retail",
        "ecommerce": "ecommerce",
        "education": "education",
        "healthcare": "healthcare",
        "finance": "finance",
        "marketing": "marketing",
        "consulting": "consulting",
    }

    STAGE_KEYWORDS = {
        "new": "New",
        "contacted": "Contacted",
        "meeting": "Meeting Scheduled",
        "closed": "Closed",
        "won": "Closed",
        "lost": "Closed",
    }

    def __init__(self, ollama=None):
        self.ollama = ollama

    def classify(self, query: str) -> dict:
        q = query.strip()
        if not q:
            return {"intent": "general", "params": {}, "confidence": 0.0}

        if self.ollama is not None:
            llm_result = self._classify_llm(q)
            if llm_result:
                return llm_result

        return self._classify_rules(q.lower())

    def _classify_llm(self, query: str) -> dict:
        """Ask the local Ollama LLM to parse the query into a structured
        intent. Returns None on any failure so the caller can fall back
        to the regex-based classifier below — this must never raise and
        must never block the chat response for long."""
        raw = self.ollama.generate_json(
            query,
            model=self.LLM_MODEL,
            system=self.SYSTEM_PROMPT,
            options={"temperature": 0, "num_predict": 150},
            timeout=20,
        )
        if not raw or not isinstance(raw, dict):
            return None

        intent = str(raw.get("intent", "")).strip()
        if intent not in self.VALID_INTENTS:
            return None

        if intent == "filter_industry":
            industry = str(raw.get("industry", "")).strip()
            if not industry:
                return None
            params = {"industry": industry}
        elif intent == "filter_stage":
            stage = str(raw.get("stage", "")).strip()
            if stage not in self.VALID_STAGES:
                return None
            params = {"stage": stage}
        elif intent == "lookup":
            name = str(raw.get("name", "")).strip()
            if not name:
                return None
            params = {"name": name}
        elif intent == "compare":
            names_raw = raw.get("names", [])
            names = [str(n).strip() for n in names_raw if str(n).strip()] if isinstance(names_raw, list) else []
            if len(names) < 2:
                return None
            params = {"names": names[:2]}
        elif intent == "meetings":
            when = str(raw.get("when", "")).strip().lower()
            params = {"when": when if when in ("today", "upcoming") else "upcoming"}
        elif intent == "campaign_performance":
            params = {"campaign": str(raw.get("campaign", "")).strip()}
        else:
            params = {}

        return {"intent": intent, "params": params, "confidence": 0.95, "source": "llm"}

    def _classify_rules(self, q: str) -> dict:
        if self._is_stats(q):
            return {"intent": "stats", "params": {}, "confidence": 0.95}

        # Checked before filter_stage below since "meeting" also matches
        # STAGE_KEYWORDS ("Meeting Scheduled") — calendar-shaped phrasing
        # like "today"/"upcoming"/"do I have" disambiguates it.
        when = self._detect_meetings_query(q)
        if when:
            return {"intent": "meetings", "params": {"when": when}, "confidence": 0.9}

        if self._is_campaign_query(q):
            return {"intent": "campaign_performance", "params": {"campaign": self._detect_campaign_name(q)}, "confidence": 0.85}

        if self._is_hot_leads_query(q):
            return {"intent": "hot_leads", "params": {}, "confidence": 0.85}

        industry = self._detect_industry(q)
        if industry and self._is_list_query(q):
            return {"intent": "filter_industry", "params": {"industry": industry}, "confidence": 0.9}

        stage = self._detect_stage(q)
        if stage and self._is_list_query(q):
            return {"intent": "filter_stage", "params": {"stage": stage}, "confidence": 0.9}

        if self._is_list_all(q):
            return {"intent": "list_all", "params": {}, "confidence": 0.9}

        names = self._detect_compare(q)
        if names:
            return {"intent": "compare", "params": {"names": names}, "confidence": 0.9}

        name = self._detect_lookup(q)
        if name:
            return {"intent": "lookup", "params": {"name": name}, "confidence": 0.85}

        if self._is_recommendation(q):
            return {"intent": "recommend", "params": {}, "confidence": 0.8}

        if industry:
            return {"intent": "filter_industry", "params": {"industry": industry}, "confidence": 0.7}

        return {"intent": "general", "params": {}, "confidence": 0.5}

    def _is_stats(self, q: str) -> bool:
        patterns = [
            r"\bhow many\b",
            r"\btotal\b.*\b(lead|company|count|number)\b",
            r"\b(lead|company)\b.*\b(total|count|number)\b",
            r"\bstat(istic)?s?\b",
            r"\b(dashboard|overview|summary)\b.*\b(number|count|lead|total)\b",
            r"\bwhat\b.*\b(total|count|number)\b",
            r"\bnumber of\b.*\b(lead|company)\b",
            r"\bcount\b.*\b(lead|company)\b",
            r"\bhow\b.*\blead\b",
            r"\bhow\b.*\bcompany\b",
        ]
        return any(re.search(p, q) for p in patterns)

    def _detect_industry(self, q: str) -> str:
        for keyword, industry in self.INDUSTRY_KEYWORDS.items():
            if keyword in q:
                return industry
        return ""

    def _detect_stage(self, q: str) -> str:
        for keyword, stage in self.STAGE_KEYWORDS.items():
            if re.search(r"\b" + keyword + r"\b", q):
                return stage
        return ""

    def _is_list_query(self, q: str) -> bool:
        patterns = [
            r"\b(list|show|find|get|give)\b",
            r"\b(lead|leads|company|companies)\b",
            r"\bare there\b",
            r"\bwhich\b",
            r"\bwhat\b.*\b(lead|company)\b",
        ]
        return any(re.search(p, q) for p in patterns)

    def _is_list_all(self, q: str) -> bool:
        patterns = [
            r"\blist all\b",
            r"\bshow all\b",
            r"\ball lead",
            r"\ball company",
            r"\bevery lead\b",
            r"\bevery company\b",
        ]
        return any(re.search(p, q) for p in patterns)

    def _detect_compare(self, q: str) -> list:
        patterns = [
            r"\bcompare\b",
            r"\bvs\.?\b",
            r"\bversus\b",
            r"\bdifference between\b",
        ]
        if not any(re.search(p, q) for p in patterns):
            return []

        parts = re.split(r"\bvs\.?\b|\bversus\b|\bcompare\b|\bdifference between\b", q, maxsplit=1)
        if len(parts) < 2:
            return []

        remaining = parts[1].strip()
        separators = [" and ", " with ", " to ", ","]
        for sep in separators:
            if sep in remaining:
                names = [n.strip() for n in remaining.split(sep, maxsplit=1)]
                return [n for n in names if n]

        words = remaining.split()
        if len(words) >= 2:
            mid = len(words) // 2
            return [" ".join(words[:mid]), " ".join(words[mid:])]

        return [remaining] if remaining else []

    def _detect_lookup(self, q: str) -> str:
        patterns = [
            r"\btell me about\b\s+(.+)",
            r"\bwho is\b\s+(.+)",
            r"\bwho's\b\s+(.+)",
            r"\bdetails?\s+(?:of|about|for)\b\s+(.+)",
            r"\binfo(?:rmation)?\s+(?:of|about|for)\b\s+(.+)",
            r"\bwhat do you know about\b\s+(.+)",
            r"\bshow me\b\s+(.+)",
            r"\bget me\b\s+(.+)",
        ]
        for p in patterns:
            m = re.search(p, q)
            if m:
                name = m.group(1).strip().rstrip("?").strip()
                stop_words = ["the", "a", "an", "company", "lead", "info", "details", "information"]
                words = name.split()
                words = [w for w in words if w.lower() not in stop_words]
                return " ".join(words)
        return ""

    def _detect_meetings_query(self, q: str) -> str:
        """Return "today" or "upcoming" if this looks like a calendar/meetings
        question, else "" (not a meetings query)."""
        # Note: deliberately excludes the bare word "scheduled" — "meeting
        # scheduled" is also the pipeline stage name (see STAGE_KEYWORDS),
        # so a query like "show meeting scheduled leads" must fall through
        # to filter_stage instead of being caught here.
        patterns = [
            r"\bmeetings?\b.*\b(today|this week|upcoming|tomorrow|do i have|coming up)\b",
            r"\b(today|upcoming|this week|tomorrow)\b.*\bmeetings?\b",
            r"\bany meetings?\b",
            r"\bwhat meetings?\b",
            r"\bmy (calendar|schedule)\b",
        ]
        if not any(re.search(p, q) for p in patterns):
            return ""
        return "today" if re.search(r"\btoday\b", q) else "upcoming"

    def _is_campaign_query(self, q: str) -> bool:
        patterns = [
            r"\bcampaign\b.*\b(performance|doing|performing|stats|results)\b",
            r"\bhow (?:is|are)\b.*\bcampaign\b",
            r"\bcampaign\b.*\bhow (?:is|are) it\b",
        ]
        return any(re.search(p, q) for p in patterns)

    def _detect_campaign_name(self, q: str) -> str:
        patterns = [
            r"how (?:is|are)\s+(.+?)\s+campaign",
            r"campaign\s+([a-z0-9 _-]+?)\s+(?:doing|performing|performance|stats|results)",
        ]
        for p in patterns:
            m = re.search(p, q)
            if m:
                name = re.sub(r"^(the|my|this|our)\s+", "", m.group(1).strip())
                if name:
                    return name
        return ""

    def _is_hot_leads_query(self, q: str) -> bool:
        patterns = [
            r"\bhot leads?\b",
            r"\brecent leads?\b",
            r"\bnew leads?\b.*\b(today|this week|recently)\b",
            r"\bleads?\b.*\badded\b.*\b(today|recently|this week)\b",
            r"\bfresh(est)? leads?\b",
        ]
        return any(re.search(p, q) for p in patterns)

    def _is_recommendation(self, q: str) -> bool:
        patterns = [
            r"\bbest\b.*\b(lead|opportunity|target|prospect)\b",
            r"\bshould I\b",
            r"\bwhich\b.*\b(lead|company)\b.*\b(target|focus|prioritize)\b",
            r"\brecommend\b",
            r"\btop\b.*\b(lead|opportunity)\b",
            r"\bhigh\b.*\b(confidence|priority)\b",
        ]
        return any(re.search(p, q) for p in patterns)
