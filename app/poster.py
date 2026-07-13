"""
Poster Module - Đăng bài vào nhóm Facebook bằng multi-tab song song.
Mở nhiều tab cùng lúc, mỗi tab đăng 1 nhóm → nhanh gấp 5 lần.
"""

import time
import random
from pathlib import Path
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
    StaleElementReferenceException,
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
    Đăng bài vào nhóm Facebook bằng multi-tab.
    Mở N tab song song, mỗi tab đăng 1 nhóm cùng lúc.
    """

    def __init__(self, browser: Browser, num_tabs: int = 5):
        self.browser = browser
        self.driver = browser.driver
        self.num_tabs = num_tabs  # Số tab chạy song song

    def post_batch(self, group_urls: list, message: str, image_paths: list = None) -> list:
        """
        Đăng bài vào danh sách nhóm bằng multi-tab.
        Chia nhóm thành từng batch (mỗi batch = num_tabs nhóm), chạy song song.

        Args:
            group_urls: Danh sách URL nhóm
            message: Nội dung bài (đã spin)
            image_paths: Danh sách ảnh

        Returns:
            List[PostResult]
        """
        results = []
        total = len(group_urls)

        # Chia thành các batch, mỗi batch = num_tabs nhóm
        for batch_start in range(0, total, self.num_tabs):
            batch_end = min(batch_start + self.num_tabs, total)
            batch = group_urls[batch_start:batch_end]
            batch_num = (batch_start // self.num_tabs) + 1
            total_batches = (total + self.num_tabs - 1) // self.num_tabs

            print(f"\n    📦 Đợt {batch_num}/{total_batches} ({len(batch)} nhóm song song)")

            # Đăng batch này
            batch_results = self._post_batch_parallel(batch, message, image_paths)
            results.extend(batch_results)

            # In kết quả batch
            for r in batch_results:
                status = "✓" if r.success else f"✗ {r.error[:40]}"
                group_short = r.group_url.split("/groups/")[-1][:20]
                print(f"      {status} - {group_short}")

            # Delay giữa các batch (trừ batch cuối)
            if batch_end < total:
                delay = random.randint(25, 50)
                print(f"    ⏳ Đợi {delay}s trước đợt tiếp...")
                time.sleep(delay)

        return results

    def _post_batch_parallel(self, group_urls: list, message: str, image_paths: list = None) -> list:
        """
        Đăng vào N nhóm song song bằng multi-tab.
        Mỗi tab mở 1 nhóm → tạo bài → đăng.
        """
        results = []
        tabs = {}  # {tab_handle: group_url}
        original_tab = self.driver.current_window_handle

        try:
            # Bước 1: Mở N tab, mỗi tab load 1 nhóm
            for i, group_url in enumerate(group_urls):
                if i == 0:
                    # Tab đầu tiên dùng tab hiện tại
                    self._navigate_to_group(group_url)
                    tabs[self.driver.current_window_handle] = group_url
                else:
                    # Mở tab mới
                    self.driver.execute_script("window.open('');")
                    new_tab = self.driver.window_handles[-1]
                    self.driver.switch_to.window(new_tab)
                    self._navigate_to_group(group_url)
                    tabs[new_tab] = group_url

                time.sleep(random.uniform(0.5, 1))

            # Chờ tất cả tab load xong
            time.sleep(random.uniform(2, 4))

            # Bước 2: Lần lượt đăng bài trên từng tab
            for tab_handle, group_url in tabs.items():
                result = PostResult(group_url)
                result.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

                try:
                    self.driver.switch_to.window(tab_handle)
                    time.sleep(random.uniform(0.5, 1))

                    # Mở dialog → gõ text → upload ảnh → đăng
                    self._open_post_dialog()
                    self._type_message(message)

                    if image_paths:
                        self._upload_images(image_paths)

                    self._click_post()

                    result.success = True

                except Exception as e:
                    result.error = str(e)[:100]

                results.append(result)

                # Delay nhỏ giữa các tab (giống người chuyển tab)
                time.sleep(random.uniform(1, 3))

        except Exception as e:
            # Nếu lỗi chung, đánh dấu tất cả nhóm chưa đăng là failed
            for group_url in group_urls:
                if not any(r.group_url == group_url for r in results):
                    r = PostResult(group_url)
                    r.error = f"Batch error: {str(e)[:80]}"
                    results.append(r)

        finally:
            # Đóng tất cả tab phụ, quay lại tab gốc
            self._close_extra_tabs(original_tab)

        return results

    def _navigate_to_group(self, group_url: str):
        """Mở trang nhóm."""
        if not group_url.startswith("http"):
            group_url = f"https://www.facebook.com/groups/{group_url}"
        self.driver.get(group_url)
        time.sleep(random.uniform(2, 4))

    def _close_extra_tabs(self, keep_tab: str):
        """Đóng tất cả tab trừ tab chính."""
        for handle in self.driver.window_handles:
            if handle != keep_tab:
                try:
                    self.driver.switch_to.window(handle)
                    self.driver.close()
                except Exception:
                    pass

        try:
            self.driver.switch_to.window(keep_tab)
        except Exception:
            if self.driver.window_handles:
                self.driver.switch_to.window(self.driver.window_handles[0])

    def _open_post_dialog(self):
        """Click vào ô 'Viết gì đó...' để mở dialog tạo bài."""
        selectors = [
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
                time.sleep(random.uniform(0.3, 0.6))
                element.click()
                time.sleep(random.uniform(2, 3))
                return
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        # Fallback
        try:
            elements = self.driver.find_elements(
                By.XPATH, '//*[contains(@aria-label, "bài viết") or contains(@aria-label, "post")]'
            )
            for el in elements:
                if el.is_displayed():
                    el.click()
                    time.sleep(random.uniform(2, 3))
                    return
        except Exception:
            pass

        raise TimeoutException("Không tìm thấy nút tạo bài viết")

    def _type_message(self, message: str):
        """Nhập nội dung - PASTE nhanh thay vì gõ từng chữ."""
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

        editor.click()
        time.sleep(random.uniform(0.3, 0.6))

        # PASTE nhanh bằng JavaScript (nhanh hơn gõ từng chữ rất nhiều)
        # Xử lý xuống dòng
        lines = message.split("\n")
        for i, line in enumerate(lines):
            if line:
                # Paste từng dòng bằng JS
                escaped = line.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "")
                self.driver.execute_script(
                    f"arguments[0].focus(); document.execCommand('insertText', false, '{escaped}');",
                    editor
                )
            if i < len(lines) - 1:
                editor.send_keys(Keys.SHIFT, Keys.ENTER)
                time.sleep(0.05)

        time.sleep(random.uniform(0.5, 1))

    def _upload_images(self, image_paths: list):
        """Upload ảnh."""
        # Tìm nút ảnh/video
        photo_selectors = [
            (By.CSS_SELECTOR, '[aria-label="Ảnh/video"]'),
            (By.CSS_SELECTOR, '[aria-label="Photo/video"]'),
            (By.CSS_SELECTOR, '[aria-label="Ảnh/Video"]'),
            (By.XPATH, '//div[@aria-label="Ảnh/video"]'),
            (By.XPATH, '//div[@aria-label="Photo/video"]'),
            (By.XPATH, '//span[contains(text(), "Ảnh/video")]'),
            (By.XPATH, '//span[contains(text(), "Photo/Video")]'),
        ]

        for by, value in photo_selectors:
            try:
                btn = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((by, value))
                )
                btn.click()
                time.sleep(random.uniform(1, 2))
                break
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        # Tìm input file
        file_inputs = self.driver.find_elements(By.CSS_SELECTOR, 'input[type="file"][accept*="image"]')
        if not file_inputs:
            file_inputs = self.driver.find_elements(By.CSS_SELECTOR, 'input[type="file"]')

        if not file_inputs:
            raise NoSuchElementException("Không tìm thấy input upload")

        # Upload
        abs_paths = []
        for img_path in image_paths:
            p = Path(img_path).resolve()
            if p.exists():
                abs_paths.append(str(p))

        if not abs_paths:
            raise FileNotFoundError("Không có ảnh hợp lệ")

        file_inputs[0].send_keys("\n".join(abs_paths))

        # Chờ upload
        time.sleep(2 + len(abs_paths) * 1.5)

    def _click_post(self):
        """Bấm nút Đăng."""
        selectors = [
            (By.CSS_SELECTOR, '[aria-label="Đăng"]'),
            (By.CSS_SELECTOR, '[aria-label="Post"]'),
            (By.XPATH, '//div[@aria-label="Đăng"]'),
            (By.XPATH, '//div[@aria-label="Post"]'),
            (By.XPATH, '//span[text()="Đăng"]'),
            (By.XPATH, '//span[text()="Post"]'),
        ]

        for by, value in selectors:
            try:
                btn = WebDriverWait(self.driver, 8).until(
                    EC.element_to_be_clickable((by, value))
                )
                time.sleep(random.uniform(0.3, 0.6))
                btn.click()
                time.sleep(random.uniform(3, 5))
                return
            except (TimeoutException, NoSuchElementException, ElementClickInterceptedException):
                continue

        raise TimeoutException("Không tìm thấy nút Đăng")
