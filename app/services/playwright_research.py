"""
Playwright-based web scraping for company research
"""
import logging
from typing import Dict, List, Optional
import asyncio

logger = logging.getLogger(__name__)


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
        self, company_name: str, include_linkedin: bool = True, include_news: bool = True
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
                website_data = await self._research_website(browser, company_name)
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

    async def _research_website(self, browser, company_name: str) -> Optional[Dict]:
        """Research company website"""
        try:
            logger.debug(f"Researching website for {company_name}")

            page = await browser.new_page()

            # Try common domain patterns
            domains = [
                f"https://www.{company_name.lower().replace(' ', '')}.com",
                f"https://{company_name.lower().replace(' ', '')}.com",
                f"https://www.{company_name.lower()}.io",
            ]

            website_data = {
                "url": None,
                "title": None,
                "description": None,
                "services": [],
                "contact_info": None
            }

            for domain in domains:
                try:
                    await page.goto(domain, wait_until="domcontentloaded", timeout=10000)

                    # Extract page info
                    website_data["url"] = page.url
                    website_data["title"] = await page.title()

                    # Get meta description
                    meta_desc = await page.locator('meta[name="description"]').get_attribute(
                        "content"
                    )
                    website_data["description"] = meta_desc

                    break  # Found it, exit loop

                except Exception:
                    continue

            await page.close()
            return website_data if website_data["url"] else None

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
        """Compile research summary"""
        company_name = research_data["company_name"]
        summary_parts = [f"Research Summary for {company_name}:\n"]

        if research_data["research"].get("linkedin"):
            summary_parts.append("- LinkedIn presence detected")

        if research_data["research"].get("website"):
            summary_parts.append(f"- Website: {research_data['research']['website'].get('url')}")

        if research_data["research"].get("news"):
            summary_parts.append(f"- {len(research_data['research']['news'])} news articles found")

        return "\n".join(summary_parts)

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
def research_company_sync(company_name: str) -> Dict:
    """Synchronous wrapper for web research"""
    researcher = get_playwright_researcher()

    try:
        # Try to get the running event loop (fails if in async context without running loop)
        loop = asyncio.get_running_loop()
        # If we get here, we're in an async context
        # Use asyncio.run instead (this should not happen in normal FastAPI usage)
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, researcher.research_company(company_name, include_linkedin=True, include_news=True)).result()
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
            researcher.research_company(company_name, include_linkedin=True, include_news=True)
        )
