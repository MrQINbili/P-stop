"""从停车场数据表生成中文关系总图。使用 --check 核对已提交的 SVG。"""
import argparse
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "停车场ER图.svg"

# 每张卡片的网格位置、中文名和代表性属性。主键与关联由建表脚本校验。
CARDS = {
    "ChargingRule": (0, 0, "收费规则", "免费时长、起步价、周期上限"),
    "Space": (2, 0, "车位", "车位编号、服务状态"),
    "ParkingArea": (3, 0, "停车区域", "区域编号、区域名称"),
    "VehicleType": (0, 1, "车辆类型", "类型名称"),
    "Vehicle": (1, 1, "车辆", "车牌号码"),
    "ParkingRecord": (2, 1, "停车记录", "入场时间、出场时间、应收金额"),
    "Payment": (3, 1, "收款流水", "金额、收款渠道、收款时间"),
    "CardPackage": (0, 2, "月卡套餐", "套餐名称、期限、价格"),
    "MonthlyCard": (1, 2, "月卡", "绑定车辆、停用时间"),
    "CardTerm": (2, 2, "月卡有效期", "生效时间、到期时间"),
    "Role": (0, 3, "角色", "角色名称"),
    "SysUser": (1, 3, "系统用户", "登录名、账号状态"),
    "OperationLog": (2, 3, "操作日志", "操作内容、操作时间"),
}
# 左、上、右、下四边上的连线端点，以及需要绕行的拐点。
LINKS = [
    ("VehicleType", "ChargingRule", "制定", "T", "B", []),
    ("VehicleType", "CardPackage", "提供", "B", "T", []),
    ("VehicleType", "Vehicle", "分类", "R", "L", []),
    ("ChargingRule", "ParkingRecord", "计费", "R", "L1", [(892, 217), (892, 416)]),
    ("ParkingArea", "Space", "包含", "L", "R", []),
    ("Space", "ParkingRecord", "分配", "B", "T", []),
    ("Vehicle", "ParkingRecord", "停放", "R", "L", []),
    ("Vehicle", "MonthlyCard", "绑定", "B", "T", []),
    ("MonthlyCard", "ParkingRecord", "减免", "R1", "L2", [(892, 656), (892, 508)]),
    ("MonthlyCard", "CardTerm", "办理", "R", "L", []),
    ("CardPackage", "CardTerm", "选用", "B", "B", [(232, 819), (1112, 819)]),
    ("ParkingRecord", "Payment", "收款", "R", "L", []),
    ("CardTerm", "Payment", "收款", "R", "B", [(1552, 697)]),
    ("Role", "SysUser", "授权", "R", "L", []),
    ("SysUser", "OperationLog", "记录", "R", "L", []),
]

WIDTH, HEIGHT = 1800, 1300
W, H = 336, 134
INK, MUTED, ACCENT, PAPER = "#182D37", "#415767", "#006958", "#F6F7F4"
CARD = {"ParkingRecord": "#123D46", "Payment": ACCENT}
FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif"
MONO = "Consolas,Menlo,monospace"


def origin(table):
    col, row = CARDS[table][:2]
    return 64 + col * 440, (150, 390, 630, 906)[row]


def port(table, side):
    x, y = origin(table)
    return {"T": (x+W//2, y), "B": (x+W//2, y+H),
            "L": (x, y+67), "R": (x+W, y+67),
            "L1": (x, y+26), "R1": (x+W, y+26), "L2": (x, y+118)}[side]


def draw(keys):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
           'role="img" aria-labelledby="title desc">',
           '<title id="title">停车场管理系统 E-R 图</title>',
           '<desc id="desc">车辆、车位与规则关联一次停车。停车记录或月卡有效期可产生一笔收款。下方列出经办用户与业务的关联。</desc>',
           f'<rect width="100%" height="100%" fill="{PAPER}"/>']

    def label(x, y, text, size=20, color=INK, weight=500, anchor="start", font=FONT):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="{font}" '
                   f'font-weight="{weight}" font-size="{size}" text-anchor="{anchor}">{text}</text>')

    def shape(x, y, w, h, fill, radius=0, stroke="none"):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                   f'fill="{fill}" stroke="{stroke}"/>')

    def endpoint(pt, side, value):
        x, y = pt
        if side in ("T", "B"):
            label(x+10, y+(-9 if side=="T" else 22), value, 17, MUTED, 600, font=MONO)
        else:
            left = side.startswith("L")
            label(x+(-8 if left else 8), y-9, value, 17, MUTED, 600, "end" if left else "start", MONO)

    label(64, 74, "停车场管理系统  /  E-R 图", 39, INK, 700)
    label(64, 116, "停车业务与月卡收费", 22, ACCENT, 700)
    label(1720, 70, "1  恰好一个　　 0..1  零或一个　　 0..N  零至多个", 22, INK, 600, "end")
    label(1720, 115, "连线两端标示实体数量 · PK 表示主键 · 仅列主要属性", 19, MUTED, 500, "end")
    for a, b, verb, start, end, bends in LINKS:
        points = [port(a, start), *bends, port(b, end)]
        path = " ".join(f"{x},{y}" for x, y in points)
        out.append(f'<polyline points="{path}" fill="none" stroke="{MUTED}" stroke-width="2"/>')
        optional = b == "Payment" or (a, b) == ("MonthlyCard", "ParkingRecord")
        endpoint(points[0], start, "0..1" if optional else "1")
        endpoint(points[-1], end, "0..1" if b == "Payment" else "0..N")
        p, q = max(zip(points, points[1:]), key=lambda pair:
                   abs(pair[0][0]-pair[1][0]) + abs(pair[0][1]-pair[1][1]))
        x, y = (p[0]+q[0])//2, (p[1]+q[1])//2
        if p[1] == q[1] and not bends:
            label(x, y+19, verb, 18, MUTED, 600, "middle")
        else:
            shape(x-25, y-14, 50, 28, PAPER)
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

    label(1400, 762, "收款来源二选一", 21, ACCENT, 700)
    label(1400, 798, "每笔款项仅收取停车费", 20)
    label(1400, 828, "或月卡办理费。", 20)
    shape(64, 855, 1656, 1, "#CAD4D4")
    label(64, 888, "账号权限与业务经办", 22, ACCENT, 700)
    label(1400, 938, "月卡归属校验", 21, ACCENT, 700)
    label(1400, 976, "停车记录引用月卡时，", 20)
    label(1400, 1006, "车辆与月卡必须同时匹配。", 20)
    label(64, 1101, "经办人外键", 23, INK, 700)
    label(235, 1101, "以下字段均引用系统用户的 user_id。每位用户可经办多条记录。", 19, MUTED)
    for i, (table, field, name, optional) in enumerate(OPERATORS):
        x, y = 64 + i%3 * 568, 1158 + i//3 * 75
        shape(x, y-35, 536, 1, "#CAD4D4")
        label(x, y, name, 19, INK, 600)
        label(x+94, y, table+"."+field, 18, MUTED, font=MONO)
        label(x+530, y, "0..1" if optional else "1", 18, ACCENT, 700, "end", MONO)
    out.append('</svg>')
    return "\n".join(out)+"\n"


OPERATORS = [
    ("ParkingRecord", "entered_by", "入场", False),
    ("ParkingRecord", "exited_by", "出场", True),
    ("Payment", "collected_by", "收款", False),
    ("ChargingRule", "published_by", "发布费率", False),
    ("CardTerm", "handled_by", "办理月卡", False),
    ("MonthlyCard", "disabled_by", "停用月卡", True),
]


def read_keys():
    sql = (ROOT / "database/schema/001_parking.sql").read_text(encoding="utf-8")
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
