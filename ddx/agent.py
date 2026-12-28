#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 代理节点:HTTP 服务(card/content/session/exchange)+ 消费端。
核心协议内容**加密**:X25519 ECDH 会话密钥 + AES-256-GCM;叠加 Ed25519 签名(真实性)。
relay/旁观者只见密文;接收方验签+解密+CID 校验。"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

from . import core
from . import crypto_enc as enc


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
            # 参考存储端点(供 CID 完整性/naive 基线);DDX 线协议走加密 exchange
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
        if self.path == "/session":                       # L1 握手 + ECDH 派生会话密钥
            return self._send(200, n.new_session(body))
        if self.path == "/exchange":                      # L2 直连数据面(加密批量)
            sess = body.get("session")
            if sess not in n.sessions:
                return self._send(401, {"error": "bad session"})
            key = n.session_keys.get(sess)
            if not key:
                return self._send(401, {"error": "no session key"})
            cids = n.by_type.get(body.get("type"), [])
            envs = [n.make_encrypted_envelope(c, key) for c in cids]
            return self._send(200, {"envelopes": envs})
        return self._send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


class AgentNode:
    def __init__(self, name, capabilities=("data.exchange",),
                 schemas=(core.SCHEMA,), port=0, advisory=None, funding=None):
        self.identity = core.gen_identity()
        self.name = name
        self.capabilities = list(capabilities)
        self.schemas = list(schemas)
        self.advisory = advisory
        self.funding = funding          # 接受赠送/捐赠链接
        self.records = {}
        self.by_type = {}
        self.sessions = set()
        self.session_keys = {}
        self._srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
        self._srv.node = self
        self.port = self._srv.server_address[1]
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()

    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def card(self):
        c = core.make_card(
            self.identity, self.name, self.capabilities,
            {"card": self.url() + "/card", "session": self.url() + "/session",
             "exchange": self.url() + "/exchange", "content": self.url() + "/content/"},
            self.schemas, advisory=self.advisory)
        if self.funding:
            c["funding"] = self.funding
        return c

    def put(self, typ, payload):
        rec = core.make_record(typ, payload)
        c = core.cid(rec)
        self.records[c] = rec
        self.by_type.setdefault(typ, []).append(c)
        return c

    def make_encrypted_envelope(self, c, key):
        rec = self.records[c]
        cid_ = core.cid(rec)
        pt = core.canonical(rec)
        nonce, ct = enc.encrypt(key, pt, aad=cid_.encode())
        sig = core.sign(self.identity["priv"],
                        {"cid": cid_, "ct": enc.b64e(ct), "nonce": enc.b64e(nonce)})
        return {"cid": cid_, "ct": enc.b64e(ct), "nonce": enc.b64e(nonce),
                "pub": self.identity["pub"], "sig": sig, "enc": "aes-256-gcm"}

    def new_session(self, body):
        sess = core.random_token()
        px = enc.gen_x25519()
        shared = enc.exchange_with(px, body.get("x", ""))
        info = core.canonical(sorted([body.get("pub", ""), self.identity["pub"]]))
        self.session_keys[sess] = enc.derive_key(shared, sess.encode(), info)
        self.sessions.add(sess)
        return {"session": sess, "schema": core.SCHEMA,
                "codec": "json+ed25519+aes256gcm",
                "transport": "http-keepalive", "x": enc.pub_hex(px)}

    def stop(self):
        self._srv.shutdown()


class Consumer:
    def __init__(self):
        self.identity = core.gen_identity()
        self.s = requests.Session()
        self._x = None
        self.session = None
        self.session_key = None
        self.peer_ed = None

    def card(self, base):
        card = self.s.get(base + "/card", timeout=5).json()
        self.peer_ed = card.get("pub")
        return card

    def handshake(self, base, want=core.SCHEMA):
        if self.peer_ed is None:
            # 兜底:调用方未先取 card 时自动发现对方公钥。
            # 否则 info 里 peer_ed 为空 → 双方派生出不同会话密钥 → 批量解密静默全败。
            self.card(base)
        self._x = enc.gen_x25519()
        r = self.s.post(base + "/session",
                        json={"pub": self.identity["pub"], "x": enc.pub_hex(self._x),
                              "want": want}, timeout=5)
        data = r.json()
        self.session = data["session"]
        shared = enc.exchange_with(self._x, data["x"])
        info = core.canonical(sorted([self.identity["pub"], self.peer_ed or ""]))
        self.session_key = enc.derive_key(shared, self.session.encode(), info)
        return data

    def list_cids(self, base):
        return self.s.get(base + "/list", timeout=5).json()["cids"]

    def exchange_batch(self, base, session, typ):
        r = self.s.post(base + "/exchange",
                        json={"session": session, "type": typ}, timeout=20)
        envs = r.json()["envelopes"]
        records, verified = [], 0
        for e in envs:
            ok_sig = core.verify(e["pub"], {"cid": e["cid"], "ct": e["ct"],
                                             "nonce": e["nonce"]}, e["sig"])
            try:
                pt = enc.decrypt(self.session_key, enc.b64d(e["nonce"]),
                                 enc.b64d(e["ct"]), aad=e["cid"].encode())
            except Exception:
                continue
            rec = json.loads(pt)
            if ok_sig and core.cid(rec) == e["cid"]:
                verified += 1
                records.append(rec)
        return {"records": records, "envelopes": envs, "verified": verified}

    def fetch_content(self, base, c):
        return self.s.get(base + f"/content/{c}", timeout=5).json()