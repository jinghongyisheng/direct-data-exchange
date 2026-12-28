# -*- coding: utf-8 -*-
"""md → docx:标题/引用/列表/围栏代码/表格/行内代码 + 锚点插图。用法: md2docx3.py SRC DST"""
import re, sys
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

SRC, DST = sys.argv[1], sys.argv[2]
FIG = "/home/sun/桌面/本机文档/文章配图/"
CODE_PREFIX = ("pip install", "python3 -c", '{"ddx"')
# (锚点子串, 图片, 宽度inches) —— 图片插在该段之后
ANCHORS = [
    ("调查组花了数周才拼出全貌", FIG + "fig2_直连vs多跳.png", 6.3),
    ("L4 兜底", FIG + "fig1_五层协议栈.png", 4.6),
    ("对抗性测试同样通过", FIG + "fig3_实测对比.png", 5.8),
]

doc = Document()
st = doc.styles["Normal"]
st.font.name = "Noto Sans CJK SC"
st.font.size = Pt(11)

def add_runs(p, text):
    for i, part in enumerate(re.split(r"`([^`]*)`", text)):
        if not part:
            continue
        run = p.add_run(part)
        if i % 2 == 1:
            run.font.name = "Consolas"
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0xC7, 0x25, 0x4E)

def code_para(line):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.left_indent = Pt(12)
    run = p.add_run(line)
    run.font.name = "Consolas"
    run.font.size = Pt(9.5)
    return p

def maybe_image(p):
    for sub, img, w in ANCHORS:
        if sub in p.text:
            pic = doc.add_paragraph()
            pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic.add_run().add_picture(img, width=Inches(w))
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            CAPS = {"fig2_": "图 1 · 直连数据面 vs 多跳路由",
                    "fig1_": "图 2 · DDX 五层协议栈",
                    "fig3_": "图 3 · 实测对比"}
            r = cap.add_run(CAPS[img[img.index("fig"):img.index("fig")+5]])
            r.font.size = Pt(9)
            r.font.color.rgb = RGBColor(0x60, 0x60, 0x60)
            p._p.addnext(pic._p)
            pic._p.addnext(cap._p)
            return

def flush_table():
    global table_buf
    if not table_buf:
        return
    rows = [[c.strip() for c in r.strip().strip("|").split("|")]
            for r in table_buf if not re.match(r"^\s*\|?\s*[-: ]+\s*(\|\s*[-: ]+\s*)*\|?\s*$", r)]
    table_buf = []
    if not rows:
        return
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Light Grid Accent 1"
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row[:len(rows[0])]):
            t.rows[ri].cells[ci].text = re.sub(r"\*\*(.+?)\*\*", r"\1", cell)

lines = open(SRC, encoding="utf-8").read().splitlines()
i, in_fence, table_buf = 0, False, []
while i < len(lines):
    line = lines[i].rstrip()
    if line.strip().startswith("```"):
        flush_table(); in_fence = not in_fence; i += 1; continue
    if in_fence:
        maybe_image(code_para(line)); i += 1; continue
    if line.strip().startswith("|"):
        table_buf.append(line); i += 1; continue
    flush_table()
    if not line.strip():
        i += 1; continue
    if line.startswith("# "):
        doc.add_heading(line[2:].strip(), level=0)
    elif line.startswith("## "):
        doc.add_heading(line[3:].strip(), level=1)
    elif line.startswith("> "):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(18)
        run = p.add_run(line[2:].strip())
        run.italic = True
        run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    elif line.startswith("- "):
        maybe_image_doc = doc.add_paragraph(style="List Bullet")
        add_runs(maybe_image_doc, line[2:].strip()); maybe_image(maybe_image_doc)
    elif line.startswith(CODE_PREFIX):
        maybe_image(code_para(line.strip()))
    else:
        p = doc.add_paragraph()
        add_runs(p, line.strip())
        maybe_image(p)
    i += 1
flush_table()
doc.save(DST)
print("已生成(含插图):", DST)
