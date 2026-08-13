import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database import Database
from dataset_builder import DatasetBuilder
from web_search import WebSearch


def enrich_leads(limit=None, lead_id=None):
    db = Database(str(Path(__file__).parent.parent / "data" / "leads.db"))
    web = WebSearch()
    builder = DatasetBuilder(ollama_url="http://localhost:11434")

    if lead_id:
        leads = [db.get_lead(lead_id)]
        if not leads[0]:
            print(f"Lead not found: {lead_id}")
            return
    else:
        leads = db.get_all_leads()
        if limit:
            leads = leads[:limit]

    total = len(leads)
    success = 0
    errors = 0

    print(f"Enriching {total} leads...\n")

    for i, lead in enumerate(leads, 1):
        lid = lead["id"]
        company = lead["lead"]["company"]
        industry = lead["company_profile"]["industry"]
        website = lead["lead"]["website"]

        print(f"[{i}/{total}] {company}...", end=" ", flush=True)

        try:
            search_results = []
            if company:
                search_results = web.search_company(company, industry)
                time.sleep(1)

            new_about = lead["company_profile"]["about_us"]
            new_services = lead["company_profile"]["services"]
            new_location = lead["company_profile"]["location"]

            for r in search_results:
                snippet = r.get("snippet", "")
                if snippet and len(snippet) > len(new_about or ""):
                    new_about = snippet

            context_parts = [
                f"Company: {company}",
                f"Industry: {industry}",
                f"Location: {new_location}",
                f"Turnover: {lead['lead']['turnover']}",
                f"Business Model: {lead['lead']['business_model']}",
            ]
            if new_about:
                context_parts.append(f"About: {new_about[:500]}")
            if new_services:
                context_parts.append(f"Services: {', '.join(new_services[:8])}")

            context = "\n".join(context_parts)

            pain_points = builder._llm_generate_pain_points(context)
            growth_opps = builder._llm_generate_growth_opps(context)
            competitors = builder._llm_generate_competitors(context)
            positioning = builder._llm_generate_positioning(context)
            meeting_strategy = builder._llm_generate_meeting_strategy(context)

            db.update_lead(lid, {
                "about_us": new_about,
                "pain_points": pain_points,
                "growth_opps": growth_opps,
                "competitors": competitors,
                "positioning": positioning,
                "meeting_strategy": meeting_strategy,
            })

            ai_analysis = {
                "pain_points": pain_points,
                "growth_opportunities": growth_opps,
                "competitor_context": competitors,
                "positioning": positioning,
                "meeting_strategy": meeting_strategy,
                "web_search_results": search_results[:3],
            }
            db.update_ai_analysis(lid, ai_analysis)

            db.log_interaction(lid, "enriched", f"Web enrichment completed. {len(search_results)} web results.")
            print("OK")
            success += 1

        except Exception as e:
            print(f"ERROR: {e}")
            errors += 1

    print(f"\nDone. {success} enriched, {errors} errors out of {total} leads.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--lead-id":
        enrich_leads(lead_id=sys.argv[2])
    else:
        limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
        enrich_leads(limit)
