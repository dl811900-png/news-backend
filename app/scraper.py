import time
import logging
from typing import List, Optional, Dict
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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

    def _extract_article_content(self, soup: BeautifulSoup, url: str) -> Dict[str, Optional[str]]:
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

        # Try to extract article text
        text_selectors = [
            "article",
            ".article-content",
            ".content",
            ".post-content",
            ".story-body",
            "main p",
            ".article-body",
        ]

        article_text = None
        for selector in text_selectors:
            elements = soup.select(selector)
            if elements:
                paragraphs = []
                for element in elements:
                    if element.name == "p":
                        paragraphs.append(element.get_text(strip=True))
                    else:
                        # Get all p tags within the container
                        for p in element.find_all("p"):
                            paragraphs.append(p.get_text(strip=True))

                if paragraphs:
                    article_text = " ".join(paragraphs)
                    break

        # Fallback: get all p tags
        if not article_text:
            paragraphs = soup.find_all("p")
            article_text = " ".join([p.get_text(strip=True) for p in paragraphs])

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

    def _scrape_with_playwright(self, url: str) -> Optional[Dict[str, Optional[str]]]:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(url, wait_until="networkidle", timeout=30000)

                html = page.content()
                soup = BeautifulSoup(html, "lxml")

                content = self._extract_article_content(soup, url)

                browser.close()
                return content
        except Exception as e:
            logger.error(f"Playwright scraping failed for {url}: {e}")
            return None

    def scrape_article(self, url: str) -> Optional[Dict[str, Optional[str]]]:
        logger.info(f"Scraping article: {url}")

        # Try with requests first
        response = self._make_request(url)
        if response:
            try:
                soup = BeautifulSoup(response.content, "lxml")
                content = self._extract_article_content(soup, url)

                # Validate that we got meaningful, non-paywall content
                if (
                    content
                    and content.get("article_text")
                    and len(content["article_text"]) > 100
                    and not self._is_paywall_content(content["article_text"])
                ):
                    logger.info(f"Successfully scraped with requests: {url}")
                    return content
                else:
                    logger.warning(f"Insufficient or paywalled content with requests, trying Playwright: {url}")
            except Exception as e:
                logger.error(f"Error parsing HTML with requests: {e}")

        # Fallback to Playwright for JS-heavy sites
        logger.info(f"Trying Playwright for: {url}")
        content = self._scrape_with_playwright(url)

        if (
            content
            and content.get("article_text")
            and len(content["article_text"]) > 100
            and not self._is_paywall_content(content["article_text"])
        ):
            logger.info(f"Successfully scraped with Playwright: {url}")
            return content
        else:
            logger.error(f"Failed to scrape article (paywall or insufficient content): {url}")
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
