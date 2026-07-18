
import os
import time
from typing import Optional

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
import config
from cache import get_cached, set_cached
from logger import get_logger

logger = get_logger(__name__)


class ScrapingAgent:

    def __init__(self, headless: bool = config.HEADLESS):
        self.headless = headless
        self.driver = None
        self._last_request_time = {}  # domain -> timestamp, for rate limiting

    # ------------------------------------------------------------------
    # Driver lifecycle
    # ------------------------------------------------------------------
    def start(self):
        
        if self.driver is not None:
            return

        logger.info("Starting Chrome WebDriver...")
        options = Options()
        if self.headless:
            options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )

        # On Streamlit Community Cloud (and most Linux containers) Chrome
        # isn't installed via webdriver-manager's usual download -- instead
        # `packages.txt` installs system chromium/chromium-driver. If those
        # binaries exist, point Selenium straight at them. Locally (Windows/
        # Mac dev), fall back to webdriver-manager auto-downloading the
        # matching driver, same as before.
        chromium_binary = next(
            (p for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)),
            None,
        )
        chromedriver_binary = next(
            (p for p in ("/usr/bin/chromedriver",) if os.path.exists(p)),
            None,
        )

        try:
            if chromium_binary and chromedriver_binary:
                logger.info(f"Using system Chromium at {chromium_binary}")
                options.binary_location = chromium_binary
                service = Service(chromedriver_binary)
            else:
                service = Service(ChromeDriverManager().install())

            self.driver = webdriver.Chrome(service=service, options=options)
            self.driver.set_page_load_timeout(config.PAGE_LOAD_TIMEOUT)
            logger.info("WebDriver started successfully.")
        except WebDriverException as e:
            short_reason = str(e).strip().splitlines()[0] if str(e).strip() else "unknown error"
            logger.error(f"Failed to start WebDriver: {short_reason}")
            raise

    def stop(self):
        """Quit the WebDriver and release resources. Always call when done."""
        if self.driver is not None:
            try:
                self.driver.quit()
                logger.info("WebDriver stopped.")
            except WebDriverException as e:
                logger.warning(f"Error while stopping WebDriver: {e}")
            finally:
                self.driver = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()

    # ------------------------------------------------------------------
    # Rate limiting
    # ------------------------------------------------------------------
    def _respect_rate_limit(self, url: str):
        """Enforce a polite delay between requests to the same domain."""
        from urllib.parse import urlparse

        domain = urlparse(url).netloc
        last = self._last_request_time.get(domain, 0)
        elapsed = time.time() - last
        if elapsed < config.REQUEST_DELAY_SECONDS:
            time.sleep(config.REQUEST_DELAY_SECONDS - elapsed)
        self._last_request_time[domain] = time.time()

    # ------------------------------------------------------------------
    # Core fetch + extract
    # ------------------------------------------------------------------
    def fetch_page(self, url: str, use_cache: bool = True) -> Optional[dict]:
       
        if any(excluded in url for excluded in config.EXCLUDED_SOURCES):
            logger.info(f"Skipping excluded source: {url}")
            return None

        if use_cache:
            cached = get_cached(url)
            if cached is not None:
                return cached

        if self.driver is None:
            raise RuntimeError("ScrapingAgent.start() must be called before fetch_page()")

        self._respect_rate_limit(url)

        for attempt in range(1, config.MAX_RETRIES_PER_PAGE + 1):
            try:
                logger.debug(f"Fetching ({attempt}/{config.MAX_RETRIES_PER_PAGE}): {url}")
                self.driver.get(url)

                
                WebDriverWait(self.driver, config.EXPLICIT_WAIT_TIMEOUT).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )

                html = self.driver.page_source
                title = self.driver.title
                text = self._extract_clean_text(html)

                result = {"url": url, "title": title, "text": text}
                if use_cache:
                    set_cached(url, result)
                return result

            except TimeoutException:
                logger.debug(f"Timeout loading {url} (attempt {attempt})")
            except WebDriverException as e:
                # Full detail (incl. Selenium's stacktrace) is fine here --
                # this is DEBUG, so it only ever lands in the file log, not
                # the console/Streamlit Cloud log.
                logger.debug(f"WebDriver error on {url} (attempt {attempt}): {e}")

            time.sleep(1)

        logger.warning(f"Failed to load: {url}")
        return None

    @staticmethod
    def _extract_clean_text(html: str) -> str:
        
        soup = BeautifulSoup(html, "html.parser")

        for tag in soup(["script", "style", "noscript", "svg", "footer", "nav"]):
            tag.decompose()

        text = soup.get_text(separator=" ", strip=True)
        # Collapse repeated whitespace produced by stripping tags
        text = " ".join(text.split())

        return text[: config.MAX_TEXT_PER_PAGE]

    def screenshot(self, path: str) -> bool:
        """Save a screenshot of the current page. Returns success bool."""
        if self.driver is None:
            return False
        try:
            self.driver.save_screenshot(path)
            logger.info(f"Screenshot saved: {path}")
            return True
        except WebDriverException as e:
            logger.warning(f"Screenshot failed: {e}")
            return False