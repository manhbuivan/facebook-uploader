#!/usr/bin/env python3
"""
CLI Interface - Giao diện dòng lệnh cho Facebook Group Uploader.

Sử dụng:
    python cli.py post -m "Nội dung" -f ảnh1.jpg ảnh2.png video.mp4
    python cli.py post -m "Nội dung" --dir ./media_folder
    python cli.py verify
    python cli.py groups
"""

import sys
import json
import argparse
from pathlib import Path

from app.config import AppConfig
from app.models import PostContent, PostStatus
from app.media import MediaHandler
from app.uploader import GroupUploader, load_groups_from_file


def load_post_content(filepath: str = "post_content.json") -> dict:
    """Đọc nội dung bài đăng từ file JSON."""
    path = Path(filepath)
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_post(args):
    """Đăng bài vào các nhóm."""
    config = AppConfig.from_env()

    # Đọc nhóm: ưu tiên --groups > groups.json > .env
    if args.groups:
        config.group_ids = [g.strip() for g in args.groups.split(",")]
    else:
        groups_from_file = load_groups_from_file()
        if groups_from_file:
            config.group_ids = groups_from_file

    # Override delay
    if args.delay:
        config.post_delay = args.delay

    # Validate config
    errors = config.validate()
    if errors:
        print(f"\n❌ Lỗi cấu hình:")
        for e in errors:
            print(f"   - {e}")
        print(f"\n   💡 Hãy điền thông tin vào file .env và groups.json")
        sys.exit(1)

    # ============================================================
    # ĐỌC NỘI DUNG: ưu tiên --content-file > post_content.json > CLI args
    # ============================================================
    message = args.message
    link = args.link
    file_list = args.files or []
    media_dir = args.dir

    # Đọc từ file nội dung
    content_file = args.content_file or "post_content.json"
    post_data = load_post_content(content_file)

    if post_data and not args.message:
        # Đọc message từ file
        message = post_data.get("message", "")
        if not message:
            print("❌ Thiếu 'message' trong file nội dung")
            sys.exit(1)

        # Đọc link từ file
        if not link and post_data.get("link"):
            link = post_data["link"]

        # Đọc danh sách media từ file
        if not file_list and post_data.get("media_files"):
            file_list = post_data["media_files"]

        # Đọc media_dir từ file
        if not media_dir and post_data.get("media_dir"):
            media_dir = post_data["media_dir"]

        print(f"  📄 Đọc nội dung từ: {content_file}")

    elif not message:
        # Không có message từ CLI cũng không có file
        print("❌ Thiếu nội dung bài đăng.")
        print("   Dùng: -m \"nội dung\" hoặc điền vào post_content.json")
        sys.exit(1)

    # ============================================================
    # CHUẨN BỊ MEDIA
    # ============================================================
    media_files = []
    media_handler = MediaHandler(config)

    if file_list:
        media_files, media_errors = media_handler.prepare_multiple(file_list)
        if media_errors:
            print("\n⚠️  Một số file không hợp lệ:")
            for err in media_errors:
                print(f"   - {err}")
            if not media_files:
                print("\n❌ Không có file media hợp lệ nào.")
                sys.exit(1)
            print()

    elif media_dir:
        media_files = media_handler.scan_directory(media_dir)
        if not media_files:
            print(f"\n⚠️  Không tìm thấy file media trong: {media_dir}")

    # Tạo nội dung bài đăng
    content = PostContent(
        message=message,
        media_files=media_files,
        link=link,
    )

    # Hiển thị thông tin trước khi đăng
    antispam_on = not getattr(args, 'no_antispam', False)
    print(f"\n{'='*60}")
    print(f"  FACEBOOK GROUP UPLOADER")
    print(f"{'='*60}")
    print(f"  Nội dung  : {content.message[:80]}{'...' if len(content.message) > 80 else ''}")
    print(f"  Link      : {content.link or '(không)'}")
    print(f"  Media     : {len(media_files)} file(s)")
    for mf in media_files:
        print(f"              - {mf.filename} ({mf.media_type.value}, {mf.size_mb}MB)")
    print(f"  Nhóm      : {len(config.group_ids)} nhóm")
    print(f"  Delay     : ~{config.post_delay}s (±random)")
    print(f"  Anti-spam : {'BẬT ✓' if antispam_on else 'TẮT'}")
    print(f"{'='*60}")

    # Dry run
    if args.dry_run:
        print(f"\n🔍 DRY-RUN: Không đăng bài thật.")
        print(f"  Group IDs: {', '.join(config.group_ids)}")
        return

    # Xác nhận
    if not args.yes:
        confirm = input(f"\n  Xác nhận đăng vào {len(config.group_ids)} nhóm? (y/N): ").strip().lower()
        if confirm != "y":
            print("  ❌ Đã huỷ.")
            return

    # Khởi tạo uploader với progress callback + anti-spam
    uploader = GroupUploader(config, antispam=antispam_on)

    def on_progress(current, total, result):
        status_icon = "✓" if result.status == PostStatus.SUCCESS else "✗"
        status_text = result.post_id if result.status == PostStatus.SUCCESS else result.error
        print(f"  [{current}/{total}] {status_icon} Nhóm {result.group_id} - {status_text}")
        if current < total:
            print(f"           ⏳ Đợi (random delay)...")

    uploader.on_progress = on_progress

    # Thực hiện đăng bài
    print(f"\n🚀 Bắt đầu đăng bài...\n")

    try:
        session = uploader.upload(content)
    except KeyboardInterrupt:
        print("\n\n⚠️  Đã dừng bởi người dùng.")
        sys.exit(0)

    # Tổng kết
    print(f"\n{'='*60}")
    print(f"  KẾT QUẢ")
    print(f"{'='*60}")
    print(f"  Tổng    : {session.total}")
    print(f"  ✓ OK    : {session.success_count}")
    print(f"  ✗ Lỗi  : {session.failed_count}")
    print(f"{'='*60}\n")

    # Lưu kết quả
    if args.save:
        uploader.save_session(session, args.save)
        print(f"  📄 Kết quả đã lưu: {args.save}\n")


def cmd_verify(args):
    """Kiểm tra access token."""
    config = AppConfig.from_env()

    if not config.access_token:
        print("❌ Thiếu FB_ACCESS_TOKEN trong file .env")
        sys.exit(1)

    uploader = GroupUploader(config)

    try:
        info = uploader.verify()
        print(f"\n✓ Token hợp lệ")
        print(f"  User ID : {info.get('id')}")
        print(f"  Tên     : {info.get('name')}\n")
    except ValueError as e:
        print(f"\n❌ {e}\n")
        sys.exit(1)


def cmd_groups(args):
    """Liệt kê các nhóm Facebook."""
    config = AppConfig.from_env()

    if not config.access_token:
        print("❌ Thiếu FB_ACCESS_TOKEN trong file .env")
        sys.exit(1)

    from app.facebook_api import FacebookAPI
    api = FacebookAPI(config)

    try:
        groups = api.get_my_groups()
        print(f"\n📋 Danh sách nhóm ({len(groups)} nhóm):\n")
        for g in groups:
            print(f"  [{g.group_id}] {g.name} ({g.member_count} members)")
        print()
    except ValueError as e:
        print(f"\n❌ {e}\n")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Facebook Group Uploader - Đăng bài hàng loạt vào nhóm Facebook",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python cli.py post -m "Xin chào!" -f photo.jpg
  python cli.py post -m "Video mới" -f video.mp4
  python cli.py post -m "Nhiều ảnh" -f img1.jpg img2.png img3.jpg
  python cli.py post -m "Lấy từ folder" --dir ./media
  python cli.py post -m "Test" --dry-run
  python cli.py verify
  python cli.py groups
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Lệnh")

    # --- post ---
    post_parser = subparsers.add_parser("post", help="Đăng bài vào các nhóm")
    post_parser.add_argument("-m", "--message", default="", help="Nội dung bài đăng (hoặc để trống nếu dùng post_content.json)")
    post_parser.add_argument("-c", "--content-file", help="File nội dung (mặc định: post_content.json)")
    post_parser.add_argument("-f", "--files", nargs="+", help="File ảnh/video đính kèm")
    post_parser.add_argument("--dir", help="Thư mục chứa media (quét tất cả file)")
    post_parser.add_argument("-l", "--link", help="URL đính kèm")
    post_parser.add_argument("-g", "--groups", help="Group IDs (cách nhau dấu phẩy, ghi đè .env)")
    post_parser.add_argument("-d", "--delay", type=int, help="Delay giữa mỗi bài (giây)")
    post_parser.add_argument("--dry-run", action="store_true", help="Chạy thử, không đăng thật")
    post_parser.add_argument("-y", "--yes", action="store_true", help="Bỏ qua xác nhận")
    post_parser.add_argument("--no-antispam", action="store_true", help="Tắt chế độ anti-spam")
    post_parser.add_argument("--save", help="Lưu kết quả vào file JSON")

    # --- verify ---
    subparsers.add_parser("verify", help="Kiểm tra access token")

    # --- groups ---
    subparsers.add_parser("groups", help="Liệt kê nhóm Facebook")

    args = parser.parse_args()

    if args.command == "post":
        cmd_post(args)
    elif args.command == "verify":
        cmd_verify(args)
    elif args.command == "groups":
        cmd_groups(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
