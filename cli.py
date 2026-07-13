#!/usr/bin/env python3
"""
CLI Interface - Facebook Group Uploader (Selenium Edition)

Sử dụng:
    python cli.py login --account 1          # Login TK, lưu cookie
    python cli.py post                       # Đăng bài tất cả TK
    python cli.py post --account 1           # Đăng bài bằng TK 1
    python cli.py post --dry-run             # Chạy thử
    python cli.py accounts                   # Xem danh sách TK
    python cli.py verify --account 1         # Kiểm tra cookie TK
"""

import sys
import json
import time
import argparse
from pathlib import Path
from datetime import datetime

from app.browser import Browser
from app.poster import FacebookPoster, PostResult
from app.account_manager import AccountManager, Account
from app.antispam import spin_message, get_human_delay, shuffle_groups, BatchController


def load_post_content(filepath: str = "post_content.json") -> dict:
    """Đọc nội dung bài đăng từ file."""
    path = Path(filepath)
    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# COMMAND: LOGIN
# ============================================================

def cmd_login(args):
    """Mở browser để user login, lưu cookie."""
    manager = AccountManager()
    accounts = manager.load_all()

    # Nếu chỉ định account
    if args.account:
        account = manager.get_account(args.account)
        if not account:
            # Tạo account mới
            print(f"\n  Account {args.account} chưa tồn tại. Tạo mới...")
            name = input("  Tên tài khoản (VD: TK Mạnh 1): ").strip() or f"Account {args.account}"
            filepath = manager.create_account_config(name, int(args.account))
            account = Account.from_file(filepath)
            print(f"  ✓ Đã tạo config: {filepath}")

        print(f"\n  🔐 Login tài khoản: {account.name}")
        manager.login_account(account)
        return

    # Không chỉ định → hỏi
    print("\n  Chọn account để login:")
    if accounts:
        for i, acc in enumerate(accounts, 1):
            print(f"    {i}. {acc.name}")
    print(f"    {len(accounts) + 1}. Tạo account mới")

    choice = input("\n  Chọn số: ").strip()

    try:
        idx = int(choice)
        if idx <= len(accounts):
            account = accounts[idx - 1]
        else:
            name = input("  Tên tài khoản: ").strip() or f"Account {idx}"
            filepath = manager.create_account_config(name, idx)
            account = Account.from_file(filepath)
            print(f"  ✓ Đã tạo config: {filepath}")
    except (ValueError, IndexError):
        print("  ❌ Lựa chọn không hợp lệ")
        return

    print(f"\n  🔐 Login tài khoản: {account.name}")
    manager.login_account(account)


# ============================================================
# COMMAND: POST
# ============================================================

def cmd_post(args):
    """Đăng bài vào các nhóm Facebook."""
    # Đọc nội dung bài đăng
    content_file = args.content or "post_content.json"
    post_data = load_post_content(content_file)

    if not post_data:
        print(f"\n  ❌ Không tìm thấy file: {content_file}")
        print(f"     Tạo file post_content.json và điền nội dung.")
        sys.exit(1)

    message = post_data.get("message", "")
    image_paths = post_data.get("images", [])

    if not message:
        print("  ❌ Thiếu 'message' trong file nội dung")
        sys.exit(1)

    # Load accounts
    manager = AccountManager()
    accounts = manager.load_all()

    if not accounts:
        print("\n  ❌ Chưa có account nào.")
        print("     Chạy: python cli.py login --account 1")
        sys.exit(1)

    # Chọn account
    if args.account:
        account = manager.get_account(args.account)
        if not account:
            print(f"  ❌ Không tìm thấy account: {args.account}")
            sys.exit(1)
        target_accounts = [account]
    else:
        target_accounts = accounts

    # Validate ảnh
    valid_images = []
    for img in image_paths:
        if Path(img).exists():
            valid_images.append(str(Path(img).resolve()))
        else:
            print(f"  ⚠️  Ảnh không tồn tại: {img}")

    # Hiển thị thông tin
    total_groups = sum(len(a.groups) for a in target_accounts)
    print(f"\n{'='*60}")
    print(f"  FACEBOOK GROUP UPLOADER v2 (Selenium)")
    print(f"{'='*60}")
    print(f"  Nội dung  : {message[:60]}{'...' if len(message) > 60 else ''}")
    print(f"  Ảnh       : {len(valid_images)} file")
    for img in valid_images:
        print(f"              - {Path(img).name}")
    print(f"  Accounts  : {len(target_accounts)} TK")
    for acc in target_accounts:
        print(f"              - {acc.name} ({len(acc.groups)} nhóm)")
    print(f"  Tổng nhóm : {total_groups}")
    print(f"  Anti-spam : BẬT (shuffle + spin + random delay + batch)")
    print(f"  Headless  : {'CÓ' if not args.visible else 'KHÔNG (hiện browser)'}")
    print(f"{'='*60}")

    # Dry run
    if args.dry_run:
        print(f"\n  🔍 DRY-RUN: Không đăng bài thật.\n")
        return

    # Xác nhận
    if not args.yes:
        confirm = input(f"\n  Xác nhận đăng vào {total_groups} nhóm? (y/N): ").strip().lower()
        if confirm != "y":
            print("  ❌ Đã huỷ.")
            return

    # ============================================================
    # BẮT ĐẦU ĐĂNG BÀI
    # ============================================================
    all_results = []
    headless = not args.visible

    for acc_idx, account in enumerate(target_accounts, 1):
        print(f"\n{'─'*60}")
        print(f"  👤 Account {acc_idx}/{len(target_accounts)}: {account.name}")
        print(f"{'─'*60}")

        # Kiểm tra cookie
        if not Path(account.cookie_file).exists():
            print(f"  ⚠️  Chưa login. Chạy: python cli.py login --account {acc_idx}")
            continue

        if not account.groups:
            print(f"  ⚠️  Chưa có nhóm. Thêm nhóm vào file accounts/")
            continue

        # Khởi động browser
        browser = Browser(headless=headless)

        try:
            browser.start()
            browser.load_cookies(account.cookie_file)

            # Kiểm tra login
            if not browser.is_logged_in():
                print(f"  ✗ Cookie hết hạn. Cần login lại.")
                continue

            print(f"  ✓ Đã login thành công")

            # Khởi tạo poster + anti-spam
            poster = FacebookPoster(browser)
            batch_ctrl = BatchController(batch_size=20, break_minutes=30)

            # Shuffle nhóm
            groups = shuffle_groups(account.groups)
            total = min(len(groups), account.max_posts_per_session)
            groups = groups[:total]

            print(f"  📋 Sẽ đăng vào {total} nhóm (đã shuffle)\n")

            for i, group_url in enumerate(groups, 1):
                # Kiểm tra nghỉ đợt
                if batch_ctrl.should_take_break():
                    break_time = batch_ctrl.get_break_duration()
                    print(f"\n  💤 Nghỉ giữa đợt: {break_time // 60} phút...")
                    time.sleep(break_time)
                    batch_ctrl.reset_batch()
                    print(f"  ▶️  Tiếp tục đăng...\n")

                # Spin nội dung
                spun_message = spin_message(message, variation_level=2)

                # Đăng bài
                print(f"  [{i}/{total}] {group_url}...", end=" ", flush=True)
                result = poster.post_to_group(group_url, spun_message, valid_images)

                if result.success:
                    print("✓")
                    batch_ctrl.record_post()
                else:
                    print(f"✗ {result.error[:50]}")

                all_results.append({
                    "account": account.name,
                    **result.to_dict(),
                })

                # Delay (trừ bài cuối)
                if i < total:
                    delay = get_human_delay(base_delay=90)
                    print(f"       ⏳ Đợi {delay}s...")
                    time.sleep(delay)

        except KeyboardInterrupt:
            print("\n\n  ⚠️  Dừng bởi người dùng.")
            break

        except Exception as e:
            print(f"\n  ✗ Lỗi browser: {e}")

        finally:
            browser.stop()

        # Nghỉ giữa các account
        if acc_idx < len(target_accounts):
            gap = 60 * 5  # 5 phút giữa các TK
            print(f"\n  ⏳ Nghỉ {gap // 60} phút trước khi chuyển TK...")
            time.sleep(gap)

    # ============================================================
    # TỔNG KẾT
    # ============================================================
    success = sum(1 for r in all_results if r["success"])
    failed = sum(1 for r in all_results if not r["success"])

    print(f"\n{'='*60}")
    print(f"  KẾT QUẢ TỔNG KẾT")
    print(f"{'='*60}")
    print(f"  Tổng    : {len(all_results)}")
    print(f"  ✓ OK    : {success}")
    print(f"  ✗ Lỗi  : {failed}")
    print(f"{'='*60}\n")

    # Lưu kết quả
    if args.save:
        output = {
            "timestamp": datetime.now().isoformat(),
            "results": all_results,
        }
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f"  📄 Kết quả: {args.save}\n")


# ============================================================
# COMMAND: ACCOUNTS
# ============================================================

def cmd_accounts(args):
    """Xem danh sách tài khoản."""
    manager = AccountManager()
    manager.load_all()
    manager.list_accounts()


# ============================================================
# COMMAND: VERIFY
# ============================================================

def cmd_verify(args):
    """Kiểm tra cookie tài khoản."""
    manager = AccountManager()
    accounts = manager.load_all()

    if args.account:
        account = manager.get_account(args.account)
        if not account:
            print(f"  ❌ Không tìm thấy account: {args.account}")
            sys.exit(1)
        targets = [account]
    else:
        targets = accounts

    print(f"\n  🔍 Kiểm tra {len(targets)} tài khoản...\n")

    for acc in targets:
        print(f"  {acc.name}...", end=" ", flush=True)
        if manager.verify_account(acc, headless=True):
            print("✓ Cookie OK")
        else:
            print("✗ Cookie hết hạn → cần login lại")


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Facebook Group Uploader v2 - Selenium Edition",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python cli.py login --account 1          Login TK 1, lưu cookie
  python cli.py post                       Đăng bài tất cả TK
  python cli.py post --account 1           Đăng bài bằng TK 1
  python cli.py post --dry-run             Chạy thử
  python cli.py post --visible             Hiện browser khi đăng
  python cli.py accounts                   Xem danh sách TK
  python cli.py verify                     Kiểm tra cookie
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Lệnh")

    # --- login ---
    login_parser = subparsers.add_parser("login", help="Login tài khoản Facebook")
    login_parser.add_argument("--account", help="Số thứ tự hoặc tên account")

    # --- post ---
    post_parser = subparsers.add_parser("post", help="Đăng bài vào các nhóm")
    post_parser.add_argument("--account", help="Chỉ dùng account này (số hoặc tên)")
    post_parser.add_argument("-c", "--content", help="File nội dung (mặc định: post_content.json)")
    post_parser.add_argument("--dry-run", action="store_true", help="Chạy thử, không đăng")
    post_parser.add_argument("--visible", action="store_true", help="Hiện browser (mặc định ẩn)")
    post_parser.add_argument("-y", "--yes", action="store_true", help="Bỏ qua xác nhận")
    post_parser.add_argument("--save", help="Lưu kết quả vào file JSON")

    # --- accounts ---
    subparsers.add_parser("accounts", help="Xem danh sách tài khoản")

    # --- verify ---
    verify_parser = subparsers.add_parser("verify", help="Kiểm tra cookie tài khoản")
    verify_parser.add_argument("--account", help="Chỉ kiểm tra account này")

    args = parser.parse_args()

    if args.command == "login":
        cmd_login(args)
    elif args.command == "post":
        cmd_post(args)
    elif args.command == "accounts":
        cmd_accounts(args)
    elif args.command == "verify":
        cmd_verify(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
