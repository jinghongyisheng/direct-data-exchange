#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP stdio 冒烟测试:真起服务进程、真走 MCP 协议往返。

运行(需已安装 mcp SDK 与本项目):
    python3 tests/test_mcp_stdio.py
    # 或指定解释器: DDX_PYTHON=/path/to/python python3 tests/test_mcp_stdio.py

覆盖:initialize → list_tools(4 个)→ ddx_discover(公网)→
ddx_exchange(公网,验签)→ ddx_demo(本地基准+对抗)。
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PY = os.environ.get("DDX_PYTHON", sys.executable)
NODE = os.environ.get("DDX_NODE_URL", "http://8.137.148.115:5275")


def _text(result) -> str:
    """从 CallToolResult 里抽出文本内容。"""
    parts = []
    for c in result.content:
        t = getattr(c, "text", None)
        if t:
            parts.append(t)
    return "\n".join(parts)


async def main() -> None:
    params = StdioServerParameters(command=PY, args=["-m", "ddx.mcp_server"],
                                   env={"DDX_NODE_URL": NODE})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("initialize ✓")

            tools = await session.list_tools()
            names = {t.name for t in tools.tools}
            assert {"ddx_discover", "ddx_exchange", "ddx_fetch_content", "ddx_demo"} <= names, \
                f"工具不全: {names}"
            print(f"list_tools ✓ {sorted(names)}")

            r = await session.call_tool("ddx_discover", {})
            card = json.loads(_text(r))["card"]
            assert card.get("name") and card.get("capabilities"), f"card 异常: {card}"
            print(f"ddx_discover ✓ node={card['name']} caps={card['capabilities']}")

            r = await session.call_tool("ddx_exchange",
                                        {"sample": 2, "url": NODE})
            data = json.loads(_text(r))
            assert data.get("all_verified") is True, f"验签失败: {data}"
            print(f"ddx_exchange ✓ {data['verified']}/{data['total']} "
                  f"({data['elapsed_ms']}ms, WAN)")

            r = await session.call_tool("ddx_demo", {"records": 50})
            demo = json.loads(_text(r))
            adv = demo["adversarial"]
            assert all(adv.values()) and demo["direct"]["verified"].endswith("/50"), \
                f"demo 异常: {demo}"
            print(f"ddx_demo ✓ 直连 {demo['direct']['requests']} 请求 "
                  f"{demo['direct']['ms']}ms vs naive {demo['naive']['requests']} 请求 "
                  f"{demo['naive']['ms']}ms → {demo['speedup']}x;对抗 {adv}")

    print("\nALL PASS ✅")


if __name__ == "__main__":
    asyncio.run(main())
