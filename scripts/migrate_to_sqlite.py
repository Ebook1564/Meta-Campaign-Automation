import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database import Database


def migrate_jsonl_to_sqlite(jsonl_path: str = "datasets/leads_rag.jsonl", db_path: str = "data/leads.db"):
    jsonl = Path(jsonl_path)
    if not jsonl.exists():
        print(f"Error: {jsonl_path} not found")
        return 0

    db = Database(db_path)
    count = 0

    with open(jsonl, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                lead = json.loads(line)
                lead_id = db.insert_lead(lead)
                count += 1
                print(f"  Migrated: {lead.get('lead', {}).get('company', 'Unknown')} -> {lead_id}")
            except Exception as e:
                print(f"  Error migrating lead: {e}")

    print(f"\nMigrated {count} leads to {db_path}")
    print(f"Total leads in database: {db.count()}")
    return count


if __name__ == "__main__":
    migrate_jsonl_to_sqlite()
