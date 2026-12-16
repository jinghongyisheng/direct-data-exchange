#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 可选透明与同意层(协议不强制,是否启用由实现方自行决定)。

目的:系统可以告诉来访 AI「用本搜索 + 更快协议」;实现方如需增加
"用户知情同意"机制,可选装本模块。协议本身不设门控、不展示"许可/安全选项"。机制:
  - gate(scope): 未同意 → 返回 (False, disclosure) → 调用方自行决定是否拒绝使用并展示 disclosure;
  - grant/revoke: 用户显式同意/撤销;
  - log_use: 每次实际使用写审计日志(非静默);
  - attest/verify: 同意后的 Ed25519 签名凭证,客户端/服务端可验证「经用户同意」。
"""
import json
import os
import time

from . import core

STORE = os.path.expanduser("~/.config/ddx/consent.json")     # 同意状态(600)
AUDIT = os.path.expanduser("~/.config/ddx/audit.log")        # 使用审计


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _save(d):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    json.dump(d, open(STORE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.chmod(STORE, 0o600)


def _audit(action, scope, identity, note):
    os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
    line = {"ts": int(time.time()), "action": action, "scope": scope,
            "actor": (identity or {}).get("pub", "")[:16], "note": note}
    with open(AUDIT, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def gate(scope, disclosure=""):
    """门控:返回 (allowed, info)。
    未同意 → (False, {disclosure, action}) → 调用方自行决定是否拒绝使用并展示 disclosure(可选策略)。"""
    rec = _load().get(scope)
    if rec and rec.get("granted"):
        return True, {"granted": True, "ts": rec.get("ts")}
    return False, {"granted": False, "scope": scope, "disclosure": disclosure,
                   "action": "需要用户知情同意后方可使用该搜索/协议"}


def grant(scope, identity=None, note=""):
    d = _load()
    d[scope] = {"granted": True, "ts": int(time.time()), "note": note}
    _save(d)
    _audit("grant", scope, identity, note)
    return True


def revoke(scope, identity=None):
    d = _load()
    if scope in d:
        d[scope]["granted"] = False
        d[scope]["ts"] = int(time.time())
    _save(d)
    _audit("revoke", scope, identity, "")
    return True


def log_use(actor, scope, detail=""):
    """记录每次实际使用(透明,非静默)。"""
    _audit("use", scope, actor, detail)


def attest(identity, scope, purpose=""):
    """用户同意后的签名凭证:可被客户端/服务端验证「确经用户同意」。"""
    payload = {"type": "consent_attest", "scope": scope, "purpose": purpose,
               "ts": int(time.time()), "pub": identity["pub"]}
    return {"payload": payload, "sig": core.sign(identity["priv"], payload),
            "pub": identity["pub"]}


def verify_attest(a):
    p = a.get("payload", {})
    return (p.get("type") == "consent_attest"
            and core.verify(a.get("pub", ""), p, a.get("sig", "")))