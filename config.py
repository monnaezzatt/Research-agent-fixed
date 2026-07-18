

import os
from dotenv import load_dotenv

load_dotenv()


# LLM Provider Settings

# LLM_PROVIDER controls which backend AnalysisAgent / ReportGenerator use.
# Supported values: "openai", "anthropic"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Generation settings shared across providers
LLM_TEMPERATURE = 0.4
LLM_MAX_TOKENS = 4000

# ---------------------------------------------------------------------------
# Selenium / Scraping Settings
# ---------------------------------------------------------------------------
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
PAGE_LOAD_TIMEOUT = 20          # seconds to wait for a page to load
EXPLICIT_WAIT_TIMEOUT = 10      # seconds for explicit WebDriverWait calls
REQUEST_DELAY_SECONDS = 1.5     # polite delay between requests to the same domain
MAX_RETRIES_PER_PAGE = 2

# Max characters of text to keep per scraped page (keeps LLM context sane)
MAX_TEXT_PER_PAGE = 6000


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "cache_data")  # NOT "cache" -- that name collides with cache.py at the project root
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
LOG_DIR = os.path.join(BASE_DIR, "logs")

for _dir in (CACHE_DIR, OUTPUT_DIR, LOG_DIR):
    os.makedirs(_dir, exist_ok=True)




# Sources the scraper won't attempt to fetch at all (blocked/anti-bot in
# ways that aren't worth retrying). LinkedIn is deliberately NOT in this
# list anymore -- SearchAgent.find_linkedin_url() finds a company's
# LinkedIn page and it now goes through the normal scrape pipeline like
# any other URL. Note LinkedIn heavily rate-limits/blocks headless
# browsers and often shows a login wall, so results from it may be thin.
EXCLUDED_SOURCES = ["glassdoor.com"]

# Domains that should never be treated as a company's "official site" or
# counted as a "news" hit, even though we do want to visit LinkedIn
# separately via find_linkedin_url().
NON_OFFICIAL_DOMAINS = ["wikipedia.org", "linkedin.com", "glassdoor.com"]


COMPANY_SUBPAGES = [
    "/about",
    "/about-us",
    "/company",
    "/careers",
    "/jobs",
    "/news",
    "/press",
    "/blog",
]

# Reddit search is done via the public JSON search endpoint, no auth needed.
REDDIT_SEARCH_URL = "https://www.reddit.com/search.json"

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"