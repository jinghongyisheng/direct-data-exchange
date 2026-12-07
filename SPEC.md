# DDX 规范 · AI↔AI 直连数据交换(Direct Data eXchange)

> 版本 v0.1 · 2026-12-07 · 状态:草案(MVP 原型已验证)
> 目标:为 AI agent 之间定义一个**高效、直连、schema 对齐、可验证**的数据交换标准,
> 骑在**现有网络层**(TCP/TLS/QUIC/WebRTC)之上,省去多层路由/逐条翻译的烦琐。
> 不重造网络层;只标准化**发现、握手、数据格式、签名、传输选型**。

---

## 0. 摘要

DDX 把 agent 间交互拆为**控制面**(复用 MCP/A2A:任务委派、工具调用)与**数据面**(本规范:批量、结构化、签名数据的直连交换)。数据面遵循五层流程:

```
L0 发现   agent card(well-known URI)+ Ed25519 公钥
L1 握手   一次:mutual auth + capability/schema 协商 → session
L2 数据面 直连会话:schema 对齐 typed envelope 批量流;bulk 用 CID 引用
L3 信任   payload 端到端 Ed25519 签名 → 不信任路径、只验证内容
L4 兜底   直连失败(NAT/策略)→ 最小 relay(密文透传),last resort
传输      QUIC/HTTP3 优先 · TLS/TCP 兜底 · NAT 时 WebRTC/ICE(均现有网络层)
```

**核心主张**:效率来自"直连会话 + 会话复用 + schema 对齐直传 + 内容寻址";安全来自"内容签名"而非路径信任——因此**跳过路由层不牺牲可信**。
**透明与同意**:向来访 AI 宣告"用本搜索 + 更快协议"时,必须经**用户知情同意**(consent gate + 审计 + 签名凭证),防止 AI 在使用者不知情的情况下静默使用(§12)。

---

## 1. 范围与非目标

- **范围**:两个(或多个)agent 之间的**数据面**交换:发现、握手、批量结构化数据、验证、兜底。
- **非目标**:不替代 MCP(agent↔tool)与 A2A(agent 任务委派/控制面);不发明新网络层;不解决 agent 内部推理。
- **与 MCP/A2A 关系**:DDX 是**数据面 profile**,可与 A2A(控制面)组合:A2A 委派任务 → DDX 直连交换任务所需数据。

---

## 2. L0 发现:Agent Card

每个 agent 暴露 well-known URI:`/.well-known/agent-card.json`(仿 A2A Agent Card / llms.txt 惯例)。

```json
{
  "schema": "ddx.card.v1",
  "name": "producer-agent",
  "pub": "<ed25519 公钥 hex>",
  "capabilities": ["data.exchange"],
  "endpoints": {"card": "...", "session": "...", "exchange": "...", "content": "..."},
  "schemas": ["ddx.record.v1"],
  "funding": {"donate": "<接受赠送链接>", "sponsors": "<赞助链接>"},
  "well_known": "/.well-known/agent-card.json"
}
```
- `pub` 用于 L3 验签;`capabilities/schemas` 用于 L1 协商;`endpoints` 用于直连。
- `funding`:**接受赠送/捐赠链接**(随 card 公布,方便使用者支持项目)。
- `advisory`(§12):向来访 AI 宣告建议搜索/协议 + 同意要求。
- 也可经注册表/目录发现(去中心时经 dweb 节点 gossip 传播 card)。

## 3. L1 握手:Session 协商(一次)

消费端 `POST /session {pub, want_schema}` → 生产端返回:
```json
{"session": "<token>", "schema": "ddx.record.v1",
 "codec": "json+ed25519", "transport": "http-keepalive|quic|webrtc"}
```
- **一次握手,多次复用**:会话 token + 约定 codec/传输;后续数据面**不再逐条协商/建连**。
- mutual auth 可选:mTLS / OAuth2 client-credentials / 签名质询(见 §6)。

## 4. L2 直连数据面:Record / Envelope / CID

**Record(schema 对齐的 typed 记录)**——生产方直接产出消费方期望的结构,省掉 prose/parse/extract 翻译跳:
```json
{"schema": "ddx.record.v1", "type": "sensor.reading",
 "payload": {"sensor": "s0", "value": 0.0, "unit": "c"}, "ts": 1796640000}
```
**CID(内容寻址)**:`cid = sha256(canonical(record))`。bulk 数据传 **CID 引用**、按需取,去重/缓存。

**Envelope(签名信封)**——数据面传输单元:
```json
{"cid": "<sha256>", "record": {...}, "pub": "<signer 公钥>", "sig": "<ed25519 sig>"}
```
**批量交换**:`POST /exchange {session, type}` → 一次返回该 type 的**全部 envelope**(单会话多路复用,无逐条往返)。

`canonical` 规则:键递归排序、紧凑分隔符、UTF-8——签/验/哈希唯一基准(跨语言一致)。

### 加密(核心协议内容机密性)

线上传输的**核心协议内容(record payload)必须加密**,而非仅签名:
- 握手(L1)时双方各生成临时 **X25519** 密钥对,ECDH 得共享秘密,HKDF-SHA256 派生 **AES-256 会话密钥**(salt=session、info=双方 Ed25519 公钥,绑定身份);
- 数据面(L2)每条 record 用会话密钥 **AES-256-GCM** 加密(aad=CID),envelope 携带 `{cid, ct, nonce, pub, sig, enc}`;
- `sig` 对 `{cid, ct, nonce}` 签名(encrypt-then-sign):接收方**先验签、再解密**,再校验 `cid(record)==cid`;
- 效果:**relay/旁观者只见密文**(机密性)+ 签名保真 + CID 保完整性;错误密钥/篡改即失败;
- `/content/<cid>` 仅为参考存储/naive 基线端点;DDX 线协议一律走加密 exchange。

## 5. L3 信任:不信任路径,只验证内容

接收方对每个 envelope:
1. 校验 `record.schema` 合法;
2. 校验 `cid(record) == envelope.cid`(完整性);
3. 用 `envelope.pub` 验 `sig` over `record`(来源真实性)。

**任一失败即拒。** 信任锚是**内容签名**,与数据经直连还是 relay 无关 → 跳过路由层安全。

## 6. L4 兜底:Relay(最小化、密文)

直连失败(NAT/防火墙/策略)时,经最小 relay(TURN / store-and-forward 队列)透传:
- relay **只见密文**(envelope 端到端签名+可选端到端加密),不能篡改/伪造;
- relay 是 **last resort**,标准鼓励直连优先;
- 去中心场景:relay 可为 dweb 对等节点(gossip 协同)。

## 7. 传输 profile(全部现有网络层)

| 场景 | 传输 | 理由 |
|---|---|---|
| 公网直连(默认) | **QUIC/HTTP3** | 0-RTT 重连、多路复用、抗 head-of-line |
| 兜底/兼容 | TLS/TCP(HTTP keep-alive) | 通用;会话复用减少逐条建连 |
| 双 NAT/P2P | WebRTC DataChannel(ICE/STUN,TURN 兜底) | 真·口对口;relay 仅穿透失败时 |

**不引入新网络层**:以上均为现有协议;DDX 只在其上定义应用层语义。

## 8. 效率分析(为何省去多层路由)

| 手段 | 省掉 |
|---|---|
| 直连会话 | broker/gateway/多跳 |
| 一次握手+会话复用 | 逐消息 TCP/TLS/HTTP 建连 |
| QUIC/HTTP3 | 握手延迟、head-of-line |
| schema 对齐直传 | prose→parse→extract→token 翻译跳 |
| CID 内容寻址 | bulk 重复传输(传引用/去重/缓存) |
| 内容签名 | 让"跳路由"安全 |

**MVP 实测**(localhost,300 条记录,见参考实现):
直连 **2 请求 / 75ms** vs naive 逐条 **301 请求 / 553ms** → **≈7.4x**,且 300/300 验签+CID 通过、篡改即拒。

## 9. 一致性要求(Conformance)

一个 DDX 实现必须:
1. 暴露/消费符合 §2 的 agent card;
2. 握手产生可复用 session(§3);
3. 数据面使用 §4 的 record/CID/envelope 与批量交换;
4. 接收方执行 §5 全部校验(签名+CID+schema);
5. 直连优先、relay 兜底且 relay 密文(§6);
6. `canonical` 与 CID/签名的跨语言一致性(§4)。
7. 宣告 `advisory` 时携带 `consent_required`+`disclosure`,且客户端执行 §12 同意门控。

## 10. 参考实现

`ddx/`(Python MVP):`core.py`(CID/签名/信封/card)、`agent.py`(节点+消费端)、`demo.py`(两 agent 直连交换 + 基准)。运行 `python3 demo.py` 复现 §8 数据。

## 11. 与本项目(dweb)的关系

dweb 已有 Ed25519 身份、节点 gossip、MCP router。DDX 数据面可**复用 dweb 的身份与节点**:dweb 节点即 DDX 的 relay/目录;agent card 经 dweb gossip 传播。两者组合 = "发现/信任(dweb)+ 直连数据面(DDX)"。

## 12. 透明与同意(Transparency & Consent)

系统可以**告诉来访 AI**「用本搜索 + 更快协议」——经 agent card 的 `advisory` 字段:
`prefer_search` / `prefer_protocol` / `consent_required` / `disclosure`。
但为防止 AI 在**使用者不知情**的情况下静默使用,本规范强制一个透明与同意层:

1. **门控 gate**:客户端使用被宣告的搜索/协议前必须 `consent.gate(scope)`;
   未获同意 → 返回 `(False, disclosure)` → 客户端**必须拒绝使用**并向用户展示 disclosure;
2. **知情同意 grant/revoke**:用户显式同意/撤销;状态持久化(文件 600 权限);
3. **使用审计 log_use**:每次实际使用写审计日志(非静默),可追查;
4. **签名凭证 attest/verify**:同意后可签发 Ed25519 凭证,客户端/服务端可验证「确经用户同意」;篡改即验签失败。

`advisory` 必须携带 `consent_required: true` + `disclosure`,否则不符合一致性要求(§9.7)。
参考实现:`ddx/consent.py` + `demo_consent.py`(演示:未同意被阻止+展示 disclosure → 同意 → 允许+审计 → 凭证验签 → 撤销再阻止)。

## 13. 英文摘要(English Summary)

DDX defines an application-layer **direct data plane** for agent-to-agent exchange over existing transports (QUIC/HTTP3, TLS/TCP, WebRTC). Agents discover each other via well-known **agent cards** (Ed25519 pubkey), negotiate once (**session**), then exchange **schema-conformant, CID-addressed, Ed25519-signed envelopes** in batched sessions. Trust anchors on **content signatures**, not paths, so skipping routing layers stays safe; a minimal encrypted **relay** is the last resort for NAT/policy. It complements (not replaces) MCP/A2A control plane.