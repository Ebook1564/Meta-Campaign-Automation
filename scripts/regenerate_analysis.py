import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database import Database
from dataset_builder import DatasetBuilder
from ollama_client import OllamaClient


def regenerate_analysis(limit=None):
    db = Database(str(Path(__file__).parent.parent / "data" / "leads.db"))
    ollama = OllamaClient()

    if not ollama.is_connected():
        print("ERROR: Ollama is not running. Start Ollama first.")
        return

    print("Connected to Ollama.")
    print(f"Database has {db.count()} leads.\n")

    leads = db.get_all_leads()
    if limit:
        leads = leads[:limit]

    builder = DatasetBuilder(ollama_url="http://localhost:11434")
    total = len(leads)
    success = 0
    errors = 0

    for i, lead in enumerate(leads, 1):
        lead_id = lead["id"]
        company = lead["lead"]["company"]
        industry = lead["company_profile"]["industry"]
        about = lead["company_profile"]["about_us"]
        services = lead["company_profile"]["services"]
        turnover = lead["lead"]["turnover"]
        business_model = lead["lead"]["business_model"]
        location = lead["company_profile"]["location"]
        name = lead["lead"]["name"]

        context_parts = [
            f"Company: {company}",
            f"Contact: {name}",
            f"Industry: {industry}",
            f"Location: {location}",
            f"Turnover: {turnover}",
            f"Business Model: {business_model}",
        ]
        if about:
            context_parts.append(f"About: {about[:500]}")
        if services:
            context_parts.append(f"Services: {', '.join(services[:8])}")

        context = "\n".join(context_parts)

        print(f"[{i}/{total}] {company} ({industry})...", end=" ", flush=True)

        try:
            pain_points = builder._llm_generate_pain_points(context)
            growth_opps = builder._llm_generate_growth_opps(context)
            competitors = builder._llm_generate_competitors(context)
            positioning = builder._llm_generate_positioning(context)
            meeting_strategy = builder._llm_generate_meeting_strategy(context)
            key_talking_points = builder._llm_generate_talking_points(context)
            discovery_questions = builder._llm_generate_discovery_questions(context)
            software_opp = builder._llm_generate_software_opp(context)

            ai_analysis = {
                "pain_points": pain_points,
                "growth_opportunities": growth_opps,
                "competitor_context": competitors,
                "positioning": positioning,
                "meeting_strategy": meeting_strategy,
                "key_talking_points": key_talking_points,
                "discovery_questions": discovery_questions,
                "software_opportunity": software_opp,
            }

            db.update_ai_analysis(lead_id, ai_analysis)

            db.update_lead(lead_id, {
                "pain_points": pain_points,
                "growth_opps": growth_opps,
                "competitors": competitors,
                "positioning": positioning,
                "meeting_strategy": meeting_strategy,
                "key_talking_points": key_talking_points,
                "discovery_questions": discovery_questions,
                "software_opportunity": software_opp,
            })

            print("OK")
            success += 1

        except Exception as e:
            print(f"ERROR: {e}")
            errors += 1

    print(f"\nDone. {success} regenerated, {errors} errors out of {total} leads.")


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    regenerate_analysis(limit)
