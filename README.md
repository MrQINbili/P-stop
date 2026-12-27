# 停车场管理系统

数据库系统原理课程专业实践周小组项目。Vue 3 管理网页、FastAPI 与 SQL Server 2025 共同处理车位、进出场、收费、月卡和对账。

[项目现状](docs/未完成事项.md) · [课程原文](docs/课程实施方案.md) · [文档索引](docs/README.md) · [数据库设计](docs/数据模型.md) · [E-R 图](docs/停车场ER图.svg) · [个人报告](report/README.md) · [里程碑](plan/README.md) · [离线演示](slides/deck.html)

## Windows 一键启动

1. 在 Windows x64 上把仓库克隆到可写目录，保持首次联网。准备好可连接的 SQL Server 2025 实例。
2. 双击根目录的 [一键启动.cmd](一键启动.cmd)。脚本自动准备运行环境并打开浏览器。无需手动启动前端、后端或逐个导入 SQL 文件。
3. 填入服务器实例和专用数据库名，选择 Windows 身份验证或 SQL Server 登录。首次建库需要相应权限。按提示创建管理员，已有项目库直接使用原账号登录。
4. 进入“区域与车位”新增区域并批量建位。需要月卡时，在“费率与套餐”添加真实套餐。系统只预置小型车费率，不生成车位或营业数据。

以后双击同一文件即可。保持启动窗口开启，按 Ctrl+C 停止。更换数据库时先停止服务，在项目目录的命令提示符运行 `一键启动.cmd --configure`。详见[启动、重连与故障处理](docs/本机开发.md)。

## 课程材料与独立验收

- 双击 [成品里的答辩稿](成品/停车场管理系统.html) 离线放映，全套 26 页。第 2 页可直接选择章节，第 9 页可打开完整 E-R 图。方向键翻页，O 打开目录，A 全显，E 编辑，Ctrl 或 Cmd 加 S 导出副本。
- [逐页高清图片](成品/逐页图片/)按页码排列。[功能模块图](成品/逐页图片/04.png)、[停车流程](成品/逐页图片/05.png)、[部署架构](成品/逐页图片/07.png)和[独立 E-R 图](成品/停车场ER图.png)可用于报告。
- 仅在需要独立验收 SQL 时安装 Microsoft sqlcmd，使用另一空白库，双击[验收数据库.cmd](验收数据库.cmd)，输入 SQL Server 2025 实例与专用新空库名。使用 Windows 集成认证。请先读[运行与回退说明](docs/本机开发.md)。
- [数据库对象与调用约定](docs/数据模型.md)列出全部视图、函数和存储过程。源码静态检查与 Windows 实测状态见[项目现状](docs/未完成事项.md)。

## 技术选型

|部分|选定方案|分工与代价|
|---|---|---|
|管理网页|Vue 3|TypeScript 与 Vite 构建，由服务端同源提供|
|服务端|Python + FastAPI|集中处理入场、出场及数据库访问，需在 Windows 验证依赖|
|数据存储|SQL Server 2025|独立主机保存数据，需检查跨机连接和恢复能力|

采用单仓库，便于一次提交同时追踪页面、接口、表结构和报告。Windows 是运行环境，交互入口为浏览器，无需另建桌面应用工程。

## 仓库结构

```text
.
├── apps/                     # 用户端工程
│   └── admin/                # Vue 3 管理网页，工程清单与锁文件在此维护
│       ├── public/           # 网页专用静态资源
│       ├── src/              # 页面源码
│       │   ├── api/          # FastAPI 请求
│       │   ├── components/   # 复用控件
│       │   └── views/        # 业务页面
│       └── tests/            # 网页交互测试
├── services/                 # 服务端工程
│   └── api/                  # Python 依赖清单与 FastAPI 工程
│       ├── app/              # 服务源码
│       │   ├── routers/      # 请求入口
│       │   ├── services/     # 业务规则与事务
│       │   └── db/           # SQL Server 数据访问
│       └── tests/            # 接口与集成测试
├── database/                 # SQL Server 数据库源文件
│   ├── schema/               # 表、约束及迁移
│   ├── seed/                 # 管理员、岗位与已确认的小型车费率
│   ├── queries/              # 查询与核对脚本
│   └── tests/                # 完整性与事务测试
├── assets/                   # 公共资源母版
│   ├── logo/                 # 标志
│   ├── font/                 # 字体
│   ├── icon/                 # 图标
│   └── image/                # 共用图片
├── docs/                     # 课程要求、设计和验收
├── report/                   # 每人手写报告提纲
├── plan/                     # 里程碑与分工
├── slides/                   # 离线汇报
├── 成品/                     # 可直接放映的单文件与 PNG 图片
├── 一键启动.cmd               # 安装依赖、启动应用并打开浏览器
├── 验收数据库.cmd             # Windows 空库验收入口
├── tools/                    # 仓库检查与导图工具
├── AGENTS.md                 # 协作约定
└── .gitignore                # 排除凭据、备份与生成物
```

## 开发与交付

|用途|地址|位置|
|---|---|---|
|开发|本地文件|Mac|
|程序演示|127.0.0.1 动态端口|Windows 应用机|
|数据库|实例待确认|另一台 Windows 主机|
|在线环境|未上线|无|

在 Mac 的仓库根执行 `python3 tools/check_docs.py`。演示稿只编辑 [HTML 源文件](slides/deck.html)，修改后在已装 Chrome 的开发机重新导出。导出工具使用 Node.js 和 playwright-core 1.58.2，在 tools 目录内执行以下命令。

```sh
cd tools
npm install --no-save --package-lock=false playwright-core@1.58.2
node export_slides.cjs --check
node export_slides.cjs
```

前端依赖和构建缓存保留在前端工程，虚拟环境保留在后端工程。按[移交方案](docs/部署方案.md)转到 Windows 调试，按[验收清单](docs/验收标准.md)核对源码、数据库与个人报告。
