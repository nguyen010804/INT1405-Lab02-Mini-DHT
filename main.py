"""Demo Mini-DHT: 6 node Chord giao tiếp bằng RPC qua TCP, tra tên, nhắn tin, đổi địa chỉ, crash.

    python main.py                       chạy cả 6 phần
    python main.py --trace               in thêm từng lời gọi RPC ở phần 2
    python main.py --log logs/trace.txt  đồng thời ghi trace ra file
"""
import argparse
import json
import math
import random
import time
from pathlib import Path

import benchmark
import tracelog
from client import Client
from node import Node, address_of, record_key
from ring import SPACE, finger_start, successor
from tracelog import log, title


def verdict(ok, text):
    log("SYSTEM", f"KẾT QUẢ: {'PASS' if ok else 'FAIL'} - {text}")
    return bool(ok)


def wait_stable(nodes, timeout=20):
    """Chờ vòng đúng: successor, predecessor, finger table khớp với tính trực tiếp, record đã đăng ký."""
    ids = [n.id for n in nodes]
    ports = {n.id: n.me["port"] for n in nodes}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        good = True
        for n in nodes:
            state = n.get_state()
            refs = [state["successors"][0], *state["fingers"]]
            wanted = [successor((n.id + 1) % SPACE, ids)] + [successor(finger_start(n.id, i), ids) for i in range(len(state["fingers"]))]
            good &= [r["id"] for r in refs] == wanted and all(r["port"] == ports[r["id"]] for r in refs)
            good &= bool(state["predecessor"]) and state["predecessor"]["id"] in ports
            key = record_key(n.name)
            owner = next(x for x in nodes if x.id == successor(key, ids))
            good &= (owner.get(key) or {}).get("port") == n.me["port"]
        if good:
            return True
        time.sleep(0.1)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--log", help="ghi trace ra file")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if args.log:
        tracelog.open_file(args.log)
    config = json.loads((Path(__file__).parent / "config" / "cluster.json").read_text(encoding="utf-8"))
    host, results = config["host"], []

    title("PHẦN 1: 6 node lập thành vòng Chord")
    nodes = {}
    for item in config["nodes"]:
        node = Node(item["name"], host, item["port"], config["interval"])
        node.start((host, config["nodes"][0]["port"]) if nodes else None)
        nodes[item["name"]] = node
        time.sleep(0.1)
    ok = wait_stable(list(nodes.values()))
    entries = [(host, n["port"]) for n in config["nodes"]]
    client = Client(entries)
    log("CLIENT", "Vòng: " + " -> ".join(f"{r['name']}({r['id']})" for r in client.members()))
    log("NodeA", "Finger table (gộp các dòng cùng successor):")
    shown = None
    for i, ref in enumerate(nodes["NodeA"].get_state()["fingers"]):
        if ref["name"] != shown:
            log("NodeA", f"    i={i:<2} start={finger_start(nodes['NodeA'].id, i):<6} -> {ref['name']}({ref['id']})")
            shown = ref["name"]
    results.append(verdict(ok, "successor và finger table của cả 6 node đúng"))

    title("PHẦN 2: tra tên, lặp và đệ quy")
    tracer = Client(entries, trace=args.trace)
    for name in nodes:
        a, b = tracer.resolve(name), tracer.resolve(name, recursive=True)
        results.append(address_of(a) == address_of(b) == address_of(nodes[name].me))
    rng, wrong, hops, ids = random.Random(1), 0, [], [n.id for n in nodes.values()]
    for _ in range(100):
        key = rng.randrange(SPACE)
        for find in (client.find_iterative, client.find_recursive):
            owner, path = find(key)
            wrong += owner["id"] != successor(key, ids)
            hops.append(len(path) - 1)
    results.append(verdict(all(results) and not wrong,
                           f"200 lượt tra ngẫu nhiên đều đúng, trung bình {sum(hops) / len(hops):.2f} chặng, nhiều nhất {max(hops)}"))

    title("PHẦN 3: nhắn tin qua tên")
    sender = Client(entries, name="Nguyên")
    results.append(verdict(sender.send("NodeC", "Xin chào NodeC"), "tin tới đúng node, client chỉ biết tên"))

    title("PHẦN 4: NodeC đổi địa chỉ")
    old = nodes["NodeC"]
    old.stop()
    log("SYSTEM", f"NodeC rời {address_of(old.me)}, quay lại ở cổng 5213 với cùng ID={old.id}")
    nodes["NodeC"] = Node("NodeC", host, 5213, config["interval"])
    nodes["NodeC"].start((host, nodes["NodeA"].me["port"]))
    ok = sender.send("NodeC", "Bạn chuyển nhà rồi à?")
    results.append(verdict(ok and nodes["NodeC"].inbox, "client tự tìm được địa chỉ mới"))
    results.append(verdict(wait_stable(list(nodes.values())), "vòng đã cập nhật địa chỉ mới của NodeC"))

    title("PHẦN 5: node đang giữ record bị crash")
    target = next(n for n in nodes if n not in ("NodeA",) and client.find_iterative(record_key(n))[0]["name"] not in (n, "NodeA"))
    owner = client.find_iterative(record_key(target))[0]["name"]
    nodes.pop(owner).stop()
    log("SYSTEM", f"{owner} (đang giữ record của {target}) crash")
    ok = Client(entries, name="Nguyên").send(target, "Vẫn tìm thấy bạn")
    results.append(verdict(ok, f"tra được {target} nhờ bản sao ở node kế tiếp"))
    results.append(verdict(wait_stable(list(nodes.values())), f"vòng tự sửa, còn {len(nodes)} node"))

    title("PHẦN 6: số chặng tăng theo O(log N)")
    rows = benchmark.show()
    results.append(verdict(all(h <= math.log2(n) for n, h, _ in rows), "số chặng trung bình không vượt log2(N)"))

    for node in nodes.values():
        node.stop()
    title(f"TỔNG KẾT: {'TẤT CẢ ĐẠT' if all(results) else 'CÓ MỤC KHÔNG ĐẠT'}")
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
