import logging
import time
from typing import Optional
from playwright.sync_api import sync_playwright, Playwright, Browser, BrowserContext, Page
import config

logger = logging.getLogger("WebsiteAgent.BrowserController")

class BrowserController:
    """
    BrowserController handles browser operations using Playwright.
    Implements the requested tools for autonomous website automation:
    - open_browser
    - navigate_to_url
    - take_screenshot
    - click_on_screen
    - send_keys
    - scroll
    - double_click
    """

    def __init__(self) -> None:
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.is_open: bool = False

    def open_browser(self) -> None:
        """Initialize and launch a browser instance."""
        if self.is_open:
            logger.warning("Browser is already open.")
            return

        logger.info("Launching browser...")
        try:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(
                headless=config.HEADLESS,
                args=["--start-maximized", "--disable-gpu"] if not config.HEADLESS else []
            )
            # Configure context with a standard desktop size viewport
            self.context = self.browser.new_context(
                viewport={"width": 1280, "height": 800},
                device_scale_factor=1,
            )
            self.page = self.context.new_page()
            self.page.set_default_timeout(config.DEFAULT_TIMEOUT)
            self.is_open = True
            logger.info("Browser successfully launched.")
        except Exception as e:
            logger.error(f"Failed to open browser: {e}")
            self.close_browser()
            raise e

    def navigate_to_url(self, url: str) -> None:
        """Direct the browser to a specific URL."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Navigating to URL: {url}")
        try:
            self.page.goto(url, wait_until="load")
            # Extra wait for dynamic client-side rendering (especially UI components like shadcn)
            time.sleep(2.5)
            logger.info(f"Successfully loaded page: {self.page.title()}")
        except Exception as e:
            logger.error(f"Navigation failed for '{url}': {e}")
            raise e

    def take_screenshot(self, filename: str) -> str:
        """Capture the current state of the browser window."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Taking screenshot and saving to: {filename}")
        try:
            self.page.screenshot(path=filename)
            logger.info("Screenshot captured successfully.")
            return filename
        except Exception as e:
            logger.error(f"Failed to capture screenshot: {e}")
            raise e

    def click_on_screen(self, x: float, y: float) -> None:
        """Perform mouse clicks at specified coordinates."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Performing click at coordinates: ({x}, {y})")
        try:
            self.page.mouse.move(x, y)
            self.page.mouse.down()
            time.sleep(0.05) # Brief hold
            self.page.mouse.up()
            # Wait for any UI change or focus to settle
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Failed to click at ({x}, {y}): {e}")
            raise e

    def send_keys(self, text: str) -> None:
        """Input text into form fields or text areas (sends keys to the currently focused element)."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Typing keys: '{text}'")
        try:
            # Type with a realistic human-like delay
            self.page.keyboard.type(text, delay=40)
            time.sleep(0.3)
        except Exception as e:
            logger.error(f"Failed to type keys: {e}")
            raise e

    def scroll(self, direction: str, pixels: int = 400) -> None:
        """Scroll the page to reveal hidden elements."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Scrolling {direction} by {pixels} pixels")
        try:
            if direction.lower() == "down":
                self.page.evaluate(f"window.scrollBy(0, {pixels})")
            elif direction.lower() == "up":
                self.page.evaluate(f"window.scrollBy(0, -{pixels})")
            elif direction.lower() == "left":
                self.page.evaluate(f"window.scrollBy(-{pixels}, 0)")
            elif direction.lower() == "right":
                self.page.evaluate(f"window.scrollBy({pixels}, 0)")
            else:
                logger.warning(f"Unknown scroll direction requested: {direction}")
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Failed to scroll page: {e}")
            raise e

    def scroll_to_selector(self, selector: str) -> None:
        """Scroll an element into view using its selector."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Scrolling to selector: '{selector}'")
        try:
            self.page.locator(selector).scroll_into_view_if_needed()
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Failed to scroll to selector '{selector}': {e}")
            raise e

    def double_click(self, x: float, y: float) -> None:
        """Perform double-click actions when necessary."""
        if not self.is_open or not self.page:
            raise RuntimeError("Browser is not open. Call open_browser() first.")
        
        logger.info(f"Performing double click at coordinates: ({x}, {y})")
        try:
            self.page.mouse.move(x, y)
            self.page.mouse.dblclick(x, y)
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Failed to double click at ({x}, {y}): {e}")
            raise e

    def close_browser(self) -> None:
        """Close browser resources and clean up."""
        if not self.is_open:
            return
            
        logger.info("Cleaning up browser context and process...")
        try:
            if self.page:
                self.page.close()
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception as e:
            logger.error(f"Error during browser teardown: {e}")
        finally:
            self.page = None
            self.context = None
            self.browser = None
            self.playwright = None
            self.is_open = False
            logger.info("Browser closed.")
