"""Lớp RPC: client stub và server stub cùng sinh ra từ MỘT đặc tả giao diện (INTERFACE).

Client stub đóng gói (marshal) lời gọi thành khung tin, server stub mở gói, kiểm tra kiểu rồi
gọi hàm thật. Khung tin: 4 byte độ dài (big-endian, thứ tự byte mạng) + JSON UTF-8, nên không
phụ thuộc kiểu máy hay ngôn ngữ của hai đầu.
"""
import json
import os
import socket
import socketserver
import struct
import threading

# tên hàm -> danh sách (tham số, kiểu). Đóng vai trò của file IDL.
INTERFACE = {
    "ping": [],
    "get_state": [],
    "notify": [("candidate", dict)],
    "route": [("key", int), ("avoid", list)],
    "find_successor": [("key", int), ("hops", int)],
    "put": [("key", int), ("record", dict), ("copies", int)],
    "get": [("key", int)],
    "deliver": [("to", str), ("sender", str), ("text", str)],
}
MAX_FRAME = 1 << 20


class RpcError(Exception):
    """Server nhận được lời gọi nhưng từ chối hoặc gặp lỗi khi xử lý."""


def check_args(method, args):
    if method not in INTERFACE:
        raise RpcError(f"Không có hàm {method} trong INTERFACE")
    spec = INTERFACE[method]
    if len(args) != len(spec):
        raise RpcError(f"{method} cần {len(spec)} tham số, nhận {len(args)}")
    for value, (name, kind) in zip(args, spec):
        if type(value) is not kind:
            raise RpcError(f"{method}.{name} phải là {kind.__name__}, nhận {type(value).__name__}")


def marshal(message):
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    return struct.pack("!I", len(body)) + body


def unmarshal(stream):
    header = stream.read(4)
    if len(header) < 4:
        raise ConnectionError("Kết nối đóng giữa chừng")
    size = struct.unpack("!I", header)[0]
    if size > MAX_FRAME:
        raise ConnectionError("Khung tin quá lớn")
    body = stream.read(size)
    if len(body) < size:
        raise ConnectionError("Khung tin bị cắt")
    return json.loads(body)


class Stub:
    """Client stub: stub.route(5, []) trông như gọi hàm cục bộ nhưng chạy ở node khác."""

    def __init__(self, host, port, timeout=0.8, trace=None):
        self._address, self._timeout, self._trace = (host, port), timeout, trace

    def __getattr__(self, method):
        if method not in INTERFACE:
            raise AttributeError(method)

        def call(*args):
            check_args(method, args)
            frame = marshal({"method": method, "args": args})
            if self._trace:
                self._trace(f"RPC -> {self._address[1]} {method}{args} | marshal {len(frame)} byte")
            with socket.create_connection(self._address, timeout=self._timeout) as conn:
                conn.sendall(frame)
                with conn.makefile("rb") as stream:
                    reply = unmarshal(stream)
            if "error" in reply:
                raise RpcError(reply["error"])
            if self._trace:
                self._trace(f"RPC <- {self._address[1]} {method} = {reply['result']}")
            return reply["result"]
        return call


class RpcServer:
    """Server stub: mở gói, kiểm tra theo INTERFACE rồi gọi phương thức cùng tên của `target`."""

    def __init__(self, host, port, target):
        class Handler(socketserver.StreamRequestHandler):
            timeout = 5

            def handle(self):
                try:
                    request = unmarshal(self.rfile)
                    try:
                        check_args(request["method"], request["args"])
                        reply = {"result": getattr(target, request["method"])(*request["args"])}
                    except (RpcError, KeyError, TypeError) as error:
                        reply = {"error": str(error)}
                    self.wfile.write(marshal(reply))
                except (OSError, ValueError):
                    pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = os.name != "nt"
            request_queue_size = 64

        self.server = Server((host, port), Handler)
        self.port = self.server.server_address[1]

    def start(self):
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
