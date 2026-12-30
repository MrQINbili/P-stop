# 高校学籍管理系统

数据库系统原理课程实训项目：Vue 3 管理端 + FastAPI 服务端 + SQL Server 2025。仅用于模拟校内办理，不接入学校、学信网或教育主管部门系统。

- 本文件给开发和联调看：怎么启动前端和后端开发模式、数据库脚本在哪、怎么跑检查。
- 面向直接使用系统的同学（安装、首次连接、导入演示数据、课堂操作）：见 [使用说明](docs/使用说明.md)。
- 全部设计与验收文档见 [文档索引](docs/README.md)，当前进度与验证记录见 [项目现状](docs/未完成事项.md)。

## 技术栈与目录

| 位置 | 职责 | 入口 |
|---|---|---|
| [apps/admin/](apps/admin/) | Vue 3 + TypeScript + Vite 管理端，Hash 路由 | `npm run dev` / `npm run build` |
| [services/api/](services/api/) | FastAPI、SQL Server 数据访问、首次配置向导、演示数据导入 | `python -m launcher` |
| [database/](database/) | 表、函数、视图、存储过程、迁移、种子和验收 SQL | 见「数据库脚本在哪里」 |
| [tools/](tools/) | 环境准备、网页打包、文档检查 | 见「测试与检查」 |
| [docs/](docs/) | 需求、接口、数据模型、部署、验收与使用说明 | [文档索引](docs/README.md) |
| [成品/](成品/) | 预构建网页包与离线答辩材料 | `一键启动.cmd` 优先使用网页包 |

环境要求：Windows x64 应用机；Python 3.15（由启动脚本准备的 uv 管理）；Node.js 24 与 npm（管理端开发、测试和构建）；SQL Server 2025（本机或另一台 Windows 主机）。Ubuntu 22.04 只用于将来的 Docker + Nginx 部署，见 [部署方案](docs/部署方案.md)。

## 本地开发

开发模式把前后端拆成两个本机进程，两个终端都要保持运行。

| 进程 | 地址 | 说明 |
|---|---|---|
| 后端 FastAPI（终端 A） | http://127.0.0.1:8000 | `--dev` 固定 8000，仅监听本机回环地址；不自动开浏览器，不热重载 |
| 前端 Vite（终端 B） | http://127.0.0.1:5173 | 端口被占用时直接报错；`/api` 原样代理到 8000 |

开发时浏览器访问 **5173**；8000 只提供 API，不提供开发页面。

下面的命令以 cmd 为例、从仓库根目录开始；终端 A 和终端 B 是两个独立的命令提示符窗口。

### 1. 首次准备依赖（仓库根目录）

```bat
一键启动.cmd --build-only
```

PowerShell 中写 `.\一键启动.cmd --build-only`。这一步会准备后端虚拟环境（Python 3.15 与 `requirements.txt` 锁定依赖），并确保管理端依赖和构建产物可用；需要联网下载 uv、Python 依赖或 Node。它只准备环境，不启动服务。

### 2. 启动后端（终端 A）

在仓库根目录打开终端 A，进入后端目录并启动：

```bat
cd services\api
.venv\Scripts\python.exe -m launcher --dev
```

启动后会打印后端地址和前端入口。没有保存数据库连接时，还会打印一个带 `#setup=<一次性令牌>` 的首次配置链接：

```text
开发模式后端已启动  http://127.0.0.1:8000
首次配置入口（请先启动 npm run dev）：http://127.0.0.1:5173/#setup=...
```

已有保存连接时打印 `前端开发地址（请先启动 npm run dev）：http://127.0.0.1:5173/`。数据库连接由启动器复用正式模式的连接设置；需要重新填写连接时，先停止服务，再到仓库根目录执行 `一键启动.cmd --configure`（会进入正式模式的配置页），完成后重新执行上面的开发命令。也可在启动前用环境变量 `CAMPUS_DB_CONNECTION` 传入 mssql-python 连接字符串，此时优先于保存的设置；真实凭据不要写进仓库。

- `--dev` 不自动重载后端，修改 Python 代码后按 `Ctrl+C` 再用原命令重启。
- 同一时间只允许一个启动器实例；已有正式或开发实例在运行时，`--dev` 会报错退出，需要先关闭原实例。
- 首次配置令牌只在当前进程有效，不要发给别人，也不要提交到仓库或截图里。

### 3. 启动前端（终端 B）

另开一个终端 B，从仓库根目录进入管理端并启动：

```bat
cd apps\admin
npm ci
npm run dev
```

首次安装或锁文件变化后需要 `npm ci`，已有匹配依赖时直接 `npm run dev`。看到 Vite 输出的 `Local: http://127.0.0.1:5173/` 后打开该地址访问。前端改动由 Vite 热更新；页面的 API 请求（`/api` 前缀）会代理到终端 A 的 8000 端口。

### 4. 开发模式与一键启动的区别

| | `launcher --dev` + `npm run dev` | `一键启动.cmd` 或 `.venv\Scripts\python.exe -m launcher` |
|---|---|---|
| 用途 | 日常开发、改代码、联调 | 课堂演示与日常使用 |
| 页面来源 | Vite 5173 实时提供 | FastAPI 托管预构建的 `dist` |
| 后端 | 固定 `127.0.0.1:8000`，手动重启 | `127.0.0.1` 随机回环端口，自动打开浏览器，重复启动只重新打开页面 |
| 数据库连接设置 | 同一份启动器保存的设置 | 同左 |

## 数据库脚本在哪里

全部在 [database/](database/)，目标数据库为 SQL Server 2025。

```text
database/
├─ schema/
│  ├─ 001_students.sql      10 张表及约束、索引（Role、SysUser、Department、Major、ClassGroup、Semester、Student、Registration、ChangeRequest、OperationLog）
│  ├─ 002_functions.sql     fn_LocalNow、fn_NextStatus
│  ├─ 003_views.sql         v_StudentRoster、v_RegistrationHistory、v_ChangeHistory
│  ├─ 004_students.sql      usp_CreateStudent、usp_RegisterStudent
│  └─ 005_changes.sql       usp_SubmitChange、usp_ReviewChange
├─ migrations/
│  └─ 001_admin_review.sql  审核约束升级（CK_ChangeRequest_Review）
├─ seed/
│  ├─ 001_initial.sql       初始角色与首位管理员
│  └─ 002_demo.sql          可选演示数据
├─ tests/
│  ├─ 001_constraints.sql
│  ├─ 002_workflow.sql
│  └─ 005_changes.sql
└─ verify.sql               数据库验收入口，依次执行上面的测试
```

### 什么时候执行哪个

| 场景 | 用什么 | 说明 |
|---|---|---|
| 首次建库、初始化 | 浏览器里的首次配置向导（推荐） | 启动器打开配置页，填写 SQL Server 主机/实例、专用库名和权限账号；有建库权限时自动新建并初始化，无建库权限时可先让管理员建好空白库。向导会在事务内执行上述 schema 与初始管理员脚本，并把连接设置加密保存给当前 Windows 用户。 |
| 手动建库或查看结构 | `database/schema` 下 001 → 005 整份按顺序执行 | 前提是专用空库；只装结构、函数、视图和过程，不创建登录账号。执行后仍要打开首次配置页填写管理员信息，由向导校验结构并写入初始角色和管理员。不要拿业务库或共享库当实验库。 |
| 旧版结构的升级 | [001_admin_review.sql](database/migrations/001_admin_review.sql) | 将旧的审核人限制替换为 `CK_ChangeRequest_Review`（允许管理员审核自己提交的申请）。启动器校验结构时会自动在事务内升级；手工处理旧库前先备份并验证回滚。 |
| 初始角色和管理员 | [001_initial.sql](database/seed/001_initial.sql) | 只由首次配置向导自动执行，脚本依赖向导传入的变量，不要单独手工执行。 |
| 演示数据 | 根目录 `一键导入演示数据.cmd`，或在 SSMS 对已初始化的**专用演示库**整份执行 [002_demo.sql](database/seed/002_demo.sql) | 可选。脚本可重复执行，会跳过已有数据，不重置已审批的申请；编号冲突时回滚，不覆盖原数据。 |
| 数据库验收 | 根目录 `验收数据库.cmd` | 需要 PATH 中有 Microsoft `sqlcmd.exe`，并在 SQL Server 2025 上另建一个空白测试库（Windows 集成认证）。脚本执行 `database/verify.sql`，安装结构、运行约束和流程测试、回滚测试数据但保留结构；拒绝非空库、系统库或非 2025 实例，不能当正式建库脚本用。 |

验收脚本会提示输入服务器实例和测试库名；等价的手动命令（在 `database` 目录执行）是：

```bat
sqlcmd.exe -S 服务器实例 -d 空白测试库 -E -b -I -f 65001 -i verify.sql
```

首次向导每一步的界面说明见 [使用说明](docs/使用说明.md)；实例、权限和回退细节见 [本机开发](docs/本机开发.md) 与 [部署方案](docs/部署方案.md)。修改表、函数、视图或过程时，同步修改 `database` 下的脚本和测试，并先在备份副本上验证。

## 测试与检查

### 文档检查（仓库根目录）

```bat
python tools\check_docs.py
```

检查文档相对链接、内联路径和 `docs` 索引；改了 README 或文档后以及提交前都要跑。提交前再执行 `git diff --cached --check`。

### 管理端（apps\admin）

```bat
cd apps\admin
npm test
npm run check
npm run build
```

`npm test` 运行 Node 测试（3 项）；`npm run check` 做 vue-tsc 类型检查；`npm run build` 会先 check 再 Vite 构建到管理端的 `dist`。修改管理端代码并准备发布时，还要在仓库根执行：

```bat
python tools\web_bundle.py --pack
```

它把新构建的 `dist` 和源码指纹打进 [网页包](成品/学籍管理网页.zip)，供 `一键启动.cmd` 直接还原；不改前端或只做本地开发时不需要每次重打包。

### 后端（services\api）

测试依赖在 `requirements-dev.txt`。先用 `一键启动.cmd --build-only` 准备环境，再安装测试依赖并运行：

```bat
cd services\api
.campus-runtime\uv-0.14.0\uv.exe pip sync --python .venv\Scripts\python.exe --require-hashes requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

测试使用隔离替身，不需要连接真实 SQL Server；数据库真实约束与流程的验证走上面的 `验收数据库.cmd`。后端改动后如果改了依赖，同步更新 `requirements.in`、锁文件和对应测试，并重新跑 `一键启动.cmd --build-only` 验证环境可复现。

## 更多文档

- [使用说明](docs/使用说明.md)：普通用户从零启动、首次连接 SQL Server、导入演示数据、课堂演示与常见问题。
- [本机开发](docs/本机开发.md)：环境检查、Windows 启动与验收步骤、前后端测试与定位问题。
- [部署方案](docs/部署方案.md)：Windows 运行环境、权限边界、回退与对外部署前置条件。
- [接口清单](docs/接口清单.md) · [数据模型](docs/数据模型.md) · [字段字典](docs/字段字典.md) · [验收标准](docs/验收标准.md) · [项目现状](docs/未完成事项.md) · [全部文档](docs/README.md)。
- 离线答辩稿：[slides/deck.html](slides/deck.html)，共 29 页，含实际运行界面截图，双击即可用浏览器放映；[成品/学籍管理系统.html](成品/学籍管理系统.html) 是带逐页图片的导出版。个人报告提纲见 [report/README.md](report/README.md)。
