"""
API Server - Dùng cho app web/mobile sau này.
Chạy: python server.py
API docs: http://localhost:8000/docs
"""

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import tempfile
import shutil
import os

from app.config import AppConfig
from app.models import PostContent, MediaType, MediaFile
from app.media import MediaHandler
from app.uploader import GroupUploader

# ============================================================
# APP SETUP
# ============================================================

app = FastAPI(
    title="Facebook Group Uploader API",
    description="API đăng bài hàng loạt vào các nhóm Facebook",
    version="1.0.0",
)

# Cho phép CORS (để app frontend gọi được)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# MODELS (API Request/Response)
# ============================================================

class PostRequest(BaseModel):
    """Request body cho endpoint đăng bài."""
    access_token: str
    group_ids: list  # List[str]
    message: str
    link: Optional[str] = None
    delay: Optional[int] = 30


class VerifyRequest(BaseModel):
    """Request body cho endpoint verify token."""
    access_token: str


class GroupListRequest(BaseModel):
    """Request body cho endpoint lấy danh sách nhóm."""
    access_token: str


class ApiResponse(BaseModel):
    """Response format chung."""
    success: bool
    data: Optional[dict] = None
    error: Optional[str] = None


# ============================================================
# ENDPOINTS
# ============================================================

@app.get("/")
async def root():
    """Health check."""
    return {"status": "ok", "app": "Facebook Group Uploader", "version": "1.0.0"}


@app.post("/api/verify", response_model=ApiResponse)
async def verify_token(req: VerifyRequest):
    """Kiểm tra access token còn hiệu lực."""
    config = AppConfig(access_token=req.access_token, group_ids=["dummy"])

    try:
        uploader = GroupUploader(config)
        info = uploader.verify()
        return ApiResponse(success=True, data=info)
    except ValueError as e:
        return ApiResponse(success=False, error=str(e))


@app.post("/api/groups", response_model=ApiResponse)
async def list_groups(req: GroupListRequest):
    """Lấy danh sách nhóm của user."""
    config = AppConfig(access_token=req.access_token, group_ids=["dummy"])

    try:
        from app.facebook_api import FacebookAPI
        api = FacebookAPI(config)
        groups = api.get_my_groups()
        return ApiResponse(
            success=True,
            data={"groups": [{"id": g.group_id, "name": g.name, "members": g.member_count} for g in groups]}
        )
    except ValueError as e:
        return ApiResponse(success=False, error=str(e))


@app.post("/api/post/text", response_model=ApiResponse)
async def post_text(req: PostRequest):
    """Đăng bài text (không có media) vào nhiều nhóm."""
    config = AppConfig(
        access_token=req.access_token,
        group_ids=req.group_ids,
        post_delay=req.delay or 30,
    )

    errors = config.validate()
    if errors:
        return ApiResponse(success=False, error="; ".join(errors))

    content = PostContent(message=req.message, link=req.link)
    uploader = GroupUploader(config)

    try:
        session = uploader.upload(content)
        return ApiResponse(success=True, data=session.to_dict())
    except Exception as e:
        return ApiResponse(success=False, error=str(e))


@app.post("/api/post/media", response_model=ApiResponse)
async def post_with_media(
    access_token: str = Form(...),
    group_ids: str = Form(...),  # comma-separated
    message: str = Form(...),
    link: Optional[str] = Form(None),
    delay: Optional[int] = Form(30),
    files: list[UploadFile] = File(...),
):
    """
    Đăng bài kèm media (ảnh/video) vào nhiều nhóm.
    Dùng multipart/form-data để upload file.
    """
    group_list = [g.strip() for g in group_ids.split(",") if g.strip()]

    config = AppConfig(
        access_token=access_token,
        group_ids=group_list,
        post_delay=delay or 30,
    )

    errors = config.validate()
    if errors:
        return ApiResponse(success=False, error="; ".join(errors))

    # Lưu file tạm
    media_handler = MediaHandler(config)
    temp_dir = tempfile.mkdtemp()
    media_files = []

    try:
        for upload_file in files:
            # Lưu ra temp
            temp_path = os.path.join(temp_dir, upload_file.filename)
            with open(temp_path, "wb") as f:
                shutil.copyfileobj(upload_file.file, f)

            # Validate và chuẩn bị
            try:
                media = media_handler.prepare_media(temp_path)
                media_files.append(media)
            except ValueError as e:
                # Bỏ qua file không hợp lệ, tiếp tục
                continue

        if not media_files and not message:
            return ApiResponse(success=False, error="Không có nội dung hoặc media hợp lệ")

        # Đăng bài
        content = PostContent(message=message, media_files=media_files, link=link)
        uploader = GroupUploader(config)
        session = uploader.upload(content)

        return ApiResponse(success=True, data=session.to_dict())

    except Exception as e:
        return ApiResponse(success=False, error=str(e))

    finally:
        # Dọn file tạm
        shutil.rmtree(temp_dir, ignore_errors=True)


# ============================================================
# RUN SERVER
# ============================================================

if __name__ == "__main__":
    import uvicorn
    print("\n🚀 Facebook Group Uploader API")
    print("   Docs: http://localhost:8000/docs")
    print("   Ctrl+C để dừng\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)
