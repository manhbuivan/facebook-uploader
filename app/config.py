"""
Quản lý cấu hình ứng dụng.
Đọc từ .env hoặc truyền trực tiếp khi dùng như module/API.
"""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class AppConfig:
    """Cấu hình chính của ứng dụng."""

    # Facebook
    access_token: str = ""
    group_ids: list = field(default_factory=list)

    # Posting
    post_delay: int = 30  # giây giữa mỗi bài
    max_retries: int = 2
    timeout: int = 60  # timeout mỗi request (giây)

    # Media
    max_image_size_mb: int = 10
    max_video_size_mb: int = 1024  # 1GB
    supported_image_ext: tuple = (".jpg", ".jpeg", ".png", ".gif", ".webp")
    supported_video_ext: tuple = (".mp4", ".mov", ".avi", ".mkv", ".wmv")

    # API
    graph_api_version: str = "v18.0"

    @property
    def graph_api_url(self) -> str:
        return f"https://graph.facebook.com/{self.graph_api_version}"

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Tạo config từ biến môi trường."""
        group_ids_raw = os.getenv("FB_GROUP_IDS", "")
        group_ids = [gid.strip() for gid in group_ids_raw.split(",") if gid.strip()]

        return cls(
            access_token=os.getenv("FB_ACCESS_TOKEN", ""),
            group_ids=group_ids,
            post_delay=int(os.getenv("POST_DELAY", "30")),
        )

    def validate(self) -> list:
        """Kiểm tra config hợp lệ. Trả về danh sách lỗi."""
        errors = []
        if not self.access_token:
            errors.append("Thiếu access_token")
        if not self.group_ids:
            errors.append("Thiếu group_ids (cần ít nhất 1 nhóm)")
        return errors
