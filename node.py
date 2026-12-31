"""Một node Chord: định tuyến bằng finger table, tự sửa vòng, lưu bảng tên -> địa chỉ.

ID của node = hash(tên) nên KHÔNG đổi khi địa chỉ đổi. Địa chỉ hiện tại được đăng ký vào chính
DHT dưới khóa hash("addr:" + tên) và được làm mới định kỳ.

Chạy riêng:  python node.py --name NodeA --port 5201
             python node.py --name NodeB --port 5202 --join 127.0.0.1:5201
"""
import argparse
import threading
import time

from ring import M, SPACE, between, closest_preceding, finger_start, hash_id, owns
from rpc import RpcError, RpcServer, Stub
from tracelog import log

SUCCESSORS = 3                              # độ dài successor list: chịu được 2 node liền kề cùng chết
COPIES = 2                                  # số bản sao thêm của mỗi record
RECORD_TTL = 30                             # record không được làm mới sẽ hết hạn


def address_of(ref):
    return f"{ref['host']}:{ref['port']}"


def record_key(name):
    return hash_id("addr:" + name)


class Node:
    def __init__(self, name, host="127.0.0.1", port=0, interval=0.3, verbose=True):
        self.server = RpcServer(host, port, self)
        self.name, self.id = name, hash_id(name)
        self.me = {"id": self.id, "name": name, "host": host, "port": self.server.port}
        self.interval, self.verbose = interval, verbose
        self.lock = threading.RLock()       # chỉ giữ khi đọc/ghi trạng thái, không giữ khi gọi RPC
        self.successors = [self.me]
        self.predecessor = None
        self.fingers = [self.me] * M
        self.records = {}                   # key -> record
        self.inbox = []
        self.stopped = threading.Event()

    def _log(self, text):
        if self.verbose:
            log(self.name, text)

    # ---------- vòng đời ----------
    def start(self, bootstrap=None):
        """bootstrap: (host, port) của một node bất kỳ đang ở trong vòng."""
        self.server.start()
        if bootstrap:
            # Hỏi ID + 1 thay vì ID: nếu vòng còn nhớ địa chỉ cũ của chính mình thì sẽ bỏ qua nó
            found = Stub(*bootstrap, timeout=5).find_successor((self.id + 1) % SPACE, 0)["node"]
            with self.lock:
                self.successors = [found]
        self._log(f"ID={self.id} tại {address_of(self.me)}"
                  + (f", vào vòng, successor = {self.successors[0]['name']}" if bootstrap else ", tạo vòng mới"))
        threading.Thread(target=self._maintain, daemon=True).start()

    def stop(self):
        """Dừng đột ngột, không báo cho ai."""
        if not self.stopped.is_set():
            self.stopped.set()
            self.server.stop()

    def _stub(self, ref):
        return self if ref["port"] == self.me["port"] and ref["host"] == self.me["host"] \
            else Stub(ref["host"], ref["port"])

    def _alive(self, ref):
        try:
            return self._stub(ref).ping() == ref["id"]
        except (OSError, RpcError, ValueError):
            return False

    # ---------- hàm RPC: định tuyến ----------
    def ping(self):
        return self.id

    def get_state(self):
        with self.lock:
            return {"me": self.me, "predecessor": self.predecessor, "successors": list(self.successors),
                    "fingers": list(self.fingers)}

    def route(self, key, avoid):
        """Một bước định tuyến. Trả {done, node}: done = node là chủ của key, ngược lại hãy hỏi node đó."""
        with self.lock:
            successors = [s for s in self.successors if address_of(s) not in avoid] or [self.me]
            known = {r["id"]: r for r in [*self.fingers, *successors] if address_of(r) not in avoid}
        if owns(key, self.id, successors[0]["id"]):
            return {"done": True, "node": successors[0]}
        best = closest_preceding(self.id, key, known)
        return {"done": best is None, "node": successors[0] if best is None else known[best]}

    def find_successor(self, key, hops):
        """Tra cứu ĐỆ QUY: node này tự hỏi tiếp node sau rồi trả kết quả cuối cùng."""
        if hops > 2 * M:
            raise RpcError("Quá nhiều chặng, vòng chưa ổn định")
        avoid = []
        for _ in range(M):
            step = self.route(key, avoid)
            ref = step["node"]
            try:
                if step["done"]:
                    if ref == self.me or self._alive(ref):
                        return {"node": ref, "path": [self.name]}
                else:
                    reply = Stub(ref["host"], ref["port"], timeout=5).find_successor(key, hops + 1)
                    return {"node": reply["node"], "path": [self.name, *reply["path"]]}
            except (OSError, RpcError, ValueError):
                pass
            avoid.append(address_of(ref))   # node chết: chọn đường khác
        raise RpcError("Không tìm được đường đi")

    # ---------- hàm RPC: giữ vòng ----------
    def notify(self, candidate):
        """candidate tin rằng nó đứng ngay trước mình."""
        with self.lock:
            old = self.predecessor
            if candidate["id"] != self.id and (
                    old is None or candidate["id"] == old["id"] or between(candidate["id"], old["id"], self.id)):
                self.predecessor = candidate
        return True

    def _stabilize(self):
        with self.lock:
            candidates = [*self.successors, *self.fingers]
        first = next((c for c in candidates if c == self.me or self._alive(c)), self.me)
        state = self._stub(first).get_state()
        closer = state["predecessor"]       # có node chen vào giữa mình và successor không?
        if closer and between(closer["id"], self.id, first["id"]) and self._alive(closer):
            first, state = closer, self._stub(closer).get_state()
        chain = [first] + [s for s in state["successors"] if s["id"] not in (self.id, first["id"])]
        with self.lock:
            if first["id"] != self.successors[0]["id"]:
                self._log(f"successor: {self.successors[0]['name']} -> {first['name']}")
            self.successors = chain[:SUCCESSORS]
        if first != self.me:
            self._stub(first).notify(self.me)
        with self.lock:
            previous = self.predecessor
        if previous and not self._alive(previous):
            with self.lock:
                if self.predecessor == previous:
                    self.predecessor = None

    def _fix_fingers(self):
        previous = None
        for i in range(M):
            start = finger_start(self.id, i)
            # Finger trước đã phủ luôn điểm này thì khỏi tra lại: còn khoảng log2(N) lần tra
            if previous is None or not owns(start, self.id, previous["id"]):
                previous = self.find_successor(start, 0)["node"]
            with self.lock:
                self.fingers[i] = previous

    def _maintain(self):
        rounds = 0
        version = time.time_ns()            # khởi động sau thì version lớn hơn, địa chỉ mới thắng
        while not self.stopped.wait(self.interval):
            try:
                self._stabilize()
                self._fix_fingers()
                if rounds % 5 == 0:
                    self._publish(version)
                rounds += 1
            except (OSError, RpcError, ValueError):
                pass                        # vòng đang đổi, lượt sau thử lại

    # ---------- hàm RPC: lưu trữ ----------
    def _publish(self, version):
        """Đăng ký tên -> địa chỉ. Làm lại định kỳ nên record tự chuyển sang chủ mới khi vòng đổi."""
        key = record_key(self.name)
        owner = self.find_successor(key, 0)["node"]
        self._stub(owner).put(key, {**self.me, "version": version}, COPIES)

    def put(self, key, record, copies):
        with self.lock:
            old = self.records.get(key)
            if old is None or record["version"] >= old["version"]:
                self.records[key] = {**record, "expires": time.time() + RECORD_TTL}
            targets = [s for s in self.successors if s != self.me][:copies]
        for ref in targets:
            try:
                self._stub(ref).put(key, record, 0)
            except (OSError, RpcError, ValueError):
                pass
        return True

    def get(self, key):
        with self.lock:
            record = self.records.get(key)
            return record if record and record["expires"] > time.time() else None

    # ---------- hàm RPC: nhắn tin ----------
    def deliver(self, to, sender, text):
        if to != self.name:                 # cổng cũ đã bị node khác dùng lại
            raise RpcError(f"Đây là {self.name}, không phải {to}")
        self.inbox.append((sender, text))
        self._log(f"Nhận tin từ {sender}: {text!r}")
        return f"{self.name} đã nhận tại {address_of(self.me)}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy một node Chord độc lập")
    parser.add_argument("--name", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--join", metavar="HOST:PORT", help="một node bất kỳ đang ở trong vòng")
    args = parser.parse_args()
    bootstrap = None
    if args.join:
        host, _, port = args.join.rpartition(":")
        bootstrap = (host, int(port))
    node = Node(args.name, port=args.port)
    try:
        node.start(bootstrap)
    except OSError as error:
        raise SystemExit(f"Không vào được vòng qua {args.join}: {error}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        node.stop()
