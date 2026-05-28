"""
browser.py — Playwright browser wrapper
Provides the tools the LangGraph agent uses to interact with web pages.
"""

from playwright.sync_api import sync_playwright


class BrowserManager:
    def __init__(self):
        self._pw = None
        self._browser = None
        self._page = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self, headless: bool = False):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=headless)
        context = self._browser.new_context(viewport={"width": 1280, "height": 720})
        self._page = context.new_page()

    def stop(self):
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._pw = None
        self._browser = None
        self._page = None

    # ------------------------------------------------------------------
    # Tools exposed to the agent
    # ------------------------------------------------------------------

    def navigate(self, url: str) -> str:
        """Navigate to a URL and return a confirmation string."""
        if not url.startswith("http"):
            url = "https://" + url
        self._page.goto(url, wait_until="domcontentloaded", timeout=15_000)
        return f"Navigated to {self._page.url} — title: '{self._page.title()}'"

    def get_content(self) -> str:
        """
        Return a structured snapshot of the current page: URL, title,
        visible text (truncated) and a list of interactive elements.
        This is what the agent 'sees' before deciding its next action.
        """
        if not self._page:
            return "No page loaded yet."

        title = self._page.title()
        url = self._page.url

        try:
            body_text = self._page.inner_text("body", timeout=3_000)[:3_000]
        except Exception:
            body_text = "(could not read body text)"

        try:
            elements = self._page.evaluate("""() => {
                const els = document.querySelectorAll(
                    'input, button, a, select, [role="button"], [role="link"]'
                );
                return Array.from(els).slice(0, 30).map(el => ({
                    tag:  el.tagName.toLowerCase(),
                    type: el.type || '',
                    id:   el.id   || '',
                    name: el.name || '',
                    text: (el.innerText || el.placeholder || el.value || '').trim().slice(0, 60)
                }));
            }""")
            el_lines = [
                f"  <{e['tag']} type='{e['type']}' id='{e['id']}' "
                f"name='{e['name']}'> {e['text']}"
                for e in elements
                if e["text"] or e["id"] or e["name"]
            ]
        except Exception:
            el_lines = ["(could not enumerate elements)"]

        return (
            f"=== PAGE STATE ===\n"
            f"URL:   {url}\n"
            f"Title: {title}\n\n"
            f"Body text (truncated):\n{body_text}\n\n"
            f"Interactive elements:\n" + "\n".join(el_lines[:20])
        )

    def click(self, target: str) -> str:
        """
        Click an element identified by CSS selector, visible text, or ARIA role.
        Tries several strategies so the agent doesn't have to be precise.
        """
        page = self._page
        strategies = [
            lambda: page.click(target, timeout=4_000),
            lambda: page.get_by_text(target, exact=False).first.click(timeout=3_000),
            lambda: page.get_by_role("button", name=target).click(timeout=3_000),
            lambda: page.get_by_role("link", name=target).click(timeout=3_000),
        ]
        for fn in strategies:
            try:
                fn()
                page.wait_for_load_state("domcontentloaded", timeout=5_000)
                return f"Clicked '{target}' — now on {page.url}"
            except Exception:
                continue
        return f"Could not click '{target}' — element not found or not clickable."

    def fill(self, target: str, value: str) -> str:
        """Fill an input field identified by selector, placeholder text, or name/id."""
        page = self._page
        strategies = [
            lambda: page.fill(target, value, timeout=4_000),
            lambda: page.get_by_placeholder(target).fill(value, timeout=3_000),
            lambda: page.locator(f"[name='{target}']").fill(value, timeout=3_000),
            lambda: page.locator(f"#{target}").fill(value, timeout=3_000),
        ]
        for fn in strategies:
            try:
                fn()
                return f"Filled '{target}' with '{value}'"
            except Exception:
                continue
        return f"Could not fill '{target}' — field not found."

    def check_text(self, text: str) -> str:
        """Assert that specific text exists anywhere on the current page."""
        try:
            content = self._page.inner_text("body", timeout=3_000).lower()
            found = text.lower() in content
            return f"'{text}' {'✓ FOUND' if found else '✗ NOT FOUND'} on page."
        except Exception as e:
            return f"Could not check for '{text}': {e}"

    @property
    def current_url(self) -> str:
        return self._page.url if self._page else ""
