"""
Quick helper to add a LinkedIn profile to cache from command line.

Usage:
    python add_cache_entry.py --name "John Doe" --company "Acme Inc" --url "https://linkedin.com/in/johndoe" --data-file profile.json
"""
import json
import argparse
from pathlib import Path

CACHE_FILE = Path(__file__).parent.parent / "linkedin_cache.json"


def main():
    parser = argparse.ArgumentParser(description="Add LinkedIn profile to cache")
    parser.add_argument("--name", help="Founder name")
    parser.add_argument("--company", help="Company name")
    parser.add_argument("--url", help="LinkedIn profile URL")
    parser.add_argument("--data-file", help="JSON file with full profile data")
    parser.add_argument("--list", action="store_true", help="List all cached profiles")
    args = parser.parse_args()

    if CACHE_FILE.exists():
        with open(CACHE_FILE, 'r', encoding='utf-8') as f:
            cache = json.load(f)
    else:
        cache = {}

    if args.list:
        print(f"Cached profiles ({len(cache)}):")
        for key in cache:
            url = cache[key].get("linkedin_url", "N/A")
            print(f"  {key}: {url}")
        return

    if not args.name or not args.company:
        parser.error("--name and --company are required (unless --list)")

    cache_key = f"{args.name.lower()}|{args.company.lower()}"

    if args.data_file:
        with open(args.data_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        data = {"linkedin_url": args.url or ""}

    cache[cache_key] = data

    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)

    print(f"Added {cache_key} to cache.")


if __name__ == "__main__":
    main()
