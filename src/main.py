import click
import shutil
import sys
import os
import re
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ocr_engine import OCREngine
from data_parser import DataParser
from doc_generator import DocGenerator
from folder_monitor import FolderMonitor
from website_scraper import WebsiteScraper


BASE_DIR = Path(__file__).parent.parent
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
PROCESSED_DIR = BASE_DIR / "processed"
FOUNDERS_DIR = BASE_DIR / "founders"


def process_image(image_path: str, max_pages: int = 30):
    click.echo(f"\n{'='*60}")
    click.echo(f"Processing: {image_path}")
    click.echo(f"{'='*60}\n")

    try:
        click.echo("[1/5] Running OCR...")
        ocr = OCREngine()
        text = ocr.extract_text(image_path)

        click.echo("[2/5] Parsing extracted data...")
        parser = DataParser()
        data = parser.parse(text)

        founder_name = re.sub(r'[<>:"/\\|?*]', '', data.get("name", "unknown")).replace(" ", "_")
        founder_dir = FOUNDERS_DIR / founder_name
        founder_dir.mkdir(parents=True, exist_ok=True)

        ocr_data_path = founder_dir / "ocr_extracted.json"
        with open(ocr_data_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        click.echo(f"  Saved OCR data to: {ocr_data_path}")

        company_name = data.get("company_name", "")
        website_url = data.get("website", "")
        founder_full_name = data.get("name", "")

        click.echo(f"\n[3/5] Scraping website: {website_url}")
        click.echo(f"  Max pages: {max_pages}")
        website_scraper = WebsiteScraper()
        website_data = website_scraper.crawl_site(website_url, max_pages=max_pages, cache_dir=str(founder_dir))

        pages_crawled = website_data.get("pages_crawled", 0)
        click.echo(f"  Pages crawled: {pages_crawled}")
        click.echo(f"  Services found: {len(website_data.get('services', []))}")
        click.echo(f"  Team members found: {len(website_data.get('team', []))}")
        click.echo(f"  Testimonials found: {len(website_data.get('testimonials', []))}")

        website_data_path = founder_dir / "website_data.json"
        with open(website_data_path, 'w', encoding='utf-8') as f:
            json.dump(website_data, f, indent=2, ensure_ascii=False)
        click.echo(f"  Saved website data to: {website_data_path}")

        founder_linkedin = {}
        company_linkedin = {}

        team = website_data.get("team", [])
        if team:
            founder = team[0]
            founder_linkedin = {
                "name": founder.get("name", ""),
                "designation": founder.get("designation", ""),
                "current_company": company_name,
                "location": website_data.get("location", ""),
                "about": website_data.get("about_us", ""),
                "linkedin_url": website_data.get("founder_social", {}).get("linkedin", ""),
            }
            click.echo(f"  Founder from website: {founder.get('name', 'N/A')}")

        company_linkedin = {
            "company_name": company_name,
            "about": website_data.get("about_us", ""),
            "industry": website_data.get("industry", ""),
            "location": website_data.get("location", ""),
            "founded": website_data.get("founded", ""),
            "company_size": website_data.get("company_size", ""),
            "specialties": website_data.get("services", [])[:5],
        }

        founder_linkedin_path = founder_dir / "founder_linkedin.json"
        with open(founder_linkedin_path, 'w', encoding='utf-8') as f:
            json.dump(founder_linkedin, f, indent=2, ensure_ascii=False)

        company_linkedin_path = founder_dir / "company_linkedin.json"
        with open(company_linkedin_path, 'w', encoding='utf-8') as f:
            json.dump(company_linkedin, f, indent=2, ensure_ascii=False)

        click.echo(f"\n[4/5] Generating meeting brief...")
        generator = DocGenerator()
        filename = f"{founder_name}_brief.docx"
        output_path = founder_dir / filename

        counter = 1
        while output_path.exists():
            filename = f"{founder_name}_brief_{counter}.docx"
            output_path = founder_dir / filename
            counter += 1

        generator.generate(data, founder_linkedin, company_linkedin, website_data, str(output_path))
        click.echo(f"  Generated: {output_path}")

        click.echo(f"\n[5/5] Copying and archiving...")
        try:
            output_copy = OUTPUT_DIR / filename
            shutil.copy2(str(output_path), str(output_copy))
            click.echo(f"  Copied to: {output_copy}")
        except Exception as copy_error:
            click.echo(f"  Warning: Could not copy to output folder: {copy_error}")

        # Image stays in input/ folder (not moved to processed/)
        click.echo(f"\n{'='*60}")
        click.echo(f"SUCCESS: Meeting brief generated for {founder_name}")
        click.echo(f"{'='*60}\n")

    except Exception as e:
        click.echo(f"Error processing {image_path}: {e}")
        import traceback
        traceback.print_exc()


@click.group()
def cli():
    pass


@cli.command()
@click.option("--image", type=str, help="Process a single image")
@click.option("--max-pages", type=int, default=30, help="Max pages to crawl per website")
def process(image, max_pages):
    OUTPUT_DIR.mkdir(exist_ok=True)
    PROCESSED_DIR.mkdir(exist_ok=True)
    FOUNDERS_DIR.mkdir(exist_ok=True)

    if image:
        process_image(image, max_pages=max_pages)
    else:
        for img in INPUT_DIR.glob("*"):
            if img.suffix.lower() in {".jpg", ".jpeg", ".png", ".gif", ".bmp"}:
                process_image(str(img), max_pages=max_pages)


@cli.command()
def watch():
    OUTPUT_DIR.mkdir(exist_ok=True)
    PROCESSED_DIR.mkdir(exist_ok=True)
    FOUNDERS_DIR.mkdir(exist_ok=True)

    monitor = FolderMonitor(str(INPUT_DIR), lambda img: process_image(img))
    monitor.start()


if __name__ == "__main__":
    cli()
