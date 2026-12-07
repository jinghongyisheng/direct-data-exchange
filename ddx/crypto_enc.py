#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 加密层:核心协议内容的机密性。

X25519 ECDH 会话密钥 + HKDF-SHA256 派生 + AES-256-GCM 加密(自带完整性);
与 Ed25519 签名(真实性)叠加 = 既保密又可信。relay/旁观者只见密文。
"""
import base64
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey, X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def b64e(b):
    return base64.urlsafe_b64encode(b).decode()


def b64d(s):
    return base64.urlsafe_b64decode(s.encode())


def gen_x25519():
    sk = X25519PrivateKey.generate()
    return {"priv": sk, "pub": sk.public_key().public_bytes_raw()}


def pub_hex(x):
    return x["pub"].hex()


def exchange_with(x, peer_pub_hex):
    """ECDH:用本端私钥 + 对端公钥得共享秘密。"""
    return x["priv"].exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(peer_pub_hex)))


def derive_key(shared, salt, info):
    """HKDF-SHA256 派生 32 字节 AES-256 会话密钥。"""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt,
                info=info).derive(shared)


def encrypt(key, plaintext, aad=b""):
    """AES-256-GCM 加密;返回 (nonce, ct),ct 含 GCM tag。"""
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return nonce, ct


def decrypt(key, nonce, ct, aad=b""):
    """解密+完整性校验;密钥错/被篡改抛 InvalidTag。"""
    return AESGCM(key).decrypt(nonce, ct, aad)