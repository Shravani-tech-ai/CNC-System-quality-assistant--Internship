import os
import requests
from bs4 import BeautifulSoup
from prompts.webscraper_prompts import WEBSCRAPER_SYSTEM_PROMPT
from gemini_client import generate_text


SCRAPE_URLS = [
    "https://en.wikipedia.org/wiki/Numerical_control",
    "https://en.wikipedia.org/wiki/Six_Sigma",
    "https://en.wikipedia.org/wiki/Machine_tool",
]


def scrape_urls():
    all_text = ""

    for url in SCRAPE_URLS:
        try:
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            text = " ".join(
                p.get_text(strip=True)
                for p in soup.find_all("p")
                if p.get_text(strip=True)
            )
            all_text += f"\n\n=== {url} ===\n{text}"
        except Exception as e:
            print(f"Failed scraping {url}: {e}")

    return all_text[:20000]


def webscraper_generate_answer(query: str):
    scraped_content = scrape_urls()

    if scraped_content.strip():
        prompt = f"""
{WEBSCRAPER_SYSTEM_PROMPT}

Scraped Content:
{scraped_content}

User Question:
{query}

Answer:
"""
    else:
        prompt = f"""
{WEBSCRAPER_SYSTEM_PROMPT}

User Question:
{query}

Answer:
"""

    generated_text = generate_text(prompt)

    return {
        "answer": generated_text,
        "sources": [{"url": u} for u in SCRAPE_URLS] if scraped_content.strip() else []
    }