
from typing import List, Optional
from urllib.parse import quote, unquote, urlparse, parse_qs

import requests 

import config 
from logger import get_logger

logger = get_logger(__name__)

HTTP_TIMEOUT = 10
USER_AGENT = "AIMeetingPrepAgent/1.0 (educational project)"


class SearchAgent:
    

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    @staticmethod
    def _resolve_ddg_href(href: str) -> Optional[str]:
        """
        DuckDuckGo's HTML results (duckduckgo.com/html/) return result
        links as a protocol-relative redirect, e.g.
        '//duckduckgo.com/l/?uddg=<url-encoded-target>&rut=...'
        instead of the real destination URL. Passed straight through,
        that missing 'https:' scheme makes Selenium's driver.get() fail
        with "invalid argument". This unwraps the redirect and returns
        the actual target URL (with a scheme) so downstream fetches hit
        the real page directly instead of bouncing through DuckDuckGo.
        """
        if not href:
            return None
        if href.startswith("//"):
            href = "https:" + href
        parsed = urlparse(href)
        if "duckduckgo.com" in parsed.netloc and parsed.path == "/l/":
            target = parse_qs(parsed.query).get("uddg", [None])[0]
            return unquote(target) if target else None
        return href

   #official website
   
    def guess_company_domain(self, company_name: str) -> Optional[str]:
       
        try:
            query = quote(f"{company_name} official site")
            url = f"https://duckduckgo.com/html/?q={query}"
            resp = self.session.get(url, timeout=HTTP_TIMEOUT) 
            resp.raise_for_status()

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")

            for link in soup.select("a.result__a"):
                href = self._resolve_ddg_href(link.get("href", ""))
                if href and not any(
                    bad in href for bad in config.NON_OFFICIAL_DOMAINS
                ):
                    logger.info(f"Guessed domain for '{company_name}': {href}")
                    return href

            logger.warning(f"No domain guess found for '{company_name}'")
            return None

        except requests.RequestException as e:
            logger.warning(f"Domain guess failed for '{company_name}': {e}")
            return None

    def build_subpage_urls(self, root_domain: str) -> List[str]: 
        
        root = root_domain.rstrip("/")
        return [root + path for path in config.COMPANY_SUBPAGES] 

    
  # wikipedia
    def find_wikipedia_url(self, company_name: str) -> Optional[str]:
        
        try:
            params = {
                "action": "query",
                "list": "search",
                "srsearch": company_name,
                "format": "json", 
                "srlimit": 1, 
            }
            resp = self.session.get(
                config.WIKIPEDIA_API_URL, params=params, timeout=HTTP_TIMEOUT
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("query", {}).get("search", [])
            if not results:
                return None

            title = results[0]["title"].replace(" ", "_")
            url = f"https://en.wikipedia.org/wiki/{quote(title)}"
            logger.info(f"Found Wikipedia article for '{company_name}': {url}")
            return url

        except (requests.RequestException, KeyError, ValueError) as e:
            logger.warning(f"Wikipedia lookup failed for '{company_name}': {e}")
            return None 

    # linkedin company page

    def find_linkedin_url(self, company_name: str) -> Optional[str]:
        """
        Find a company's LinkedIn page (e.g. linkedin.com/company/...)
        via a DuckDuckGo search. Note: LinkedIn aggressively blocks
        headless scrapers and often shows a login wall, so even when a
        URL is found here, ScrapingAgent may only be able to pull a
        thin/partial page from it.
        """
        try:
            query = quote(f"{company_name} linkedin company page")
            url = f"https://duckduckgo.com/html/?q={query}"
            resp = self.session.get(url, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")

            for link in soup.select("a.result__a"):
                href = self._resolve_ddg_href(link.get("href", "")) or ""
                if "linkedin.com/company" in href or "linkedin.com/school" in href:
                    logger.info(f"Found LinkedIn page for '{company_name}': {href}")
                    return href

            logger.warning(f"No LinkedIn page found for '{company_name}'")
            return None

        except requests.RequestException as e:
            logger.warning(f"LinkedIn lookup failed for '{company_name}': {e}")
            return None

    # reddit discussions search
   
    
    def search_reddit_discussions(
        self, company_name: str, role: Optional[str] = None, limit: int = 5
    ) -> List[dict]:
       
        query = f"{company_name} interview"
        if role:
            query += f" {role}"

        try:
            params = {"q": query, "limit": limit, "sort": "relevance"}
            resp = self.session.get(
                config.REDDIT_SEARCH_URL, params=params, timeout=HTTP_TIMEOUT
            )
            resp.raise_for_status()
            data = resp.json() # convert json to python dictionary

            posts = [] 
            for child in data.get("data", {}).get("children", []):
                post = child.get("data", {})
                posts.append(
                    {
                        "title": post.get("title", ""),
                        "url": f"https://www.reddit.com{post.get('permalink', '')}",
                        "selftext": post.get("selftext", "")[:1500],
                    }
                )
            logger.info(f"Found {len(posts)} Reddit threads for '{query}'")
            return posts

        except (requests.RequestException, ValueError) as e:
            logger.warning(f"Reddit search failed for '{query}': {e}")
            return []

    
    
    def find_news_urls(self, company_name: str, limit: int = 5) -> List[str]:
        
        try:
            query = quote(f"{company_name} news")
            url = f"https://duckduckgo.com/html/?q={query}"
            resp = self.session.get(url, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")

            urls = []
            for link in soup.select("a.result__a"):
                href = self._resolve_ddg_href(link.get("href", ""))
                if href and not any(
                    bad in href for bad in config.EXCLUDED_SOURCES + ["linkedin.com"]
                ):
                    urls.append(href)
                if len(urls) >= limit:
                    break

            logger.info(f"Found {len(urls)} news URLs for '{company_name}'")
            return urls

        except requests.RequestException as e:
            logger.warning(f"News search failed for '{company_name}': {e}")
            return []