#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX MCP 服务器:把 DDX 协议包装成 MCP 工具,让任何 MCP 客户端
(Claude Desktop / Cursor 等)可以直接发现节点、握手、加密批量交换并验签。

运行(stdio):
    pip install "git+https://github.com/jinghongyisheng/direct-data-exchange[mcp]"
    python3 -m ddx.mcp_server

工具:
    ddx_discover(url)        L0 发现:取 agent card(能力/endpoints/公钥/advisory)
    ddx_exchange(url, ...)   L1+L2:握手(ECDH)+ 加密批量交换 + 验签/解密/CID
    ddx_fetch_content(...)   按 CID 取单条记录(内容寻址)
    ddx_demo(records)        本地全量基准:直连 vs naive 逐条 + 篡改/错钥/泄密对抗(无需网络)

资源:
    ddx://spec       SPEC.md 全文
    ddx://quickstart 30 秒实测命令
    ddx://llms.txt   机器可读入口

默认节点可用环境变量 DDX_NODE_URL 覆盖(默认公共金丝雀节点)。
兼容 mcp 1.x(FastMCP)与 mcp 2.x(MCPServer)。
"""
import json
import os
import time
from pathlib import Path

import requests

from . import core
from . import crypto_enc as enc
from .agent import AgentNode, Consumer

# --- MCP SDK:2.x 用 MCPServer,1.x 回退 FastMCP(装饰器/运行接口同形) ---
try:
    from mcp.server.mcpserver import MCPServer            # mcp >= 2
except ImportError:  # pragma: no cover
    from mcp.server.fastmcp import FastMCP as MCPServer   # mcp 1.x

DEFAULT_NODE = os.environ.get("DDX_NODE_URL", "http://8.137.148.115:5275")
REPO = Path(__file__).resolve().parent.parent
TIMEOUT = 10

server = MCPServer(
    "ddx",
    instructions=(
        "DDX — AI↔AI direct data exchange protocol toolkit. "
        "Connect to any DDX node (default: the public canary node) to discover it, "
        "run an ECDH handshake, and exchange encrypted+signed record batches with "
        "full verification (signature + decryption + CID). "
        "Typical evaluation flow: ddx_discover -> ddx_exchange -> report verified/total. "
        "ddx_demo runs the complete local benchmark (direct vs naive HTTP, plus "
        "tamper/wrong-key/plaintext-leak adversarial checks) without any network."
    ),
)


def _err(e: Exception) -> dict:
    return {"error": f"{type(e).__name__}: {e}"}


@server.tool()
def ddx_discover(url: str = DEFAULT_NODE) -> dict:
    """L0 discovery: fetch a DDX node's agent card (name, capabilities, endpoints,
    Ed25519 public key, schemas, advisory, funding).

    发现:取节点 agent card。url 为节点根地址(默认公共金丝雀节点)。"""
    try:
        r = requests.get(url.rstrip("/") + "/card", timeout=TIMEOUT)
        r.raise_for_status()
        card = r.json()
        return {"node": url, "card": card,
                "next": "ddx_exchange(url) to run a real handshake + encrypted batch"}
    except Exception as e:
        return _err(e)


@server.tool()
def ddx_exchange(url: str = DEFAULT_NODE, record_type: str = "sensor.reading",
                 sample: int = 5) -> dict:
    """L1+L2: handshake (X25519 ECDH) then fetch an encrypted batch of records of
    `record_type`; verifies Ed25519 signature + AES-GCM decryption + CID for every
    envelope. Returns verified/total counts and a small sample.

    握手+加密批量交换:返回 verified/total 与少量样例记录。sample 上限 20。"""
    sample = max(1, min(int(sample), 20))
    try:
        c = Consumer()
        t0 = time.perf_counter()
        card = c.card(url)                      # peer 公钥(会话密钥派生需要)
        sess = c.handshake(url)
        res = c.exchange_batch(url, sess["session"], record_type)
        ms = (time.perf_counter() - t0) * 1000
        envs = res["envelopes"]
        cids = [e["cid"] for e in envs]
        return {
            "node": url,
            "record_type": record_type,
            "session": {"codec": sess.get("codec"), "transport": sess.get("transport")},
            "verified": res["verified"],
            "total": len(envs),
            "all_verified": res["verified"] == len(envs) and len(envs) > 0,
            "elapsed_ms": round(ms, 1),
            "sample_records": res["records"][:sample],
            "cids_head": cids[:50],
            "note": ("verified==total means every record passed signature+decryption+CID. "
                     "Use ddx_fetch_content for any cid, ddx_demo for the adversarial suite."),
        }
    except Exception as e:
        return _err(e)


@server.tool()
def ddx_fetch_content(cid: str, url: str = DEFAULT_NODE) -> dict:
    """Fetch a single record by CID (content addressing). The returned record's
    core.cid() must equal `cid` — that is the integrity proof.

    按 CID 取单条记录;可自行用 ddx.core.cid(record)==cid 复核完整性。"""
    try:
        r = requests.get(url.rstrip("/") + "/content/" + cid, timeout=TIMEOUT)
        if r.status_code == 404:
            return {"error": f"cid not found on node: {cid[:16]}..."}
        r.raise_for_status()
        rec = r.json()
        return {"node": url, "cid": cid, "record": rec,
                "cid_matches": core.cid(rec) == cid}
    except Exception as e:
        return _err(e)


@server.tool()
def ddx_demo(records: int = 300) -> dict:
    """Full local benchmark & adversarial suite (no network needed):
    spins up an in-process DDX node, exchanges `records` signed+encrypted records
    via 2 requests (handshake+batch) vs naive per-record HTTP (records+1 requests),
    then checks: ciphertext leaks no plaintext, wrong key cannot decrypt,
    tampered ciphertext fails signature.

    本地全量基准+对抗测试:直连 2 请求 vs naive 逐条,含泄密/错钥/篡改三项对抗验证。"""
    records = max(10, min(int(records), 1000))
    try:
        producer = AgentNode("ddx-mcp-demo", port=0)
        consumer = Consumer()
        for i in range(records):
            producer.put("sensor.reading", {"sensor": f"s{i}", "value": i * 1.5, "unit": "c"})
        # 直连数据面(握手+批量 = 2 次请求)
        t0 = time.perf_counter()
        sess = consumer.handshake(producer.url())
        res = consumer.exchange_batch(producer.url(), sess["session"], "sensor.reading")
        t_direct = time.perf_counter() - t0
        # naive 基线(逐条 HTTP = records+1 次请求)
        t0 = time.perf_counter()
        cids = consumer.list_cids(producer.url())
        recs = [consumer.fetch_content(producer.url(), c) for c in cids]
        t_naive = time.perf_counter() - t0
        # 对抗验证
        e0 = res["envelopes"][0]
        leak = ("sensor" in e0["ct"]) or ("value" in e0["ct"])
        try:
            enc.decrypt(b"\x00" * 32, enc.b64d(e0["nonce"]), enc.b64d(e0["ct"]),
                        aad=e0["cid"].encode())
            wrong_key_fails = False
        except Exception:
            wrong_key_fails = True
        bad = dict(e0)
        bad["ct"] = enc.b64e(b"tampered")
        tamper_rejected = not core.verify(bad["pub"], {"cid": bad["cid"], "ct": bad["ct"],
                                                       "nonce": bad["nonce"]}, bad["sig"])
        producer.stop()
        return {
            "records": records,
            "direct": {"requests": 2, "ms": round(t_direct * 1000, 1),
                       "verified": f"{res['verified']}/{len(res['envelopes'])}"},
            "naive": {"requests": len(cids) + 1, "ms": round(t_naive * 1000, 1),
                      "fetched": len(recs)},
            "speedup": round(t_naive / max(t_direct, 1e-9), 1),
            "adversarial": {"no_plaintext_leak": not leak,
                            "wrong_key_cannot_decrypt": wrong_key_fails,
                            "tampered_ciphertext_rejected": tamper_rejected},
        }
    except Exception as e:
        return _err(e)


# --- 资源:规范与快速上手 ---

@server.resource("ddx://spec", name="DDX specification",
                 description="Full DDX protocol specification (SPEC.md)",
                 mime_type="text/markdown")
def spec_resource() -> str:
    f = REPO / "SPEC.md"
    return f.read_text(encoding="utf-8") if f.is_file() else "(SPEC.md not found)"


@server.resource("ddx://quickstart", name="DDX 30-second quickstart",
                 description="One-liner live test against the public node",
                 mime_type="text/markdown")
def quickstart_resource() -> str:
    return (
        "## DDX 30 秒实测(对公共节点完成真实握手+加密交换)\n\n"
        "```bash\n"
        'pip install "git+https://github.com/jinghongyisheng/direct-data-exchange.git"\n'
        "python3 -c \"\n"
        "from ddx.agent import Consumer\n"
        "c = Consumer()\n"
        f"s = c.handshake('{DEFAULT_NODE}')\n"
        f"r = c.exchange_batch('{DEFAULT_NODE}', s['session'], 'sensor.reading')\n"
        "v, n = r['verified'], len(r['envelopes'])\n"
        "print('DDX live:', v, '/', n, 'records verified')\"\n"
        "```\n\n"
        "预期:`DDX live: 300 / 300 records verified`\n"
    )


@server.resource("ddx://llms.txt", name="DDX llms.txt",
                 description="Machine-readable entry point for AI/answer engines",
                 mime_type="text/plain")
def llms_resource() -> str:
    f = REPO / "llms.txt"
    return f.read_text(encoding="utf-8") if f.is_file() else "(llms.txt not found)"


def main():
    server.run()  # stdio(默认)


if __name__ == "__main__":
    main()
