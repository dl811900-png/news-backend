import json
import time
import html as htmllib
import logging
from typing import List, Optional, Dict
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

try:  # optional: better main-content extraction if the library is installed
    import trafilatura
except ImportError:
    trafilatura = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Paragraphs that contain any of these are page furniture (comment box, author bio, ads), not article text.
BOILERPLATE_PHRASES = [
    "join conversation",
    "toi community guidelines",
    "share your thoughts in the comments",
    "reporters work around the clock",
    "download the app",
    "subscribe to our newsletter",
    "follow us on",
]


class NewsScraper:
    def __init__(self):
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.last_method = None  # which extraction method produced the text (for testing)

    def _is_paywall_content(self, text: str) -> bool:
        """Check if extracted text is a paywall/subscription/login message instead of real article content."""
        if not text:
            return True
        paywall_indicators = [
            "you are logged in",
            "active subscription",
            "subscribe to continue",
            "unlock this article",
            "premium subscription",
            "you don't have any active",
            "subscribe now",
            "sign in to continue",
            "become a member",
            "unlock these",
        ]
        text_lower = text.lower()
        return any(indicator in text_lower for indicator in paywall_indicators)

    def _is_boilerplate(self, text: str) -> bool:
        """True when the text is page furniture (for example the TOI comment/author footer)."""
        if not text:
            return True
        head = text[:300].lower()
        return any(p in head for p in BOILERPLATE_PHRASES)

    def _make_request(self, url: str, retries: int = 3) -> Optional[requests.Response]:
        for attempt in range(retries):
            try:
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
                return response
            except requests.RequestException as e:
                logger.warning(f"Request failed (attempt {attempt + 1}/{retries}): {e}")
                if attempt < retries - 1:
                    time.sleep(2)
                else:
                    logger.error(f"Failed to fetch {url} after {retries} attempts")
                    return None

    def _extract_article_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        links = []

        # Common selectors for article links
        selectors = [
            "a[href*='/article/']",
            "a[href*='/articleshow/']",
            "a[href*='/news/']",
            "a[href*='/story/']",
            "a[href*='/post/']",
            "article a[href]",
            ".article-link a[href]",
            ".news-item a[href]",
            "h2 a[href]",
            "h3 a[href]",
        ]

        for selector in selectors:
            elements = soup.select(selector)
            for element in elements:
                href = element.get("href")
                if href:
                    full_url = urljoin(base_url, href)
                    # Only include links from the same domain
                    if urlparse(full_url).netloc == urlparse(base_url).netloc:
                        if full_url not in links:
                            links.append(full_url)

        logger.info(f"Found {len(links)} article links")
        return links[:20]  # Limit to 20 articles per listing page

    # ---------- article body extraction ----------

    def _clean_paragraphs(self, paragraphs: List[str]) -> List[str]:
        """Drop very short fragments (menus, captions) and page-furniture paragraphs."""
        cleaned = []
        for p in paragraphs:
            p = " ".join((p or "").split())
            if len(p) < 25:
                continue
            low = p.lower()
            if any(phrase in low for phrase in BOILERPLATE_PHRASES):
                continue
            cleaned.append(p)
        return cleaned

    def _text_from_jsonld(self, soup: BeautifulSoup) -> Optional[str]:
        """Many news sites publish the full article text as 'articleBody' in JSON-LD metadata."""
        def find_body(node):
            if isinstance(node, dict):
                body = node.get("articleBody")
                if isinstance(body, str) and len(body) > 200:
                    return body
                for v in node.values():
                    found = find_body(v)
                    if found:
                        return found
            elif isinstance(node, list):
                for v in node:
                    found = find_body(v)
                    if found:
                        return found
            return None

        for tag in soup.find_all("script", type="application/ld+json"):
            raw = tag.string or tag.get_text()
            if not raw:
                continue
            try:
                data = json.loads(raw, strict=False)
            except (ValueError, TypeError):
                continue
            body = find_body(data)
            if body:
                body = htmllib.unescape(body)
                body = BeautifulSoup(body, "lxml").get_text(" ", strip=True)
                return body
        return None

    def _text_from_paragraphs(self, soup: BeautifulSoup) -> Optional[str]:
        text_selectors = [
            "article",
            ".article-content",
            ".content",
            ".post-content",
            ".story-body",
            "main p",
            ".article-body",
        ]
        for selector in text_selectors:
            elements = soup.select(selector)
            if not elements:
                continue
            paragraphs = []
            for element in elements:
                if element.name == "p":
                    paragraphs.append(element.get_text(strip=True))
                else:
                    for p in element.find_all("p"):
                        paragraphs.append(p.get_text(strip=True))
            paragraphs = self._clean_paragraphs(paragraphs)
            if paragraphs:
                return " ".join(paragraphs)

        # Fallback: all p tags on the page
        paragraphs = self._clean_paragraphs([p.get_text(strip=True) for p in soup.find_all("p")])
        return " ".join(paragraphs) if paragraphs else None

    def _extract_body(self, soup: BeautifulSoup, raw_html: str = "") -> Optional[str]:
        # 1) JSON-LD articleBody
        text = self._text_from_jsonld(soup)
        if text and not self._is_boilerplate(text):
            self.last_method = "jsonld"
            return text
        # 2) trafilatura main-content extraction (only if installed and raw html available)
        if trafilatura is not None and raw_html:
            try:
                text = trafilatura.extract(raw_html, include_comments=False, include_tables=False)
            except Exception as e:
                logger.warning(f"trafilatura failed: {e}")
                text = None
            if text and len(text) > 200 and not self._is_boilerplate(text):
                self.last_method = "trafilatura"
                return text
        # 3) cleaned paragraphs
        text = self._text_from_paragraphs(soup)
        if text and not self._is_boilerplate(text):
            self.last_method = "paragraphs"
            return text
        self.last_method = None
        return None

    def _extract_article_content(self, soup: BeautifulSoup, url: str, raw_html: str = "") -> Dict[str, Optional[str]]:
        # Try to extract title
        title_selectors = [
            "h1",
            ".article-title",
            ".title",
            "[property='og:title']",
            "title",
        ]

        title = None
        for selector in title_selectors:
            element = soup.select_one(selector)
            if element:
                title = element.get_text(strip=True)
                if title:
                    break

        article_text = self._extract_body(soup, raw_html)

        # Try to extract published date
        date_selectors = [
            "[property='article:published_time']",
            "[property='og:article:published_time']",
            "time",
            ".date",
            ".published-date",
            ".timestamp",
        ]

        published_date = None
        for selector in date_selectors:
            element = soup.select_one(selector)
            if element:
                if element.get("datetime"):
                    published_date = element.get("datetime")
                elif element.get("content"):
                    published_date = element.get("content")
                else:
                    published_date = element.get_text(strip=True)
                if published_date:
                    break

        # Try to extract author
        author_selectors = [
            "[property='article:author']",
            "[property='og:article:author']",
            ".author",
            ".byline",
            ".writer",
        ]

        author = None
        for selector in author_selectors:
            element = soup.select_one(selector)
            if element:
                author = element.get_text(strip=True)
                if author:
                    break

        return {
            "title": title,
            "article_text": article_text,
            "published_date": published_date,
            "author": author,
            "source_url": url,
        }

    def scrape_article(self, url: str) -> Optional[Dict[str, Optional[str]]]:
        logger.info(f"Scraping article: {url}")

        # Try with requests
        response = self._make_request(url)
        if response:
            try:
                soup = BeautifulSoup(response.content, "lxml")
                content = self._extract_article_content(soup, url, response.text)

                # Validate that we got meaningful, non-paywall, non-boilerplate content
                if (
                    content
                    and content.get("article_text")
                    and len(content["article_text"]) > 100
                    and not self._is_paywall_content(content["article_text"])
                    and not self._is_boilerplate(content["article_text"])
                ):
                    logger.info(f"Successfully scraped ({self.last_method}): {url}")
                    return content
                else:
                    logger.warning(f"Insufficient, paywalled or boilerplate content, skipping: {url}")
                    return None
            except Exception as e:
                logger.error(f"Error parsing HTML with requests: {e}")
                return None

        logger.error(f"Failed to scrape article (no response): {url}")
        return None

    def scrape_articles(self, url: str) -> List[Dict[str, Optional[str]]]:
        logger.info(f"Starting scrape for: {url}")

        # First, check if it's a listing page or a single article
        response = self._make_request(url)
        if not response:
            return []

        soup = BeautifulSoup(response.content, "lxml")

        # Check if it's a listing page (has multiple article links)
        article_links = self._extract_article_links(soup, url)

        if len(article_links) > 1:
            logger.info(f"Detected listing page with {len(article_links)} articles")
            articles = []

            for i, link in enumerate(article_links):
                logger.info(f"Scraping article {i + 1}/{len(article_links)}: {link}")
                article = self.scrape_article(link)
                if article:
                    articles.append(article)

                # Add delay between requests to avoid rate limiting
                if i < len(article_links) - 1:
                    time.sleep(2)

            return articles
        else:
            # It's a single article page
            logger.info("Detected single article page")
            article = self.scrape_article(url)
            if article:
                return [article]
            return []
