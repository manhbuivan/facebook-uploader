# Facebook Group Uploader

Đăng bài (text + ảnh + video) vào nhiều nhóm Facebook cùng lúc.  
Hỗ trợ cả CLI (dùng ngay) và API server (cho app sau này).

## Flow hoạt động

```
1. Nhập nội dung bài đăng (1 nội dung cho tất cả nhóm)
2. Chọn ảnh/video từ máy đính kèm
3. Chọn danh sách nhóm muốn đăng
4. Tool tự động đăng bài giống nhau vào từng nhóm (có delay)
5. Hiển thị kết quả: thành công / thất bại
```

## Cấu trúc project

```
facebook-uploader/
├── app/
│   ├── __init__.py         # Package init
│   ├── config.py           # Quản lý cấu hình
│   ├── models.py           # Data models (Post, Group, Result...)
│   ├── media.py            # Xử lý & validate ảnh/video
│   ├── facebook_api.py     # Core Facebook Graph API
│   └── uploader.py         # Orchestrator đăng bài hàng loạt
├── cli.py                  # Giao diện dòng lệnh
├── server.py               # API server (FastAPI) cho app
├── .env.example            # Cấu hình mẫu
├── .gitignore
├── requirements.txt
└── README.md
```

## Cài đặt

```bash
cd facebook-uploader
pip install -r requirements.txt
cp .env.example .env
```

Sửa file `.env` → điền token và group IDs.

## Sử dụng CLI

### Đăng bài text

```bash
python cli.py post -m "Xin chào mọi người!"
```

### Đăng bài + ảnh

```bash
python cli.py post -m "Ảnh mới nè" -f photo1.jpg photo2.png
```

### Đăng bài + video

```bash
python cli.py post -m "Video hay" -f video.mp4
```

### Đăng bài + lấy tất cả media từ folder

```bash
python cli.py post -m "Bộ sưu tập mới" --dir ./media_folder
```

### Đăng bài + link

```bash
python cli.py post -m "Xem bài này" -l "https://example.com"
```

### Chạy thử (không đăng thật)

```bash
python cli.py post -m "Test" -f img.jpg --dry-run
```

### Đăng vào nhóm cụ thể (ghi đè .env)

```bash
python cli.py post -m "Hello" -g "111222333,444555666"
```

### Kiểm tra token

```bash
python cli.py verify
```

### Xem danh sách nhóm

```bash
python cli.py groups
```

## Sử dụng API Server

Chạy server:

```bash
python server.py
```

Server chạy tại `http://localhost:8000`, docs tự động tại `http://localhost:8000/docs`.

### Endpoints

| Method | Endpoint | Mô tả |
|--------|----------|--------|
| POST | `/api/verify` | Kiểm tra token |
| POST | `/api/groups` | Lấy danh sách nhóm |
| POST | `/api/post/text` | Đăng bài text/link |
| POST | `/api/post/media` | Đăng bài kèm ảnh/video |

### Ví dụ gọi API (curl)

```bash
# Verify token
curl -X POST http://localhost:8000/api/verify \
  -H "Content-Type: application/json" \
  -d '{"access_token": "YOUR_TOKEN"}'

# Đăng bài text
curl -X POST http://localhost:8000/api/post/text \
  -H "Content-Type: application/json" \
  -d '{
    "access_token": "YOUR_TOKEN",
    "group_ids": ["123456", "789012"],
    "message": "Hello from API!"
  }'

# Đăng bài kèm media
curl -X POST http://localhost:8000/api/post/media \
  -F "access_token=YOUR_TOKEN" \
  -F "group_ids=123456,789012" \
  -F "message=Ảnh mới" \
  -F "files=@photo1.jpg" \
  -F "files=@photo2.png"
```

## Sử dụng như Python module

```python
from app.config import AppConfig
from app.models import PostContent
from app.media import MediaHandler
from app.uploader import GroupUploader

# Cấu hình
config = AppConfig(
    access_token="your_token",
    group_ids=["123456789", "987654321"],
    post_delay=30,
)

# Chuẩn bị media
media = MediaHandler(config)
files, errors = media.prepare_multiple(["photo1.jpg", "video.mp4"])

# Tạo nội dung (giống nhau cho mọi nhóm)
content = PostContent(
    message="Bài đăng chung cho tất cả nhóm!",
    media_files=files,
)

# Đăng bài
uploader = GroupUploader(config)
session = uploader.upload(content)

# Xem kết quả
print(f"Thành công: {session.success_count}/{session.total}")

# Lưu kết quả
uploader.save_session(session, "results.json")
```

## Cách lấy Access Token

1. Vào [Facebook Developer](https://developers.facebook.com/) → tạo App
2. Tools → Graph API Explorer
3. Chọn App → thêm permission `publish_to_groups`
4. Generate token
5. (Nên) Đổi sang long-lived token (60 ngày):
   ```
   GET /oauth/access_token?grant_type=fb_exchange_token
       &client_id={app-id}&client_secret={app-secret}
       &fb_exchange_token={short-lived-token}
   ```

## Lưu ý

- **Rate Limit**: Delay tối thiểu 30s giữa mỗi bài đăng
- **Token**: User token hết hạn nhanh, nên dùng long-lived token
- **Video**: Facebook cho upload tối đa 1 video/post
- **Nhiều ảnh**: Hỗ trợ đăng nhiều ảnh trong 1 bài
- **Bảo mật**: Không commit file `.env`
- **Spam**: Đăng quá nhiều có thể bị khoá tài khoản
