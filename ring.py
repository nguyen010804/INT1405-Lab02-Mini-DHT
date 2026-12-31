"""Toán trên vòng Chord. Không có mạng, nên dùng chung được cho node thật, test và benchmark."""
import hashlib

M = 16                                      # không gian ID: 0 .. 2^16 - 1
SPACE = 1 << M


def hash_id(text):
    return int.from_bytes(hashlib.sha1(text.encode("utf-8")).digest(), "big") % SPACE


def distance(a, b):
    """Đi từ a tới b theo chiều kim đồng hồ."""
    return (b - a) % SPACE


def between(x, a, b):
    """x nằm trong khoảng mở (a, b) trên vòng. Khi a == b, khoảng là cả vòng trừ a."""
    return x != a and (a == b or 0 < distance(a, x) < distance(a, b))


def owns(key, a, b):
    """key thuộc (a, b], tức là b là successor của key khi a đứng ngay trước b."""
    return key == b or between(key, a, b)


def finger_start(node_id, i):
    return (node_id + (1 << i)) % SPACE


def closest_preceding(my_id, key, candidates):
    """ID xa nhất mà vẫn đứng trước key. Mỗi bước rút ngắn ít nhất một nửa quãng đường còn lại."""
    ahead = [c for c in candidates if between(c, my_id, key)]
    return max(ahead, key=lambda c: distance(my_id, c)) if ahead else None


def successor(key, ids):
    """Tính trực tiếp khi biết toàn bộ vòng. Chỉ dùng để đối chiếu kết quả."""
    return min(ids, key=lambda i: distance(key, i))
