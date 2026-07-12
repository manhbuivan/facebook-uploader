"""
Data models cho ứng dụng.
Dùng dataclass để dễ serialize sang JSON khi build API/app.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class PostStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class MediaType(str, Enum):
    IMAGE = "image"
    VIDEO = "video"


@dataclass
class MediaFile:
    """Thông tin file media đính kèm."""
    path: str
    media_type: MediaType
    size_mb: float = 0.0
    filename: str = ""

    def __post_init__(self):
        if not self.filename:
            self.filename = self.path.split("/")[-1]


@dataclass
class PostContent:
    """Nội dung bài đăng (giống nhau cho mọi nhóm)."""
    message: str
    media_files: list = field(default_factory=list)  # List[MediaFile]
    link: Optional[str] = None


@dataclass
class GroupInfo:
    """Thông tin một nhóm Facebook."""
    group_id: str
    name: str = ""
    member_count: int = 0


@dataclass
class PostResult:
    """Kết quả đăng bài vào một nhóm."""
    group_id: str
    group_name: str = ""
    status: PostStatus = PostStatus.PENDING
    post_id: str = ""
    error: str = ""
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "group_name": self.group_name,
            "status": self.status.value,
            "post_id": self.post_id,
            "error": self.error,
            "timestamp": self.timestamp,
        }


@dataclass
class UploadSession:
    """Một phiên đăng bài (chứa toàn bộ kết quả)."""
    content: PostContent = None
    results: list = field(default_factory=list)  # List[PostResult]
    started_at: str = ""
    finished_at: str = ""

    def __post_init__(self):
        if not self.started_at:
            self.started_at = datetime.now().isoformat()

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def success_count(self) -> int:
        return sum(1 for r in self.results if r.status == PostStatus.SUCCESS)

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if r.status == PostStatus.FAILED)

    def finish(self):
        self.finished_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total": self.total,
            "success": self.success_count,
            "failed": self.failed_count,
            "results": [r.to_dict() for r in self.results],
        }
