"""Chạy:  python -m unittest discover -s tests -v"""
import io
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from client import Client, LookupFailed
from main import wait_stable
from node import Node, record_key
from ring import SPACE, between, closest_preceding, owns, successor
from rpc import RpcError, Stub, marshal, unmarshal


class RingTest(unittest.TestCase):
    def test_intervals_wrap_around(self):
        self.assertTrue(between(5, 1, 9))
        self.assertTrue(between(2, SPACE - 3, 9))       # khoảng vắt qua 0
        self.assertFalse(between(9, 1, 9))
        self.assertTrue(owns(9, 1, 9))
        self.assertFalse(owns(1, 1, 9))
        self.assertTrue(owns(7, 3, 3))                  # vòng chỉ có một node

    def test_successor_and_preceding(self):
        self.assertEqual(successor(10, [4, 12, 20]), 12)
        self.assertEqual(successor(21, [4, 12, 20]), 4)
        self.assertEqual(closest_preceding(4, 20, [5, 12, 20, 28]), 12)


class MarshalTest(unittest.TestCase):
    def test_roundtrip_and_bad_frames(self):
        message = {"method": "deliver", "args": ["NodeC", "a", "Tiếng Việt"]}
        frame = marshal(message)
        self.assertEqual(unmarshal(io.BytesIO(frame)), message)
        for bad in (b"", frame[:3], frame[:-1], b"\xff\xff\xff\xff"):
            with self.assertRaises(ConnectionError):
                unmarshal(io.BytesIO(bad))


class ClusterTest(unittest.TestCase):
    def setUp(self):
        self.nodes = {}
        for i in range(5):
            self.add(f"N{i}")
        self.assertTrue(wait_stable(list(self.nodes.values())))

    def tearDown(self):
        for node in self.nodes.values():
            node.stop()

    def add(self, name):
        entry = next(iter(self.nodes.values()), None)
        node = Node(name, interval=0.05, verbose=False)
        node.start((entry.me["host"], entry.me["port"]) if entry else None)
        self.nodes[name] = node

    def client(self):
        return Client([(n.me["host"], n.me["port"]) for n in self.nodes.values()], verbose=False)

    def test_lookups_match_direct_computation(self):
        client, rng, ids = self.client(), random.Random(7), [n.id for n in self.nodes.values()]
        for _ in range(40):
            key = rng.randrange(SPACE)
            self.assertEqual(client.find_iterative(key)[0]["id"], successor(key, ids))
            self.assertEqual(client.find_recursive(key)[0]["id"], successor(key, ids))

    def test_address_change(self):
        client = self.client()
        self.assertTrue(client.send("N3", "một"))
        self.nodes.pop("N3").stop()
        self.add("N3")
        self.assertTrue(client.send("N3", "hai", wait=0.1))
        self.assertEqual(self.nodes["N3"].inbox, [("client", "hai")])

    def test_record_survives_owner_crash(self):
        client = self.client()
        owner = client.find_iterative(record_key("N1"))[0]["name"]
        if owner == "N1":
            self.skipTest("N1 tự giữ record của mình")
        self.nodes.pop(owner).stop()
        self.assertEqual(self.client().resolve("N1")["port"], self.nodes["N1"].me["port"])
        self.assertTrue(wait_stable(list(self.nodes.values())))

    def test_server_stub_checks_types(self):
        me = self.nodes["N0"].me
        with self.assertRaises(RpcError):
            Stub(me["host"], me["port"]).route("không phải số", [])
        with self.assertRaises(AttributeError):
            Stub(me["host"], me["port"]).delete_everything
        with self.assertRaises(RpcError):               # nhầm node thì không nhận tin
            Stub(me["host"], me["port"]).deliver("N4", "x", "y")

    def test_unknown_name(self):
        with self.assertRaises(LookupFailed):
            self.client().resolve("KhongCo")


if __name__ == "__main__":
    unittest.main()
