# -*- coding: utf-8 -*-
"""DDX 文章配图:五层协议栈 / 直连vs多跳 / 实测对比。"""
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK SC"
plt.rcParams["axes.unicode_minus"] = False

from pathlib import Path
OUT = str(Path(__file__).resolve().parent.parent / "figs") + "/"
GREEN, BLUE, GRAY, RED, ORANGE = "#2e7d32", "#1565c0", "#9e9e9e", "#c62828", "#ef6c00"

def box(ax, x, y, w, h, text, fc, ec, fs=11, tc="white", bold=False, alpha=1):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06",
                                fc=fc, ec=ec, lw=1.6, alpha=alpha))
    ax.text(x + w/2, y + h/2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", linespacing=1.5)

# ---------- 图1:五层协议栈 ----------
fig, ax = plt.subplots(figsize=(6.4, 7.2), dpi=200)
ax.set_xlim(0, 10); ax.set_ylim(0, 12.6); ax.axis("off")
layers = [
    ("L0 发现",   "agent card(well-known URI)+ Ed25519 公钥", "#0d47a1"),
    ("L1 握手",   "mutual auth + capability/schema 协商 → 可复用 session", "#1565c0"),
    ("L2 数据面", "schema 对齐加密批量流;bulk 用 CID 内容寻址", "#1976d2"),
    ("L3 信任",   "payload 端到端 Ed25519 签名 → 只验内容,不信路径", "#1e88e5"),
    ("L4 兜底",   "直连失败 → 最小 relay(密文透传),last resort", "#42a5f5"),
]
y = 10.4
for i, (tag, desc, color) in enumerate(layers):
    box(ax, 0.6, y, 2.2, 1.5, tag, color, color, fs=13, bold=True)
    box(ax, 3.1, y, 6.3, 1.5, desc, "#e3f2fd", color, fs=10.5, tc="#0d2b4e")
    if i < len(layers) - 1:
        ax.add_patch(FancyArrowPatch((1.7, y), (1.7, y - 0.55), arrowstyle="-|>",
                                     mutation_scale=18, color="#546e7a", lw=1.8))
    y -= 2.05
box(ax, 0.6, 1.1, 8.8, 1.3, "传输层:QUIC/HTTP3 优先 · TLS/TCP 兜底 · WebRTC/ICE(NAT 穿透)",
    "#eceff1", "#546e7a", fs=11, tc="#263238")
ax.text(5, 12.2, "DDX 五层流程(全骑现有网络层)", ha="center", fontsize=15, fontweight="bold")
ax.text(5, 0.35, "效率来自直连与会话复用 · 安全来自内容签名而非路径信任", ha="center",
        fontsize=10.5, color="#37474f")
fig.tight_layout(); fig.savefig(OUT + "fig1_五层协议栈.png", bbox_inches="tight", facecolor="white"); plt.close(fig)

# ---------- 图2:直连 vs 多跳 ----------
fig, ax = plt.subplots(figsize=(11.5, 4.4), dpi=200)
ax.set_xlim(0, 23.6); ax.set_ylim(0, 7.6); ax.axis("off")
# 左:DDX
box(ax, 1.0, 3.2, 3.4, 1.8, "消费方 Agent", "#e8f5e9", GREEN, fs=12, tc="#1b5e20", bold=True)
box(ax, 8.6, 3.2, 3.4, 1.8, "生产方 Agent", "#e8f5e9", GREEN, fs=12, tc="#1b5e20", bold=True)
ax.add_patch(FancyArrowPatch((4.5, 4.4), (8.5, 4.4), arrowstyle="<|-|>", mutation_scale=22,
                             color=GREEN, lw=3.0))
ax.text(6.5, 5.0, "1 次握手 + 加密批量", ha="center", fontsize=11, color=GREEN, fontweight="bold")
ax.text(6.5, 2.6, "2 次请求 · 端到端签名可审计", ha="center", fontsize=10, color=GREEN)
ax.text(6.5, 6.6, "DDX 直连数据面", ha="center", fontsize=14, fontweight="bold", color=GREEN)
# 右:naive
nodes = ["消费方\nAgent", "路由器", "翻译层", "路由器", "生产方\nAgent"]
xs = [13.0, 14.9, 16.8, 18.7, 20.6]
for i, (n, x) in enumerate(zip(nodes, xs)):
    c = "#e8f5e9" if i in (0, 4) else "#ffebee"
    e = GREEN if i in (0, 4) else RED
    t = "#1b5e20" if i in (0, 4) else "#b71c1c"
    box(ax, x, 3.4, 1.7, 1.6, n, c, e, fs=9.5, tc=t, bold=(i in (0, 4)))
    if i < 4:
        ax.add_patch(FancyArrowPatch((x + 1.75, 4.2), (xs[i+1] - 0.05, 4.2), arrowstyle="-|>",
                                     mutation_scale=14, color=RED, lw=1.6))
ax.text(17.35, 6.4, "Naive 多跳 HTTP", ha="center", fontsize=14, fontweight="bold", color=RED)
ax.text(17.35, 2.3, "301 次请求 · 逐跳解析/翻译 · 内容无人可审计", ha="center",
        fontsize=10, color=RED)
fig.tight_layout(); fig.savefig(OUT + "fig2_直连vs多跳.png", bbox_inches="tight", facecolor="white"); plt.close(fig)

# ---------- 图3:实测对比 ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.8), dpi=200)
labels = ["DDX 直连", "naive 逐条 HTTP"]
colors = [GREEN, GRAY]
a1.bar(labels, [2, 301], color=colors, width=0.55)
a1.set_title("请求数(传 300 条记录)", fontsize=12, fontweight="bold")
for i, v in enumerate([2, 301]):
    a1.text(i, v + 8, str(v), ha="center", fontsize=12, fontweight="bold")
a1.set_ylim(0, 340)
a2.bar(labels, [75, 550], color=colors, width=0.55)
a2.set_title("耗时 ms(本机回环)", fontsize=12, fontweight="bold")
for i, v in enumerate([75, 550]):
    a2.text(i, v + 14, f"{v} ms", ha="center", fontsize=12, fontweight="bold")
a2.set_ylim(0, 640)
for a in (a1, a2):
    a.spines[["top", "right"]].set_visible(False)
    a.tick_params(labelsize=10.5)
fig.suptitle("DDX 实测:300 条签名记录,2 次请求完成交换(≈7.4x)", fontsize=13, fontweight="bold")
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(OUT + "fig3_实测对比.png", bbox_inches="tight", facecolor="white"); plt.close(fig)
print("三张图已生成")
