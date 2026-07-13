"""
Browser Module - Điều khiển trình duyệt Chrome bằng Selenium.
Quản lý mở/đóng browser, load cookie, chờ element.
"""

import json
import time
import random
from pathlib import Path
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException


class Browser:
    """Quản lý Chrome browser instance."""

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.driver: Optional[webdriver.Chrome] = None

    def start(self):
        """Khởi động browser."""
        options = Options()

        if self.headless:
            options.add_argument("--headless=new")

        # Cấu hình giống người dùng thật
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--disable-infobars")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--lang=vi-VN")
        options.add_argument(
            "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        # Ẩn dấu hiệu automation
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        self.driver = webdriver.Chrome(options=options)

        # Xoá flag webdriver
        self.driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
        )

        return self.driver

    def stop(self):
        """Đóng browser."""
        if self.driver:
            self.driver.quit()
            self.driver = None

    def load_cookies(self, cookie_file: str):
        """Load cookies từ file JSON để giữ login."""
        path = Path(cookie_file)
        if not path.exists():
            raise FileNotFoundError(f"Cookie file không tồn tại: {cookie_file}")

        # Mở Facebook trước để set domain
        self.driver.get("https://www.facebook.com")
        time.sleep(2)

        # Load cookies
        with open(path, "r", encoding="utf-8") as f:
            cookies = json.load(f)

        for cookie in cookies:
            # Bỏ các field không cần thiết
            cookie.pop("sameSite", None)
            cookie.pop("storeId", None)
            cookie.pop("id", None)

            try:
                self.driver.add_cookie(cookie)
            except Exception:
                continue

        # Refresh để áp dụng cookie
        self.driver.get("https://www.facebook.com")
        time.sleep(3)

    def save_cookies(self, cookie_file: str):
        """Lưu cookies hiện tại ra file."""
        path = Path(cookie_file)
        path.parent.mkdir(parents=True, exist_ok=True)

        cookies = self.driver.get_cookies()

        with open(path, "w", encoding="utf-8") as f:
            json.dump(cookies, f, indent=2)

    def is_logged_in(self) -> bool:
        """Kiểm tra đã login Facebook chưa."""
        try:
            self.driver.get("https://www.facebook.com")
            time.sleep(3)

            # Nếu có nút tạo bài viết hoặc avatar → đã login
            page_source = self.driver.page_source.lower()
            if "login" in self.driver.current_url.lower():
                return False
            if "tạo bài viết" in page_source or "create a post" in page_source:
                return True
            # Check có avatar/profile link không
            try:
                self.driver.find_element(By.CSS_SELECTOR, '[aria-label="Tài khoản của bạn"]')
                return True
            except NoSuchElementException:
                pass
            try:
                self.driver.find_element(By.CSS_SELECTOR, '[aria-label="Your profile"]')
                return True
            except NoSuchElementException:
                pass

            # Nếu không redirect về login → khả năng cao đã login
            return "facebook.com/login" not in self.driver.current_url

        except Exception:
            return False

    def wait_for_element(self, by: By, value: str, timeout: int = 15):
        """Chờ element xuất hiện."""
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )

    def wait_and_click(self, by: By, value: str, timeout: int = 15):
        """Chờ element rồi click."""
        element = WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable((by, value))
        )
        time.sleep(random.uniform(0.3, 0.8))
        element.click()
        return element

    def human_type(self, element, text: str):
        """Gõ text giống người thật (delay giữa các ký tự)."""
        for char in text:
            element.send_keys(char)
            time.sleep(random.uniform(0.02, 0.08))

    def random_sleep(self, min_sec: float = 1, max_sec: float = 3):
        """Sleep ngẫu nhiên."""
        time.sleep(random.uniform(min_sec, max_sec))

    def scroll_down(self, pixels: int = 300):
        """Scroll trang xuống."""
        self.driver.execute_script(f"window.scrollBy(0, {pixels})")
        self.random_sleep(0.5, 1.5)
