# HTTP 接口契约（自研 Go 服务）

适用范围：工作区内提供 HTTP 服务的自研 Go 仓库；无 HTTP 的 CLI / 库见第三节末尾。
PWA 探活与容器 `HEALTHCHECK` 的落点见 [`docker.md`](docker.md)，备份子命令见
[`backup.md`](backup.md)，目录与构建见 [`project-structure.md`](project-structure.md)
与 [`build-script.md`](build-script.md)。

自检脚本：`python3 scripts/check-api-contract.py`（在本仓库根目录跑）。

---

## 一、分层与适用范围

| 层级 | 仓库 | 约束 |
|---|---|---|
| **A 新契约**（优先落地） | shenshi、qiansi、zhichang、mujian、fengyue、guanfu、chuanyan、siwu、youlv、tuqie | 新增 / 改动的接口遵守第二至四节；错误响应 5xx 不得回传内部错误细节 |
| **B 存量信封 / 兼容** | huozhi、qingye、qbhive、bili-history、chaxin、feixi、diarum、liuxia、yuexi、whoami、zhongmiao/server/push-relay、ntfy（上游 fork，只增 `/healthz` 别名） | 存量路径、响应信封冻结，不为统一而改名；必须提供 `/healthz` 别名、5xx 不得新增内部错误回传；新接口沿用本仓既有风格，整仓迁移时再切新契约 |
| **C 无 HTTP** | apprise、docker-db-auto-backup、liuying-engine、zero-report | 不适用本契约；只遵守 [`backup.md`](backup.md) 与 Makefile / 构建约定 |

> 为什么分层：A 层是仍在高频迭代、共享前端预设与 AI 协作的活跃服务，统一收益
> 可以直接兑现；B 层的路径与响应体已和既有前端、脚本、外部客户端绑死，强行改名
> 只会制造回归。存量冻结、增量收敛。

---

## 二、URL 与命名

1. **前缀**：统一 `/api`。版本只在发生破坏性变更时出现为 `/api/v2`，新项目不默认
   `/api/v1`；已有 `/api/v1` 的存量项目（chuanyan、diarum、guanfu、qiansi、feixi）
   保留现状，不再新增版本号。
2. **路径段**：小写 kebab-case（`saved-filters`、`cn-keywords`、`roll-over`），禁止
   snake_case（`video_info` 属 bili-history 存量冻结）与 camelCase。
3. **资源名**：集合用复数名词（`/api/tasks`、`/api/topics`、`/api/events`）。
4. **路径参数**：标准库与 chi 统一 `{id}`（`/api/tasks/{id}`）；gin / echo 存量
   `:id` 不改，新项目不选 gin/echo 作为路由层。
5. **动作子资源**：状态变更用 `POST /api/resources/{id}/verb`，动词小写、语义明确
   （`archive`、`restore`、`retry`、`toggle`、`done`、`skip`、`test`、`run`、
   `reorder`、`merge`）；批量入口用 `POST /api/resources/batch-...` 或
   `/api/resources/batch`。
6. **查询参数与 JSON 字段**：snake_case（`dry_run`、`library_id`、`from`/`to`），
   布尔查询参数接受 `1/true/0/false`，分页统一 `limit` + `offset`。

## 三、健康检查与运维端点

1. 每个 HTTP 服务**必须**提供 `GET /healthz`：
   - 免鉴权、不依赖数据库或外部服务（只证明进程可响应；就绪检查另设端点）；
   - 2xx，JSON `{"ok":true}` 或 `{"status":"ok"}`（存量可用纯文本 `ok`）；
   - 方法模式写 `GET /healthz`（Go 1.22+ ServeMux 的 GET 模式自动匹配 HEAD）。
2. 存量健康路径保留为别名，不删除：`/health`、`/api/health`、`/api/healthz`、
   `/api/v1/health`。容器探针、compose `healthcheck`、外部监控**新接入一律指向
   `/healthz`**。
3. `/metrics` 可选，按需暴露；新服务如提供，独立于 `/healthz`，且不默认放开敏感指标。
4. 无 HTTP 项目不适用：apprise、docker-db-auto-backup、liuying-engine、zero-report。
   `zhongmiao/server/push-relay` 使用独立 `/v1` 前缀，已有 `/healthz`，保留。

## 四、错误响应与状态码

1. **状态码先行**：语义由 HTTP 状态码表达，禁止 200 携带业务错误。映射固定：

   | 状态 | 语义 |
   |---|---|
   | 400 | 参数 / 请求体不合法（JSON、字段类型、越界） |
   | 401 | 未认证（缺令牌、令牌无效、会话过期） |
   | 403 | 已认证但无权 / 跨站写被拒 |
   | 404 | 资源不存在（统一中文文案，不区分“不存在 / 已删除”防枚举） |
   | 405 | 方法不允许 |
   | 409 | 状态 / 唯一约束冲突 |
   | 413 | 请求体或上传超限 |
   | 422 | 语义校验失败（可细分字段错误） |
   | 429 | 限流 / 口令尝试过多 |
   | 500 | 未预期的内部错误 |
   | 502 / 503 / 504 | 上游不可用 / 依赖不可用 / 上游超时 |

2. **A 层错误体**（新接口唯一形态）：

   ```json
   {"error":"可直接展示给用户的中文文案"}
   ```

   可附加稳定机器码 `"code":"snake_case"`，不得再套一层 `data`；成功响应直接返回
   资源 JSON（裸对象/数组），不加成功信封。已存在的定制错误体保持冻结：fengyue
   `{"detail":"..."}`、guanfu `{"code":500,"message":"..."}`、chuanyan
   `{"error":{"code":"...","message":"..."}}`、zhichang
   `{"error":"...","status":500}`。
3. **5xx 绝不回传内部细节**：`err.Error()`、SQL 文本、文件路径、上游响应体、
   堆栈只写服务端日志（带请求方法、路径、request id）。对外统一：
   - A 层：`{"error":"服务器内部错误，请稍后重试"}`（qiansi 保留“操作已完成 + 后
     续步骤失败”的前半句上下文，只追加通用后缀）；
   - B 层：沿用本仓错误格式，但 5xx 文案同样只给通用中文句。
4. **4xx** 文案面向用户、中文可读；数据库原文 / 英文驱动错误不得出现在 400/409。
5. 校验失败字段可附带 `fields` 映射；不要在错误体里返回接收到的敏感值。

## 五、鉴权约定

1. 机器客户端优先 `Authorization: Bearer <token>`（支持 API Key 的服务同样走
   Bearer，不新增自定义头）；`X-<App>-Token`、`?token=` 仅作为存量兼容保留。
2. 浏览器会话用 Cookie（`HttpOnly` + `SameSite=Lax`），写请求必须校验同源 / CSRF；
   `/healthz` 永远免鉴权。
3. 未配置令牌时的行为必须显式：本地自托管应用可默认关闭鉴权，但对外暴露或带写能力
   的入口（如 MCP）不得在无令牌时静默放行（qiansi 的 503 行为是参考实现）。

## 六、配置与 Go 基线

1. 配置优先级：`flag > 环境变量 > 配置文件 > 默认值`；环境变量统一带 `<APP>_` 前缀；
   敏感值只从环境变量或文件读，禁止提交仓库。
2. Go 基线：全部 Go 仓库统一 `go 1.27`（含 toolchain 行按各仓现约定；fork `ntfy`
   已于 P2 由 1.26 升到 1.27）；`apprise` 保留 `toolchain go1.27.4`，`zero-report`、
   `push-relay` 已由 Go 1.22 升至 1.27，观察项清零。
3. 环境变量前缀：各仓应用自身配置统一 `<APP>_` 前缀；老项目升级时**保留旧名称作为
   兼容回退**（`<APP>_<KEY>` 优先，其次旧名），并在 README 写明。已登记例外：
   - 跨工具 / 容器协议变量保持原名：`BACKUP_SQLITE_CMD`、`BACKUP_SQLITE_EXT`、`PUID`、
     `PGID`、`TZ` 等；
   - 上游集成与代理共享的凭据变量沿用对应服务或共享约定：`guanfu` 的
     `<SOURCE>_BASE_URL` / `<SOURCE>_API_KEY` / `APPRISE_*`、`liuying-engine` 与
     `bili-history` 对齐的 `SESSDATA` / `BILI_JCT` 等、`apprise` 上游 fork 自带变量；
   - `docker-db-auto-backup` 的部署变量（`BACKUP_DIR`、`NOTIFY_URLS`、`KOPIA_*` 等）
     属工具级契约，保留原名。
4. 构建入口与七目标 Makefile 约定见 [`makefile.md`](makefile.md) 与
   [`build-script.md`](build-script.md)，不在此重复。
5. 新项目默认从 [`../templates/AGENTS.md`](../templates/AGENTS.md) 起步，写入目录、
   命令、HTTP 契约摘要与改动后自查；所有自研仓库均应具备 `AGENTS.md`（存量缺失的
   已补齐）。

## 七、备份契约

应用自导出 `backup` 子命令、`stdout` / `stderr` 分工、`VACUUM INTO` 与 exec 身份见
[`backup.md`](backup.md)。补一条清单约定：

- zip 备份内的 JSON 清单（如 `manifest.json`）必须带整数格式版本字段，新实现统一用
  `manifest.json` + `format_version`（初始 `1`），恢复端遇到未知版本必须拒绝执行；
- 现有例外冻结：shenshi 的 `shenshi-backup.json` 用 `version: 1`、qiansi 的纯流式
  zip 无清单（同版本应用导入）——不追溯改名，布局变更时必须升级版本号并校验；
- 清单可含 `created_at`（RFC3339）与 `files[]`（`name` / `size` / `sha256`），
  不强制所有应用补齐，但凡写入就必须与包内文件一致。

## 八、自检与例外登记

```bash
python3 scripts/check-api-contract.py            # 全部仓库
python3 scripts/check-api-contract.py shenshi    # 只看指定仓库
```

脚本检查三类事实：所有 HTTP 服务仓是否注册了 `/healthz`、各仓是否具备 `AGENTS.md`、
`go.mod` 的 Go 基线是否达到 `1.27`。接口路径、错误体与 5xx 脱敏仍以代码评审 +
各仓测试为准；无 HTTP 仓与豁免项登记在脚本 `REPOS` 表。fork 仓 `ntfy` 自 2026-12 P2
起纳入（只增 `/healthz` 与通用错误文案，不改上游路由；`/healthz` 采用
`r.URL.Path == "/healthz"` 分支，脚本 `ROUTE_RE` 已支持该写法）。
