"""
Core Facebook Graph API module.
Xử lý tất cả các request đến Facebook API.
"""

import time
import requests
from typing import Optional

from .config import AppConfig
from .models import MediaFile, MediaType, GroupInfo


class FacebookAPI:
    """Client gọi Facebook Graph API."""

    def __init__(self, config: AppConfig = None):
        self.config = config or AppConfig.from_env()
        self._session = requests.Session()

    @property
    def _base_url(self) -> str:
        return self.config.graph_api_url

    @property
    def _token(self) -> str:
        return self.config.access_token

    # ----------------------------------------------------------
    # VERIFY & INFO
    # ----------------------------------------------------------

    def verify_token(self) -> dict:
        """Kiểm tra token còn hiệu lực. Raise nếu không hợp lệ."""
        url = f"{self._base_url}/me"
        params = {"access_token": self._token, "fields": "id,name"}

        resp = self._session.get(url, params=params, timeout=self.config.timeout)
        data = resp.json()

        if "error" in data:
            raise ValueError(f"Token không hợp lệ: {data['error']['message']}")

        return data

    def get_my_groups(self) -> list:
        """Lấy danh sách nhóm mà user là thành viên."""
        url = f"{self._base_url}/me/groups"
        params = {
            "access_token": self._token,
            "fields": "id,name,member_count",
            "limit": 100,
        }

        resp = self._session.get(url, params=params, timeout=self.config.timeout)
        data = resp.json()

        if "error" in data:
            raise ValueError(f"Lỗi lấy danh sách nhóm: {data['error']['message']}")

        groups = []
        for g in data.get("data", []):
            groups.append(GroupInfo(
                group_id=g["id"],
                name=g.get("name", ""),
                member_count=g.get("member_count", 0),
            ))

        return groups

    def get_group_info(self, group_id: str) -> GroupInfo:
        """Lấy thông tin một nhóm."""
        url = f"{self._base_url}/{group_id}"
        params = {
            "access_token": self._token,
            "fields": "id,name,member_count,privacy",
        }

        resp = self._session.get(url, params=params, timeout=self.config.timeout)
        data = resp.json()

        if "error" in data:
            return GroupInfo(group_id=group_id, name=f"[Lỗi: {data['error']['message']}]")

        return GroupInfo(
            group_id=data["id"],
            name=data.get("name", ""),
            member_count=data.get("member_count", 0),
        )

    # ----------------------------------------------------------
    # ĐĂNG BÀI
    # ----------------------------------------------------------

    def post_text(self, group_id: str, message: str) -> dict:
        """Đăng bài chỉ có text."""
        url = f"{self._base_url}/{group_id}/feed"
        payload = {
            "message": message,
            "access_token": self._token,
        }

        resp = self._session.post(url, data=payload, timeout=self.config.timeout)
        return resp.json()

    def post_with_link(self, group_id: str, message: str, link: str) -> dict:
        """Đăng bài kèm link."""
        url = f"{self._base_url}/{group_id}/feed"
        payload = {
            "message": message,
            "link": link,
            "access_token": self._token,
        }

        resp = self._session.post(url, data=payload, timeout=self.config.timeout)
        return resp.json()

    def post_with_image(self, group_id: str, message: str, image_path: str) -> dict:
        """Đăng bài kèm 1 ảnh."""
        url = f"{self._base_url}/{group_id}/photos"

        with open(image_path, "rb") as img:
            payload = {"message": message, "access_token": self._token}
            files = {"source": img}
            resp = self._session.post(url, data=payload, files=files, timeout=self.config.timeout)

        return resp.json()

    def post_with_multiple_images(self, group_id: str, message: str, image_paths: list) -> dict:
        """
        Đăng bài kèm nhiều ảnh.
        Flow: upload từng ảnh unpublished → tạo post gắn tất cả ảnh.
        """
        photo_ids = []

        # Bước 1: Upload từng ảnh (unpublished)
        for img_path in image_paths:
            url = f"{self._base_url}/{group_id}/photos"
            with open(img_path, "rb") as img:
                payload = {
                    "published": "false",
                    "access_token": self._token,
                }
                files = {"source": img}
                resp = self._session.post(url, data=payload, files=files, timeout=self.config.timeout)
                data = resp.json()

                if "error" in data:
                    return data  # Trả lỗi ngay nếu upload ảnh thất bại

                photo_ids.append(data["id"])

        # Bước 2: Tạo post với tất cả ảnh
        url = f"{self._base_url}/{group_id}/feed"
        payload = {
            "message": message,
            "access_token": self._token,
        }

        for i, photo_id in enumerate(photo_ids):
            payload[f"attached_media[{i}]"] = f'{{"media_fbid":"{photo_id}"}}'

        resp = self._session.post(url, data=payload, timeout=self.config.timeout)
        return resp.json()

    def post_with_video(self, group_id: str, message: str, video_path: str) -> dict:
        """Đăng bài kèm video."""
        url = f"{self._base_url}/{group_id}/videos"

        with open(video_path, "rb") as vid:
            payload = {
                "description": message,
                "access_token": self._token,
            }
            files = {"source": vid}
            resp = self._session.post(url, data=payload, files=files, timeout=300)

        return resp.json()

    def post_with_media(self, group_id: str, message: str, media_files: list) -> dict:
        """
        Đăng bài với media tự động phân loại.
        - Nếu toàn ảnh → post_with_multiple_images
        - Nếu có video → post video đầu tiên (FB không hỗ trợ multi-video trong 1 post)
        - Mix ảnh + video → post video, ảnh đăng riêng hoặc bỏ qua

        Args:
            media_files: List[MediaFile]
        """
        images = [m for m in media_files if m.media_type == MediaType.IMAGE]
        videos = [m for m in media_files if m.media_type == MediaType.VIDEO]

        # Ưu tiên video (FB giới hạn 1 video/post)
        if videos:
            return self.post_with_video(group_id, message, videos[0].path)

        # Nhiều ảnh
        if len(images) > 1:
            image_paths = [img.path for img in images]
            return self.post_with_multiple_images(group_id, message, image_paths)

        # 1 ảnh
        if len(images) == 1:
            return self.post_with_image(group_id, message, images[0].path)

        # Không có media → text only
        return self.post_text(group_id, message)
