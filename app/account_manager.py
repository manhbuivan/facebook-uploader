"""
Account Manager - Quản lý nhiều tài khoản Facebook.
Đọc config từ accounts/*.json, quản lý cookie, xoay vòng TK.
"""

import json
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from .browser import Browser


@dataclass
class Account:
    """Thông tin 1 tài khoản Facebook."""
    name: str
    cookie_file: str
    groups: list = field(default_factory=list)  # List[str] - URLs nhóm
    max_posts_per_session: int = 50
    enabled: bool = True

    @classmethod
    def from_file(cls, filepath: str) -> "Account":
        """Đọc account config từ file JSON."""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        return cls(
            name=data.get("name", Path(filepath).stem),
            cookie_file=data.get("cookie_file", ""),
            groups=data.get("groups", []),
            max_posts_per_session=data.get("max_posts_per_session", 50),
            enabled=data.get("enabled", True),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "cookie_file": self.cookie_file,
            "groups": self.groups,
            "max_posts_per_session": self.max_posts_per_session,
            "enabled": self.enabled,
        }

    def save(self, filepath: str):
        """Lưu config ra file."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)


class AccountManager:
    """Quản lý nhiều tài khoản Facebook."""

    def __init__(self, accounts_dir: str = "accounts"):
        self.accounts_dir = Path(accounts_dir)
        self.accounts: list = []  # List[Account]

    def load_all(self) -> list:
        """Đọc tất cả account từ thư mục accounts/."""
        self.accounts = []

        if not self.accounts_dir.exists():
            self.accounts_dir.mkdir(parents=True, exist_ok=True)
            return []

        for f in sorted(self.accounts_dir.glob("*.json")):
            try:
                account = Account.from_file(str(f))
                if account.enabled:
                    self.accounts.append(account)
            except (json.JSONDecodeError, KeyError) as e:
                print(f"  ⚠️  Lỗi đọc {f.name}: {e}")
                continue

        return self.accounts

    def get_account(self, name_or_index) -> Optional[Account]:
        """Lấy account theo tên hoặc index (bắt đầu từ 1)."""
        if not self.accounts:
            self.load_all()

        # Theo index
        if isinstance(name_or_index, int):
            idx = name_or_index - 1
            if 0 <= idx < len(self.accounts):
                return self.accounts[idx]
            return None

        # Theo tên
        for acc in self.accounts:
            if acc.name.lower() == str(name_or_index).lower():
                return acc

        # Theo tên file (không extension)
        for acc in self.accounts:
            if Path(acc.cookie_file).stem == str(name_or_index):
                return acc

        return None

    def get_enabled_accounts(self) -> list:
        """Lấy danh sách account đang bật."""
        if not self.accounts:
            self.load_all()
        return [a for a in self.accounts if a.enabled]

    def login_account(self, account: Account, headless: bool = False) -> bool:
        """
        Mở browser để user login thủ công, sau đó lưu cookie.
        Headless=False bắt buộc vì cần user tự login.
        """
        browser = Browser(headless=False)  # Luôn hiện browser để login

        try:
            browser.start()
            browser.driver.get("https://www.facebook.com")

            print(f"\n  🌐 Browser đã mở.")
            print(f"  👉 Hãy đăng nhập tài khoản: {account.name}")
            print(f"  ⏳ Sau khi login xong, quay lại đây bấm Enter...")

            input("\n  [Bấm Enter khi đã login xong] ")

            # Kiểm tra login thành công
            if browser.is_logged_in():
                # Lưu cookie
                browser.save_cookies(account.cookie_file)
                print(f"  ✓ Đã lưu cookie vào: {account.cookie_file}")
                return True
            else:
                print(f"  ✗ Chưa login thành công. Thử lại.")
                return False

        except Exception as e:
            print(f"  ✗ Lỗi: {e}")
            return False

        finally:
            browser.stop()

    def verify_account(self, account: Account, headless: bool = True) -> bool:
        """Kiểm tra cookie còn hoạt động không."""
        cookie_path = Path(account.cookie_file)
        if not cookie_path.exists():
            return False

        browser = Browser(headless=headless)

        try:
            browser.start()
            browser.load_cookies(account.cookie_file)
            return browser.is_logged_in()
        except Exception:
            return False
        finally:
            browser.stop()

    def create_account_config(self, name: str, account_index: int) -> str:
        """Tạo file config mẫu cho account mới."""
        filename = f"account_{account_index}.json"
        filepath = self.accounts_dir / filename
        cookie_file = f"cookies/account_{account_index}_cookies.json"

        account = Account(
            name=name,
            cookie_file=cookie_file,
            groups=[],
            max_posts_per_session=50,
            enabled=True,
        )

        account.save(str(filepath))
        return str(filepath)

    def list_accounts(self):
        """In danh sách account."""
        if not self.accounts:
            self.load_all()

        if not self.accounts:
            print("\n  Chưa có account nào. Chạy: python cli.py login")
            return

        print(f"\n  📋 Danh sách tài khoản ({len(self.accounts)}):\n")
        for i, acc in enumerate(self.accounts, 1):
            cookie_exists = "✓" if Path(acc.cookie_file).exists() else "✗"
            status = "BẬT" if acc.enabled else "TẮT"
            print(f"  {i}. {acc.name}")
            print(f"     Cookie: {cookie_exists} {acc.cookie_file}")
            print(f"     Nhóm: {len(acc.groups)} | Max/phiên: {acc.max_posts_per_session} | {status}")
            print()
