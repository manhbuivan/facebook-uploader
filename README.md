# Facebook Group Uploader v2

Đăng bài (text + ảnh) vào 50-100 nhóm Facebook / ngày / tài khoản.  
Dùng Selenium (tự động hoá trình duyệt), không cần Facebook App hay API token.  
Hỗ trợ nhiều tài khoản xoay vòng.

## Flow hoạt động

```
1. Login 1 lần → tool lưu cookie (không cần đăng nhập lại)
2. Soạn nội dung + ảnh vào post_content.json
3. Paste link nhóm vào accounts/account_X.json
4. Chạy: python cli.py post
5. Tool tự:
   - Shuffle thứ tự nhóm
   - Spin nội dung nhẹ mỗi bài (anti-spam)
   - Đăng bài + upload ảnh
   - Random delay 1-3 phút giữa mỗi bài
   - Nghỉ 20-40 phút sau mỗi 20 nhóm
   - Chuyển TK tiếp theo
```

## Cấu trúc project

```
facebook-uploader/
├── app/
│   ├── __init__.py
│   ├── browser.py          # Điều khiển Chrome (Selenium)
│   ├── poster.py           # Logic đăng bài (text + ảnh)
│   ├── account_manager.py  # Quản lý multi-account + cookie
│   └── antispam.py         # Anti-spam (spin, delay, batch)
├── accounts/
│   ├── account_1.json      # Config TK 1 + danh sách nhóm
│   └── account_2.json      # Config TK 2 + danh sách nhóm
├── cookies/                # Cookie đã lưu (auto-generated)
├── images/                 # Ảnh đính kèm bài đăng
├── post_content.json       # Nội dung bài đăng
├── cli.py                  # Giao diện dòng lệnh
├── requirements.txt
└── README.md
```

## Cài đặt

```bash
cd facebook-uploader
pip install -r requirements.txt
```

Cần có Chrome browser đã cài trên máy.

## Sử dụng

### 1. Login tài khoản (chỉ 1 lần)

```bash
# Login TK 1
python cli.py login --account 1

# Login TK 2
python cli.py login --account 2
```

Browser mở ra → bạn tự login Facebook → quay lại terminal bấm Enter → cookie được lưu.

### 2. Thêm nhóm vào account

Mở file `accounts/account_1.json`, paste link nhóm vào:

```json
{
  "name": "TK Chính",
  "cookie_file": "cookies/account_1_cookies.json",
  "groups": [
    "https://www.facebook.com/groups/123456789",
    "https://www.facebook.com/groups/987654321",
    "https://www.facebook.com/groups/111222333"
  ],
  "max_posts_per_session": 50,
  "enabled": true
}
```

### 3. Soạn nội dung bài đăng

Mở file `post_content.json`:

```json
{
  "message": "Nội dung bài đăng dài ở đây.\n\nXuống dòng bằng \\n\n\nViết bao nhiêu cũng được.",
  "images": [
    "./images/anh1.jpg",
    "./images/anh2.png"
  ]
}
```

Copy ảnh vào thư mục `images/`.

### 4. Đăng bài

```bash
# Chạy thử (không đăng thật)
python cli.py post --dry-run

# Đăng bằng tất cả TK
python cli.py post

# Đăng bằng TK 1 thôi
python cli.py post --account 1

# Bỏ qua xác nhận
python cli.py post -y

# Hiện browser (để debug)
python cli.py post --visible

# Lưu kết quả
python cli.py post --save results.json
```

### 5. Kiểm tra & quản lý

```bash
# Xem danh sách TK
python cli.py accounts

# Kiểm tra cookie còn sống
python cli.py verify
python cli.py verify --account 1
```

## Anti-Spam (tự động)

| Kỹ thuật | Mô tả |
|----------|--------|
| Spin text | Chèn invisible char + thêm emoji → mỗi bài hash khác |
| Random delay | 60-160s giữa mỗi bài (không đều) |
| Batch | Nghỉ 20-40 phút sau mỗi 20 nhóm |
| Shuffle | Đăng nhóm theo thứ tự ngẫu nhiên |
| Human typing | Gõ text theo chunk, tốc độ biến thiên |

## Config cho 50-100 nhóm/TK/ngày

Trong `accounts/account_X.json`:
- `max_posts_per_session`: 50 (an toàn) → 100 (aggressive)
- Delay mặc định: ~90s/bài = ~25 bài/45 phút + 30 phút nghỉ
- Tổng thời gian: ~3-5 tiếng cho 50-100 nhóm

## Lưu ý

- **Cookie hết hạn**: Thường sau 30-90 ngày. Khi bị, chạy `login` lại.
- **Checkpoint**: Nếu FB bắt xác minh → dừng tool, xác minh thủ công, login lại.
- **Headless**: Mặc định ẩn browser. Dùng `--visible` khi debug.
- **Ảnh**: Hỗ trợ JPG, PNG, WEBP. Nhiều ảnh được.
- **Không commit cookies**: Thư mục `cookies/` đã trong `.gitignore`.
