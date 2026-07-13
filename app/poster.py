"""
Poster Module - Logic đăng bài vào nhóm Facebook.
Tự động mở nhóm, tạo bài viết, nhập text, upload ảnh, bấm đăng.
"""

import os
import time
import random
from pathlib import Path
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
)

from .browser import Browser


class PostResult:
    """Kết quả đăng bài vào 1 nhóm."""

    def __init__(self, group_url: str):
        self.group_url = group_url
        self.success = False
        self.error = ""
        self.timestamp = ""

    def to_dict(self) -> dict:
        return {
            "group_url": self.group_url,
            "success": self.success,
            "error": self.error,
            "timestamp": self.timestamp,
        }


class FacebookPoster:
    """
    Đăng bài vào nhóm Facebook bằng Selenium.
    Mô phỏng hành vi người dùng thật.
    """

    def __init__(self, browser: Browser):
        self.browser = browser
        self.driver = browser.driver

    def post_to_group(self, group_url: str, message: str, image_paths: list = None) -> PostResult:
        """
        Đăng bài vào 1 nhóm.

        Args:
            group_url: URL nhóm (https://www.facebook.com/groups/xxx)
            message: Nội dung bài đăng
            image_paths: Danh sách đường dẫn ảnh

        Returns:
            PostResult
        """
        result = PostResult(group_url)
        result.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        try:
            # Bước 1: Mở trang nhóm
            self._open_group(group_url)

            # Bước 2: Mở hộp tạo bài viết
            self._open_post_dialog()

            # Bước 3: Nhập nội dung
            self._type_message(message)

            # Bước 4: Upload ảnh (nếu có)
            if image_paths:
                self._upload_images(image_paths)

            # Bước 5: Bấm đăng
            self._click_post()

            # Chờ đăng xong
            time.sleep(random.uniform(3, 5))

            result.success = True

        except TimeoutException as e:
            result.error = f"Timeout: Không tìm thấy element - {str(e)[:100]}"
        except NoSuchElementException as e:
            result.error = f"Không tìm thấy element - {str(e)[:100]}"
        except ElementClickInterceptedException:
            result.error = "Không thể click (có popup chặn)"
        except Exception as e:
            result.error = f"Lỗi: {str(e)[:150]}"

        return result

    def _open_group(self, group_url: str):
        """Mở trang nhóm Facebook."""
        # Đảm bảo URL đúng format
        if not group_url.startswith("http"):
            group_url = f"https://www.facebook.com/groups/{group_url}"

        self.driver.get(group_url)
        self.browser.random_sleep(3, 5)

        # Scroll nhẹ để load content
        self.browser.scroll_down(200)
        self.browser.random_sleep(1, 2)

    def _open_post_dialog(self):
        """Click vào ô 'Viết gì đó...' để mở dialog tạo bài."""
        # Thử nhiều selector vì Facebook thay đổi UI thường xuyên
        selectors = [
            # Nút "Viết gì đó..." / "Write something..."
            (By.CSS_SELECTOR, '[role="button"][tabindex="0"] span'),
            (By.XPATH, '//span[contains(text(), "Viết gì đó")]'),
            (By.XPATH, '//span[contains(text(), "Write something")]'),
            (By.XPATH, '//span[contains(text(), "Bạn viết gì đi")]'),
            (By.CSS_SELECTOR, '[aria-label="Tạo bài viết công khai..."]'),
            (By.CSS_SELECTOR, '[aria-label="Create a public post…"]'),
            (By.CSS_SELECTOR, '[aria-label="Viết gì đó..."]'),
            (By.CSS_SELECTOR, '[aria-label="Write something..."]'),
        ]

        for by, value in selectors:
            try:
                element = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((by, value))
                )
                self.browser.random_sleep(0.5, 1)
                element.click()
                self.browser.random_sleep(2, 3)
                return
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        # Fallback: tìm bất kỳ element nào có text tạo bài
        try:
            elements = self.driver.find_elements(By.XPATH, '//*[contains(@aria-label, "bài viết") or contains(@aria-label, "post")]')
            for el in elements:
                if el.is_displayed():
                    el.click()
                    self.browser.random_sleep(2, 3)
                    return
        except Exception:
            pass

        raise TimeoutException("Không tìm thấy nút tạo bài viết")

    def _type_message(self, message: str):
        """Nhập nội dung bài đăng vào editor."""
        # Tìm text editor trong dialog
        selectors = [
            (By.CSS_SELECTOR, '[role="textbox"][contenteditable="true"]'),
            (By.CSS_SELECTOR, '[aria-label="Viết gì đó..."][contenteditable="true"]'),
            (By.CSS_SELECTOR, '[aria-label="Write something..."][contenteditable="true"]'),
            (By.CSS_SELECTOR, '[data-lexical-editor="true"]'),
            (By.CSS_SELECTOR, 'div[contenteditable="true"][role="textbox"]'),
        ]

        editor = None
        for by, value in selectors:
            try:
                editor = WebDriverWait(self.driver, 8).until(
                    EC.presence_of_element_located((by, value))
                )
                if editor.is_displayed():
                    break
                editor = None
            except (TimeoutException, NoSuchElementException):
                continue

        if not editor:
            raise NoSuchElementException("Không tìm thấy text editor")

        # Click vào editor
        editor.click()
        self.browser.random_sleep(0.5, 1)

        # Nhập text - chia thành từng đoạn để tự nhiên hơn
        lines = message.split("\n")
        for i, line in enumerate(lines):
            if line:
                # Gõ từng dòng với tốc độ random
                self._type_with_variation(editor, line)

            # Xuống dòng (trừ dòng cuối)
            if i < len(lines) - 1:
                editor.send_keys(Keys.SHIFT, Keys.ENTER)
                time.sleep(random.uniform(0.1, 0.3))

        self.browser.random_sleep(1, 2)

    def _type_with_variation(self, element, text: str):
        """Gõ text với tốc độ biến thiên giống người thật."""
        # Chia text thành từng chunk nhỏ (3-8 ký tự)
        i = 0
        while i < len(text):
            chunk_size = random.randint(3, 8)
            chunk = text[i:i + chunk_size]
            element.send_keys(chunk)
            i += chunk_size

            # Pause nhỏ giữa các chunk
            time.sleep(random.uniform(0.05, 0.15))

        # Pause sau khi gõ xong
        time.sleep(random.uniform(0.2, 0.5))

    def _upload_images(self, image_paths: list):
        """Upload ảnh vào bài đăng."""
        # Tìm nút thêm ảnh/video
        photo_button_selectors = [
            (By.CSS_SELECTOR, '[aria-label="Ảnh/video"]'),
            (By.CSS_SELECTOR, '[aria-label="Photo/video"]'),
            (By.CSS_SELECTOR, '[aria-label="Ảnh/Video"]'),
            (By.XPATH, '//div[@aria-label="Ảnh/video"]'),
            (By.XPATH, '//div[@aria-label="Photo/video"]'),
            (By.XPATH, '//span[contains(text(), "Ảnh/video")]'),
            (By.XPATH, '//span[contains(text(), "Photo/Video")]'),
        ]

        # Click nút thêm ảnh
        clicked = False
        for by, value in photo_button_selectors:
            try:
                btn = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((by, value))
                )
                btn.click()
                clicked = True
                self.browser.random_sleep(1, 2)
                break
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        # Tìm input file (ẩn) để upload
        # Facebook dùng input[type="file"] ẩn
        file_inputs = self.driver.find_elements(By.CSS_SELECTOR, 'input[type="file"][accept*="image"]')
        if not file_inputs:
            file_inputs = self.driver.find_elements(By.CSS_SELECTOR, 'input[type="file"]')

        if not file_inputs:
            raise NoSuchElementException("Không tìm thấy input upload file")

        # Upload tất cả ảnh
        file_input = file_inputs[0]

        # Chuẩn bị đường dẫn tuyệt đối
        abs_paths = []
        for img_path in image_paths:
            abs_path = str(Path(img_path).resolve())
            if Path(abs_path).exists():
                abs_paths.append(abs_path)

        if not abs_paths:
            raise FileNotFoundError("Không có file ảnh hợp lệ")

        # Upload nhiều file cùng lúc (phân cách bằng \n)
        file_input.send_keys("\n".join(abs_paths))

        # Chờ upload xong
        self.browser.random_sleep(2, 4)

        # Chờ thêm nếu ảnh lớn
        time.sleep(len(abs_paths) * 1.5)

    def _click_post(self):
        """Bấm nút Đăng."""
        post_button_selectors = [
            (By.CSS_SELECTOR, '[aria-label="Đăng"]'),
            (By.CSS_SELECTOR, '[aria-label="Post"]'),
            (By.XPATH, '//div[@aria-label="Đăng"]'),
            (By.XPATH, '//div[@aria-label="Post"]'),
            (By.XPATH, '//span[text()="Đăng"]'),
            (By.XPATH, '//span[text()="Post"]'),
        ]

        for by, value in post_button_selectors:
            try:
                btn = WebDriverWait(self.driver, 8).until(
                    EC.element_to_be_clickable((by, value))
                )
                self.browser.random_sleep(0.5, 1)
                btn.click()

                # Chờ bài đăng xong (dialog đóng)
                self.browser.random_sleep(3, 6)
                return
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        raise TimeoutException("Không tìm thấy nút Đăng")
