# 跨仓库统一治理变更说明（P1）

- 日期：2026-12-19
- 范围：`.github` 契约仓 + 22 个自研 Go 仓库（共 24 条本地提交，未推送）
- 前置：P0（`/healthz` 统一入口、5xx 内部错误脱敏、契约文档与自检脚本骨架）
- 依据：[`api-contract.md`](api-contract.md) 第六、八节

## 一、变更目标与原则

P0 解决了「健康检查入口不统一」与「5xx 泄露内部错误」。P1 继续收敛四类存量不一致：

1. **4xx 仍透出内部原文**：JSON 解码、数据库驱动、上游服务的 `err.Error()` 被直接拼进 400/409 响应；
2. **老项目环境变量无前缀**：与契约要求的 `<APP>_` 前缀冲突，跨应用部署时容易撞名；
3. **`AGENTS.md` 缺失**：10 个仓库没有本地协作约束（目录、命令、契约摘要、自查）；
4. **Go 基线滞后**：`apprise` 停在 1.26，`zero-report`、`push-relay` 停在 1.22。

兼容原则：

- 存量 API 路径、响应信封、既有前端与外部客户端保持可用，不为统一而改名；
- 老项目环境变量**新增 `<APP>_` 前缀，同时保留旧名作为回退**（新名优先，旧名其次），README 写明；
- 状态码只修正明显错位：业务校验归 4xx 并保留中文文案，内部 / 上游 / 驱动错误归 5xx 且只给通用文案；
- 跨工具 / 容器协议变量（`BACKUP_SQLITE_*`、`PUID`、`PGID`、`TZ` 等）与上游集成凭据保持原名，登记在契约文档例外清单。

## 二、变更总览

| 主题 | 涉及仓库 | 结果 |
|---|---|---|
| 4xx/5xx 错误脱敏 | qiansi、zhichang、mujian、fengyue、guanfu、chuanyan、youlv、tuqie、chaxin、feixi、diarum | 业务校验错误与内部错误类型分离；内部/驱动/上游原文只写日志；JSON 解析失败统一固定文案；测试断言同步 |
| 环境变量前缀 | qingye、liuxia、bili-history、chaxin、mujian、huozhi、diarum | 统一 `<APP>_` 前缀（huozhi AI 为 `HUOZHI_AI_`），旧名兼容回退；Dockerfile / compose / Makefile / README / `.env.example` / 测试同步 |
| `AGENTS.md` 补齐 | qbhive、chaxin、feixi、liuxia、yuexi、whoami、docker-db-auto-backup、liuying-engine、zero-report、zhongmiao/server/push-relay | 按 `.github/templates/AGENTS.md` 写入项目概览、目录、命令、契约摘要、改动后自查与禁止项，共 10 仓（部分仓库与上述主题合并提交） |
| Go 1.27 基线 | apprise、zero-report、zhongmiao/server/push-relay | 观察项清零，全部自研 Go 仓 ≥ 1.27 |
| 契约与自检 | `.github` | 自检扩展为 `/healthz` + `AGENTS.md` + Go 基线三类；文档更新 §6/§8 与例外登记；README 现状快照同步 |

## 三、4xx / 5xx 错误脱敏

### 3.1 统一做法

- 被调包 / 服务层定义专用校验错误类型（`ValidationError` / `InvalidInputError` / `apperr.Validation` 等），API 层判定：
  - 命中校验错误 → 保留原 4xx 与面向用户的中文文案；
  - 其余错误 → 写服务端日志（含请求方法、路径或业务上下文），对外只返回通用中文文案（4xx 或 5xx）。
- JSON 请求体解析失败统一改为固定文案（如「请求体不是合法 JSON」「请求体解析失败」），不再拼接 `json: cannot unmarshal ...` 等语法细节。
- 面向用户的业务校验中文文案原样保留，不做机械改写。
- 测试中依赖旧英文断言的地方同步改为新文案或新状态码。

### 3.2 逐仓变更

| 仓库 | 关键改动 | 可感知行为变化 |
|---|---|---|
| **qiansi** | `api.go` 提取固定的 `errBadJSON`；备份上传/打开/结构校验、表单解析、vCard、导出明细解析改为固定中文文案 | 400 响应不再带 JSON 语法或底层原文；状态码不变 |
| **zhichang** | 新增 `internal/api/errors.go`（`writeQueryError`）与 `internal/store/postgres/errors.go`（`ValidationError` / `Validationf` / `IsValidation`）；查询/汇总/删除/目标层改用校验错误；HAE 载入错误中文化 | 非法日期查询参数返回 400（原 500）；未登记指标等校验 400（原 500）；`context canceled` 等内部错误 500（原 400）；5xx/4xx 不再回传驱动原文 |
| **mujian** | 新增 `internal/db/errors.go`；合并/场馆/自动补全/字段/回收站改用校验错误；备份新增 `ErrInvalidName` / `ErrNotFound`；handlers 新增 `jsonValidationErr` / `jsonBadForm`，zip / JSON 导入解析固定中文 | 合并、场馆、回收站等校验返回 400/404 可读中文；备份下载不存在 404、名称不合法 400；内部/导入解析失败 500 且不拼接原文 |
| **fengyue** | 新增 `internal/apperr`（`Validation` / `New` / `Errorf` / `IsValidation`）；store 固定校验文案改用 `apperr`；api 新增 `writeRequestError` / `errorReason`；库冲突、cron 非法等给出可读中文；任务回执 `reason` 走 `errorReason` | 校验错误 400 保留原文；内部错误 500 通用文案；任务逐条回执不再泄出内部错误 |
| **guanfu** | 请求体、导入、设置解析错误固定文案；导入 `UpsertEvent` 失败原因改日志 + 通用提示；地址解析错误中文化 | 400 错误不再拼接解析或上游原文；导入失败仍逐条返回但原因为通用中文 |
| **chuanyan** | `ParseActions` 与 ingress JSON 错误固定英文文案（沿用本仓英文响应风格）；`ValidateTags` 等既有固定校验文案保留 | 400 不再带 `json:` 细节，响应格式不变 |
| **youlv** | 设置请求 JSON 解析错误改为固定中文 | 400 不再拼接解析细节 |
| **tuqie** | 新增 `internal/store/errors.go`（`InvalidInputError` / `invalidf` / `IsInvalidInput`）；`store.Put` / `readConfig` 校验走类型化错误；server 分流校验与内部错误；裁剪 / 格式文案中文化 | 上传类型、空文件、超大、裁剪范围等校验返回 400 中文；内部错误 500 通用文案；图片解码失败 400 中文且保留 "decode" 提示 |
| **chaxin** | handlers 的请求体/备份/仓库信息错误固定中文；notifier 通知 URL 解析错误中文化 | 400 不再拼接 JSON / 上游错误原文 |
| **feixi** | `internal/server/api.go` 新增 `validationErr`、`invalidf`、`isValidation`、`writeInternalErr`；渠道解析、创建/更新检查、spec 校验分流；`recomputeDeadline` 失败按校验处理 | 渠道不存在/跨项目等校验 400（原 500）；内部错误 500 通用文案；spec 校验 400 保留字段细节 |
| **diarum** | `internal/api/helpers.go` 新增 `validationError`、`validationf`、`isValidation`；`badRequest` / `serverError` / `serviceUnavailable` 改为记日志且不拼 `err.Error()`；AI、天气、假期刷新（502）、Chevereto、导出、备份、健康检查全部改造；导出起止日期校验类型化 | 内部/上游错误统一通用文案；备份触发、导出构建等内部失败返回 500（原 400 带原文）；校验失败仍 400；SSE 失败只回通用文案 |

## 四、环境变量前缀统一

规则：应用自身配置统一 `<APP>_` 前缀；解析顺序 `APP_KEY` → 旧名 `KEY`（huozhi 为 `HUOZHI_*` → `HZ_*`）；文档、容器模板与测试同步写明/覆盖新名称。

| 仓库 | 新前缀 | 覆盖的旧名（仍兼容） | 同步更新 |
|---|---|---|---|
| **qingye** | `QINGYE_` | `PORT`、`DB_PATH`、`UPLOAD_DIR`、`CORS_ORIGINS`、`MAX_UPLOAD_MB`、`WEB_DIR`、`PLANTBOOK_CLIENT_ID`、`PLANTBOOK_CLIENT_SECRET`、`PLANTBOOK_ACCESS_TOKEN`；天气 `QWEATHER_KEY` / `QWEATHER_API` 对应 `QINGYE_QWEATHER_KEY` / `QINGYE_QWEATHER_API` | `internal/config`、`weather_client.go`、Dockerfile、compose、Makefile、`.env.example`、README、配置测试 |
| **liuxia** | `LIUXIA_` | `CITY`、`FORECAST_URL`、`FORECAST_MODELS`、`AQ_URL`、`GEOCODING_URL`、`DB_PATH`、`PUSH_*`、`*_ENABLE`、`MORNING_*`、`EVENING_*`、`DATA_RETENTION_DAYS`、`WEB_PORT` | `cmd/liuxia/config.go` 及测试、compose、README、`AGENTS.md` |
| **bili-history** | `BILI_HISTORY_` | `SESSDATA`、`BILI_JCT`、`DEDE_USER_ID`、`DEDE_USER_ID_CKMD5`、`SERVER_HOST`、`SERVER_PORT`（`BILI_HISTORY_API_TOKEN` 原已符合前缀） | `internal/config` 及测试、Dockerfile、compose（探针改 `/healthz`）、README |
| **chaxin** | `CHAXIN_` | `DATA_DIR`、`LISTEN_ADDR`、`LOG_LEVEL`、`GITHUB_TOKEN`、`NOTIFY_URL`、`POLL_INTERVAL`、`GITHUB_API_BASE_URL`、`NOTIFY_ON_FIRST_RUN`、`MONITOR_NEW_STARS` | `cmd/server/main.go` 及测试、Dockerfile、compose、Makefile、README、`AGENTS.md` |
| **mujian** | `MUJIAN_` | `PORT`、`DB_PATH`、`UPLOAD_DIR`、`TZ`、`ALLOW_LOCAL_STORAGE`、`BACKUP_*`、`THEME`、`STORAGE_TYPE`、`IMAGE_FORMAT`、`S3_*`、`HUOZHI_*`；鉴权 `MJ_AUTH_TOKEN` 兼容为 `MUJIAN_AUTH_TOKEN` 的旧名 | `internal/config` 及测试、Dockerfile、compose、README、`docs/*.md`、`cmd/mujian/main.go` 注释 |
| **huozhi** | `HUOZHI_`；AI 配置 `HUOZHI_AI_` | `HZ_*`（DB/端口/S3/备份/上传/FX/MCP 等）；AI 配置原 `AI_ENABLED` / `AI_API_KEY` / `AI_MODEL` / `AI_ENDPOINT` 回退为 `HUOZHI_AI_*` | `internal/config` 及测试、`internal/handlers/ai.go` 及测试、Dockerfile、compose、`config.example.yaml`、`scripts/docker-entrypoint.sh`、README、`docs/MCP.md` |
| **diarum** | `DIARUM_` | `LOG_LEVEL`、`DEBUG`、`QWEATHER_API_KEY` / `QWEATHER_API_HOST`；数据目录 `DIARUM_DATA_PATH` 已兼容 `DIARIA_DATA_PATH`（原有逻辑） | `internal/logger` 及测试、`internal/weather/qweather.go`、README |

保持原名（已登记例外）：

- 容器 / 工具协议：`TZ`、`PUID`、`PGID`、`BACKUP_SQLITE_CMD`、`BACKUP_SQLITE_EXT`、`GIN_MODE` 等；
- 跨仓共享 / 上游集成：`guanfu` 的 `<SOURCE>_BASE_URL` / `<SOURCE>_API_KEY` / `APPRISE_*`；`liuying-engine` 与 `bili-history` 对齐的 Cookie 变量（`SESSDATA`、`BILI_JCT`、`DEDE_USER_ID` 等）；`apprise` 上游 fork 自带变量；`docker-db-auto-backup` 部署变量（`BACKUP_DIR`、`NOTIFY_URLS`、`KOPIA_*`、`BACKUP_INCLUDE_*` 等）。

## 五、`AGENTS.md` 补齐

新增 10 份（均含项目概览、目录职责、常用命令、HTTP / 备份契约或配置约定、改动后自查、禁止项）：

qbhive、chaxin、feixi、liuxia、yuexi、whoami、docker-db-auto-backup、liuying-engine、zero-report、zhongmiao/server/push-relay。

其中 `chaxin`、`feixi`、`liuxia` 与主题改动同批提交。至此所有自研仓库均已具备 `AGENTS.md`（此前 A 层缺失的 chuanyan/guanfu/zhichang/tuqie 已在 P0 补齐）。

## 六、Go 基线升级

| 仓库 | 变更 | 备注 |
|---|---|---|
| apprise | `go.mod`：`go 1.26.0` → `go 1.27.0` | 保留 `toolchain go1.27.4` |
| zero-report | `go.mod`：`go 1.22` → `go 1.27` | 未触动该仓其它未提交工作区改动 |
| zhongmiao/server/push-relay | `go.mod`：`go 1.22` → `go 1.27`；`Dockerfile` 构建镜像 `golang:1.22-alpine` → `golang:1.27-alpine` | 同步补 `AGENTS.md` |

## 七、契约与自检（`.github`）

- `scripts/check-api-contract.py`：由只查 `/healthz` 扩展为检查三项——HTTP 仓 `/healthz` 注册、所有仓库 `AGENTS.md` 存在、`go.mod` Go 基线 ≥ 1.27；`--all` 显示全部结果。
- `docs/api-contract.md`：§6 更新 Go 基线现状（观察项清零）、环境变量前缀规则与例外清单；§8 更新自检覆盖范围。
- `README.md`：目录树与现状快照同步。

## 八、升级与排障提示

1. **错误文案**：若调用方/监控按旧英文错误文本匹配，需要改为按 HTTP 状态码判断；JSON 解析、数据库与上游失败的具体原因只出现在服务端日志中。
2. **状态码修正点**（详见 3.2）：zhichang 非法日期查询参数与未登记指标由 500 改 400，内部错误由 400 改 500；feixi 渠道校验由 500 改 400；diarum 备份触发 / 导出内部失败由 400 改 500；mujian 备份/导入内部失败回 500；tuqie 内部与解码错误回 500。
3. **环境变量**：新部署请使用带前缀名称；旧部署可继续使用旧名，无需立即修改；同一变量新旧名同时设置时以新名为准。
4. **Go 工具链**：本地与 CI 需 Go ≥ 1.27；`apprise` 仍以 toolchain 行固定 1.27.4。
5. **探针**：bili-history、huozhi、liuxia 的 Dockerfile/compose 探针已从旧健康路径指向 `/healthz`（旧路径仍保留别名）。

## 九、验证

- 所有改动仓库：改动文件 `gofmt -l` 无输出、`go vet ./...` 通过、`go test ./...` 通过。
- `diarum` 天气相关测试依赖实时访问 Nominatim/Open-Meteo，在无外网或 `CI=1` 环境下跳过，与本次改动无关。
- `python3 scripts/check-api-contract.py --all`：三项检查全部通过。
- 原有未提交内容（mujian 的 `docs/caldav-lessons.md` 与 `frontend/`、diarum 的 `site/`、zero-report 既有改动）未混入本次提交。

## 十、提交清单（本地提交，未推送）

| 仓库 | 提交 | 说明 |
|---|---|---|
| `.github` | `a14df6e` | 自检扩展至 AGENTS.md 与 Go 基线并登记 P1 例外 |
| qiansi | `a59cec3` | 4xx 请求解析错误脱敏为通用中文文案 |
| zhichang | `9c041ec` | 区分校验与内部错误并脱敏 4xx/5xx 响应 |
| mujian | `b5c8ade` | 4xx 错误脱敏并统一 MUJIAN_ 环境变量前缀 |
| fengyue | `e609e77`、`a1c31e0` | 4xx/5xx 错误脱敏并区分校验与内部错误；新增 apperr |
| guanfu | `8e3157a` | 请求解析与导入错误脱敏为通用中文文案 |
| chuanyan | `ce85769` | JSON 解析错误脱敏为通用文案 |
| youlv | `e1662bb` | 设置请求解析错误脱敏为通用文案 |
| tuqie | `092f5ba` | 上传校验与内部错误分离并脱敏 4xx 文案 |
| chaxin | `63aee5e` | 4xx 错误脱敏并统一 CHAXIN_ 前缀与 AGENTS.md |
| feixi | `e3adcdf` | 校验与内部错误分离并补齐 AGENTS.md |
| diarum | `63ed050` | 上游与内部错误脱敏并统一 DIARUM_ 前缀 |
| qingye | `250f616` | 环境变量统一 QINGYE_ 前缀并保留旧名兼容 |
| liuxia | `868db23` | 环境变量统一 LIUXIA_ 前缀并补齐 AGENTS.md |
| bili-history | `598ed9d` | 环境变量统一 BILI_HISTORY_ 前缀并更新探针 |
| huozhi | `b1d4bca` | 环境变量统一 HUOZHI_ 前缀并保留 HZ_/AI_ 回退 |
| qbhive | `6b13bd7` | 补齐 AGENTS.md |
| yuexi | `5c70122` | 补齐 AGENTS.md |
| whoami | `0aa069b` | 补齐 AGENTS.md |
| apprise | `063223f` | Go 基线升级至 1.27 |
| zero-report | `f694beb` | Go 基线升级至 1.27 并补齐 AGENTS.md |
| zhongmiao/server/push-relay | `c70b436` | Go 基线升级至 1.27 并补齐 AGENTS.md |
| docker-db-auto-backup | `ebd2c79` | 补齐 AGENTS.md |
| liuying-engine | `83e0694` | 补齐 AGENTS.md |

## 十一、未纳入本次变更

- 不修改 A/B 层存量 API 路径、响应信封与前端调用方式。
- 不追溯修改 shenshi 的 `shenshi-backup.json`（`version: 1`）与 qiansi 纯流式 zip 备份布局。
- 不重命名 C 层工具与跨仓共享的既有环境变量（见第四节例外）。
- 不处理各仓原有未提交的本机工作内容。
