"""
Xử lý media files (ảnh, video).
Validate kích thước, định dạng, chuẩn bị cho upload.
"""

import os
from pathlib import Path

from .config import AppConfig
from .models import MediaFile, MediaType


class MediaHandler:
    """Quản lý và validate các file media trước khi upload."""

    def __init__(self, config: AppConfig = None):
        self.config = config or AppConfig.from_env()

    def validate_file(self, file_path: str) -> tuple:
        """
        Validate một file media.

        Returns:
            (is_valid: bool, error_message: str)
        """
        path = Path(file_path)

        # Kiểm tra file tồn tại
        if not path.exists():
            return False, f"File không tồn tại: {file_path}"

        if not path.is_file():
            return False, f"Không phải file: {file_path}"

        # Kiểm tra extension
        ext = path.suffix.lower()
        is_image = ext in self.config.supported_image_ext
        is_video = ext in self.config.supported_video_ext

        if not is_image and not is_video:
            supported = self.config.supported_image_ext + self.config.supported_video_ext
            return False, f"Định dạng không hỗ trợ: {ext}. Hỗ trợ: {', '.join(supported)}"

        # Kiểm tra kích thước
        size_mb = path.stat().st_size / (1024 * 1024)

        if is_image and size_mb > self.config.max_image_size_mb:
            return False, f"Ảnh quá lớn: {size_mb:.1f}MB (tối đa {self.config.max_image_size_mb}MB)"

        if is_video and size_mb > self.config.max_video_size_mb:
            return False, f"Video quá lớn: {size_mb:.1f}MB (tối đa {self.config.max_video_size_mb}MB)"

        return True, ""

    def prepare_media(self, file_path: str) -> MediaFile:
        """
        Chuẩn bị MediaFile object từ đường dẫn.
        Raise ValueError nếu file không hợp lệ.
        """
        is_valid, error = self.validate_file(file_path)
        if not is_valid:
            raise ValueError(error)

        path = Path(file_path)
        ext = path.suffix.lower()
        size_mb = path.stat().st_size / (1024 * 1024)

        media_type = MediaType.IMAGE if ext in self.config.supported_image_ext else MediaType.VIDEO

        return MediaFile(
            path=str(path.resolve()),
            media_type=media_type,
            size_mb=round(size_mb, 2),
            filename=path.name,
        )

    def prepare_multiple(self, file_paths: list) -> tuple:
        """
        Chuẩn bị nhiều file media cùng lúc.

        Returns:
            (valid_files: List[MediaFile], errors: List[str])
        """
        valid_files = []
        errors = []

        for file_path in file_paths:
            try:
                media = self.prepare_media(file_path)
                valid_files.append(media)
            except ValueError as e:
                errors.append(str(e))

        return valid_files, errors

    def scan_directory(self, directory: str) -> list:
        """Quét thư mục và trả về tất cả file media hợp lệ."""
        path = Path(directory)
        if not path.is_dir():
            raise ValueError(f"Thư mục không tồn tại: {directory}")

        all_ext = self.config.supported_image_ext + self.config.supported_video_ext
        media_files = []

        for file in sorted(path.iterdir()):
            if file.is_file() and file.suffix.lower() in all_ext:
                try:
                    media = self.prepare_media(str(file))
                    media_files.append(media)
                except ValueError:
                    continue

        return media_files
