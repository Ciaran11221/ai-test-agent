from playwright.sync_api import Page, expect, sync_playwright
import pytest


@pytest.fixture(scope="function")
def page():
    """Launches Chromium and yields a Playwright Page. Closes browser after test."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        yield page
        context.close()
        browser.close()


class LoginPage:
    """Page object for the login page."""

    def __init__(self, page: Page):
        self.page = page
        self.username_field = page.locator("#user-name")
        self.password_field = page.locator("#password")
        self.login_button = page.locator("#login-button")
        self.error_message = page.locator("[data-test='error']")

    def navigate(self):
        """Navigates to the login page."""
        self.page.goto("https://www.saucedemo.com/")

    def enter_username(self, username: str):
        """Enters the username into the username field."""
        self.username_field.fill(username)

    def enter_password(self, password: str):
        """Enters the password into the password field."""
        self.password_field.fill(password)

    def click_login(self):
        """Clicks the login button."""
        self.login_button.click()

    def assert_error_message(self, message: str):
        """Asserts that the error message is displayed."""
        expect(self.error_message).to_have_text(message)


class InventoryPage:
    """Page object for the inventory page."""

    def __init__(self, page: Page):
        self.page = page
        self.products_header = page.locator(".title")

    def assert_products_header_is_displayed(self):
        """Asserts that the Products header is displayed."""
        expect(self.products_header).to_have_text("Products")


def test_valid_login(page: Page):
    """Tests the login flow with valid credentials."""
    login_page = LoginPage(page)
    inventory_page = InventoryPage(page)

    login_page.navigate()
    login_page.enter_username("standard_user")
    login_page.enter_password("secret_sauce")
    login_page.click_login()
    inventory_page.assert_products_header_is_displayed()


def test_invalid_login(page: Page):
    """Tests the login flow with invalid credentials."""
    login_page = LoginPage(page)

    login_page.navigate()
    login_page.enter_username("invalid_user")
    login_page.enter_password("wrong_password")
    login_page.click_login()
    login_page.assert_error_message(
        "Epic sadface: Username and password do not match any user in this service"
    )
