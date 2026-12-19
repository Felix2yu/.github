# AGENTS.md（Go 服务模板）

把尖括号占位替换为本仓事实后放到仓库根。跨仓库契约以 `Felix2yu/.github` 为准，
尤其是 [`docs/api-contract.md`](../docs/api-contract.md)、[`docs/backup.md`](../docs/backup.md)、
[`docs/makefile.md`](../docs/makefile.md)、[`docs/build-script.md`](../docs/build-script.md)。

## 项目概览

- 一句话说明用途与运行形态：`<app>` 是 `<...>`，Go `<1.27>` 单二进制，数据存 `<SQLite / PostgreSQL / 无>`。
- 前端：`<React 19 / Svelte 5>` + Vite + Tailwind v4，产物经 `//go:embed all:dist` 内嵌；
  包管理器固定 pnpm（`.nvmrc` + `packageManager` + `pnpm-lock.yaml` 三件套）。

## 目录

- `cmd/<app>/`：唯一 main 包；版本变量由 CI 用 `-X` 注入，必须保持被引用
- `internal/`：业务包（`api/`、`store/`、`config/` 等），禁止跨包反向依赖
- `web/`：前端工程；`dist/` 只提交 `.gitkeep`
- `scripts/build.sh`：唯一构建实现，Makefile 的 `build` 只调它
- `AGENTS.md` / `README.md`：文档声称的交付形态必须与实现一致

## 命令

```bash
make build / dev / test / lint / fmt / docker / clean
```

前端一律用 pnpm，禁止生成 `package-lock.json` / `yarn.lock` / `bun.lockb`。

## HTTP 契约（必须）

- 路由前缀统一 `/api`，路径小写 kebab-case，集合用复数，路径参数用 `{id}`，
  状态变更用 `POST /api/resources/{id}/verb`；新项目不选 gin/echo。
- 必须提供免鉴权 `GET /healthz`（不依赖数据库 / 外部服务）；存量健康路径保留为别名。
- 错误体统一 `{"error":"可直接展示给用户的中文文案"}`；状态码语义固定
  （400 / 401 / 403 / 404 / 405 / 409 / 413 / 422 / 429 / 500 / 502 / 503 / 504），
  禁止 200 携带业务错误。
- **5xx 绝不回传 `err.Error()`、SQL、路径或上游响应体**：原文只写服务端日志，
  对外统一「服务器内部错误，请稍后重试」。
- 鉴权：机器客户端优先 `Authorization: Bearer <token>`；浏览器会话 Cookie
  `HttpOnly` + `SameSite=Lax`，写请求校验同源 / CSRF；未配置令牌时写入口不得静默放开。
- 配置优先级：`flag > 环境变量 > 配置文件 > 默认值`；环境变量统一 `<APP>_` 前缀。

## 备份与构建

- 内嵌 SQLite 时提供 `backup` 子命令：在 `main()` 最前面拦截、只读打开、
  `VACUUM INTO` 后流式写 stdout（日志只走 stderr）；zip 产物清单统一
  `manifest.json` + 整数 `format_version`（初始 1）。
- Go 基线 `go 1.27`；`CGO_ENABLED=0`（SQLite 用 `modernc.org/sqlite`）。
- 前端产物构建后进 `go:embed` 目录，二进制自包含；`docker build` 装配式，不重复编译。

## 改动后自查

1. `gofmt -l ./cmd ./internal` 无输出
2. `go vet ./...`
3. `go test ./...`
4. `make lint` / 前端 `pnpm run check && pnpm run build`
5. 涉及容器或探针时确认 `/healthz` 免鉴权且 `HEALTHCHECK` 指向它

## 不要做

- 不要为统一而重命名存量 B 层引用的旧路径或错误信封；只收敛新增接口。
- 不要把 `err.Error()` 或驱动原文拼进 5xx 响应体。
- 不要在 handler 里手写另一套存储 / 抓取逻辑，统一走现有 service 层。
- 不要把用户可见文案写成翻译腔；界面文案用自然中文。
