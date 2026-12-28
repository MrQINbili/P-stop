"""从学籍数据表生成中文关系总图。使用 --check 核对已提交的 SVG。"""
import argparse
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "学籍ER图.svg"

# 每张卡片的网格位置、中文名和代表性属性。主键与关联由建表脚本校验。
CARDS = {
    "Department": (0, 0, "院系", "院系代码、名称"),
    "Major": (1, 0, "专业", "专业代码、名称"),
    "ClassGroup": (2, 0, "行政班", "班级代码、名称、入学年份"),
    "Student": (2, 1, "学生", "学号、姓名、入学日期、状态"),
    "Registration": (3, 1, "学期注册", "办理时班级、注册时间"),
    "Semester": (3, 2, "学期", "学期名称、起止日期"),
    "ChangeRequest": (1, 1, "异动申请", "类型、原班、目标班、审核状态"),
    "Role": (0, 3, "角色", "角色代码、名称"),
    "SysUser": (1, 3, "系统用户", "登录名、显示名称、启用标志"),
    "OperationLog": (2, 3, "操作日志", "操作时间、对象、事件、摘要"),
}

# 各边端点和折点由图中布局决定，同一对实体可存在不同含义的联系。
LINKS = [
    ("Department", "Major", "开设", "R", "L", []),
    ("Major", "ClassGroup", "设置", "R", "L", []),
    ("ClassGroup", "Student", "归属", "B", "T", []),
    ("ClassGroup", "ChangeRequest", "原班", "B1", "T", [(1012, 368), (585, 368)]),
    ("ClassGroup", "ChangeRequest", "目标班", "B2", "T1", [(1048, 436), (757, 436)]),
    ("ClassGroup", "Registration", "注册时所在班", "R", "T", [(1552, 217)]),
    ("Student", "ChangeRequest", "异动", "L", "R", []),
    ("Student", "Registration", "注册", "R", "L", []),
    ("Semester", "Registration", "所属学期", "T", "B", []),
    ("Role", "SysUser", "授权", "R", "L", []),
    ("SysUser", "OperationLog", "记录", "R", "L", []),
]
WIDTH, HEIGHT = 1800, 1300
W, H = 336, 134
INK, MUTED, ACCENT, PAPER = "#182D37", "#415767", "#006958", "#F6F7F4"
CARD = {"Student": "#123D46", "ChangeRequest": ACCENT}
FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif"
MONO = "Consolas,Menlo,monospace"


def origin(table):
    col, row = CARDS[table][:2]
    return 64 + col * 440, (150, 502, 720, 965)[row]


def port(table, side):
    x, y = origin(table)
    return {"T": (x + (81 if table == "ChangeRequest" else W//2), y),
            "T1": (x+253, y), "B": (x+W//2, y+H),
            "B1": (x+68, y+H), "B2": (x+104, y+H),
            "L": (x, y+67), "R": (x+W, y+67)}[side]


def draw(keys):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
           'role="img" aria-labelledby="title desc">',
           '<title id="title">大学学籍管理系统 E-R 图</title>',
           '<desc id="desc">院系下设专业和班级，学生参与学期注册和学籍异动。下方列出经办用户与业务的关联。</desc>',
           f'<rect width="100%" height="100%" fill="{PAPER}"/>']

    def label(x, y, text, size=20, color=INK, weight=500, anchor="start", font=FONT):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="{font}" '
                   f'font-weight="{weight}" font-size="{size}" text-anchor="{anchor}">{text}</text>')

    def shape(x, y, w, h, fill, radius=0, stroke="none"):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                   f'fill="{fill}" stroke="{stroke}"/>')

    def endpoint(pt, side, value):
        x, y = pt
        if side in ("T", "B", "B1", "B2", "T1"):
            label(x+10, y+(-9 if side.startswith("T") else 22), value, 17, MUTED, 600, font=MONO)
        else:
            left = side.startswith("L")
            label(x+(-8 if left else 8), y-9, value, 17, MUTED, 600, "end" if left else "start", MONO)

    label(64, 74, "大学学籍管理系统  /  E-R 图", 39, INK, 700)
    label(64, 116, "教学组织、学生档案与业务记录", 22, ACCENT, 700)
    label(1720, 70, "1  恰好一个　　 0..1  零或一个　　 0..N  零至多个", 22, INK, 600, "end")
    label(1720, 115, "连线两端标示实体数量 · PK 表示主键 · 仅列主要属性", 19, MUTED, 500, "end")
    for a, b, verb, start, end, bends in LINKS:
        points = [port(a, start), *bends, port(b, end)]
        path = " ".join(f"{x},{y}" for x, y in points)
        out.append(f'<polyline points="{path}" fill="none" stroke="{MUTED}" stroke-width="2"/>')
        optional = verb == "目标班"
        endpoint(points[0], start, "0..1" if optional else "1")
        endpoint(points[-1], end, "0..N")
        p, q = max(zip(points, points[1:]), key=lambda pair:
                   abs(pair[0][0]-pair[1][0]) + abs(pair[0][1]-pair[1][1]))
        x, y = (p[0]+q[0])//2, (p[1]+q[1])//2
        if p[1] == q[1] and not bends:
            label(x, y+19, verb, 18, MUTED, 600, "middle")
        else:
            width = 18 * len(verb) + 12
            shape(x-width//2, y-14, width, 28, PAPER)
            label(x, y+7, verb, 18, MUTED, 600, "middle")
    for table, (_, _, name, attributes) in CARDS.items():
        x, y = origin(table)
        dark = table in CARD
        color, second = ("white", "#D3EEE8") if dark else (INK, MUTED)
        shape(x, y, W, H, CARD.get(table, "white"), 12, "#BECBCB")
        label(x+18, y+36, name, 25, color, 700)
        label(x+W-18, y+35, table, 18, second if dark else ACCENT, 600, "end", MONO)
        shape(x+18, y+51, W-36, 1, "#65908D" if dark else "#D8E0DE")
        label(x+18, y+82, "PK  "+keys[table], 19, color, 600, font=MONO)
        label(x+18, y+113, attributes, 19, second)

    label(64, 418, "异动记录", 23, ACCENT, 700)
    label(64, 465, "申请时保存原班和学籍状态。", 21)
    label(64, 507, "仅转专业或转班需要目标班。", 21)
    label(64, 549, "同一学生最多有一笔待审申请。", 21)
    label(64, 741, "注册名册", 23, ACCENT, 700)
    label(64, 786, "学生与学期通过注册记录建立多对多联系。同一名学生在同一学期最多登记一次。", 21)
    label(64, 830, "注册时保留办理当时的班级，后续异动不改写已有注册记录。", 21)
    shape(64, 899, 1656, 1, "#CAD4D4")
    label(64, 940, "账号权限与业务经办", 22, ACCENT, 700)
    label(1400, 1006, "审核分工", 21, ACCENT, 700)
    label(1400, 1045, "管理员审核他人申请，", 20)
    label(1400, 1081, "驳回时不修改学生档案。", 20)
    label(64, 1142, "经办人外键", 23, INK, 700)
    label(235, 1142, "以下字段均引用系统用户的 user_id。每位用户可经办多条记录。", 19, MUTED)
    for i, (table, field, name, optional) in enumerate(OPERATORS):
        x, y = 64 + i%2 * 840, 1200 + i//2 * 65
        shape(x, y-35, 790, 1, "#CAD4D4")
        label(x, y, name, 19, INK, 600)
        label(x+126, y, table+"."+field, 19, MUTED, font=MONO)
        label(x+780, y, "0..1" if optional else "1", 19, ACCENT, 700, "end", MONO)
    out.append('</svg>')
    return "\n".join(out)+"\n"


OPERATORS = [
    ("Student", "created_by", "建档", False),
    ("Registration", "registered_by", "注册", False),
    ("ChangeRequest", "submitted_by", "提交申请", False),
    ("ChangeRequest", "reviewed_by", "审核", True),
]


def read_keys():
    sql = (ROOT / "database/schema/001_students.sql").read_text(encoding="utf-8")
    tables = dict(re.findall(r"CREATE TABLE dbo\.\[(\w+)\] \((.*?)\n\);", sql, re.S))
    if tables.keys() != CARDS.keys():
        raise ValueError("实体与建表脚本不一致")
    links = Counter((a, b) for a, b, *_ in LINKS)
    for table, field, _, optional in OPERATORS:
        links["SysUser", table] += 1
        null = "NULL" if optional else "NOT NULL"
        if f"{field} int {null} REFERENCES dbo.[SysUser](user_id)" not in tables[table]:
            raise ValueError(f"经办人约束有变动：{table}.{field}")
    foreign_keys = Counter((parent, table) for table, body in tables.items()
                           for parent in re.findall(r"REFERENCES dbo\.\[(\w+)\]", body))
    if links != foreign_keys:
        raise ValueError("关联与建表脚本不一致")
    return {table: re.search(r"\n +([a-z_]+) [^\n]+PRIMARY KEY", body)[1]
            for table, body in tables.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    svg = draw(read_keys())
    if check:
        if svg != OUTPUT.read_text(encoding="utf-8"):
            raise SystemExit("请运行 python3 tools/render_erd.py 更新 E-R 图")
    else:
        OUTPUT.write_text(svg, encoding="utf-8")
    print(f"E-R 图核对通过，{len(CARDS)} 个实体，{len(LINKS)+len(OPERATORS)} 个外键。")
