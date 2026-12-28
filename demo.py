#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 最小原型:两 agent 走直连数据面交换【加密+签名】记录 + 基准对比 + 赠送链接。
运行: python3 demo.py
"""
import time

from ddx import agent, core, crypto_enc as enc

N = 300
TYPE = "sensor.reading"
FUNDING = {"wechat_reward": "https://github.com/jinghongyisheng/direct-data-exchange/raw/main/assets/reward_qrcode.png",
           "note": "微信扫码赞赏(晓东)"}


def main():
    producer = agent.AgentNode("producer-agent", funding=FUNDING)
    for i in range(N):
        producer.put(TYPE, {"sensor": f"s{i}", "value": i * 1.5, "unit": "c"})
    consumer = agent.Consumer()

    print("=== L0 发现:agent card(含 funding 接受赠送链接)===")
    card = consumer.card(producer.url())
    print(f"  {card['name']} | caps={card['capabilities']}")
    print(f"  funding(接受赠送): {card.get('funding')}")

    print(f"=== L1-L2 直连数据面:握手(ECDH)+ 加密批量交换 {N} 条 ===")
    t0 = time.perf_counter()
    sess = consumer.handshake(producer.url())
    res = consumer.exchange_batch(producer.url(), sess["session"], TYPE)
    t_direct = time.perf_counter() - t0
    print(f"  直连: 2 次请求 / {len(res['records'])} 条 / 验签+解密+CID 通过 "
          f"{res['verified']}/{len(res['envelopes'])} / {t_direct * 1000:.1f}ms")

    e0 = res["envelopes"][0]
    leak = ("sensor" in e0["ct"]) or ("value" in e0["ct"])
    print("  密文是否泄漏明文(应 False):", leak)
    try:
        enc.decrypt(b"\x00" * 32, enc.b64d(e0["nonce"]), enc.b64d(e0["ct"]),
                    aad=e0["cid"].encode())
        print("  错误密钥解密: UNEXPECTED 成功")
    except Exception:
        print("  错误密钥解密失败(机密性成立)✓")
    bad = dict(e0)
    bad["ct"] = enc.b64e(b"tampered")
    print("  篡改密文后验签(应 False):",
          core.verify(bad["pub"], {"cid": bad["cid"], "ct": bad["ct"],
                                   "nonce": bad["nonce"]}, bad["sig"]))

    print(f"=== naive 基线:逐条 HTTP {N} 次 ===")
    t0 = time.perf_counter()
    cids = consumer.list_cids(producer.url())
    recs = [consumer.fetch_content(producer.url(), c) for c in cids]
    t_naive = time.perf_counter() - t0
    print(f"  naive: {len(cids) + 1} 次请求 / {len(recs)} 条 / {t_naive * 1000:.1f}ms")

    print("=== 对比 ===")
    speed = t_naive / max(t_direct, 1e-9)
    print(f"  耗时: 直连(加密) {t_direct * 1000:.1f}ms vs naive {t_naive * 1000:.1f}ms → {speed:.1f}x")
    print(f"  请求数: 直连 2 vs naive {len(cids) + 1}")
    producer.stop()


if __name__ == "__main__":
    main()