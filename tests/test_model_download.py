"""Exercise Ollama pull framing and cancellation on paired sockets, without a daemon."""
from contextlib import ExitStack
import http.client
import json
import socket
from threading import Thread
import time
import unittest
from unittest.mock import patch

from skyfall import model_download as download
from skyfall.model_download import pull_model
from skyfall.ollama import ModelStop, Ollama, ProbeError


SUCCESS = b'{"status":"success"}\n'
TAG = "qwen3.5:2b"


class PullTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.client = Ollama(dict(url="http://localhost:11666", pull_timeout_s=2))
        self.calls, self.progress, self.pending = [], [], []

        def connect(conn):
            self.calls.append((conn.host, conn.port))
            conn.sock = self.pending.pop(0)
            conn.sock.settimeout(conn.timeout)

        self.stack.enter_context(patch.object(http.client.HTTPConnection, "connect", connect))

    def pair(self, reply=b""):
        local, remote = socket.socketpair()
        self.stack.enter_context(local)
        self.stack.enter_context(remote)
        self.pending.append(local)
        remote.settimeout(1)
        if reply:
            remote.sendall(reply)
            remote.shutdown(socket.SHUT_WR)
        return local, remote

    def reply(self, body):
        return self.pair(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    def record(self, completed, total):
        self.progress.append((completed, total))

    def fail(self, tag=TAG, reason="pull_failed", progress=None):
        with self.assertRaises(ProbeError) as caught:
            pull_model(self.client, tag, progress or self.record)
        self.assertEqual(caught.exception.args, (reason,))

    def test_compact_only_literal_loopback_one_post(self):
        for tag in ("qwen3.5:4b", "qwen3.5:2b", "qwen3-vl:4b", "gemma4:e4b"):
            local, peer = self.reply(SUCCESS)
            with ModelStop():
                self.assertIsNone(pull_model(self.client, tag, self.record))
            self.assertEqual(local.fileno(), -1)
            with peer.makefile("rb") as data:
                self.assertEqual(data.readline(), b"POST /api/pull HTTP/1.1\r\n")
                headers = http.client.parse_headers(data)
                self.assertEqual(headers["Host"], "127.0.0.1:11666")
                self.assertEqual(headers["Connection"], "close")
                self.assertEqual(headers["Content-Type"], "application/json")
                body = data.read(int(headers["Content-Length"]))
                self.assertEqual(json.loads(body), {"model": tag, "stream": True})
                self.assertEqual(data.read(), b"")
        self.assertEqual(self.calls, [("127.0.0.1", 11666)] * 4)
        self.assertFalse(self.progress)

    def test_bad_tag_address_port_or_timeout_never_connect(self):
        for tag in (None, [], "qwen3.5:27b", "qwen3.5:2b\n", "qwen3.5:2b-cloud",
                    "fixture:2b", "example.org/qwen3.5:2b"):
            self.fail(tag)
        for url in ("https://127.0.0.1:11666", "http://localhost:11434", "http://example.org:11666"):
            with patch.dict(self.client.settings, url=url):
                self.fail()
        for port in (-1, True, 65536):
            with patch.object(self.client, "port", port):
                self.fail()
        for seconds in (0, True, 7201, float("nan"), float("inf")):
            with patch.dict(self.client.settings, pull_timeout_s=seconds):
                self.fail()
        self.assertEqual(self.calls, [])

    def test_chunked_split_records_throttle_and_flush(self):
        pieces = (b'{"status":"pulling manifest"}\n{"status":"pulling',
                  b' private","digest":"secret","total":100}\n',
                  b'{"status":"pulling private","total":100,"completed":33}\n',
                  b'{"status":"pulling private","total":100,"completed":100}\n',
                  b'{"status":"other layer","total":8,"completed":8}\n' + SUCCESS)
        body = b"".join(b"%X\r\n" % len(chunk) + chunk + b"\r\n" for chunk in pieces)
        self.pair(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + body + b"0\r\n\r\n")
        with patch.object(download, "_INTERVAL", 10):
            pull_model(self.client, TAG, self.record)
        self.assertEqual(self.progress, [(0, 100), (8, 8)])

    def test_reports_before_terminal_chunk_without_waiting_for_eof(self):
        local, peer = self.pair()
        line = b'{"status":"pulling","total":100,"completed":12}\n'
        peer.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                     + b"%X\r\n" % len(line) + line + b"\r\n")

        def finish(completed, total):
            self.record(completed, total)
            peer.sendall(b"%X\r\n" % len(SUCCESS) + SUCCESS + b"\r\n0\r\n\r\n")

        pull_model(self.client, TAG, finish)
        self.assertEqual(self.progress, [(12, 100)])
        self.assertEqual(local.fileno(), -1)

    def test_only_integer_layer_counts(self):
        for fragment in (b'"total":0', b'"total":true', b'"completed":1', b'"total":1.5',
                         b'"total":3,"completed":false', b'"total":2,"completed":-1',
                         b'"total":3,"completed":4', b'"total":6,"completed":"private"',
                         b'"total":9223372036854775808', b'"total":1,"total":2'):
            self.reply(b'{"status":"pulling",' + fragment + b'}\n' + SUCCESS)
            self.fail()
        self.assertEqual(self.progress, [])

    def test_malformed_or_unfinished_replies_are_redacted(self):
        for body in (b"", b"[]\n", b"{}\n", b"\xff", b'{"status":"pulling"}\n',
                     b'{"status":"success","error":"private"}\n', b'{"status":"success","invalid":NaN}\n',
                     b'{"status":"private","status":"success"}\n',
                     SUCCESS + b'{"error":"private"}\n', SUCCESS + SUCCESS):
            self.reply(body)
            self.fail()
        self.assertFalse(self.progress)

    def test_bad_framing_and_redirect_do_not_retry(self):
        for header in (b"307 Temporary Redirect\r\nLocation: https://example.org/private",
                       b"500 Private", b"200 OK\r\nContent-Length: 99",
                       b"200 OK\r\nContent-Length: 21\r\nContent-Length: 21",
                       b"200 OK\r\nTransfer-Encoding: chunked\r\nContent-Length: 21",
                       b"200 OK\r\nContent-Encoding: gzip", b"200 OK\r\nTransfer-Encoding: chunked"):
            before = len(self.calls)
            self.pair(b"HTTP/1.1 " + header + b"\r\n\r\n" + SUCCESS)
            self.fail()
            self.assertEqual(len(self.calls), before + 1)

    def test_independent_size_and_count_limits(self):
        body = b'{"status":"manifest"}\n' + SUCCESS
        for key, limit in (("_MAX_LINE", 12), ("_MAX_LINES", 1), ("_MAX_BODY", len(body)-1), ("_MAX_WIRE", 30)):
            with self.subTest(key=key), patch.object(download, key, limit):
                self.pair(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n" + body)
                self.fail()

    def test_cancel_before_connect_and_in_callback(self):
        with ModelStop() as stop:
            stop.stop()
            self.fail(reason="control_cancelled")
        self.assertFalse(self.calls)
        with ModelStop() as stop:
            local, _ = self.reply(b'{"status":"download","total":3}\n' + SUCCESS)
            self.fail(reason="control_cancelled", progress=lambda *_: stop.stop())
            self.assertEqual(local.fileno(), -1)

    def test_cancel_stalled_headers_or_partial_line_closes_socket(self):
        for data in (b"", b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n{"status":"pulling',
                     b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5a\r\n{"):
            local, remote = self.pair()
            with ModelStop() as stop:
                def cancel():
                    remote.recv(4096)
                    remote.sendall(data)
                    time.sleep(.03)
                    stop.stop()

                worker = Thread(target=cancel)
                worker.start()
                start = time.monotonic()
                try:
                    self.fail(reason="control_cancelled")
                finally:
                    worker.join(1)
                self.assertFalse(worker.is_alive())
                self.assertLess(time.monotonic() - start, 1)
                self.assertEqual(local.fileno(), -1)

    def test_deadline_covers_whole_response_and_progress(self):
        with patch.dict(self.client.settings, pull_timeout_s=.05):
            local, _ = self.pair()
            self.fail()
            self.assertEqual(local.fileno(), -1)
            local, _ = self.reply(b'{"status":"download","total":3}\n' + SUCCESS)
            self.fail(progress=lambda *_: time.sleep(.07))
            self.assertEqual(local.fileno(), -1)
