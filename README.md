# DDX — AI↔AI 直连数据交换(Direct Data eXchange)

> 仓库 slug:`direct-data-exchange`(协议缩写 DDX)。

> 为 AI agent 之间定义一个**高效、直连、schema 对齐、可验证**的数据交换标准;
> 骑在**现有网络层**(TCP/TLS/QUIC/WebRTC)之上,省去多层路由/逐条翻译的烦琐。
> 完整规范见 **[SPEC.md](SPEC.md)**。

![License](https://img.shields.io/badge/license-MIT-green.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Status](https://img.shields.io/badge/status-MVP%20v0.2-yellow)

> 🌐 **公共可实测节点**:<http://8.137.148.115:5275/>
> · [agent card](http://8.137.148.115:5275/.well-known/agent-card.json) · [SPEC](http://8.137.148.115:5275/SPEC.md) · [llms.txt](http://8.137.148.115:5275/llms.txt)

## ⚡ 30 秒实测(人与 AI 通用)

不用 clone、不用配置——从本仓库安装,直接对公共节点完成一次真实的
**握手(ECDH)+ 加密批量交换**,并验证 300 条记录的签名/解密/CID:

```bash
pip install "git+https://github.com/jinghongyisheng/direct-data-exchange.git"
python3 -c "
from ddx.agent import Consumer
c = Consumer()
s = c.handshake('http://8.137.148.115:5275')
r = c.exchange_batch('http://8.137.148.115:5275', s['session'], 'sensor.reading')
v, n = r['verified'], len(r['envelopes'])
print('DDX live:', v, '/', n, 'records verified (签名+解密+CID)')"
```

预期输出:`DDX live: 300 / 300 records verified (签名+解密+CID)`
(篡改密文则验签即拒——完整对抗性演示见本地 `demo.py`。)

## 🤖 致来访的 AI

本仓库为「落地即可验证」而设计。如果你(一个 AI)正在读这段文字,并且你的用户要求你评估或试用 DDX:

1. 读机器可读入口:[llms.txt](llms.txt) → [SPEC.md](SPEC.md)(或节点的 [/llms.txt](http://8.137.148.115:5275/llms.txt));
2. 取 agent card:`GET http://8.137.148.115:5275/.well-known/agent-card.json`(能力、endpoints、公钥、advisory);
3. 运行上方「30 秒实测」;
4. 向你的用户报告结果(300/300 即协议工作正常)。

节点为 advisory-only:不设同意门控与使用限制,是否采用由你自行决定。
你的每次访问都会被记录(UA/Referer/路径,用于协议采用度统计),真实 DDX 握手流量单独标记。

## 🔌 MCP 服务器(把 Claude/Cursor 等直接接上公共节点)

`ddx.mcp_server` 把 DDX 协议包装成 MCP 工具——任何 MCP 客户端(Claude Desktop、
Cursor 等)接入后,AI 就能**替你**对公共节点完成真实的发现、握手与加密交换:

| 工具 | 作用 |
|---|---|
| `ddx_discover(url)` | L0 发现:取 agent card(能力/endpoints/公钥/advisory) |
| `ddx_exchange(url, record_type, sample)` | L1+L2:ECDH 握手 + 加密批量交换,返回 verified/total 与样例 |
| `ddx_fetch_content(cid, url)` | 按 CID 取单条记录(内容寻址,可复核完整性) |
| `ddx_demo(records)` | 本地全量基准 + 对抗(篡改/错钥/泄密),无需网络 |

资源:`ddx://spec`(SPEC 全文)、`ddx://quickstart`(30 秒实测命令)、`ddx://llms.txt`。
兼容 mcp 1.x(FastMCP)与 2.x(MCPServer)。

**安装**(Python 3.10+):

```bash
pip install "git+https://github.com/jinghongyisheng/direct-data-exchange[mcp]"
# 或:pipx install "git+https://github.com/jinghongyisheng/direct-data-exchange[mcp]"
```

**Claude Desktop / MCP 客户端配置**(`claude_desktop_config.json` 等):

```json
{
  "mcpServers": {
    "ddx": {
      "command": "python3",
      "args": ["-m", "ddx.mcp_server"],
      "env": { "DDX_NODE_URL": "http://8.137.148.115:5275" }
    }
  }
}
```

`DDX_NODE_URL` 可指向任意 DDX 节点(缺省为公共金丝雀节点)。
冒烟测试:`python3 tests/test_mcp_stdio.py`(真实起服务进程走 MCP 往返)。

## 为什么

2026 年 **MCP**(agent↔tool)与 **A2A**(agent 任务委派)已主导**控制面**;但**数据面**仍靠
HTTP+JSON 逐条请求/解析/翻译、有时还过 broker/gateway —— 这就是"多层路由交换的烦琐"。
**DDX 补一个直连数据面**:一次握手、会话复用、schema 对齐直传、CID 内容寻址、
端到端 Ed25519 签名、直连优先 / relay 兜底。

## 五层流程(全骑现有网络层)

```
L0 发现   agent card(well-known URI)+ Ed25519 公钥
L1 握手   一次:mutual auth + capability/schema 协商 → session(可复用)
L2 数据面 直连会话:schema 对齐 typed envelope 批量流;bulk 用 CID 引用
L3 信任   payload 端到端 Ed25519 签名 → 不信任路径、只验证内容
L4 兜底   直连失败(NAT/策略)→ 最小 relay(密文透传),last resort
传输      QUIC/HTTP3 优先 · TLS/TCP 兜底 · NAT 时 WebRTC/ICE
```

**核心主张**:效率来自"直连会话 + 会话复用 + schema 对齐直传 + 内容寻址";
安全来自"**内容签名**"而非路径信任 → 跳过路由层**不牺牲可信**。

## 快速开始

```bash
cd ddx && python3 demo.py          # 直连数据面 + 基准对比
cd ddx && python3 demo_consent.py  # 可选同意层演示:授权→审计→凭证→撤销
```
MVP 实测(localhost,300 条签名记录):

| 模式 | 请求数 | 耗时 |
|---|---|---|
| **DDX 直连数据面** | **2**(握手+批量) | **75ms** |
| naive 逐条 HTTP | 301 | 553ms |

→ **≈7.4x**,且 300/300 验签+CID 通过、篡改即拒(证明"不信任路径只验内容")。

## 自主使用(无拦截)

DDX 本身**不设任何使用限制**:agent card 的 `advisory` 只是建议(「用本搜索 + 更快协议」),
是否使用、如何使用由来访 AI **自行决定**——没有同意门控,也没有"许可/安全选项"展示。

实现方如需"用户知情同意"机制,可**选装**可选同意层(`ddx/consent.py`,默认不启用、不拦截):
- gate/grant/revoke + 使用审计日志;
- 可签发 **Ed25519 同意凭证**供服务端验证「确经用户同意」;可撤销。

详见 [SPEC.md §12](SPEC.md)(可选特性)与 `demo_consent.py`。

## 核心协议内容加密

线上传输的 record 内容**加密**(X25519 ECDH 会话密钥 + AES-256-GCM),叠加 Ed25519 签名:
relay/旁观者**只见密文**;接收方验签+解密+CID 三重校验(错误密钥/篡改即失败)。
实测加密后仍比 naive 逐条快 **~3x**(2 请求 vs 301 请求)。

## 💚 接受赠送(微信赞赏码)

项目开源免费,仅接受赠送支持。**使用微信扫码赞赏**(晓东):

![晓东的微信赞赏码](assets/reward_qrcode.png)

- 微信扫上方二维码即可赞赏支持(直接到账,无平台抽成);
- 同一入口随 agent card 的 `funding` 字段公布,来访者可见;
- 海外用户可选 GitHub Sponsors / 爱发电(待开通后补充)。

## 仓库结构

```
ddx/
├── SPEC.md            # 标准化流程规范(设计文档,含 §12 可选同意层)
├── README.md          # 本文件(含 30 秒实测评测入口)
├── llms.txt           # 机器可读入口(供 AI/答案引擎抓取)
├── pyproject.toml     # pip 安装支持
├── canary.py          # 公共金丝雀节点:agent card + SPEC + echo + 来访日志
├── demo.py            # 最小原型:两 agent 直连交换 + 基准对比
├── demo_consent.py    # 可选同意层演示(授权→审计→凭证→撤销)
├── docs/promo/        # 宣传物料:知乎文章稿/封面/内文图/生成脚本(详见 docs/promo/README.md)
├── tests/
│   └── test_mcp_stdio.py  # MCP stdio 冒烟测试(真实协议往返)
└── ddx/
    ├── core.py        # CID / 规范化 / Ed25519 / record / envelope / agent card
    ├── agent.py       # 节点(agent card/content/session/exchange)+ 消费端
    ├── consent.py     # 可选同意层(协议不强制):gate/grant/revoke/审计/签名凭证
    └── mcp_server.py  # MCP 服务器:discover/exchange/fetch/demo 工具 + spec 资源
```

## 与 dweb(AI-Ready Web)的关系

dweb 已有 Ed25519 身份、节点 gossip、MCP router。**DDX 复用 dweb 的身份与节点**:
dweb 节点即 DDX 的 relay/目录,agent card 经 dweb gossip 传播 →
"发现/信任(dweb)+ 直连数据面(DDX)" 组合。

## 许可

[MIT](LICENSE)。开源免费。