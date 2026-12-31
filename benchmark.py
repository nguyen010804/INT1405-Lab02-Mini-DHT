"""Đo số chặng tra cứu theo số node N, so với đi tuần tự từng successor.

Dùng đúng hàm định tuyến của node thật (ring.closest_preceding) trên vòng dựng sẵn trong bộ nhớ.
"""
import bisect
import math
import random

from ring import M, SPACE, closest_preceding, distance, finger_start, owns
from tracelog import log


def measure(n, lookups=400, seed=1405):
    rng = random.Random(seed)
    ids = sorted(rng.sample(range(SPACE), n))

    def after(key):
        return ids[bisect.bisect_left(ids, key) % n]
    fingers = {i: {after(finger_start(i, k)) for k in range(M)} for i in ids}
    hops = linear = 0
    for _ in range(lookups):
        node, key = rng.choice(ids), rng.randrange(SPACE)
        linear += sum(distance(node, i) < distance(node, key) for i in ids if i != node)
        while not owns(key, node, after((node + 1) % SPACE)):
            node = closest_preceding(node, key, fingers[node])
            hops += 1
    return hops / lookups, linear / lookups


def show():
    log("BENCH", f"{'N':>6}{'log2(N)':>9}{'Finger table':>14}{'Tuần tự':>10}")
    rows = []
    for n in (8, 32, 128, 512, 2048):
        hops, linear = measure(n)
        rows.append((n, hops, linear))
        log("BENCH", f"{n:>6}{math.log2(n):>9.0f}{hops:>14.2f}{linear:>10.1f}")
    return rows


if __name__ == "__main__":
    show()
