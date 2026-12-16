#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 核心:CID / 规范化 JSON / Ed25519 签名 / 记录与信封 / agent card。
对应 SPEC 的 L0(发现)/L3(信任)与数据格式层。"""
import hashlib
import json
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)

SCHEMA = "ddx.record.v1"
CARD_SCHEMA = "ddx.card.v1"


def canonical(obj):
    """规范化 JSON(键递归排序、紧凑、UTF-8):签/验/哈希的唯一基准。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def cid(obj):
    """内容寻址:sha256(canonical(obj))。传引用不传 bulk 的基础。"""
    return hashlib.sha256(canonical(obj)).hexdigest()


def gen_identity():
    """Ed25519 身份(像加密钱包):私钥签、公钥验。"""
    sk = Ed25519PrivateKey.generate()
    return {"pub": sk.public_key().public_bytes_raw().hex(),
            "priv": sk.private_bytes_raw().hex()}


def _priv(h):
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(h))


def _pub(h):
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(h))


def sign(priv_hex, obj):
    return _priv(priv_hex).sign(canonical(obj)).hex()


def verify(pub_hex, obj, sig_hex):
    try:
        _pub(pub_hex).verify(bytes.fromhex(sig_hex), canonical(obj))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def random_token():
    return secrets.token_hex(16)


def make_record(typ, payload, ts=None):
    """schema 对齐的 typed 记录(生产方直接产出消费方期望的结构)。"""
    return {"schema": SCHEMA, "type": typ, "payload": payload,
            "ts": ts if ts is not None else int(time.time())}


def make_envelope(identity, record):
    """签名信封:{cid, record, pub, sig}。接收方验签+校验 CID 完整性。"""
    c = cid(record)
    return {"cid": c, "record": record, "pub": identity["pub"],
            "sig": sign(identity["priv"], record)}


def verify_envelope(env):
    """验签 + CID 完整性 + schema 校验。不信任路径,只验证内容。"""
    rec = env.get("record")
    if not isinstance(rec, dict) or rec.get("schema") != SCHEMA:
        return False
    if cid(rec) != env.get("cid"):
        return False
    return verify(env.get("pub", ""), rec, env.get("sig", ""))


def make_card(identity, name, capabilities, endpoints, schemas, advisory=None):
    """agent card(L0 发现):capabilities + endpoints + schemas + 公钥。
    advisory: 向来访 AI 宣告「建议用本搜索/更快协议」(仅为建议,是否使用由来访 AI
    自行决定);可选携带 consent_required+disclosure(可选同意层,协议不强制)。"""
    card = {"schema": CARD_SCHEMA, "name": name, "pub": identity["pub"],
            "capabilities": list(capabilities), "endpoints": endpoints,
            "schemas": list(schemas),
            "well_known": "/.well-known/agent-card.json"}
    if advisory:
        card["advisory"] = advisory
    return card