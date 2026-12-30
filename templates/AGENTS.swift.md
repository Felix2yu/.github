# AGENTS.md（Swift 客户端模板）

把尖括号占位替换为本仓事实后放到仓库根。跨仓库契约以 `Felix2yu/.github` 为准，
尤其是 [`docs/code-style.md`](../docs/code-style.md)、[`docs/makefile.md`](../docs/makefile.md)、
[`docs/repo-baseline.md`](../docs/repo-baseline.md)、[`docs/dependabot.md`](../docs/dependabot.md)。

## 项目概览

- 一句话说明用途与运行形态：`<app>` 是 `<...>`，macOS `<26/27>` + Swift `<6.4>`，
  `<SwiftUI + AppKit / 纯命令行>` 应用，依赖 `<SwiftPM（Package.swift）/ XcodeGen（project.yml + xcodebuild）>`。
- 无 Go 后端、无 Docker 镜像：`docker` 目标按 `NO_DOCKER` 登记豁免；
  CI 若走 `xcode-27` runner，在 `check-repo-baseline.py` 的 `ci_exempt` 里写明理由。

## 目录

- `Package.swift` / `Package.resolved`（或 `project.yml` + `*.xcodeproj`）：依赖与工程定义
- `Sources/<模块>/`（或 `<App>/`）：应用与业务代码；测试在 `Tests/<模块>Tests/`（或 `<App>Tests/`）
- `.swift-format`：swift-format 配置，由 `Felix2yu/.github` 的 `templates/swift-format.json` 分发，
  **禁止逐仓手改**，要改先改模板再跑 `scripts/sync-format-baseline.py`
- `Makefile`：只做入口转发，构建细节放 `scripts/` 或 `Package.swift`
- `AGENTS.md` / `README.md`：文档声称的交付形态必须与实现一致

## 命令

```bash
make build   # swift build（或 xcodebuild）
make dev     # swift run <app>（或 open 构建产物）
make test    # swift test（离线样本，不访问账号）
make lint    # 编译期类型检查（swift build / xcodebuild）
make fmt     # xcrun swift-format format -i -r <源码目录>（写回）
make clean   # swift package clean（或清 DerivedData）
```

- 工具链自带 `swift-format`，统一用 `xcrun swift-format` 调用——`which swift-format` 在未把
  工具链 `usr/bin` 加进 PATH 的机器上会返回空，`command -v swift-format` 的判空分支会误判「未安装」。
- `lint` 不直接并入 `swift-format lint`：存量告警未清零前并入会让 `make lint` 恒红。
  需要严格检查时单开 `lint-strict`：

```makefile
lint-strict: lint
	@xcrun swift-format lint -r --strict <源码目录>
```

## Swift 代码约定

- 缩进 4 空格、行宽 120（`.swift-format` 已固定）；`make fmt` 后 `git status` 只应出现源码改动。
- 格式与 lint 规则以 `.swift-format` 为准：基础是 `swift-format` 6.4 默认规则，另开三条安全性检查
  `NeverForceUnwrap` / `NeverUseForceTry` / `NeverUseImplicitlyUnwrappedOptionals`。
  新增代码不要引入强制解包与 `try!`；需要失败路径时用 `guard let` / `do-catch` / 明确报错。
- `.swift-format` 的 `rules` 是**整表替换**：手写配置时漏列的规则等于关闭，增删规则请改模板后重新分发。
- 并发：默认 Swift 6 严格并发；UI 状态标 `@MainActor`，跨 actor 传递的类型满足 `Sendable`，
  共享可变状态不要用 `@unchecked Sendable` 绕过。
- 面向用户的文案用自然中文；错误提示说明「发生了什么 + 怎么办」，不要直接暴露底层错误原文给界面。

## 改动后自查

1. `xcrun swift-format lint -r --strict <源码目录>`（新增/修改的文件不应新增告警）
2. `make build`
3. `make test`
4. 涉及界面时附截图或离屏快照；涉及文件写入时验证往返（写入后重新读取/重新扫描仍能恢复）

## 不要做

- 不要手改 `.swift-format` / `.editorconfig` / `.gitattributes`（下次同步会被覆盖）。
- 不要为了少写几行而加入 `try!`、`as!` 或无解释的强制解包；测试里的 `XCTUnwrap` 不算。
- 不要把构建产物（`.build/`、`DerivedData/`、`*.xcodeproj/project.xcworkspace/xcuserdata`）提交进仓库。
- 不要用 `@unchecked Sendable` 或 `nonisolated(unsafe)` 掩盖并发告警，先检查隔离边界。
