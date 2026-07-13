"""
Anti-Spam Module - Tránh bị Facebook đánh dấu spam.

Kỹ thuật:
1. Random delay: Không đăng đều đặn, thêm random vào delay
2. Spin text: Biến đổi nhẹ nội dung mỗi bài (thêm emoji, invisible char)
3. Shuffle order: Đăng nhóm theo thứ tự ngẫu nhiên
4. Rate control: Giới hạn số bài/đợt, nghỉ giữa các đợt
5. Batch posting: Chia nhóm thành từng đợt 25 nhóm
"""

import random
import time
from datetime import datetime, timedelta


# ============================================================
# SPIN TEXT - Biến đổi nội dung nhẹ mỗi lần đăng
# ============================================================

EMOJI_POOL = [
    "👍", "🔥", "✅", "💯", "⭐", "🎉", "💪", "👏",
    "📢", "📌", "🙏", "❤️", "😊", "🤝", "💼", "🏷️",
    "📣", "✨", "🎯", "💡", "🌟", "👉", "📍", "🔔",
]

FILLER_PREFIXES = [
    "", "", "", "",  # 60% không thêm gì
    "📢 ", "👉 ", "⭐ ", "🔔 ", "📌 ",
]

# Ký tự invisible - Facebook không hiển thị nhưng hash khác
INVISIBLE_CHARS = [
    "\u200b",  # zero-width space
    "\u200c",  # zero-width non-joiner
    "\u200d",  # zero-width joiner
    "\ufeff",  # zero-width no-break space
]


def spin_message(original: str, variation_level: int = 2) -> str:
    """
    Biến đổi nhẹ nội dung bài đăng.
    Mỗi bài sẽ hơi khác nhau để tránh duplicate detection.

    Args:
        original: Nội dung gốc
        variation_level: 1=nhẹ, 2=vừa, 3=mạnh

    Returns:
        Nội dung đã biến đổi (vẫn giữ ý nghĩa gốc)
    """
    text = original.strip()

    if variation_level >= 1:
        # Chèn 1-2 invisible char vào vị trí random
        num_inserts = random.randint(1, 2)
        for _ in range(num_inserts):
            pos = random.randint(len(text) // 4, len(text) * 3 // 4)
            invisible = random.choice(INVISIBLE_CHARS)
            text = text[:pos] + invisible + text[pos:]

    if variation_level >= 2:
        # Thêm prefix emoji ngẫu nhiên
        prefix = random.choice(FILLER_PREFIXES)
        text = prefix + text

        # 50% chance thêm 1 emoji cuối bài
        if random.random() < 0.5:
            emoji = random.choice(EMOJI_POOL)
            text = text.rstrip() + " " + emoji

    if variation_level >= 3:
        # Thêm random spaces hoặc dòng trống
        if random.random() < 0.3:
            text += "\n\n" + random.choice(EMOJI_POOL)

    return text


# ============================================================
# RANDOM DELAY - Delay không đều giống người thật
# ============================================================

def get_human_delay(base_delay: int = 90) -> int:
    """
    Tính delay ngẫu nhiên giống người thật.
    Base mặc định 90s (1.5 phút) cho 50-100 nhóm/ngày.

    Args:
        base_delay: Delay cơ bản (giây)

    Returns:
        Delay thực tế (giây)
    """
    # Random ±50% quanh base
    min_delay = int(base_delay * 0.6)
    max_delay = int(base_delay * 1.8)
    delay = random.randint(min_delay, max_delay)

    # 15% chance nghỉ thêm 30-120s (giả vờ đọc feed)
    if random.random() < 0.15:
        delay += random.randint(30, 120)

    return delay


# ============================================================
# BATCH CONTROL - Chia đợt, nghỉ giữa các đợt
# ============================================================

class BatchController:
    """
    Quản lý đăng bài theo đợt.
    Chia nhóm thành từng batch, nghỉ dài giữa các batch.

    Config cho 50-100 nhóm/ngày:
    - Batch size: 20-25 nhóm
    - Delay giữa bài: 1-3 phút
    - Nghỉ giữa batch: 20-40 phút
    """

    def __init__(self, batch_size: int = 20, break_minutes: int = 30):
        self.batch_size = batch_size
        self.break_minutes = break_minutes
        self.posts_in_batch = 0
        self.total_posts = 0

    def should_take_break(self) -> bool:
        """Kiểm tra có cần nghỉ giữa đợt không."""
        return self.posts_in_batch >= self.batch_size

    def get_break_duration(self) -> int:
        """Tính thời gian nghỉ giữa đợt (giây)."""
        # Random ±30% quanh break_minutes
        base = self.break_minutes * 60
        min_break = int(base * 0.7)
        max_break = int(base * 1.3)
        return random.randint(min_break, max_break)

    def record_post(self):
        """Ghi nhận 1 bài đã đăng."""
        self.posts_in_batch += 1
        self.total_posts += 1

    def reset_batch(self):
        """Reset counter sau khi nghỉ."""
        self.posts_in_batch = 0


# ============================================================
# SHUFFLE GROUPS
# ============================================================

def shuffle_groups(group_urls: list) -> list:
    """Xáo trộn thứ tự nhóm."""
    shuffled = group_urls.copy()
    random.shuffle(shuffled)
    return shuffled
