#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 代理节点:HTTP 服务(agent card / content / session / exchange)+ 消费端。
L1 握手(/session)、L2 直连数据面(/exchange 批量)、L0 发现(/card)、内容寻址(/content/<cid>)。"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

from . import core


class _Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        n = self.server.node
        if self.path in ("/card", "/.well-known/agent-card.json"):
            return self._send(200, n.card())
        if self.path == "/list":
            return self._send(200, {"cids": list(n.records.keys())})
        if self.path.startswith("/content/"):
            c = self.path.split("/content/", 1)[1]
            rec = n.records.get(c)
            return self._send(200, rec) if rec else self._send(404, {"error": "no cid"})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        n = self.server.node
        ln = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(ln) or b"{}")
        except Exception:
            body = {}
        if self.path == "/session":                      # L1 握手
            return self._send(200, n.new_session(body))
        if self.path == "/exchange":                     # L2 直连数据面(批量)
            if body.get("session") not in n.sessions:
                return self._send(401, {"error": "bad session"})
            cids = n.by_type.get(body.get("type"), [])
            envs = [core.make_envelope(n.identity, n.records[c]) for c in cids]
            return self._send(200, {"envelopes": envs})
        return self._send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


class AgentNode:
    """一个 agent:暴露 card/content/session/exchange,持有签名记录库。"""

    def __init__(self, name, capabilities=("data.exchange",),
                 schemas=(core.SCHEMA,), port=0, advisory=None):
        self.identity = core.gen_identity()
        self.name = name
        self.capabilities = list(capabilities)
        self.schemas = list(schemas)
        self.advisory = advisory
        self.records = {}        # cid -> record
        self.by_type = {}        # type -> [cid]
        self.sessions = set()
        self._srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
        self._srv.node = self
        self.port = self._srv.server_address[1]
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()

    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def card(self):
        return core.make_card(
            self.identity, self.name, self.capabilities,
            {"card": self.url() + "/card", "session": self.url() + "/session",
             "exchange": self.url() + "/exchange", "content": self.url() + "/content/"},
            self.schemas, advisory=self.advisory)

    def put(self, typ, payload):
        rec = core.make_record(typ, payload)
        c = core.cid(rec)
        self.records[c] = rec
        self.by_type.setdefault(typ, []).append(c)
        return c

    def new_session(self, body):
        tok = core.random_token()
        self.sessions.add(tok)
        return {"session": tok, "schema": core.SCHEMA,
                "codec": "json+ed25519", "transport": "http-keepalive"}

    def stop(self):
        self._srv.shutdown()


class Consumer:
    """消费端 agent:发现→握手→批量交换 / 或 naive 逐条(基线)。"""

    def __init__(self):
        self.identity = core.gen_identity()
        self.s = requests.Session()          # keep-alive 复用连接

    def card(self, base):
        return self.s.get(base + "/card", timeout=5).json()

    def handshake(self, base, want=core.SCHEMA):
        r = self.s.post(base + "/session",
                        json={"pub": self.identity["pub"], "want": want}, timeout=5)
        return r.json()

    def list_cids(self, base):
        return self.s.get(base + "/list", timeout=5).json()["cids"]

    def exchange_batch(self, base, session, typ):
        r = self.s.post(base + "/exchange",
                        json={"session": session, "type": typ}, timeout=20)
        return r.json()["envelopes"]

    def fetch_content(self, base, c):
        return self.s.get(base + f"/content/{c}", timeout=5).json()