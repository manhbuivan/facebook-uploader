"""
Logic đăng bài hàng loạt vào nhiều nhóm.
Đây là orchestrator chính - kết nối tất cả các module lại.
Tích hợp anti-spam: spin text, random delay, rate control, shuffle groups.
"""

import time
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .config import AppConfig
from .models import PostContent, PostResult, PostStatus, UploadSession
from .media import MediaHandler
from .facebook_api import FacebookAPI
from .antispam import (
    spin_message,
    get_human_delay,
    shuffle_groups,
    RateController,
)


def load_groups_from_file(filepath: str = "groups.json") -> list:
    """
    Đọc danh sách nhóm từ file groups.json.
    Chỉ trả về các nhóm có enabled=true.
    """
    path = Path(filepath)
    if not path.exists():
        return []

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    groups = data.get("groups", [])
    # Chỉ lấy nhóm enabled
    return [g["group_id"] for g in groups if g.get("enabled", True)]


class GroupUploader:
    """
    Orchestrator đăng bài vào nhiều nhóm Facebook.
    Tích hợp anti-spam để tránh bị Facebook đánh dấu.

    Sử dụng:
        uploader = GroupUploader(config)
        session = uploader.upload(content)
    """

    def __init__(self, config: AppConfig = None, antispam: bool = True):
        self.config = config or AppConfig.from_env()
        self.api = FacebookAPI(self.config)
        self.media_handler = MediaHandler(self.config)
        self.antispam = antispam
        self.rate_controller = RateController()

        # Callback để UI/CLI có thể nhận update realtime
        self.on_progress: Optional[Callable] = None
        self.on_complete: Optional[Callable] = None

    def verify(self) -> dict:
        """Kiểm tra token trước khi bắt đầu."""
        return self.api.verify_token()

    def upload(self, content: PostContent, group_ids: list = None,
               delay: int = None) -> UploadSession:
        """
        Đăng bài vào tất cả nhóm.
        Áp dụng anti-spam: shuffle thứ tự, random delay, spin text, rate control.

        Args:
            content: Nội dung bài đăng (message + media)
            group_ids: Danh sách nhóm (nếu None, đọc từ groups.json hoặc config)
            delay: Delay cơ bản giữa mỗi bài (nếu None, dùng từ config)

        Returns:
            UploadSession chứa toàn bộ kết quả
        """
        # Ưu tiên: tham số → groups.json → config
        if not group_ids:
            group_ids = load_groups_from_file() or self.config.group_ids

        delay = delay if delay is not None else self.config.post_delay

        # ANTI-SPAM: Xáo trộn thứ tự nhóm
        if self.antispam:
            group_ids = shuffle_groups(group_ids)

        session = UploadSession(content=content)
        total = len(group_ids)

        for index, group_id in enumerate(group_ids):
            # ANTI-SPAM: Kiểm tra rate limit
            if self.antispam:
                can_post, wait_time, reason = self.rate_controller.can_post()
                if not can_post:
                    if self.on_progress:
                        self.on_progress(index + 1, total, PostResult(
                            group_id=group_id,
                            status=PostStatus.SKIPPED,
                            error=f"Rate limit: {reason}. Đợi {wait_time}s"
                        ))
                    # Tự động đợi rồi tiếp tục
                    time.sleep(wait_time)

            # ANTI-SPAM: Spin nội dung (text hơi khác nhau mỗi nhóm)
            post_content = content
            if self.antispam:
                spun_message = spin_message(content.message, variation_level=2)
                post_content = PostContent(
                    message=spun_message,
                    media_files=content.media_files,
                    link=content.link,
                )

            # Đăng bài
            result = self._post_to_group(group_id, post_content)
            session.results.append(result)

            # Ghi nhận vào rate controller
            if result.status == PostStatus.SUCCESS and self.antispam:
                self.rate_controller.record_post()

            # Gọi callback progress
            if self.on_progress:
                self.on_progress(index + 1, total, result)

            # Delay (trừ bài cuối)
            if index < total - 1:
                # ANTI-SPAM: Random delay thay vì delay cố định
                if self.antispam:
                    actual_delay = get_human_delay(delay)

                    # Kiểm tra có cần nghỉ dài không
                    break_time = self.rate_controller.get_break_time()
                    if break_time > 0:
                        actual_delay += break_time
                        if self.on_progress:
                            print(f"    💤 Nghỉ {break_time}s để tránh spam detection...")
                else:
                    actual_delay = delay

                time.sleep(actual_delay)

        session.finish()

        # Gọi callback complete
        if self.on_complete:
            self.on_complete(session)

        return session

    def _post_to_group(self, group_id: str, content: PostContent) -> PostResult:
        """Đăng bài vào một nhóm, xử lý lỗi và retry."""
        result = PostResult(group_id=group_id)

        for attempt in range(self.config.max_retries + 1):
            try:
                # Có media → đăng kèm media
                if content.media_files:
                    data = self.api.post_with_media(
                        group_id, content.message, content.media_files
                    )
                # Có link → đăng kèm link
                elif content.link:
                    data = self.api.post_with_link(
                        group_id, content.message, content.link
                    )
                # Text only
                else:
                    data = self.api.post_text(group_id, content.message)

                # Xử lý response
                if "error" in data:
                    error_msg = data["error"].get("message", "Lỗi không xác định")
                    error_code = data["error"].get("code", 0)

                    # Nếu là rate limit → không retry, nghỉ dài
                    if error_code in (32, 4, 368):
                        result.status = PostStatus.FAILED
                        result.error = f"Rate limit: {error_msg}"
                        # Nghỉ thêm 60-120s khi bị rate limit
                        if self.antispam:
                            time.sleep(random.randint(60, 120))
                        return result

                    # Lỗi khác → có thể retry
                    if attempt < self.config.max_retries:
                        time.sleep(5)
                        continue

                    result.status = PostStatus.FAILED
                    result.error = error_msg
                else:
                    result.status = PostStatus.SUCCESS
                    result.post_id = data.get("id", data.get("post_id", ""))

                return result

            except Exception as e:
                if attempt < self.config.max_retries:
                    time.sleep(5)
                    continue

                result.status = PostStatus.FAILED
                result.error = str(e)
                return result

        return result

    def save_session(self, session: UploadSession, filepath: str = "results.json"):
        """Lưu kết quả session ra file JSON."""
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(session.to_dict(), f, ensure_ascii=False, indent=2)
