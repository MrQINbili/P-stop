"""检查实训文档的本地链接、目录引用与索引覆盖。"""
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[1]
index = root / "docs/README.md"
documents = [*root.glob("*.md")]
for folder in ("docs", "assets", "report", "plan"):
    documents.extend((root / folder).glob("*.md"))

errors = []
indexed = set()
count = 0
for doc in documents:
    body = doc.read_text(encoding="utf-8")
    for link in re.findall(r"\]\(([^)]+)\)", body):
        url = urlsplit(link)
        if url.scheme or not url.path:
            continue
        target = (doc.parent / unquote(url.path)).resolve()
        if not target.is_relative_to(root) or not target.exists():
            errors.append(f"{doc.name} 缺失本地目标 {link}")
        if doc == index:
            indexed.add(target)
        count += 1
    for path in re.findall(r"\x60([^\x60\s]+/[^\x60\s]*)\x60", body):
        if not (root / path).exists():
            errors.append(f"{doc.name} 缺失仓库路径 {path}")

for doc in index.parent.glob("*.md"):
    if doc != index and doc not in indexed:
        errors.append(f"索引缺少 {doc.name}")

if errors:
    raise SystemExit("\n".join(errors))
print(f"通过，已检查 {len(documents)} 份文档、{count} 个本地链接及文档索引。")
