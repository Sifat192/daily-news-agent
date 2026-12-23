import os
import re
import requests
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq

load_dotenv()

SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY")

app = FastAPI(title="Daily News Agent")

# --- Output Schema ---
class NewsItem(BaseModel):
    headline: str
    source: str
    published: str
    summary: str
    url: str

class NewsDigest(BaseModel):
    category: str
    articles: List[NewsItem]

class FilteredIndices(BaseModel):
    keep_indices: List[int] = Field(
        description="List of 0-based integer indices of articles to keep"
    )

# --- 24-Hour Verification & Deduplication ---
def is_within_24_hours(date_str: str) -> bool:
    if not date_str:
        return False
    lower = date_str.lower()
    fresh_markers = ("minute", "minutes", "hour", "hours", "just now", "min ago", "hr ago")
    return any(marker in lower for marker in fresh_markers)

def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", title.lower()).strip()

def fetch_recent_news(query: str) -> List[NewsItem]:
    """Fetch deduplicated Google News stories published within the last 24 hours."""
    clean_query = re.sub(r"site:\S+", "", query).strip() or "technology"
    endpoint = "https://serpapi.com" + "/search.json"

    response = requests.get(
        endpoint,
        params={
            "engine": "google",
            "tbm": "nws",
            "tbs": "qdr:d",
            "q": clean_query,
            "api_key": SERPAPI_API_KEY,
        },
        timeout=15,
    )
    response.raise_for_status()

    articles = response.json().get("news_results", [])
    seen_titles = set()
    verified_recent: List[NewsItem] = []

    for item in articles:
        published = item.get("date", "")
        if not is_within_24_hours(published):
            continue

        title = item.get("title", "").strip()
        norm = normalize_title(title)
        if not title or norm in seen_titles:
            continue
        seen_titles.add(norm)

        verified_recent.append(
            NewsItem(
                headline=title,
                source=item.get("source", "Unknown source").strip(),
                published=published.strip(),
                summary=item.get("snippet", "No summary available.").strip(),
                url=item.get("link", "").strip(),
            )
        )

    return verified_recent

llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0)
filter_llm = llm.with_structured_output(FilteredIndices, method="json_mode")

# --- Routes ---
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def serve_home():
    return FileResponse("static/index.html")

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/api/news", response_model=NewsDigest)
def get_news(category: str = Query(default="technology", min_length=2, max_length=50)):
    try:
        candidates = fetch_recent_news(category)
        if not candidates:
            return NewsDigest(category=category, articles=[])

        numbered_list = "\n".join(
            f"[{idx}] {art.headline} ({art.source}, {art.published}) - {art.summary}"
            for idx, art in enumerate(candidates)
        )

        prompt = (
            f"You are a strict news editor filtering stories for the category: '{category}'.\n"
            "Return a JSON object with a single key `keep_indices` containing the 0-based integer indices of valid stories.\n"
            "Rules:\n"
            "1. Keep ONLY stories genuinely relevant to the requested category.\n"
            "2. Exclude stock-picking clickbait, promotional templates, and unrelated press releases.\n"
            "3. If two articles cover the exact same event, keep ONLY the primary/wire source (e.g., Reuters over secondary blogs).\n\n"
            f"Candidate Articles:\n{numbered_list}"
        )

        selection = filter_llm.invoke(prompt)
        filtered_articles = [
            candidates[i]
            for i in selection.keep_indices
            if 0 <= i < len(candidates)
        ]

        return NewsDigest(category=category, articles=filtered_articles)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
