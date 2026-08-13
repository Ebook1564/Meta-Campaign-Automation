"""
Helper script to add LinkedIn profiles to the cache.

Usage:
    python add_to_cache.py

Workflow:
    1. Use the `websearch` tool to find LinkedIn profile data
    2. Run this script interactively
    3. Paste the JSON data when prompted
    4. The data is saved to linkedin_cache.json
"""
import json
from pathlib import Path

CACHE_FILE = Path(__file__).parent.parent / "linkedin_cache.json"


def load_cache() -> dict:
    if CACHE_FILE.exists():
        with open(CACHE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_cache(cache: dict):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
    print(f"Saved to {CACHE_FILE}")


def add_entry():
    cache = load_cache()

    founder_name = input("Founder name: ").strip()
    company_name = input("Company name: ").strip()

    if not founder_name or not company_name:
        print("Both fields required.")
        return

    cache_key = f"{founder_name.lower()}|{company_name.lower()}"

    print(f"\nPaste JSON data for {founder_name} at {company_name}:")
    print("(Press Enter twice to finish)\n")

    lines = []
    empty_count = 0
    while True:
        line = input()
        if line == "":
            empty_count += 1
            if empty_count >= 2:
                break
            lines.append(line)
        else:
            empty_count = 0
            lines.append(line)

    json_str = "\n".join(lines).strip()
    if not json_str:
        print("No data provided.")
        return

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"Invalid JSON: {e}")
        return

    cache[cache_key] = data
    save_cache(cache)
    print(f"\nAdded {cache_key} to cache.")


def list_entries():
    cache = load_cache()
    if not cache:
        print("Cache is empty.")
        return

    print(f"\nCached profiles ({len(cache)}):")
    for key in cache:
        data = cache[key]
        url = data.get("linkedin_url", "N/A")
        print(f"  {key}: {url}")


def delete_entry():
    cache = load_cache()
    list_entries()

    key = input("\nEnter key to delete (format: name|company): ").strip()
    if key in cache:
        del cache[key]
        save_cache(cache)
        print(f"Deleted {key}")
    else:
        print("Key not found.")


if __name__ == "__main__":
    while True:
        print("\n--- LinkedIn Cache Manager ---")
        print("1. Add profile")
        print("2. List profiles")
        print("3. Delete profile")
        print("4. Exit")

        choice = input("\nChoice: ").strip()

        if choice == "1":
            add_entry()
        elif choice == "2":
            list_entries()
        elif choice == "3":
            delete_entry()
        elif choice == "4":
            break
        else:
            print("Invalid choice.")
