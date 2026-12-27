# 停车场管理系统

数据库系统原理课程专业实践周小组项目。拟通过车位查询、车辆入场和出场登记追溯每次停车。

[项目现状](docs/未完成事项.md) · [课程原文](docs/课程实施方案.md) · [文档索引](docs/README.md) · [数据库设计](docs/数据模型.md) · [E-R 图](docs/停车场ER图.svg) · [个人报告](report/README.md) · [里程碑](plan/README.md) · [离线演示](slides/deck.html)

## 克隆后直接使用

- 双击 [成品里的答辩稿](成品/停车场管理系统.html) 离线放映，全套 26 页。第 2 页可直接选择章节，第 9 页可打开完整 E-R 图。方向键翻页，O 打开目录，A 全显，E 编辑，Ctrl 或 Cmd 加 S 导出副本。
- [逐页高清图片](成品/逐页图片/)按页码排列。[功能模块图](成品/逐页图片/04.png)、[停车流程](成品/逐页图片/05.png)、[部署架构](成品/逐页图片/07.png)和[独立 E-R 图](成品/停车场ER图.png)可用于报告。
- Windows 安装 Microsoft sqlcmd 后，双击[验收数据库.cmd](验收数据库.cmd)，输入 SQL Server 2025 实例与专用新空库名。使用 Windows 集成认证。请先读[运行与回退说明](docs/本机开发.md)。
- [数据库对象与调用约定](docs/数据模型.md)列出全部视图、函数和存储过程。源码静态检查与 Windows 实测状态见[项目现状](docs/未完成事项.md)。

## 技术选型

|部分|选定方案|分工与代价|
|---|---|---|
|管理网页|Vue 3|浏览器操作，需单独构建前端并联调接口|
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
│   ├── seed/                 # 初始化与脱敏演示数据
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
├── 验收数据库.cmd             # Windows 空库验收入口
├── tools/                    # 仓库检查与导图工具
├── AGENTS.md                 # 协作约定
└── .gitignore                # 排除凭据、备份与生成物
```

## 开发与交付

|用途|地址|位置|
|---|---|---|
|开发|本地文件|Mac|
|程序演示|待确认|Windows 应用机|
|数据库|实例待确认|另一台 Windows 主机|
|在线环境|未上线|无|

在 Mac 的仓库根执行 `python3 tools/check_docs.py`。演示稿只编辑 [HTML 源文件](slides/deck.html)，修改后在已装 Chrome 的开发机重新导出。导出工具使用 Node.js 和 playwright-core 1.58.2，在 tools 目录内执行以下命令。

```sh
cd tools
npm install --no-save --package-lock=false playwright-core@1.58.2
node export_slides.cjs --check
node export_slides.cjs
```

业务工程清单、安装与启动步骤在开发阶段补齐。前端依赖和构建缓存保留在前端工程，虚拟环境保留在后端工程。按[移交方案](docs/部署方案.md)转到 Windows 调试，按[验收清单](docs/验收标准.md)核对源码、数据库与个人报告。
