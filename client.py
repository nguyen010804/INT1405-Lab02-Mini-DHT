"""Client: tra tên bằng Chord rồi nhắn tin. Tự tìm lại khi địa chỉ node thay đổi.

    python client.py list
    python client.py lookup NodeC                 tra lặp (iterative)
    python client.py lookup NodeC --recursive     tra đệ quy
    python client.py send NodeC "Xin chào" --trace
"""
import argparse
import time

from node import address_of, record_key
from rpc import RpcError, Stub
from tracelog import log

ERRORS = (OSError, RpcError, ValueError)


class LookupFailed(Exception):
    pass


class Client:
    def __init__(self, bootstraps, name="client", trace=False, verbose=True):
        self.bootstraps = list(bootstraps)  # nhiều điểm vào để không phụ thuộc một node
        self.name = name
        self.cache = {}                     # tên -> địa chỉ lần trước
        self.trace = (lambda text: log("RPC", text)) if trace else None
        self.verbose = verbose

    def _log(self, text):
        if self.verbose:
            log("CLIENT", text)

    def _stub(self, ref, timeout=0.8):
        return Stub(ref["host"], ref["port"], timeout, self.trace)

    def _entry(self):
        for host, port in self.bootstraps:
            try:
                return Stub(host, port).get_state()["me"]
            except ERRORS:
                self._log(f"Điểm vào {host}:{port} không trả lời, thử điểm khác")
        raise LookupFailed("Không có node nào trả lời")

    def find_iterative(self, key):
        """Tra LẶP: client tự hỏi từng node, mỗi node chỉ trả về node kế tiếp."""
        current, path, avoid, back = self._entry(), [], [], []
        for _ in range(64):
            try:
                step = self._stub(current).route(key, avoid)
            except ERRORS:                  # node chết: quay lại node trước và xin đường khác
                avoid.append(address_of(current))
                if not back:
                    raise LookupFailed("Điểm vào không trả lời") from None
                current = back.pop()
                path.pop()
                continue
            if not path or path[-1] != current["name"]:
                path.append(current["name"])
            if step["done"]:
                try:
                    self._stub(step["node"]).ping()
                    return step["node"], path
                except ERRORS:
                    avoid.append(address_of(step["node"]))
                    continue
            back.append(current)
            current = step["node"]
            path.append(current["name"])
        raise LookupFailed("Quá nhiều chặng, vòng chưa ổn định")

    def find_recursive(self, key):
        try:
            reply = self._stub(self._entry(), timeout=5).find_successor(key, 0)
            return reply["node"], reply["path"]
        except ERRORS as error:
            raise LookupFailed(str(error)) from None

    def resolve(self, name, recursive=False):
        """Tên -> khóa -> node giữ record -> địa chỉ hiện tại."""
        key = record_key(name)
        owner, path = (self.find_recursive if recursive else self.find_iterative)(key)
        state = self._stub(owner).get_state()
        found = []
        for ref in [owner, *state["successors"]]:   # chủ mới có thể chưa kịp nhận record, hỏi cả bản sao
            try:
                record = self._stub(ref).get(key)
                if record:
                    found.append(record)
            except ERRORS:
                continue
        if not found:
            raise LookupFailed(f"Không tìm thấy {name}")
        record = max(found, key=lambda r: r["version"])
        self._log(f"Tra {'đệ quy' if recursive else 'lặp'} {name}: key={key} | đường đi "
                  f"{' -> '.join(path)} | record ở {owner['name']} | địa chỉ {address_of(record)}")
        self.cache[name] = record
        return record

    def send(self, name, text, attempts=20, wait=0.4):
        for i in range(attempts):
            try:
                record = self.cache.get(name) or self.resolve(name)
            except (LookupFailed, *ERRORS) as error:
                self._log(f"Chưa tra được {name} ({error}), thử lại")
                time.sleep(wait)
                continue
            try:
                ack = self._stub(record).deliver(name, self.name, text)
                self._log(f"Gửi {text!r} -> {ack}")
                return True
            except ERRORS:
                if i < 2:
                    self._log(f"{address_of(record)} không còn là {name}. Bỏ địa chỉ đã nhớ, tra lại DHT")
                self.cache.pop(name, None)
                time.sleep(wait if i else 0)
        self._log(f"Không gửi được cho {name}")
        return False

    def members(self):
        """Đi một vòng theo successor để liệt kê các node."""
        first = current = self._entry()
        nodes = []
        while current["id"] not in {n["id"] for n in nodes}:
            nodes.append(current)
            state = self._stub(current).get_state()
            for ref in state["successors"]:
                try:
                    self._stub(ref).ping()
                    current = ref
                    break
                except ERRORS:
                    continue
            if current["id"] == first["id"]:
                break
        return nodes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["list", "lookup", "send"])
    parser.add_argument("name", nargs="?")
    parser.add_argument("text", nargs="?")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--trace", action="store_true", help="in từng lời gọi RPC")
    parser.add_argument("--via", default="127.0.0.1:5201,127.0.0.1:5202,127.0.0.1:5203", help="các điểm vào vòng")
    args = parser.parse_args()
    if args.action != "list" and not args.name or args.action == "send" and args.text is None:
        parser.error("thiếu tên node hoặc nội dung")
    entries = [(h, int(p)) for h, _, p in (item.rpartition(":") for item in args.via.split(","))]
    client = Client(entries, trace=args.trace)
    try:
        if args.action == "list":
            for ref in client.members():
                log("CLIENT", f"{ref['name']}: ID={ref['id']}, địa chỉ {address_of(ref)}")
        elif args.action == "lookup":
            client.resolve(args.name, args.recursive)
        elif not client.send(args.name, args.text):
            raise SystemExit(1)
    except (LookupFailed, *ERRORS) as error:
        log("CLIENT", f"LỖI: {error}")
        raise SystemExit(1)
