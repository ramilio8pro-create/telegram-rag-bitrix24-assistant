from __future__ import annotations

import html
import logging
import re
from collections import deque
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

from .models import KnowledgeDocument, utc_now

logger = logging.getLogger(__name__)


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self._in_title = False
        self._ignored = 0
        self._parts: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._ignored += 1
        if tag == "title":
            self._in_title = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag in {"script", "style", "noscript", "svg"} and self._ignored:
            self._ignored -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored:
            return
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title += f" {text}"
        self._parts.append(text)

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", html.unescape(" ".join(self._parts))).strip()


class DocumentationCrawler:
    """Crawls the whole allowed host unless an explicit test limit is configured."""

    def __init__(self, base_url: str, max_pages: int | None = None, timeout: int = 20, use_selenium: bool = False):
        self.base_url = self._normalize(base_url)
        self.max_pages = max_pages
        self.timeout = timeout
        self.use_selenium = use_selenium
        self._allowed_host = urlparse(self.base_url).netloc

    @staticmethod
    def _normalize(url: str) -> str:
        clean, _ = urldefrag(url)
        parsed = urlparse(clean)
        path = parsed.path or "/"
        last_segment = path.rsplit("/", 1)[-1]
        if not path.endswith("/") and "." not in last_segment:
            path += "/"
        return urlunparse(parsed._replace(path=path))

    def _allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and parsed.netloc == self._allowed_host

    def _limit_reached(self, documents: list[KnowledgeDocument]) -> bool:
        return self.max_pages is not None and len(documents) >= self.max_pages

    def _fetch(self, url: str) -> str:
        request = Request(url, headers={"User-Agent": "telegram-rag-bitrix24/0.2"})
        with urlopen(request, timeout=self.timeout) as response:
            return response.read().decode(response.headers.get_content_charset() or "utf-8", errors="replace")

    def _document_from_html(self, url: str, source: str) -> tuple[KnowledgeDocument | None, list[str]]:
        parser = _PageParser()
        parser.feed(source)
        if not parser.text:
            return None, parser.links
        return KnowledgeDocument(
            url=url,
            title=parser.title.strip() or url,
            content=parser.text,
            updated_at=utc_now(),
        ), parser.links

    def crawl_http(self) -> list[KnowledgeDocument]:
        queue = deque([self.base_url])
        queued = {self.base_url}
        visited: set[str] = set()
        documents: list[KnowledgeDocument] = []
        while queue and not self._limit_reached(documents):
            url = self._normalize(queue.popleft())
            if url in visited or not self._allowed(url):
                continue
            visited.add(url)
            try:
                source = self._fetch(url)
            except (HTTPError, URLError, OSError, ValueError) as exc:
                logger.warning("Could not fetch %s: %s", url, exc)
                continue
            document, links = self._document_from_html(url, source)
            if document:
                documents.append(document)
            for link in links:
                absolute = self._normalize(urljoin(url, link))
                if self._allowed(absolute) and absolute not in visited and absolute not in queued:
                    queue.append(absolute)
                    queued.add(absolute)
        logger.info("Crawled %s pages from %s", len(documents), self._allowed_host)
        return documents

    def crawl_selenium(self) -> list[KnowledgeDocument]:
        """Browser-backed full crawl for pages whose content is rendered by JavaScript."""
        try:
            from selenium import webdriver
            from selenium.common.exceptions import WebDriverException
            from selenium.webdriver.chrome.options import Options
        except ImportError as exc:
            raise RuntimeError("Install Selenium support to use USE_SELENIUM=true") from exc
        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        driver = webdriver.Chrome(options=options)
        queue = deque([self.base_url])
        queued = {self.base_url}
        visited: set[str] = set()
        documents: list[KnowledgeDocument] = []
        try:
            while queue and not self._limit_reached(documents):
                url = self._normalize(queue.popleft())
                if url in visited or not self._allowed(url):
                    continue
                visited.add(url)
                try:
                    driver.get(url)
                    title = driver.title or url
                    content = driver.find_element("tag name", "body").text.strip()
                    links = [element.get_attribute("href") for element in driver.find_elements("css selector", "a[href]")]
                except WebDriverException as exc:
                    logger.warning("Could not render %s: %s", url, exc)
                    continue
                if content:
                    documents.append(KnowledgeDocument(url=url, title=title, content=content, updated_at=utc_now()))
                for link in links:
                    if not link:
                        continue
                    absolute = self._normalize(link)
                    if self._allowed(absolute) and absolute not in visited and absolute not in queued:
                        queue.append(absolute)
                        queued.add(absolute)
        finally:
            driver.quit()
        logger.info("Crawled %s rendered pages from %s", len(documents), self._allowed_host)
        return documents

    def crawl(self) -> list[KnowledgeDocument]:
        return self.crawl_selenium() if self.use_selenium else self.crawl_http()
