"""
Playwright-based web scraping for company research
"""
import logging
import re
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse
import asyncio

from app.config import get_settings

logger = logging.getLogger(__name__)

BODY_TEXT_CHARS = 2500        # per page, keeps prompts small while still giving the LLM real content
SUBPAGE_LINK_PATTERN = re.compile(r"about|services|products|solutions|company", re.IGNORECASE)


class PlaywrightResearcher:
    """
    Uses Playwright to scrape web data for company research
    - LinkedIn company pages
    - Official websites
    - News articles
    - Industry reports
    """

    def __init__(self, headless: bool = True, timeout: int = 30000):
        self.headless = headless
        self.timeout = timeout
        self.browser = None
        self.context = None

    async def research_company(
        self, company_name: str, website: Optional[str] = None,
        include_linkedin: bool = True, include_news: bool = True
    ) -> Dict[str, any]:
        """
        Research a company using web scraping

        Returns:
        {
            "company_name": str,
            "research": {
                "linkedin": {...},
                "website": {...},
                "news": [...]
            },
            "summary": str
        }
        """
        logger.info(f"Starting research for: {company_name}")

        research_data = {
            "company_name": company_name,
            "research": {
                "linkedin": None,
                "website": None,
                "news": []
            },
            "summary": "",
            "sources": []
        }

        try:
            # Import here to avoid requiring Playwright if not used
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.headless)

                # LinkedIn research
                if include_linkedin:
                    linkedin_data = await self._research_linkedin(browser, company_name)
                    research_data["research"]["linkedin"] = linkedin_data

                # Website research
                website_data = await self._research_website(browser, company_name, website)
                research_data["research"]["website"] = website_data

                # News research
                if include_news:
                    news_data = await self._research_news(browser, company_name)
                    research_data["research"]["news"] = news_data

                await browser.close()

            # Compile summary
            research_data["summary"] = self._compile_summary(research_data)
            research_data["sources"] = self._extract_sources(research_data)

        except Exception as e:
            logger.error(f"Error researching {company_name}: {e}")
            research_data["error"] = str(e)

        return research_data

    async def _research_linkedin(self, browser, company_name: str) -> Optional[Dict]:
        """Research company on LinkedIn"""
        try:
            logger.debug(f"Researching LinkedIn for {company_name}")

            page = await browser.new_page()

            # Search LinkedIn
            search_url = f"https://www.linkedin.com/search/results/companies/?keywords={company_name}"
            await page.goto(search_url, wait_until="domcontentloaded", timeout=self.timeout)

            # Extract company data
            company_data = {
                "url": page.url,
                "company_size": None,
                "industry": None,
                "headquarters": None,
                "description": None,
                "employees_count": None
            }

            await page.close()
            return company_data

        except Exception as e:
            logger.error(f"LinkedIn research error: {e}")
            return None

    async def _page_text(self, page) -> str:
        """Visible body text, trimmed - this (not just the title/meta description) is
        what actually gives the LLM something substantive to reason about."""
        try:
            text = await page.locator("body").inner_text()
            return " ".join(text.split())[:BODY_TEXT_CHARS]
        except Exception:
            return ""

    async def _find_subpage_links(self, page, base_url: str, limit: int) -> List[str]:
        """Same-domain links whose text/href look like About/Services/Products pages."""
        try:
            anchors = await page.locator("a").all()
        except Exception:
            return []

        base_domain = urlparse(base_url).netloc
        seen = set()
        links = []
        for a in anchors:
            try:
                href = await a.get_attribute("href")
                text = (await a.inner_text()) or ""
            except Exception:
                continue
            if not href or not SUBPAGE_LINK_PATTERN.search(f"{href} {text}"):
                continue
            full_url = urljoin(base_url, href)
            if urlparse(full_url).netloc != base_domain or full_url in seen:
                continue
            seen.add(full_url)
            links.append(full_url)
            if len(links) >= limit:
                break
        return links

    async def _research_website(self, browser, company_name: str, website: Optional[str] = None) -> Optional[Dict]:
        """Research company website: homepage plus a few About/Services-style
        subpages (how many controlled by RESEARCH_MAX_DEPTH), with real body text
        instead of just the title and meta description."""
        try:
            logger.debug(f"Researching website for {company_name}")
            settings = get_settings()

            page = await browser.new_page()

            # Use the website the user actually gave us first - guessing from the
            # company name is a fallback, not the primary path, since most real
            # domains don't follow a "companyname.com" pattern.
            domains = ([website] if website else []) + [
                f"https://www.{company_name.lower().replace(' ', '')}.com",
                f"https://{company_name.lower().replace(' ', '')}.com",
                f"https://www.{company_name.lower()}.io",
            ]

            website_data = {
                "url": None,
                "title": None,
                "description": None,
                "body_text": "",
                "pages": []
            }

            for domain in domains:
                try:
                    await page.goto(domain, wait_until="domcontentloaded", timeout=10000)
                    website_data["url"] = page.url
                    website_data["title"] = await page.title()
                    website_data["description"] = await page.locator('meta[name="description"]').get_attribute("content")
                    website_data["body_text"] = await self._page_text(page)
                    break  # Found it, exit loop
                except Exception:
                    continue

            if not website_data["url"]:
                await page.close()
                return None

            subpage_limit = max(0, settings.RESEARCH_MAX_DEPTH - 1)
            if subpage_limit:
                links = await self._find_subpage_links(page, website_data["url"], subpage_limit)
                for link in links:
                    try:
                        await page.goto(link, wait_until="domcontentloaded", timeout=10000)
                        website_data["pages"].append({
                            "url": link,
                            "title": await page.title(),
                            "text": await self._page_text(page)
                        })
                    except Exception:
                        continue

            await page.close()
            return website_data

        except Exception as e:
            logger.error(f"Website research error: {e}")
            return None

    async def _research_news(self, browser, company_name: str) -> List[Dict]:
        """Research company news"""
        try:
            logger.debug(f"Researching news for {company_name}")

            page = await browser.new_page()

            # Google News search
            search_url = f"https://news.google.com/search?q={company_name}"
            await page.goto(search_url, wait_until="domcontentloaded", timeout=self.timeout)

            # Extract news articles (limited to avoid scraping too much)
            news_articles = []

            await page.close()
            return news_articles

        except Exception as e:
            logger.error(f"News research error: {e}")
            return []

    def _compile_summary(self, research_data: Dict) -> str:
        """Compile research summary - this (not the raw nested dict) is what actually
        gets fed to the LLM, so it needs the real scraped content, not just presence flags."""
        company_name = research_data["company_name"]
        summary_parts = [f"Research Summary for {company_name}:\n"]

        website = research_data["research"].get("website")
        if website and (website.get("body_text") or website.get("description")):
            summary_parts.append(f"Website ({website.get('url')}): {website.get('title') or ''}")
            if website.get("description"):
                summary_parts.append(f"Description: {website['description']}")
            if website.get("body_text"):
                summary_parts.append(f"Homepage content: {website['body_text']}")
            for sub in website.get("pages", []):
                summary_parts.append(f"\n{sub.get('title') or sub['url']} ({sub['url']}): {sub.get('text', '')}")
        else:
            summary_parts.append("Website: could not be found or scraped.")

        # ponytail: LinkedIn and news scraping are stubs (LinkedIn blocks anonymous
        # scraping without login; Google News parsing was never implemented) - say so
        # plainly rather than implying data was gathered when none was.
        summary_parts.append(
            "\nLinkedIn: no public data available without logging in."
            if research_data["research"].get("linkedin") else ""
        )
        if not research_data["research"].get("news"):
            summary_parts.append("News: not available (not yet implemented).")

        return "\n".join(p for p in summary_parts if p)

    def _extract_sources(self, research_data: Dict) -> List[str]:
        """Extract all source URLs"""
        sources = []

        if research_data["research"].get("linkedin"):
            sources.append("LinkedIn")

        if research_data["research"].get("website"):
            sources.append(research_data["research"]["website"].get("url"))

        return sources


# Singleton instance
_researcher = None


def get_playwright_researcher(headless: bool = True, timeout: int = 30000) -> PlaywrightResearcher:
    """Get or create researcher instance"""
    global _researcher
    if _researcher is None:
        _researcher = PlaywrightResearcher(headless=headless, timeout=timeout)
    return _researcher


# Async wrapper for sync code
def research_company_sync(company_name: str, website: Optional[str] = None) -> Dict:
    """Synchronous wrapper for web research"""
    researcher = get_playwright_researcher()

    try:
        # Try to get the running event loop (fails if in async context without running loop)
        loop = asyncio.get_running_loop()
        # If we get here, we're in an async context
        # Use asyncio.run instead (this should not happen in normal FastAPI usage)
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, researcher.research_company(company_name, website, include_linkedin=True, include_news=True)).result()
    except RuntimeError:
        # No event loop running, create one
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                raise RuntimeError("Event loop is closed")
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return loop.run_until_complete(
            researcher.research_company(company_name, website, include_linkedin=True, include_news=True)
        )
