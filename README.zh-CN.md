# Checkout Atlas · 跨平台检出兼容性工作台

[English](README.md) · [直接打开交互示例](https://master-626.github.io/checkout-atlas/demo.html) · [观看实录](https://master-626.github.io/checkout-atlas/#watch) · [下载发行物](https://github.com/Master-626/checkout-atlas/releases)

![Checkout Atlas 工作台实景](docs/media/cover.png)

发布前，维护者需要分清三个问题：**这次 PR 有没有新增风险？风险在哪次提交进入了发布分支？还有哪些旧问题、由谁跟进？** Checkout Atlas 把基线闸门、Git 真实历史、SQLite 治理记录和可双击打开的离线 HTML 放进同一条工作流。不依赖服务器，不执行被审计仓库的代码。

### 从一次失败到可交接的报告

需要 Python 3.10+、Git 2.45+。下载 Release 中的 wheel 后用 pip 安装，或用 `python checkout-atlas.pyz` 代替下面的 `checkout-atlas`。在可信的本项目源代码目录可直接运行：

```sh
python -m pip install --no-index --no-deps .
python examples/history_demo.py relay.git
checkout-atlas gate --repo relay.git --base release-base --head release-candidate
# 退出 1：目录大小写冲突、目录名末尾的点、导出文件名中的冒号。
checkout-atlas gate --repo relay.git --base release-base --head release-fixed
# 退出 0：三个新增风险均已修复；仍有一个继承的设备保留名。
checkout-atlas index --repo relay.git --ref main --db relay.sqlite
checkout-atlas query --db relay.sqlite --state active
checkout-atlas report --db relay.sqlite --out handoff.html
```

双击 HTML，按状态/规则或路径筛选，点选风险与提交交叉核对。交互不需要联网。Relay 是人为构造的示例，不是真实用户项目；八个第一父提交和一个侧线提交均为真实、可重复生成的 Git 对象。[OrFeed 真实公开案例](docs/case-study/README.md) 独立于演示数据。

### 日常使用

- **PR/暂存区**：对比两个明确指定的 Git 树，或用 `gate --staged --base HEAD` 检查整个暂存区，不读取未暂存内容。退出码 0 无新增、1 有新增、2 无法比较。未指定基线表示全量检查。可复用 Action 及 `pull_request` 配置见 [英文 README](README.md#pull-request-gate)。
- **历史归因**：`index --ref main --limit 200 --db release.sqlite` 只沿第一父线比较，合并提交表示问题在此进入这条线，并不指认原作者。遇到浅克隆或扫描窗口，只说「已观察到」，不虚构引入提交。使用 `runs` 查询各次采样，以 `--run` 指定要导出的历史。
- **治理**：用 `query --db release.sqlite --state active` 复制完整 ID；大型结果可用 `--limit N --offset N` 分页（默认仍返回全部匹配项），运行 `triage --db release.sqlite --id ID --status planned --owner release --note "下次打包前重命名"`。处置可设 open、planned、accepted；`log --db release.sqlite --id ID` 返回变更记录。处置不会给新问题开绿灯。
- **交接**：HTML 或 JSON 会包含路径、提交摘要及当前治理备注，外发前应审阅。修改处置后用 `report --force` 重新导出。SQLite 是维护者的本地可信状态，不要直接打开他人提供的数据库。

### 边界与实现

覆盖大小写/Unicode 等价、Windows 设备保留名、禁用字符、末尾空格或点、非 UTF-8 名称；不是文件系统模拟器，不判断完整路径长度、依赖、构建、安装器、符号链接目标或子模块内部文件。工作树和暂存区是不同输入。分支被改写后旧快照仍可复核；同一索引只属于同一仓库位置和规则版本。

[架构与失败恢复](docs/architecture.md) · [历史语义与 SQL](docs/history.md) · [可复现构建和测试](CONTRIBUTING.md)。MIT 许可，保留内置 Git Pathgate 模块原始声明。本项目使用 AI 辅助开发及文档编写；截图和视频来自实际运行。
