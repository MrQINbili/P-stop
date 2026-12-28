"""把 Vite 生成的网页随源码交付；源码有变动时交回本地构建流程。"""
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
ADMIN = ROOT / 'apps/admin'
DIST = ADMIN / 'dist'
BUNDLE = ROOT / '成品/学籍管理网页.zip'


def fingerprint():
    inputs = [ADMIN / name for name in ('index.html', 'package.json', 'package-lock.json',
                                         'tsconfig.json', 'vite.config.ts')]
    for directory in ('src', 'public'):
        inputs.extend(p for p in (ADMIN / directory).rglob('*') if p.is_file() and not p.name.startswith('.'))
    digest = hashlib.sha256()
    for path in sorted(inputs, key=lambda f: f.relative_to(ADMIN).as_posix()):
        digest.update(path.relative_to(ADMIN).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).digest())
    return digest.hexdigest().encode()


def pack():
    if not (DIST / 'index.html').is_file():
        raise SystemExit('请先构建网页。')
    with ZipFile(BUNDLE, 'w') as archive:
        archive.comment = fingerprint()
        for f in sorted(DIST.rglob('*')):
            if f.is_file() and not f.name.startswith('.'):
                archive.writestr(ZipInfo(f.relative_to(DIST).as_posix()), f.read_bytes(), ZIP_DEFLATED)


def restore():
    if not BUNDLE.is_file():
        return False
    with ZipFile(BUNDLE) as archive:
        if archive.comment != fingerprint():
            return False
        if 'index.html' not in archive.namelist() or archive.testzip():
            raise ValueError('网页包校验失败，请重新获取完整项目。')
        for item in archive.infolist():
            target = (DIST / item.filename).resolve()
            if not target.is_relative_to(DIST.resolve()):
                raise ValueError('网页包路径异常。')
            content = archive.read(item)
            if not target.is_file() or target.read_bytes() != content:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
    return True


if __name__ == '__main__':
    if sys.argv[1:] == ['--pack']:
        pack()
    elif sys.argv[1:] == ['--restore']:
        sys.exit(0 if restore() else 2)
    else:
        sys.exit('web_bundle.py --pack | --restore')
