# 前端工具链契约

13 个 Go 仓库里有 10 个带前端，形态各不相同（Vite / SvelteKit / Nuxt）。
但有一件事是共通的：**CI 绿不等于产物对**。构建能不能过是一回事，
产物落在哪个目录、用什么版本编出来、能不能被 Go 的 `go:embed` 找到，是另一回事。

本文档把「Node 版本、包管理器、产物位置」三件事钉成契约，避免每个仓库各写一套。

> CI 侧的实现细节（reusable workflow 怎么读这些声明）见
> [README 第七节](../README.md#七已知坑)。本文是「仓库侧要交什么」的那半边。

---

## 一、三个文件，一个都不能少

| 文件 | 位置 | 内容 |
|---|---|---|
| `.nvmrc` | **仓库根**（不是前端目录） | 一个版本号，如 `26` |
| `packageManager` | **前端目录**的 `package.json` | `"pnpm@11.22.0"` |
| `pnpm-lock.yaml` | 与上面的 `package.json` 同级 | pnpm 生成，勿手改 |

**缺任何一项 CI 直接失败，不设兜底版本。** 这不是严厉，是因为放过它就要付更大的代价：

- 以前靠 lockfile 是否存在来「猜」包管理器，`bun.lock` 与 `package-lock.json` 并存时
  把 CI 猜偏了——用的是 npm 装 pnpm 的 lock，报出来的错误却完全不像装错了东西。
- 以前 Node 版本写在 workflow 里，于是「升 Node」要改 13 个仓库的 workflow。

现在版本由**各仓库自己的声明**决定，升级只要在仓库里改一行，不用动 13 个 workflow。

### 常见错误

**`.nvmrc` 放进了前端目录。** CI 的 `node-version-file` 是相对仓库根的，放错位置等于
没放——报错是「读不到文件」，容易被误判成内容写错了，于是有人去改文件内容。

**留下多个 lockfile。** `package-lock.json` / `yarn.lock` / `bun.lockb` 与
`pnpm-lock.yaml` 同时存在，就是给歧义留门。迁到 pnpm 之后要删掉旧的。

---

## 二、包管理只能是 pnpm

### 为什么是 pnpm 而不是 npm

不是偏好问题。npm 会把同一个依赖装成多份副本（「扁平化」之后依然可能重复），
最坏的情况不是占磁盘——是运行时存在两份不同版本的同一个库，谁先生效取决于
解析顺序，现象是「本地正常、CI 偶发报某个方法不存在」。

统一到 pnpm 之后的唯一额外成本是：**它的 peer 依赖检查更严格**。

### `overrides` 的坑

npm 风格写在 `package.json` 顶层的 `overrides` **不会被 pnpm 读取**。pnpm 认的是：

```yaml
# pnpm-workspace.yaml
overrides:
  "vulnerable-pkg@*": "1.2.3"
peerDependencyRules:
  allowedVersions:
    typescript: "^6"        # 与 @typescript/native（TS 7）并存
```

或者 `package.json` 里的 `pnpm.overrides`。

**这意味着迁移前它们很可能一直是空转的**——写了、CI 也绿了、但实际从未生效。
迁完要用 `pnpm why <包名>` 逐条核实是否真的置换了版本。

### `--legacy-peer-deps` 不存在

pnpm 没有对应物，该入参已废除。遇到 peer 冲突的正确处理顺序：

1. 升级那个 peer 依赖本身（多半是它落后了）
2. 确实无解的，写 `peerDependencyRules.allowedVersions` 并注明原因
3. 不要在两者之间用撸平依赖的方式绕过

### pnpm 10+ 不跑 install 脚本

这是 pnpm 的安全默认值。本仓群唯一带 install script 的包是 macOS-only 的 `fsevents`，
CI 跑 linux 不受影响；本地需要时在该仓 `pnpm-workspace.yaml` 写：

```yaml
onlyBuiltDependencies:
  - fsevents
```

---

## 三、Node / pnpm 版本策略

| 项 | 当前 | 升级触发条件 |
|---|---|---|
| Node | 全组织统一 `.nvmrc` = `26` | 独立一次 PR：先在一个 canary 仓库清 CI 缓存跑通 |
| pnpm | `pnpm@11.22.0`（`packageManager` 唯一来源） | 同上 |

**为什么不是最新版**：

- Node：8 个前端仓库已拉平到 26，与 Docker 里 `node:26-alpine` 对齐。三个版本要同步改：
  `.nvmrc` → Dockerfile → CI（CI 读 `.nvmrc`，所以只需前两个）。
- pnpm 11.22.0 而不是 12：现有 lockfile 全是 `lockfileVersion: 9.0`，由 pnpm 11 生成。
  升大版本等于同时赌 lock 格式与 `--frozen-lockfile` 的匹配，**必须独立成一次 PR**，
  先在 canary 仓库清缓存跑通再铺开。

> 本机装的 pnpm 比声明新时，pnpm 会自己按 `packageManager` 切到 11.22.0
> （需要联网解析一次）。这是它的 corepack 行为，不是报错。

**canary：司寤 `siwu`（2026-10-22 接入）声明 `pnpm@12.14.0`**，是当前唯一跑 12 的仓库。
实测 `pnpm-lock.yaml` 仍是 `lockfileVersion: 9.0`，`pnpm install --frozen-lockfile` 26ms 通过，
Vite 8 构建与 `pnpm run check` 全绿 —— 即「12 会改 lock 格式」这个假设在当前版本不成立。
铺开仍需独立一次 PR：12 新增的供应链策略校验会在安装时把「发布过新」的包写进
`minimumReleaseAgeExclude`，需要逐个仓库确认 diff 是否只包含这一项。

---

## 四、产物放哪

装配式 CI 要把前端产物搬到 Go 的 `go:embed` 位置，靠的是 `frontend-stage-command`。

> **本节原立场已限位（2026-10-16，见 [project-structure.md](project-structure.md)）**：
> 「各仓库的位置不一致是历史原因，不要为了统一而统一」对**已运行服务的运行时产物路径**
> （容器内 `/app/web/dist`、`QIANSI_WEB_DIR` 这类 env 契约）依然有效——那确实不该为
> 统一而统一；但**源码目录结构**（前端目录名、Go 模块位置、embed 位、entrypoint 位置）
> 自该日起按 project-structure.md 有意统一。理由：目录名分裂使 CI 输入、dependabot
> `directory`、check-repo-baseline 的 `REPOS` 三处重复维护同一份事实，且 internal/web
> 混居型（feixi）已违反「web/ 是前端工程」的心智模型。

各仓库当前的产物位置如下（**目标形态与迁移批次见 [project-structure.md](project-structure.md)**；
交付形态由 `scripts/check-embed.py` 校验）：

| 仓库 | 前端目录 | 产物落到 | 交付形态 |
|---|---|---|---|
| shenshi / feixi / guanfu / huozhi / youlv | `web` | `web/dist` → `internal/web/dist` | 内嵌 |
| qiansi | `web` | `web/dist` → `internal/web/dist` | 内嵌（2026-12-06 自运行时读盘迁入） |
| qingye | `web` | `web/build` → `internal/web/dist` | 内嵌（2026-12-06 同上；产物目录是 `build` 不是 `dist`） |
| mujian | `web` | `web/dist` → `internal/web/dist` **+ 根 `dist/`** | 内嵌 + 根 dist 双写（Dockerfile `COPY dist`，已登记） |
| diarum | `web` | `web/build` → `internal/static/build` | 内嵌（embed 位变体，已登记） |
| bili-history | `web` | `web/.output/public` → `internal/web/dist` | 内嵌（Nuxt generate） |
| chaxin | `web` | `web/build.sh` → `internal/web/dist` | 内嵌（无 npm，shell stage） |
| siwu | `web` | `scripts/build.sh --stage-only` → `internal/web/dist` | 内嵌 |
| ntfy | `web` | `web/build` → `server/site`（`index.html → app.html`） | 内嵌（fork，embed 位在 `server/`） |
| tuqie / zhichang | `web` | 构建输出由 `web/embed.go` 直读 | 内嵌（免 stage，已登记） |
| qbhive | `web/static` | 无构建链；Dockerfile `COPY web/static` | **磁盘交付（已登记例外）** |

**Nuxt / SvelteKit 的产物目录与 Vite 不同**，这也是 `web-build-command` 存在的原因
（bili-history 是 `pnpm run generate`）——别假设都是 `pnpm run build && dist/`。

### 交付形态不变量（`check-embed.py`）

1. **声称 ↔ 实现**：`AGENTS.md`/`README` 写「单文件 / go:embed / 内嵌」的仓，代码里必须有前端 `//go:embed`；反向（写了 embed 却在文档里说「运行时读取、不 embed」）同样判红。
2. **stage 目标**：有 `frontend-stage-command` 的内嵌型仓，拷贝目标必须是 embed 位（`internal/web/dist` 等），除非 stage 走已登记的脚本（`web/build.sh`、`scripts/build.sh`）。
3. **占位**：基于目录 stage 的 embed 位必须有 `.gitkeep`，否则新克隆 `go test` 直接编译失败。
4. **Docker**：内嵌型 Dockerfile 不得 `COPY` 前端产物到运行时目录；mujian 的根 `dist/` 双写须在 `project-structure.md` 登记理由。
5. **例外显式**：磁盘交付（qbhive）或免 stage（`web/embed.go` 变体）必须登记，不接受静默偏离。

---

## 五、构建命令与 check

带类型的项目（SvelteKit）要把类型检查并入构建，否则 CI 里 build 绿但 `svelte-check`
有问题也没人知道：

```json
"scripts": {
  "check": "svelte-kit sync && svelte-check --tsconfig ./tsconfig.json",
  "build": "vite build"
}
```

CI 侧用 `web-build-command: pnpm run check && pnpm run build`（qingye 就是这样接的）。

---

## 六、lint 与格式化

每个前端工程都要有 `eslint.config.js`（flat config）与 Prettier 配置（首选 `prettier.config.js`；
`.prettierrc*` 或 `package.json` 的 `"prettier"` 键等官方解析位置同样认可，上游 fork ntfy 即用内联键），
`package.json` 里两个脚本：

```json
"lint": "prettier --check . && eslint .",
"format": "prettier --write ."
```

`lint` 放 `prettier --check` 在前面：格式不一致直接失败，不用等 eslint 跑完。

### 规则基线

`js.configs.recommended` + `ts.configs.recommended` + 框架推荐集（`eslint-plugin-svelte`
或 `eslint-plugin-react-hooks`）全开，`eslint-config-prettier` 收尾关掉与格式化冲突的规则。

**只有两类存量风格规则降为 `warn`**，其余一律 `error`：

| 规则 | 为什么放宽 |
|---|---|
| `@typescript-eslint/no-explicit-any` | 存量里成片的 `API.get<any>` 与 echarts 配置对象，一次性改造等于重写前端 |
| `svelte/prefer-svelte-reactivity` | `URLSearchParams` / `Map` / `Set` 与响应式无关的场合占多数，逐处判定成本高于收益 |

正确性规则（`each` 块的 key、未使用变量、空块、`no-undef`）**必须真修**，不许降级——
`{#each}` 缺 key 会让 Svelte 在列表增删时复用错 DOM 节点，这是可观测的 bug。

### ESLint 大版本：React 群停在 9 是上游约束

不追求所有仓同一 ESLint 大版本：`eslint-plugin-react@7`（最新 7.37.5）的 peer 是
`eslint ^3 || … || ^9.7`，在 ESLint 10 上其规则会因 context API 变更直接抛
`contextOrFilename.getFilename is not a function`。因此使用该插件的 React 仓
（feixi / shenshi / tuqie / youlv / chuanyan）统一在 `eslint@^9.39` 线，配置注释里写明原因；
不使用 `eslint-plugin-react` 的 React 仓（siwu、fengyue——fengyue 目前仍写 `^9.17`
但无 peer 约束，可随依赖升级走到 10）与 Svelte 群可以走 ESLint 10。
待该插件发布支持 ESLint 10 的版本后，再作为独立依赖升级 PR 统一，不要用 peer overrides 强推。

### 缩进与 `.editorconfig` 对齐

`prettier.config.js` 用 `useTabs: false, tabWidth: 2`，与 `.editorconfig` 的
「TS/Svelte/CSS 统一 2 空格」保持一致。`huozhi` 是唯一的历史例外（`useTabs: true`），
改动它会产生全仓重排 diff，单独一轮处理。

### 首次接入的 diff 会很大

`prettier --write` 会重排全部源文件（引号、尾逗号、换行、Tailwind class 顺序）。
这是机械改动，review 时看 `git diff -w` 或者直接看配置，别逐行读。

---

## 七、运行时预设：`web-presets/` 与 `sync-web-preset.py`

格式基线解决「代码长什么样」，运行时预设解决「请求怎么发、错误怎么形状」；
同框架组件参考集（Confirm/Modal/Toast/Banner）见第八节。

### 分发物

- [`web-presets/http-client.ts`](../web-presets/http-client.ts)：框架无关的 HTTP 客户端参考实现——
  统一 `ApiError`（`status` / `code` / `message` / `body`）、30s 超时、调用方 `signal` 合并、
  响应先取 text 再容错 JSON、401 注入点、`resolveErrorMessage` 与 `normalize` 两个适配槽，
  并同时识别 `AbortError` 与 `AbortSignal.timeout()` 在 Chrome/Node 中产生的 `TimeoutError`。
  由 [`scripts/sync-web-preset.py`](../scripts/sync-web-preset.py) **逐字节分发**到 `TARGETS`
  登记的仓内路径（当前 14 个目标：feixi、guanfu、fengyue、siwu、youlv、tuqie、qiansi、qingye、
  mujian、shenshi、chuanyan、huozhi、diarum、bili-history；具体仓内路径以脚本 `TARGETS` 为准）。
  **应用仓里的副本是产物，不要直接改**；要演进就改 `web-presets/` 源文件后重新 sync。
- [`web-presets/tailwind-theme.css`](../web-presets/tailwind-theme.css)：Tailwind v4
  `@theme` token 参考片段（画布/表面/描边/墨色/语义色/圆角 + dark 覆盖 + focus/reduced-motion 基线）。
  **只作参考、不分发**：feixi（`index.css` 静态 `@theme`）与 guanfu（`app.css` 原始变量 +
  `@theme inline` 映射）已有成熟 token 体系，不回填、不覆盖；新仓照抄片段起步。

### 各仓只写 envelope 适配，不改传输层

- feixi（React）：错误体取 `{"error": "..."}`，纯文本错误回退原文前 300 字（旧契约）；
  成功归一化用副本自带的 `defaultNormalize`（按 content-type 区分 JSON/文本，204/空体 → undefined）。
- guanfu（Svelte）：envelope 是 `{ code, data, message }`、`code === 0` 才算成功；
  HTTP 错误文案保持 `API <status>: <text 前 200 字>`，业务错误保持 `API code=<n>` 历史格式，
  仅把抛出的错误从 `Error` 升级为 `ApiError`（仍是 `Error` 子类，`instanceof Error` 不受影响）。
- fengyue（React）：FastAPI 错误体取 `{"detail": "..."}`；传输层 `ApiError` 在仓内转回本地旧
  `ApiError(status, message)`，保留 App/MetadataPage 既有 `instanceof` 分支。
- siwu（React）：错误 envelope 为 `{"error": "..."}`，空文本归一为 `null`；捕获传输错误后抛出带
  `cause` 的普通 `Error`；5 个探针/长端点显式 `timeoutMs: 0`。
- youlv（React）：保留动态 `X-Auth-Token`（localStorage `youlv.token`）注入与本地 `ApiError`
  （`Import.tsx` 依赖 `instanceof ApiError`）；401 文案引导到设置页填 token；detect/preview/
  commit/rollback/purge 等长端点显式不超时。
- tuqie（React）：JSON 端点进入标准客户端，FormData 分析请求显式 `timeoutMs: 0`；切片与 ZIP 是
  Blob/二进制响应，继续使用专用 `send()` + `errorMessage()` + `res.blob()`，不能走只处理
  text/JSON 的标准客户端。
- qiansi（Svelte）：保留 `Authorization: Bearer <localStorage q_token>`，错误体取 `{error}`；
  附件上传与备份恢复走 `postForm()`（multipart 默认不超时），notify/import/backup 快照与自动执行等
  长端点显式 `timeoutMs: 0`；Blob 下载与会话探针刻意保留专用路径。
- qingye（Svelte 5 + plain CSS）：envelope 为 `{code,message,data}` 且 `code === 0` 才解包 `data`；
  FormData 上传默认不超时，普通 JSON 使用标准 30s；离线 mutation 队列、SSE 批量同步与 `offline.ts`
  重放仍保留原有 fetch 路径，不强行并入客户端。
- mujian（Svelte 5 + 纯 JavaScript）：错误体统一取 `{error}`，204/空体归一为 `null`；保留动态
  `X-Auth-Token`（localStorage `mujian:auth_token`）与 `mujian:unauthorized` 全局锁定事件，普通
  JSON 沿用旧的 15s 超时，FormData 导入/上传显式 `timeoutMs: 0`。NDJSON 流式批量接口
  （封面缩略图、批量转码、存储迁移）继续使用 `streamRequest()` 逐行读取；令牌门 `verifyAuthToken()`
  也刻意保留裸 fetch，避免探测 401 触发全局锁定。纯 JS ESLint 工程不引入 TS parser，同步副本在
  `eslint.config.js` 中显式 ignore，Vite/esbuild 仍可消费该无运行时依赖的 `.ts` 文件。
- shenshi（React 19 + TypeScript）：保留本地 `ApiError extends Error`（全应用 `instanceof` 与
  `status === 0` 离线分流依赖它），标准客户端抛出的 `HttpApiError` 经 `toLocalError()` 转回本地类型，
  `status === 0` 沿用旧文案「无法连接到服务，请确认『慎始』服务正在运行」。错误体取 `{error}`，
  非 JSON 错误正文回退原文；成功空文本归一为 `null`，非法 JSON 成功响应保留旧契约 `{ error: text }`。
  鉴权用同源 Cookie `shenshi_token`（首次 `/?token=` 由后端补种），`credentials: 'same-origin'`，
  401 接既有 `setUnauthorizedHandler` 口令门；旧 `request()` 本就没有统一超时，显式 `timeoutMs: 0`。
  备份/第三方导入与附件上传统一走 `formRequest()` / `uploadHttpClient`（FormData 不手设
  Content-Type，由浏览器生成 boundary）；`offline.ts` 离线重放与 Service Worker 通道保留原有 fetch，
  不强行并入客户端。
- chuanyan（React 19 + TypeScript）：envelope 为 `{data,error:{code,message}}`，成功取 `data`，
  错误优先显示后端 `error.message`，缺失时按 400/401/403/404/413/429/500/503 映射既有 i18n 文案；
  保留本地 `ApiError(message,status,code='request_failed')` 与全部 `instanceof` 分支。标准客户端显式
  30s 超时、`credentials: 'same-origin'`，使用同源会话 Cookie `chuanyan_session`；仅非登录请求的 401
  广播 `chuanyan:unauthorized`，`POST /api/v1/auth/login` 的 401 留给登录页展示。空文本或非法 JSON
  成功响应归一为 `undefined`，保持旧 `payload?.data` 契约。ingress `POST /`（`X-Priority`/`X-Tags`/
  `X-Markdown` 头）、`/healthz` 布尔探针与 `/file/{key}` 附件 arrayBuffer 下载保留刻意的裸 fetch；
  SSE `/api/v1/events` 也不并入 JSON 客户端。
- huozhi（SvelteKit 3 + Svelte 5 + TypeScript）：标准副本落在 `web/src/lib/api/http-client.ts`，旧
  `http.ts` 收敛为兼容层而不是保留第二套传输实现。envelope 为 `{code,message,data}` 且 `code === 0`
  才解包 `data`，继续抛出仓内旧 `ApiError(code,message,status?)`；鉴权使用 Bearer `hz_token`，
  `credentials: 'same-origin'`，普通请求 30s、`/auth/me` 5s。兼容层保留 `/api` 前缀拼接（用
  `startsWith('/api/')` 避开 `/api-key` 误判）、query 空值跳过、`hz_offline_queue_v1` 离线队列与
  `hz:queue-changed` 事件；`io.ts` 的备份/ZIP/raw File 恢复、`upload.ts` 的 FormData 上传和离线队列
  自身 replay 仍保留专用 fetch。标准核心统一经 `Response.text()` 读体并把 headers 规范为 `Headers`，
  旧单测 mock 相应从只提供 `json()` 迁移到 `text()` + `Headers.get()`；因 huozhi Prettier 强制 Tab，
  `.prettierignore` 显式忽略逐字节分发的 `http-client.ts`。
- diarum（SvelteKit + Svelte 5 + TypeScript）：标准副本落在 `web/src/lib/api/http-client.ts`，
  `client.ts` 以 `baseUrl: '/api/v1'`、`credentials: 'same-origin'` 创建 `apiHttpClient`，错误文案依次解析
  JSON `message`、JSON `error` 与原始文本；导出的 `apiRequest<T>()` 每次从既有 `pb.authStore.token`
  动态注入 Bearer，保留自定义 auth store、`diarum_auth_token` 与全局 401 处理。首批收敛
  `auth.ts` 的 login/register、`settings.ts` 的 API Token toggle/reset 与 Memos webhook reset，以及
  `diaries.ts` 的历史版本 list/get/restore（失败仍返回 `null`）；备份 Blob/下载、FormData 上传、
  NDJSON/流式 AI、SSE 与导入导出等专用 fetch 暂不并入，作为后续 fetch 专项边界。
- bili-history（Nuxt 4 / Vue 3 + JavaScript 组件）：标准副本落在 `web/utils/http-client.ts`，
  同时保留存量 axios 实例与大量 `response.data` 调用形态。`utils/api.js` 新增 `standardRequest()`
  与 `standardAxiosRequest()` 兼容层：标准核心负责 URL/超时/JSON/错误规范化，外层再返回
  `{data,status,statusText,headers,config}` 并把 `ApiError` 转成带 `response.status/data` 的类 axios
  错误；运行时 baseURL 继续跟随设置页写入的 `localStorage.baseUrl`。首批迁移图片管理
  `getImagesStatus`、`startImagesDownload`、`stopImagesDownload`、`clearImages` 四个 JSON 接口；
  其余 axios API、下载/上传/流式与外部 B 站请求仍按专项逐步迁移。
- chaxin（无 npm 原生 JavaScript + Go embed）：不进入 TS `TARGETS`，仓内 `web/js/http.js` 维护等价
  JS 核心（`ApiError`、30s 超时、调用方 signal 合并、text/JSON 容错与 `TimeoutError` 分类）。
  `web/js/api.js` 以 `baseUrl: '/api'`、`credentials: 'same-origin'` 和默认 JSON 请求头创建客户端，
  错误文案取后端 `{error}`，`/monitor/run` 按长任务显式放宽到 180s；该仓没有打包器，因此 JS 副本
  只要求与 TS 预设保持行为契约一致，不做逐字节同步。

### 命令

```bash
python3 scripts/sync-web-preset.py              # 分发/更新 TARGETS 中所有副本
python3 scripts/sync-web-preset.py --check      # CI 口径：缺失或漂移即 exit 1
python3 scripts/sync-web-preset.py feixi        # 只处理指定仓
```

新增推广仓时，在脚本 `TARGETS` 里登记仓名与目标路径，再跑一次不带参数的 sync。

---

## 八、组件与交互契约（React / Svelte / Vue / Vanilla JS）

「不造新组件库、只提供同框架参考件」：批次 3 起把试点中验证过的组件收入
[`web-presets/react/`](../web-presets/react)、[`web-presets/svelte/`](../web-presets/svelte)，
批次 4 为 Nuxt/Vue 仓新增 [`web-presets/vue/`](../web-presets/vue)；无构建的 chaxin、qbhive、yuexi
不新增 TS 参考文件，分别以仓内 `web/js/confirm.js`、`web/static/app.js` 内联确认框与
`internal/handler/static/confirm.js` 作为 vanilla / Go 模板形态落地。
它们在 sync 脚本的 `REFERENCE_FILES` 清单中**只校验文件在位，不逐字节分发**——落地到各仓时
允许改 token 类名与 import 别名（`#lib`/`$lib`/`~`/相对路径），但下列交互契约不得删除或弱化。

### 四件契约

1. **Promise 化确认框取代 `window.confirm`**：调用方 `await` 一个 `boolean`，按结果分支。
   - React：`lib/confirm.ts`（`useConfirm()` / `ConfirmProvider`）+ `components/ConfirmProvider.tsx`；
     Provider 挂在根部，未挂载时 hook 安全降级为「取消」。
   - Svelte 5：`lib/confirm.svelte.ts`（`askConfirm()` / `confirmState` 单例）+ 根部挂一次
     `components/ConfirmDialog.svelte`。
   - Vue 3/Nuxt：`composables/useConfirm.ts`（`confirmDialog()` / `confirmState` 单例）+ 根部挂一次
     `components/ConfirmHost.vue`；组件保持纯 JS `<script setup>`，兼容未启用 Vue TS 解析的 ESLint 配置。
   - 共同行为：单例（后开的确认先把前一个 resolve 为 false）；Esc / 遮罩 / 取消按钮 = `false`，
     确认 = `true`；`danger` 操作（删除、清空、放弃修改）必须用危险样式，且**初始焦点落在取消按钮**，
     防止回车误删；打开时锁页面滚动，Tab 在对话框内循环。
   - 焦点归还目前是增强项而非参考件最低契约：qingye 与 mujian 已把 `opener` 保存在 `askConfirm()`
     的用户手势调用栈，并在 effect cleanup 后的微任务中读取最新单例状态、确认弹层已关闭再
     `opener.focus()`（mujian 使用 svelte/store，微任务中通过 `get(confirmState)` 避免 cleanup
     闭包读到旧值）；React 仓 shenshi 的通用 `Modal` 在打开 effect 中保存 `document.activeElement`、
     cleanup 让出一拍（等背景 inert 移除）后 `focus()` 归还，ConfirmHost 直接复用，本批另为其确认框补
     `role="alertdialog"` 与 body 滚动锁（Esc 顶层仲裁、Tab 陷阱、危险初始焦点取消均为既有能力）；
     qiansi 的 AskHost 与标准 Svelte 参考件尚未做归还；chuanyan 的自有 `Dialog` 在批次 1 已有
     capture 阶段 Esc、Tab/Shift+Tab 陷阱、body 滚动锁与同步焦点归还，批次 4 为 `ConfirmDialog` 补
     `role="alertdialog"`、`data-autofocus`（危险给取消、非危险给主按钮）和
     `data-confirm-cancel/ok` 测试钩子，并在遮罩 `mousedown` 关闭前 `preventDefault()`，避免浏览器默认
     把焦点重置到 body 而覆盖 cleanup 的 opener 归还；huozhi 新增 `confirm-store.svelte.ts` 单例与根部
     `ConfirmHost.svelte`，统一替换 12 个路由文件中的 16 处原生 confirm，危险给取消、普通给主按钮，
     同样实现 `role="alertdialog"`、`aria-modal`、Tab/Shift+Tab 陷阱、body 滚动锁、Esc/遮罩关闭，
     并在 cleanup 微任务中把焦点归还保存的 opener；diarum 新增 `confirm-store.svelte.ts` 与根部
     `ConfirmHost.svelte`，替换设置页重置 API Token、重置 Memos Webhook、删除备份和日记历史版本恢复
     共 4 处原生 confirm，其中历史版本恢复为普通确认（初始焦点主按钮），重置/删除为危险确认（初始焦点
     取消），并保持同一套 Esc/遮罩关闭、Tab 陷阱、滚动锁与 opener 归还契约；bili-history 新增 Vue 版
     `useConfirm.ts` 与根部 `ConfirmHost.vue`，替换全部 3 处原生 confirm（下载中关闭、动态批量删除、
     单条动态删除），并额外把侧边栏退出登录、图片停止下载、图片清空 3 个 Vant 命令式确认收敛到统一宿主；
     图片清空/动态删除等危险操作初始焦点在取消，退出登录等普通操作初始焦点在主按钮，同样验证
     Esc/遮罩关闭、Tab/Shift+Tab 陷阱、body 滚动锁与 opener 焦点归还。若后续提升为共同契约，
     需要同步参考件、各仓冒烟与焦点陷阱口径。
2. **Modal**：Esc、遮罩、右上角 X 走同一个关闭入口；焦点陷阱 + 滚动锁；表单脏（`dirty`）时
   关闭先弹确认，放弃后才关；Svelte 版在确认框打开期间把 Esc 让给确认框（`confirmState.current` 让位）。
3. **Toast 承载瞬时反馈**：操作成功/失败的轻提示，不承担需要阅读的错误详情。TTL 固定
   成功 2.6s / 信息 3s / 错误 6s，同时最多 4 条；可带 undo（5s 有效）；失败文案统一
   「动作：原因」（`errText` 取 `Error.message`，否则 `String(err)`）。
4. **Banner 承载页面级持久状态**：四 tone（`error`/`success`/`warning`/`info`），**不自动消失**；
   `error` 用 `role="alert"`（其余 `status`），用于列表/详情加载失败等需要留在原地的信息。
   与 Toast 的分工：瞬时操作结果用 Toast，需要用户阅读或重试的页面状态用 Banner。

### 图标方向：lucide

- React 仓统一 `lucide-react`，Svelte 仓统一 `@lucide/svelte`；新仓按需安装（纯静态构建仓放
  `devDependencies`，并遵循该仓既有依赖分组惯例）。
- 不强制回填：guanfu 自研 `components/Icon.svelte`、mujian 的 emoji 字形 Banner 属存量实现，
  随批次 4 推广逐步替换，不为形式一致制造大 diff。

### 试点来源（2026-09 批次 3，均通过各仓 lint/typecheck/单测/构建）

- **feixi（React 19 + Tailwind v4）**：新增 `confirm.ts` / `ConfirmProvider.tsx` / `Banner.tsx`，
  `ui.tsx` 的 Button 补 `ref` 透传，`main.tsx` 挂 Provider；5 处 `window.confirm`
  （Dashboard 批量删除/单删、CheckDetail 清空历史/删除检查项、Channels 删除渠道）全部替换，
  Dashboard/CheckDetail 的查询错误接入 Banner。
- **guanfu（Svelte 5 runes + Tailwind v4）**：新增 `confirm.svelte.ts` / `toast.svelte.ts` 与
  `ConfirmDialog` / `Modal` / `Toaster` / `Banner` 四个组件，根布局挂 ConfirmDialog + Toaster；
  设置页 2 处 `window.confirm`（收起编辑器、切换编辑对象，均为未保存修改确认）替换，
  原手写错误条换成 Banner；新增 devDependency `@lucide/svelte`。Toast 状态层源自 qiansi 的生产实现。

### 推广口径

批次 4 逐仓推广：React 仓以 feixi 副本为起点，Svelte 仓以 guanfu/qiansi 为起点，Vue 仓以 bili-history
落地的 `web-presets/vue/` 为起点；每仓独立闭环，存量 `window.confirm` 按「删除/清空/放弃」优先替换，
不强求一次铺满；既有组件库命令式确认框可按页面风险与冒烟条件分批迁移。

### 批次 4 已闭环记录（2026-12，均为本地真实后端 + Playwright 浏览器验证）

- **fengyue（React，18/18）**：接入标准 HTTP 副本并适配 FastAPI `{detail}`，保留本地 `ApiError`
  与 `instanceof` 分支；修复 `CNKeywords.tsx` 漏挂 `{confirm.element}` 导致删除确认不可见的真实缺陷。
- **siwu（React，28/28；Vitest 25/25）**：接入 `{error}` envelope 与空体 `null` 归一；
  ConfirmProvider/Modal 统一初始焦点入口，避免父层命令式聚焦被子组件 effect 覆盖；5 个探针端点
  显式不超时。`packageManager: pnpm@12.14.0` canary 是既有决策，未在本批擅改。
- **youlv（React，19/19）**：标准客户端保留动态 `X-Auth-Token` 与本地 `ApiError`；长耗时
  detect/preview/commit/rollback/purge 显式 `timeoutMs: 0`。仓内删除/清空是自有内联两步确认，
  按产品形态保留；ManualEntry/VisitDrawer/PlaceDrawer 的 Esc、焦点陷阱、滚动锁仍为后续 a11y 缺口。
- **tuqie（React，17/17）**：JSON 与 FormData 分析请求进入标准客户端；切片/ZIP 等 Blob 端点刻意
  保留专用二进制读取。浏览器实测真实图片切出 7 片、ZIP 下载后含 7 个完整 JPEG；Lightbox 已有 Esc、
  滚动锁与 opener 归还，但尚无 Tab 焦点陷阱，记录为已知缺口。
- **qiansi（Svelte 5，23/23）**：统一 Bearer 注入、`{error}` envelope 与 `postForm()`；长端点显式
  不超时。AskHost 补齐捕获阶段 Esc、Tab/Shift+Tab 陷阱和滚动锁；产品口径选择**所有确认框初始焦点
  都给取消**。冒烟使用同源 Go 服务托管最新 `web/dist`，避免 vite 跨端口触发既有 Origin/CSRF 守卫。
  全仓 ESLint 仍有 2 个改动前 error（EventForm/PersonForm 的 `no-useless-assignment`），不计入本批。
- **qingye（Svelte 5 + plain CSS，29/29；Vitest 40/40）**：5 处原生 `confirm()` 全部替换为
  `confirm.svelte.ts` + plain-CSS `ConfirmDialog.svelte`；适配 `{code,message,data}` envelope，
  保留离线写队列与 SSE 特例。修复关闭后焦点未归还：opener 在 `askConfirm()` 手势栈保存，cleanup
  后的微任务在单例完全关闭时恢复焦点。prettier/eslint/svelte-check/vite build 退出码均为 0；
  ESLint 仅余 import 页 2 个改动前 `svelte/prefer-svelte-reactivity` warning。
- **mujian（Svelte 5 + 纯 JavaScript，41/41）**：全站本就使用自有 `confirm.js` + `ConfirmModal.svelte`，
  本次补齐捕获阶段 Esc、Tab/Shift+Tab 循环、body 滚动锁、初始焦点（danger 给取消、非 danger 给主按钮）
  与关闭后焦点归还；`api.js` 的 JSON/FormData 路径接入标准客户端，保留 NDJSON `streamRequest()` 与
  令牌门裸 fetch。真实 Go 后端（临时 `DB_PATH`/`UPLOAD_DIR`/`MJ_AUTH_TOKEN`，构建产物同步至
  `internal/web/dist` 后 `go run ./cmd/mujian`）验证动态 `X-Auth-Token`、危险删除 Esc/遮罩均不发
  DELETE、确认删除 2xx 后跳首页且进入软删除列表、404 同源 `{error}` Banner、JSON 导入预览/提交与
  multipart boundary。`prettier --write`、`pnpm lint`、`pnpm build` 退出码均为 0；ESLint 为
  0 error、16 个改动前 `svelte/prefer-svelte-reactivity` warning。最终日志
  `/tmp/mujian-smoke/smoke-run5.log`（`SMOKE_EXIT=0`、`SUMMARY 41/41 passed`），截图使用
  `/tmp/mujian-smoke/mj-r3-59437-1797558493-*.png`；临时库/上传目录和脚本均在 `/tmp/mujian-smoke/`。
- **shenshi（React 19 + TypeScript，40/40，连续两轮）**：全站本就无原生 confirm，统一走自有
  `confirm()` store + `Overlays.tsx` 的 `ConfirmHost`；通用 `ui.tsx/Modal` 已有 `useEscapeLayer`
  顶层 Esc 仲裁、Tab/Shift+Tab 焦点陷阱、`data-autofocus` 初始焦点和关闭后 setTimeout 焦点归还，
  危险确认初始焦点给取消。本批仅给确认框补 `role="alertdialog"`、给 Modal 补 body `overflow`
  滚动锁（多层各自保存/恢复旧值）。`api/client.ts` 接入标准副本并保留本地 `ApiError`、Cookie
  `shenshi_token` + same-origin、`{error}` 与 `timeoutMs: 0` 旧契约，FormData 备份/第三方导入/附件
  上传走标准客户端，`offline.ts` 离线重放保留 fetch。真实 Go 后端（`-addr 127.0.0.1:8084`
  `-db /tmp/shenshi-smoke/data/shenshi.db -token ...`，构建产物同步至 `internal/web/dist` 后
  `go run ./cmd/shenshi`）验证晨省非危险确认主按钮初始焦点/Tab 循环/Esc 归还、顺延
  `POST /api/overdue/roll-over` 2xx 且 `rolled >= 1`、附件 multipart 上传（断言 boundary 与
  Cookie 头）、危险删除附件初始焦点取消且 Esc 不发 DELETE、外部删除任务后页面 toggle 真实 404 与
  toast 显示后端 `{error:"记录不存在"}`、任务删除 Esc/遮罩均不发 DELETE 而确认后 2xx 且列表行消失、
  数字不存在 ID 的 404 信封；无 pageerror、无非预期 4xx（SSE `/api/stream` 由测试上下文 abort，
  避免外部删除后的去抖对账提前卸载待点详情，业务请求仍全部打到真实后端）。
  `pnpm typecheck`/`lint`/`build` 退出码均为 0。最终日志 `/tmp/shenshi-smoke/smoke-run2.log`
  （`SMOKE_EXIT=0`、`SUMMARY 40/40 passed RUN_ID=69843-1797560194`；首轮 `smoke-run1.log` 同为
  40/40），截图 `/tmp/shenshi-smoke/smoke-69843-1797560194-0[1-5]-*.png`；临时库、附件与脚本均在
  `/tmp/shenshi-smoke/`。
- **chuanyan（React 19 + TypeScript，55/55，连续两轮）**：该仓开始时已有 44 个 tracked 修改 +
  3 个未跟踪格式化配置（批次 1），批次 4 与其共存且未覆盖；本批在 chuanyan 仓内仅新增
  `web/src/api/http-client.ts`，并修改 `web/src/api/client.ts`、`web/src/components/Dialog.tsx`，
  `.github/scripts/sync-web-preset.py` 登记第 11 个目标。批次 1 基线快照与批次 4 隔离补丁保存在
  `/tmp/chuanyan-smoke/baseline/`、`batch4-client.patch`、`batch4-dialog.patch`，完整 tracked diff 为
  `/tmp/chuanyan-smoke/chuanyan-tracked.diff`。`client.ts` 保留本地 `ApiError`、`{data,error:{code,message}}`
  拆包与按状态码选择 i18n 文案；ingress、healthz、附件 arrayBuffer 与 SSE 保留专用路径。真实 Go 后端使用
  `CHUANYAN_ADDR=127.0.0.1:8085`、`CHUANYAN_DATA_DIR=/tmp/chuanyan-smoke/data` 启动临时编译二进制；
  冒烟先经 UI 登录换取 `chuanyan_session`，再通过同源 ingress 发中文消息并验证列表渲染与 Cookie 头。
  覆盖设置保留策略的非危险 `alertdialog`（初始焦点主按钮、Tab/Shift+Tab 循环、Esc/遮罩均归还 opener 且
  不发 PUT，确认后 `PUT /api/v1/settings` 200），以及令牌撤销危险确认（初始焦点取消、Tab 循环、Esc/遮罩
  不发 DELETE，确认后 `DELETE /api/v1/tokens/{id}` 200 且卡片进入 `is-revoked`）。消息 DELETE 后端设计为
  幂等，因此 404 信封改用令牌：外部先撤销同一令牌得到 200，UI 再撤销时真实 `DELETE .../tokens/{id}` 返回
  404，单条 Toast 显示后端 `error.message`「令牌不存在、已撤销或是管理员令牌」。测试上下文 abort
  `/api/v1/events` 冻结 SSE 对账；无原生 confirm、无 pageerror，除启动期 `GET /api/v1/auth/me` 401 探针
  与故意制造的令牌 404 外无非预期 4xx。prettier/eslint/typecheck/vite build 退出码均为 0
  （`/tmp/chuanyan-smoke/final-gates.exit`）。最终两轮日志 `/tmp/chuanyan-smoke/smoke-run3.log` 与
  `smoke-run4.log` 均为 `SMOKE_EXIT=0`、`SUMMARY 55/55 passed`（RUN_ID 分别为
  `78321-1797561512`、`78604-1797561556`），最终截图
  `/tmp/chuanyan-smoke/smoke-78604-1797561556-0[1-6]-*.png`，后端请求证据见
  `/tmp/chuanyan-smoke/backend-run3.log`；临时库、脚本与日志均在 `/tmp/chuanyan-smoke/`，仓内未保留测试产物。
- **huozhi（SvelteKit 3 + Svelte 5 + TypeScript，61/61，连续两轮）**：该仓批次开始时 `git status`
  干净，因此本批改动全部归属批次 4：新增标准 `http-client.ts`、`ConfirmHost.svelte` 与
  `confirm-store.svelte.ts`，修改 `http.ts` 兼容层、2 个 HTTP 测试、根布局、`.prettierignore` 和
  12 个路由页面，共 17 个 tracked 修改 + 3 个未跟踪新文件；完整 tracked diff 保存为
  `/tmp/huozhi-smoke/huozhi-tracked.diff`。真实 Go 服务使用临时编译二进制
  `/tmp/huozhi-smoke/huozhi-server -c /tmp/huozhi-smoke/config.yaml`，监听 `127.0.0.1:18086`，
  SQLite/上传/备份均在 `/tmp/huozhi-smoke/data/`，`static_dir` 指向本仓最新 `web/build`。冒烟经 UI
  注册并登录，验证 `hz_token` 以 Bearer 注入、`{code,message,data}` 拆包和中文列表渲染；覆盖账户归档的
  非危险确认（初始焦点主按钮、Tab/Shift+Tab 循环、Esc/遮罩归还 opener 且不发 DELETE），以及标签删除的
  危险确认（初始焦点取消、循环焦点、Esc/遮罩不发请求，确认后 `DELETE /api/tags/{id}` 200、行消失并出现
  成功 toast）。真实 404 用 API 密钥构造：外部先 `DELETE /api/api-keys/{id}` 得 200，UI 再确认吊销同一把
  密钥时得到 404，sonner toast 显示后端 `message`「密钥不存在」。全局无原生 confirm、无 pageerror，
  除故意制造的密钥 404 外无非预期 4xx。最终 prettier/eslint/svelte-check/Vitest/build 退出码均为 0，
  其中 Vitest 19 个文件、212/212 通过，svelte-check 为 0 errors、10 个改动前 warnings
  （`/tmp/huozhi-smoke/final-gates.exit`）。两轮日志 `/tmp/huozhi-smoke/smoke-run1.log` 与
  `smoke-run2.log` 均为 `SMOKE_EXIT=0`、`SUMMARY 61/61 passed`（RUN_ID 分别为
  `94553-1797564123`、`94758-1797564154`），截图 `/tmp/huozhi-smoke/smoke-94758-1797564154-0[1-6]-*.png`，
  后端日志 `/tmp/huozhi-smoke/backend.log`；临时库、脚本、二进制与日志均在 `/tmp/huozhi-smoke/`，仓内未保留测试产物。
- **diarum（SvelteKit + Svelte 5 + TypeScript，58/58，连续两轮）**：该仓开始时仅存在与本任务无关的未跟踪
  `site/`，已全程避让。本批新增标准 `http-client.ts`、`ConfirmHost.svelte` 与 `confirm-store.svelte.ts`，
  修改 `client.ts`、`auth.ts`、`settings.ts`、`diaries.ts`、根布局、设置页和 `DiaryVersionHistoryModal.svelte`，
  共 7 个 tracked 修改 + 3 个本任务新增未跟踪文件；完整 tracked diff（394 行）保存为
  `/tmp/diarum-smoke/diarum-tracked.diff`。真实 Go/Echo + SQLite 服务使用临时编译二进制
  `/tmp/diarum-smoke/diarum-server serve --data-dir /tmp/diarum-smoke/data --http 127.0.0.1:18087`，
  前端 `web/build` 已同步到 Go embed 目录 `internal/static/build/`（该目录构建产物被 `.gitignore` 忽略）。
  冒烟经 UI 注册新用户并自动登录，验证 `diarum_auth_token` 中的 JWT 以 Bearer 注入、标准 `apiRequest` 与
  既有 `pb.authStore` 共存；覆盖日记历史版本恢复的普通确认（初始焦点主按钮、Tab/Shift+Tab 循环、Esc/遮罩
  归还 opener 且不发 restore，确认后 restore 200 并关闭版本弹窗），以及设置页重置 API Token 的危险确认
  （初始焦点取消、Esc/遮罩不发 reset，确认后 reset 200 且请求带 Bearer）。备份重复删除用例先通过 API 创建备份、
  开启隔离用户备份设置，再在外部 `DELETE /api/v1/backups/{id}` 得 200 后点击 UI 确认，等待同一 DELETE 返回
  404，并断言页面内联显示「删除失败」。全局无原生 confirm、无 pageerror，除故意制造的备份 stale DELETE 404
  外无非预期 4xx，restore/reset 均只请求一次。最终 prettier/eslint/`pnpm run check`/build 退出码均为 0；
  该仓未配置前端 Vitest，`check` 为 0 errors、81 个既有 warnings（`/tmp/diarum-smoke/final-gates.exit`）。
  两轮通过日志为 `/tmp/diarum-smoke/smoke-run5.log` 与 `smoke-run6.log`，均为 `SMOKE_EXIT=0`、
  `SUMMARY 58/58 passed`（RUN_ID 分别为 `8085-1797566154`、`8293-1797566184`；run1-run4 为脚本选择器与
  前置状态调试日志，保留在同目录），第二轮截图 `/tmp/diarum-smoke/smoke-8293-1797566184-0[1-6]-*.png`，
  后端日志 `/tmp/diarum-smoke/backend.log`；临时库、脚本、二进制与日志均在 `/tmp/diarum-smoke/`，仓内未保留测试产物。
- **bili-history（Nuxt 4 / Vue 3 + JavaScript，42/42，连续两轮）**：该仓开始时工作区干净；本批新增标准
  `web/utils/http-client.ts`、Vue 参考实现 `composables/useConfirm.ts` 与 `components/ConfirmHost.vue`，
  修改 `app.vue`、`utils/api.js`、`DownloadDialog.vue`、`DynamicDownloader.vue`、`DynamicCardNormal.vue`、
  `Sidebar.vue`、`Images.vue`，并顺手用仓内 Prettier 归一了基线已不合规的 `HistoryContent.vue`、
  `AnimatedAnalytics.vue`、`WatchLater.vue`、`WatchLaterBacklog.vue`；最终为 11 个 tracked 修改 +
  3 个本任务新增未跟踪文件，完整 tracked diff（587 行）保存为 `/tmp/bili-smoke/bili-tracked.diff`。
  真实 Go/Gin + SQLite 服务使用临时二进制 `/tmp/bili-smoke/bili-server`，工作目录
  `/tmp/bili-smoke/run`，监听 `127.0.0.1:18088`；`pnpm generate` 产物同步到 Go embed 目录
  `internal/web/dist`（构建产物被 `.gitignore` 忽略），并在 `/tmp/bili-smoke/config/config.yaml`
  提供可写配置以支持退出接口落盘。冒烟通过 `page.route` 把 `/api/login/check` 模拟为已登录用户，
  图片状态和清空接口走真实后端；通过请求 `Accept: */*` 且无 axios 默认 JSON Accept 断言这两个调用已走标准
  fetch 核心。危险路径覆盖图片清空的 `role="alertdialog"`、`aria-modal/labelledby/describedby`、初始焦点取消、
  body 锁、Tab/Shift+Tab 循环、Esc/遮罩关闭后焦点归还且不发请求，最终确认 `POST /api/images/clear` 200；
  普通路径覆盖侧边栏退出登录初始焦点主按钮、同样焦点陷阱和关闭取消，最终确认 `POST /api/login/logout` 200
  并等待 Sidebar 触发 reload。全局无原生 confirm、无 pageerror、无非预期 4xx，clear/logout 各只请求一次。
  最终 `pnpm format:check`、`pnpm lint`、`pnpm generate` 退出码均为 0；该仓未配置 typecheck/test 脚本
  （`/tmp/bili-smoke/final-gates.exit`）。两轮通过日志为 `/tmp/bili-smoke/smoke-run2.log` 与 `smoke-run3.log`，
  均为 `SMOKE_EXIT=0`、`SUMMARY 42/42 passed`（RUN_ID 分别为 `16215-1797567410`、`16423-1797567441`；
  run1 为冒烟 init script 注入写法问题，应用断言已全过，脚本修正后保留作调试记录），第二轮截图
  `/tmp/bili-smoke/smoke-16423-1797567441-0[1-4]-*.png`，后端日志 `/tmp/bili-smoke/backend.log`；
  临时库、脚本、二进制与日志均在 `/tmp/bili-smoke/`，仓内未保留测试产物。
- **chaxin（无 npm 原生 JavaScript + Go embed，19/19，连续两轮）**：该仓开始时工作区干净，且没有
  `package.json`/打包器，因此不新增 TS 同步目标，而是在仓内维护等价 vanilla 实现：新增
  `web/js/http.js`（`ApiError`、30s 超时、调用方 signal 合并、text/JSON 容错与 `TimeoutError` 分类）
  和 `web/js/confirm.js`（无框架 alertdialog 单例），修改 `web/js/api.js`、`web/js/views/repos.js`、
  `web/styles.css`，替换仓库删除链路唯一的 `window.confirm`；最终为 3 个 tracked 修改 + 2 个本任务新增
  未跟踪文件，tracked diff 保存为 `/tmp/chaxin-smoke/chaxin-tracked.diff`。验证包含
  `node --check` 四个改动/新增 JS 模块、`/opt/homebrew/bin/go test ./...` 全绿、`web/build.sh`
  复制到被 `.gitignore` 忽略的 `internal/web/dist`，再编译临时 Go 二进制；真实 Go + SQLite 服务监听
  `127.0.0.1:18089`，每轮通过 sqlite 预置 `smoke/example` 仓库并由 UI 真实 `DELETE /api/repos/{id}`
  （204）删除。Playwright 上下文显式阻塞 Service Worker，避免 PWA 网络层干扰 `/api/slow` 超时拦截；
  冒烟覆盖 ARIA、危险初始焦点取消、body 锁、Tab/Shift+Tab 循环、Esc/遮罩取消不发请求、焦点归还 opener、
  最终删除只请求一次、HTTP 404 错误归一和 30ms 超时归一。两轮最终日志为
  `/tmp/chaxin-smoke/smoke-run6.log` 与 `smoke-run7.log`，均为 `SUMMARY 19/19 passed`（RUN_ID 分别为
  `45696-1797572418`、`45783-1797572436`；run1-run5 保留为焦点/超时/SW 调试记录），第二轮截图
  `/tmp/chaxin-smoke/smoke-45783-1797572436-0[1-4]-*.png`，后端日志 `/tmp/chaxin-smoke/backend.log`。
  冒烟中发现遮罩 `mousedown` 的默认行为会抢走归还焦点，已在关闭前 `preventDefault()`；同时发现
  `AbortSignal.timeout()` 在 Chrome/Node 中 reject 为 `TimeoutError`，该修复已回灌 TS 预设源并 sync 到
  全部 14 个标准副本。
- **qbhive（无 npm 静态 JS + Go 磁盘交付，11/11，连续两轮）**：跨仓补扫发现停滞回收的暂停/下沉确认仍使用
  原生 `confirm`；本批只修改 `web/static/app.js`，复用并增强既有 `openModal(html, options)` 与
  `confirmDialog(title, message, options)`，替换 `pause`/`demote` 两处入口。通用弹窗补齐
  `role`/`aria-modal`/`aria-labelledby`/`aria-describedby`、可选 body 滚动锁、捕获阶段 Esc、
  Tab/Shift+Tab 陷阱、遮罩 `mousedown` 先 `preventDefault()` 再关闭，以及关闭后微任务归还 opener；
  确认框固定为 `alertdialog`，危险操作初始焦点在取消，普通确认初始焦点在主按钮。该仓不进入 TS `TARGETS`，
  也不做逐字节 sync；tracked diff（128 行）保存为 `/tmp/qbhive-smoke/qbhive-tracked.diff`。验证包含
  复制为 `.mjs` 后 `node --check`、`git diff --check`、`go test ./cmd/server ./internal/web ./internal/config`
  通过；全量 `go test ./...` 仅 `internal/proxy` 的 `TestResolve/system_无系统代理且无_env_→_直连`
  因本机系统代理 `http://127.0.0.1:6152` 失败（日志 `/tmp/qbhive-smoke/go-test-all.log`），与本次静态 JS
  改动无关。真实 Go 服务监听 `127.0.0.1:18090` 提供静态资源；由于临时环境没有 qBittorrent，浏览器 route
  仅把强依赖 qB 的 `POST /api/stalled/scan` 模拟为 200，以隔离验证确认框交互。两轮最终日志
  `/tmp/qbhive-smoke/smoke-run5.log` 与 `smoke-run6.log` 均为 `SUMMARY 11/11 passed`（RUN_ID 分别为
  `51010-1797573711`、`51043-1797573726`），截图 `/tmp/qbhive-smoke/smoke-51010-1797573711-0[1-2]-*.png`；
  覆盖 ARIA、危险初始焦点取消、body 锁、Tab 循环、Esc/遮罩不发扫描请求、焦点归还、最终仅一次扫描请求和
  普通确认初始焦点主按钮。服务停止后 `18090` 已释放。
- **yuexi（Go html/template + Alpine.js + embed 静态 JS，13/13，连续两轮）**：跨仓补扫发现人员删除与首页
  记录删除两处原生 `confirm`；新增 `internal/handler/static/confirm.js`（IIFE 挂到
  `window.confirmDialog`，自带样式注入与单例），修改 `internal/handler/template/layout.html` 引入脚本、
  `person.html` 替换删除人员确认、`home.html` 替换删除记录确认；最终为 3 个 tracked 修改 + 1 个未跟踪新文件，
  tracked diff 保存为 `/tmp/yuexi-smoke/yuexi-tracked.diff`。该实现不进入 TS `TARGETS`：确认框具备
  `role="alertdialog"`、`aria-modal="true"`、标题/描述 id、Esc、Tab/Shift+Tab 循环、body 滚动锁、
  危险初始焦点取消、遮罩 `mousedown` `preventDefault()` 与 opener 焦点归还。验证包含 `node --check`、
  `/opt/homebrew/bin/go test ./...` 全绿与 `git diff --check`。真实 Go + SQLite 服务使用临时二进制
  `/tmp/yuexi-smoke/yuexi-server` 与 `YUEXI_DB_PATH=/tmp/yuexi-smoke/data/yuexi.db` 监听
  `127.0.0.1:18091`，每轮通过登录 API 自动播种人员和当日记录；首页先点击日期格打开 day popup，再真实触发
  `DELETE /api/records/{id}`（200），人员页最后真实触发 `DELETE /api/persons/{id}`（200）。两轮最终日志
  `/tmp/yuexi-smoke/smoke-run2.log` 与 `smoke-run3.log` 均为 `SUMMARY 13/13 passed`（RUN_ID 分别为
  `51347-1797573914`、`51385-1797573929`；run1 为未打开日期弹层的选择器调试记录），截图
  `/tmp/yuexi-smoke/smoke-51347-1797573914-0[1-3]-*.png`；覆盖记录/人员两类危险确认的 ARIA、初始焦点、
  body 锁、Tab 陷阱、Esc/遮罩取消不发 DELETE、焦点归还、最终删除成功与无 pageerror。服务停止后 `18091` 已释放。

以上批次 4 的 12 个 npm/框架仓与试点 feixi/guanfu 合计 14 个 TS 同步目标；`sync-web-preset.py --check`
实测通过（输出「14 个同步目标；参考文件 13 个在位」）。chaxin、qbhive、yuexi 作为无构建/Go 模板 vanilla
例外单独闭环，不占用 TS `TARGETS`。浏览器日志、截图与临时数据库均放在各仓 `/tmp/<repo>-smoke/`，
仓内未保留测试产物，代码改动尚未提交。

### 后续仓库边界

- **zhichang**：本批次按用户指示跳过，未修改其代码或 Git 历史。收尾只读检查时工作区干净，
  交接中提到的 `cmd/devdb/`、`internal/auth/`、`web/src/lib/auth.svelte.ts`、
  `web/src/lib/components/JsonImport.svelte`、`web/src/lib/components/Login.svelte` 已位于本地提交
  `77eded2 feat(auth): 接入单用户会话登录与网页 JSON 导入`（`main` 领先 `origin/main` 1 个提交）；
  后续恢复前应先审阅该本地提交，避免重复改造或覆盖已有实现。
- **ntfy**：前端预设仍不纳入（上游 Vue 工程随上游演进，不套用 web-presets / sync-web-preset），
  保留上游合并结构；自 2026-12 P2 起后端与仓库契约已纳管（`/healthz`、Go 1.27、Makefile、
  卫生基线、dependabot labels、`AGENTS.md`），前端改动仍以上游为准。
- **chaxin**：原生 JS 最小确认框与 HTTP 核心已闭环；后续新增确认优先复用 `web/js/confirm.js`，JS HTTP
  副本需与 TS 预设保持行为语义一致（尤其 `AbortError`/`TimeoutError` 分类）。该仓无 npm lint/format/test
  门禁，验证口径为 `node --check`、`go test ./...`、`web/build.sh` 与真实浏览器冒烟。
- **qbhive**：静态 JS 仓的两处停滞回收确认已收敛到增强后的 `confirmDialog()`；后续新增危险操作应复用同一
  `openModal/confirmDialog` 入口，不要回退到原生 `confirm`。该仓不使用标准 TS HTTP 副本；本机全量 Go 测试
  受系统代理环境影响时，以相关包测试与浏览器冒烟为准，并保留失败日志供复核。
- **yuexi**：Go template + Alpine 页面的两处删除确认已收敛到 `/static/confirm.js`；后续服务端模板内新增确认
  应调用 `window.confirmDialog()`，不要在内联脚本中新增原生 `confirm`。该仓无 npm 门禁，验证口径为
  `node --check`、`go test ./...` 与真实浏览器冒烟。
- **diarum**：确认框已全部收敛，HTTP 标准核心已接入并完成首批 JSON API 迁移；其余约 96 处分散 fetch
  （Blob/FormData/AI 流/SSE/导入导出等）仍属后续专项治理，并继续避让既有未跟踪 `site/`。
- **bili-history**：Vue/Nuxt 参考形态、全部原生 confirm 与首批图片 JSON API 已闭环；存量 axios API、
  其余 Vant 命令式确认框（下载/动态/调度/数据管理等页面）以及下载、上传、流式和外部 B 站请求仍属后续专项。

---

## 九、自检

```bash
python3 scripts/check-repo-baseline.py          # 「前端基线」列：三件套 + lint/format 接线
python3 scripts/check-embed.py                  # 交付形态（内嵌 / 登记例外 / 文档声称）
python3 scripts/sync-web-preset.py --check      # 传输层副本一致 + 组件参考集在位
```
