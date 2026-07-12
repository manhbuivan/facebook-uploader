"""
Anti-Spam Module - Tránh bị Facebook đánh dấu spam.

Các kỹ thuật:
1. Random delay: Không đăng đều đặn, thêm random vào delay
2. Spin text: Biến đổi nhẹ nội dung mỗi bài (thêm emoji, thay từ đồng nghĩa)
3. Shuffle order: Đăng nhóm theo thứ tự ngẫu nhiên
4. Rate control: Giới hạn số bài/giờ, tự nghỉ nếu đăng nhiều
5. Session gap: Nghỉ dài giữa các đợt đăng
"""

import random
import time
from datetime import datetime, timedelta
from typing import Optional


# ============================================================
# SPIN TEXT - Biến đổi nội dung nhẹ mỗi lần đăng
# ============================================================

# Các emoji phổ biến, thêm vào cuối bài ngẫu nhiên
EMOJI_POOL = [
    "👍", "🔥", "✅", "💯", "⭐", "🎉", "💪", "👏",
    "📢", "📌", "🙏", "❤️", "😊", "🤝", "💼", "🏷️",
    "📣", "✨", "🎯", "💡", "🌟", "👉", "📍", "🔔",
]

# Dấu câu kết thúc thay thế
ENDING_VARIANTS = [
    ".", "!", "..", " .", " !", "~", " ~",
]

# Các từ đệm có thể thêm/bỏ ở đầu bài
FILLER_PREFIXES = [
    "", "", "",  # 60% không thêm gì
    "📢 ", "👉 ", "⭐ ", "🔔 ", "📌 ",
]

# Các ký tự Unicode trông giống nhau (zero-width, invisible)
INVISIBLE_CHARS = [
    "\u200b",  # zero-width space
    "\u200c",  # zero-width non-joiner
    "\u200d",  # zero-width joiner
    "\ufeff",  # zero-width no-break space
]


def spin_message(original: str, variation_level: int = 2) -> str:
    """
    Biến đổi nhẹ nội dung bài đăng để mỗi bài không giống hệt nhau.
    Facebook detect spam dựa trên nội dung trùng lặp 100%.

    Args:
        original: Nội dung gốc
        variation_level: 1=nhẹ, 2=vừa, 3=mạnh

    Returns:
        Nội dung đã biến đổi nhẹ (vẫn giữ ý nghĩa gốc)
    """
    text = original.strip()

    if variation_level >= 1:
        # Chèn invisible char ngẫu nhiên vào giữa text
        # Facebook không hiển thị nhưng hashing sẽ khác
        pos = random.randint(len(text) // 3, len(text) * 2 // 3)
        invisible = random.choice(INVISIBLE_CHARS)
        text = text[:pos] + invisible + text[pos:]

    if variation_level >= 2:
        # Thêm prefix emoji ngẫu nhiên
        prefix = random.choice(FILLER_PREFIXES)
        text = prefix + text

        # Thêm 1-2 emoji cuối bài
        num_emoji = random.randint(0, 2)
        if num_emoji > 0:
            emojis = random.sample(EMOJI_POOL, num_emoji)
            text = text.rstrip() + " " + " ".join(emojis)

    if variation_level >= 3:
        # Thêm dòng trống + emoji ngẫu nhiên ở cuối
        extra_line = random.choice([
            "", "", "",  # 60% không thêm
            f"\n\n{random.choice(EMOJI_POOL)}",
            f"\n\n---",
            f"\n\n.",
        ])
        text += extra_line

    return text


# ============================================================
# RANDOM DELAY - Delay không đều để giống người thật
# ============================================================

def get_human_delay(base_delay: int) -> int:
    """
    Tính delay ngẫu nhiên giống hành vi người dùng thật.
    Không ai đăng bài đều đặn 30s/bài.

    Args:
        base_delay: Delay cơ bản (giây)

    Returns:
        Delay thực tế (giây), dao động ±50% quanh base
    """
    # Random ±50% quanh base delay
    min_delay = int(base_delay * 0.6)
    max_delay = int(base_delay * 1.8)

    delay = random.randint(min_delay, max_delay)

    # 20% chance thêm "micro-break" (nghỉ thêm 30-90s)
    if random.random() < 0.2:
        delay += random.randint(30, 90)

    return delay


# ============================================================
# RATE CONTROL - Giới hạn tốc độ đăng bài
# ============================================================

class RateController:
    """
    Quản lý tốc độ đăng bài để tránh trigger spam detection.

    Rules:
    - Tối đa 10 bài/giờ
    - Tối đa 30 bài/ngày
    - Nghỉ 5-10 phút sau mỗi 5 bài
    - Nghỉ 30-60 phút sau mỗi 15 bài
    """

    def __init__(self, max_per_hour: int = 10, max_per_day: int = 30):
        self.max_per_hour = max_per_hour
        self.max_per_day = max_per_day
        self.posts_this_session = 0
        self.session_start = datetime.now()
        self.post_timestamps = []

    def can_post(self) -> tuple:
        """
        Kiểm tra có thể đăng tiếp không.

        Returns:
            (can_post: bool, wait_seconds: int, reason: str)
        """
        now = datetime.now()

        # Xoá timestamps cũ hơn 24h
        self.post_timestamps = [
            ts for ts in self.post_timestamps
            if now - ts < timedelta(hours=24)
        ]

        # Check limit/giờ
        posts_last_hour = sum(
            1 for ts in self.post_timestamps
            if now - ts < timedelta(hours=1)
        )
        if posts_last_hour >= self.max_per_hour:
            wait = 3600 - int((now - self.post_timestamps[-self.max_per_hour]).total_seconds())
            return False, max(wait, 60), f"Đã đạt {self.max_per_hour} bài/giờ"

        # Check limit/ngày
        posts_today = sum(
            1 for ts in self.post_timestamps
            if now - ts < timedelta(hours=24)
        )
        if posts_today >= self.max_per_day:
            return False, 3600, f"Đã đạt {self.max_per_day} bài/ngày"

        return True, 0, ""

    def record_post(self):
        """Ghi nhận 1 bài đã đăng."""
        self.post_timestamps.append(datetime.now())
        self.posts_this_session += 1

    def get_break_time(self) -> int:
        """
        Tính thời gian nghỉ giữa chừng (nếu cần).
        Trả về 0 nếu không cần nghỉ.
        """
        n = self.posts_this_session

        # Sau mỗi 5 bài: nghỉ 3-8 phút
        if n > 0 and n % 5 == 0:
            return random.randint(180, 480)

        # Sau mỗi 15 bài: nghỉ 20-40 phút
        if n > 0 and n % 15 == 0:
            return random.randint(1200, 2400)

        return 0


# ============================================================
# SHUFFLE GROUPS - Đăng theo thứ tự ngẫu nhiên
# ============================================================

def shuffle_groups(group_ids: list) -> list:
    """
    Xáo trộn thứ tự nhóm.
    Không đăng theo thứ tự cố định để tránh pattern detection.
    """
    shuffled = group_ids.copy()
    random.shuffle(shuffled)
    return shuffled
