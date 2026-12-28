"""从本项目带中文行注释的建表脚本生成字段字典。"""
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sql = (root / 'database/schema/001_students.sql').read_text(encoding='utf-8')
target = root / 'docs/字段字典.md'
lines = [
    '# SQL Server 2025 字段字典',
    '供开发者和报告作者核对字段、必填条件、主外键和索引。',
    '请修改[建表源文件](../database/schema/001_students.sql)中的定义和中文注释，再运行 [生成工具](../tools/render_dictionary.py)。',
    '',
    'IDENTITY 为自增主键。业务日期精确到日，操作时间按郑州本地时间精确到秒。表内约束和索引保留 SQL 原文，业务规则见[数据模型](数据模型.md)。',
]
tables = re.findall(r'CREATE TABLE dbo\.\[(\w+)\] \( -- ([^\n]+)\n(.*?)\n\);', sql, re.S)
if len(tables) != sql.count('CREATE TABLE ') or not tables:
    raise ValueError('有表缺少中文标题或格式错误')
count = 0
for i, (name, title, body) in enumerate(tables, 1):
    lines += ['', f'## {i}. {title} · {name}', '',
              '|字段|类型|可空|键与引用|含义|', '|---|---|---|---|---|']
    constraints = []
    for row in body.splitlines():
        definition, _, note = row.strip().partition(' -- ')
        definition = definition.removesuffix(',')
        if not note:
            if not constraints and not definition.startswith(('CHECK ', 'UNIQUE ', 'FOREIGN KEY ')):
                raise ValueError(row)
            constraints.append(definition)
            continue
        field, kind, rest = definition.split(maxsplit=2)
        nullable = '否' if 'NOT NULL' in rest else '是'
        keys = ' '.join(rest.replace('NOT NULL', '').replace('NULL', '').split())
        keys = re.sub(r'REFERENCES dbo\.\[(\w+)\]\((\w+)\)', r'外键 → \1.\2', keys)
        lines.append(f'|{field}|{kind}|{nullable}|{keys or "—"}|{note}|')
        count += 1
    indexes = [s for s in sql.splitlines() if ' INDEX ' in s and f' ON dbo.[{name}]' in s]
    # 在表名和列清单间留空，避免被 Markdown 当作链接。
    if constraints or indexes:
        lines += ['', '```sql', *[s.replace('](', '] (') for s in constraints + indexes], '```']
content = '\n'.join(lines) + '\n'
if '--check' in sys.argv:
    if not target.exists() or target.read_text(encoding='utf-8') != content:
        raise SystemExit('字段字典与建表脚本不一致')
else:
    target.write_text(content, encoding='utf-8')
print(f'{len(tables)} 张表，{count} 个字段，{sql.count("REFERENCES ")} 条外键')
