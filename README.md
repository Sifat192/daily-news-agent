# 24-Hour Verified Daily News Agent

An agentic AI news aggregator that fetches, deduplicates, and verifies news stories published within the **last 24 hours**, served through a FastAPI backend and a clean dark-mode web interface.

**Live Demo:** [daily-news-agent-voej.onrender.com](https://daily-news-agent-voej.onrender.com/)

---

## Key Features

- **Strict 24-Hour Freshness Filter:** Filters SerpAPI Google News results in Python using relative timestamp checks (`minutes`, `hours`, `just now`) before passing candidates to the LLM.
- **Title Deduplication:** Normalizes headlines to eliminate syndicated duplicates across outlets (e.g., identical wire articles republished on multiple finance sites).
- **Zero-Hallucination Structured Output:** Uses Groq (`openai/gpt-oss-20b`) in `json_mode` to return only the integer indices (`keep_indices`) of relevant, non-clickbait stories—preserving original headlines, sources, timestamps, snippets, and URLs untouched from SerpAPI.
- **FastAPI + Vanilla JS UI:** Serves both the responsive frontend (`/`) and typed REST API (`/api/news`) from a single lightweight deployment.

---

## How It Works

1. **Fetch & Filter (`fetch_recent_news`):** Queries SerpAPI (`engine=google`, `tbm=nws`, `tbs=qdr:d`), discards articles older than 24 hours, and removes duplicate titles.
2. **Editorial Curation (`ChatGroq` + `json_mode`):** Passes numbered candidate stories to `openai/gpt-oss-20b` to drop stock-picking clickbait, promotional templates, and duplicate event coverage.
3. **Structured Response (`NewsDigest`):** Maps the selected indices back to verified `NewsItem` objects and returns clean JSON to the browser.

---

## Project Structure

```text
daily-news-agent/
├── app.py              # FastAPI server, SerpAPI fetcher, and Groq curation pipeline
├── static/
│   └── index.html      # Single-page frontend UI with topic chips and custom search
├── requirements.txt    # Python dependencies
└── .gitignore          # Excludes .env, .venv/, and __pycache__/
```

---

## Local Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd daily-news-agent
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Create a `.env` file in the project root:
   ```env
   GROQ_API_KEY=your_groq_api_key
   SERPAPI_API_KEY=your_serpapi_api_key
   ```

5. **Run the server locally:**
   ```bash
   uvicorn app:app --reload
   ```
   Open `http://127.0.0.1:8000` in your browser.

---

## API Reference

### `GET /api/news`
Returns verified news articles from the past 24 hours for a given topic.

- **Query Parameter:** `category` (string, default: `"technology"`, length: `2–50`)
- **Example Request:**
  ```http
  GET /api/news?category=artificial%20intelligence
  ```
- **Example Response:**
  ```json
  {
    "category": "artificial intelligence",
    "articles": [
      {
        "headline": "Example Verified Headline",
        "source": "Reuters",
        "published": "3 hours ago",
        "summary": "Concise factual summary from the news snippet.",
        "url": "https://reuters.com..."
      }
    ]
  }
  ```

### `GET /health`
Health-check endpoint returning `{"status": "ok"}`.

---

## Tech Stack

- **Backend:** FastAPI, Uvicorn, Pydantic
- **AI / Orchestration:** LangChain, Groq (`openai/gpt-oss-20b`)
- **Search Data:** SerpAPI (Google News)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Hosting:** Render
