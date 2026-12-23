import os
import re
import requests
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_groq import ChatGroq

load_dotenv()

SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY")

app = FastAPI(title="Daily News Agent")

# --- Structured Output Schema ---
class NewsItem(BaseModel):
    headline: str = Field(description="Clear, factual headline from the search results")
    source: str = Field(description="Publisher name, e.g., Reuters, TechCrunch")
    published: str = Field(description="Relative timestamp, e.g., 3 hours ago")
    summary: str = Field(description="1-2 sentence factual summary strictly matching the snippet")
    url: str = Field(description="Exact article URL from search results")

class NewsDigest(BaseModel):
    category: str
    articles: List[NewsItem]

# --- 24-Hour Verification & Deduplication ---
def is_within_24_hours(date_str: str) -> bool:
    if not date_str:
        return False
    lower = date_str.lower()
    fresh_markers = ("minute", "minutes", "hour", "hours", "just now", "min ago", "hr ago")
    return any(marker in lower for marker in fresh_markers)

def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", title.lower()).strip()

@tool
def web_search(query: str) -> str:
    """Search Google News for deduplicated stories published within the last 24 hours.
    Pass ONLY a short topic or category keyword (e.g., 'technology', 'artificial intelligence', 'world').
    Do NOT include 'site:', '24 hours', or date operators.
    """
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
    if not response.ok:
        return f"SEARCH_API_ERROR: {response.status_code}"

    articles = response.json().get("news_results", [])
    seen_titles = set()
    verified_recent = []

    for item in articles:
        published = item.get("date", "")
        if not is_within_24_hours(published):
            continue

        title = item.get("title", "").strip()
        norm = normalize_title(title)
        if not title or norm in seen_titles:
            continue
        seen_titles.add(norm)

        source = item.get("source", "Unknown source").strip()
        snippet = item.get("snippet", "").strip()
        link = item.get("link", "").strip()

        verified_recent.append(
            f"- Title: {title}\n"
            f"  Source: {source}\n"
            f"  Published: {published}\n"
            f"  Summary: {snippet}\n"
            f"  URL: {link}"
        )

    if not verified_recent:
        return "NO_RECENT_NEWS_FOUND"

    return "\n\n".join(verified_recent)

llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0)

agent = create_agent(
    model=llm,
    tools=[web_search],
    response_format=NewsDigest,
    system_prompt=(
        "You are a strict, fact-checking news editor. "
        "Always call `web_search` with the requested category keyword. "
        "Rules:\n"
        "1. Include ONLY facts explicitly stated in `web_search`. Never extrapolate or invent.\n"
        "2. Exclude stock-picking clickbait and promotional templates.\n"
        "3. If two articles cover the exact same event, merge them into ONE entry using the primary source.\n"
        "4. Preserve exact URLs and timestamps from `web_search`."
    ),
)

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
        result = agent.invoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": f"Provide verified news from the {category} category.",
                    }
                ]
            }
        )
        structured = result.get("structured_response")
        if not structured:
            return NewsDigest(category=category, articles=[])
        return structured
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
