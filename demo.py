#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 最小原型:两个 agent 走直连数据面交换签名记录,并与 naive 逐条 HTTP 对比。
运行: python3 demo.py
"""
import time

from ddx import agent, core

N = 300
TYPE = "sensor.reading"


def main():
    producer = agent.AgentNode("producer-agent")
    for i in range(N):
        producer.put(TYPE, {"sensor": f"s{i}", "value": i * 1.5, "unit": "c"})
    consumer = agent.Consumer()

    print("=== L0 发现:agent card ===")
    card = consumer.card(producer.url())
    print(f"  {card['name']} | caps={card['capabilities']} | schemas={card['schemas']}")

    print(f"=== L1-L2 直连数据面:握手 + 批量交换 {N} 条(签名+CID)===")
    t0 = time.perf_counter()
    sess = consumer.handshake(producer.url())
    envs = consumer.exchange_batch(producer.url(), sess["session"], TYPE)
    t_direct = time.perf_counter() - t0
    ok = sum(1 for e in envs if core.verify_envelope(e))
    print(f"  直连: 2 次请求 / {len(envs)} 条 / 验签+CID 通过 {ok}/{len(envs)} "
          f"/ {t_direct * 1000:.1f}ms")

    bad = dict(envs[0])
    bad["record"] = dict(envs[0]["record"])
    bad["record"]["payload"] = {"tampered": True}
    print("  篡改内容后验签(应 False,证明'不信任路径只验内容'):",
          core.verify_envelope(bad))

    print(f"=== naive 基线:逐条 HTTP {N} 次 ===")
    t0 = time.perf_counter()
    cids = consumer.list_cids(producer.url())
    recs = [consumer.fetch_content(producer.url(), c) for c in cids]
    t_naive = time.perf_counter() - t0
    print(f"  naive: {len(cids) + 1} 次请求 / {len(recs)} 条 / {t_naive * 1000:.1f}ms")

    print("=== 对比 ===")
    speed = t_naive / max(t_direct, 1e-9)
    print(f"  耗时: 直连 {t_direct * 1000:.1f}ms  vs  naive {t_naive * 1000:.1f}ms  →  {speed:.1f}x")
    print(f"  请求数: 直连 2  vs  naive {len(cids) + 1}(省去逐条建连/解析的往返)")
    producer.stop()


if __name__ == "__main__":
    main()