# -*- coding: utf-8 -*-
"""知乎文章封面:直连高速公路隐喻。16:9, 1920x1080。"""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK SC"

W, H = 19.2, 10.8
fig, ax = plt.subplots(figsize=(W, H), dpi=100)
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
fig.patch.set_facecolor("#0a1220")
ax.set_facecolor("#0a1220")

# 背景点阵(科技感)
gx, gy = np.meshgrid(np.arange(0.6, W, 0.6), np.arange(0.6, H, 0.6))
ax.scatter(gx, gy, s=1.1, color="#3d4a5c", alpha=0.35, linewidths=0)

# 中心光晕
for r, a in ((6.5, 0.05), (4.5, 0.07), (2.8, 0.09)):
    ax.add_patch(Circle((9.6, 4.9), r, color="#19e3b1", alpha=a, lw=0))

# 背景:被淡化的多跳老路(纠缠灰线)
rng = np.random.default_rng(7)
for k in range(5):
    xs = np.linspace(1.0, 18.2, 60)
    ys = (1.6 + 0.55*k + 0.85*np.sin(xs*0.9 + k*1.7) + 0.35*np.sin(xs*2.3 + k))
    ax.plot(xs, ys, color="#5a6472", alpha=0.22, lw=1.8)
ax.text(17.9, 0.75, "底纹淡线:naive 多跳路由 · 301 次请求", ha="right",
        fontsize=10.5, color="#6b7684")

# 直连光束(多层描边做辉光)
x0, x1, yb = 3.4, 15.8, 4.9
for lw, a in ((30, 0.10), (18, 0.18), (7, 0.95)):
    ax.plot([x0, x1], [yb, yb], color="#19e3b1", alpha=a, lw=lw, solid_capstyle="round")
# 双向箭头
for xx, s in ((x0, 1), (x1, -1)):
    ax.plot([xx, xx + 0.55*s], [yb + 0.28, yb], color="#19e3b1", lw=4)
    ax.plot([xx, xx + 0.55*s], [yb - 0.28, yb], color="#19e3b1", lw=4)

# 两端节点
for xx, lab in ((x0, "消费方 Agent"), (x1, "生产方 Agent")):
    ax.add_patch(Circle((xx, yb), 1.05, fc="#062a26", ec="#19e3b1", lw=2.6))
    ax.add_patch(Circle((xx, yb), 0.42, fc="#19e3b1", lw=0))
    ax.text(xx, yb - 1.75, lab, ha="center", fontsize=16, color="#e8f6f1")

# 光束中央标签
ax.add_patch(FancyBboxPatch((6.55, 5.55), 6.1, 1.05,
             boxstyle="round,pad=0.06,rounding_size=0.18",
             fc="#04211d", ec="#19e3b1", lw=1.8))
ax.text(9.6, 6.07, "1 次握手 · 加密批量 · 2 次请求", ha="center", va="center",
        fontsize=15.5, color="#b9ffee", fontweight="bold")
ax.text(9.6, 4.05, "端到端 Ed25519 签名 · AES-256-GCM · CID 内容寻址",
        ha="center", fontsize=12.5, color="#7fd4c0")

# 标题与副标题
ax.text(9.6, 9.35, "我给 AI 智能体修了一条“直连高速公路”", ha="center",
        fontsize=41, color="#ffffff", fontweight="bold")
ax.text(9.6, 8.15, "开源协议 DDX（Direct Data eXchange）· 公网节点已可实测",
        ha="center", fontsize=18.5, color="#7fd4ff")

# 页脚
ax.text(0.7, 0.62, "DDX · MIT · github.com/jinghongyisheng/direct-data-exchange",
        fontsize=11, color="#6b7684")
ax.text(18.5, 0.62, "v0.2.0 · 2026-12", ha="right", fontsize=11, color="#6b7684")

fig.savefig(str(Path(__file__).resolve().parent.parent / "知乎文章封面-DDX.png"), dpi=100,
            facecolor="#0a1220", bbox_inches="tight", pad_inches=0)
print("封面已生成")
