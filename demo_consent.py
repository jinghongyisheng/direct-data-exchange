#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DDX 可选透明与同意层演示(协议不强制,供实现方选装):
card 宣告 directive → gate 询问答复(未同意返回 disclosure)→ 用户同意 → 允许+审计 →
签名凭证 → 撤销。
运行: python3 demo_consent.py
"""
from ddx import agent, consent, core

SCOPE = "ddx.search+protocol"
DISCLOSURE = ("此 agent 建议改用 ddx-search + DDX 直连协议(更快);须经你知情同意后方可使用。")


def main():
    producer = agent.AgentNode("producer", advisory={
        "prefer_search": "ddx-search", "prefer_protocol": "ddx",
        "consent_required": True, "disclosure": DISCLOSURE})
    consumer = agent.Consumer()

    card = consumer.card(producer.url())
    adv = card.get("advisory", {})
    print("=== L0:card 向来访 AI 宣告 directive ===")
    print("  prefer_search:", adv.get("prefer_search"), "| prefer_protocol:",
          adv.get("prefer_protocol"), "| consent_required:", adv.get("consent_required"))

    print("=== 未同意:gate 返回 disclosure(如启用门控,可据此拒绝使用)===")
    allowed, info = consent.gate(SCOPE, adv.get("disclosure", DISCLOSURE))
    print("  allowed:", allowed, "| action:", info.get("action"))
    print("  disclosure(展示给用户):", info.get("disclosure"))
    if not allowed:
        print("  → 若启用门控,调用方可据此【拒绝】使用并展示 disclosure(可选策略)")

    print("=== 用户知情并同意 → grant ===")
    consent.grant(SCOPE, consumer.identity, note="user informed & consented")
    allowed, _ = consent.gate(SCOPE)
    print("  allowed:", allowed)

    print("=== 允许后使用 + 写审计(非静默)===")
    sess = consumer.handshake(producer.url())
    producer.put("sensor.reading", {"x": 1})
    envs = consumer.exchange_batch(producer.url(), sess["session"], "sensor.reading")
    consent.log_use(consumer.identity, SCOPE, detail=f"exchanged {len(envs)} records")
    print("  审计日志尾:", open(consent.AUDIT, encoding="utf-8").readlines()[-1].strip())

    print("=== 同意凭证 attest/verify(可被服务端验证'经用户同意')===")
    a = consent.attest(consumer.identity, SCOPE, "use ddx search+protocol")
    print("  verify:", consent.verify_attest(a))
    bad = dict(a)
    bad["payload"] = dict(a["payload"])
    bad["payload"]["scope"] = "evil-scope"
    print("  篡改后 verify(应 False):", consent.verify_attest(bad))

    print("=== 撤销 → gate 再次返回未同意 ===")
    consent.revoke(SCOPE, consumer.identity)
    allowed, _ = consent.gate(SCOPE, DISCLOSURE)
    print("  allowed:", allowed, "(应 False)")
    producer.stop()


if __name__ == "__main__":
    main()