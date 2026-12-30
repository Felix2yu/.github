# Felix2yu/.github — 统一 CI/CD 工作流

13 个自研 Go 仓库共用的 GitHub Actions 规范。构建、版本发布、镜像构建、公共基镜、
Codecov 上报五处逻辑各只有一份实现；各仓库只保留一个薄调用文件传参数。

前端一律用 **pnpm**：工具与版本不靠 workflow 猜，而是读各仓库自己的声明——
Node 版本读 `.nvmrc`，包管理器读 `package.json` 的 `packageManager` 字段，
两者缺任何一项 CI 直接失败（不设兜底值）。

```
Felix2yu/.github/
├── .github/workflows/
│   ├── reusable-test.yml      测试 + 覆盖率 → Codecov
│   ├── reusable-image.yml     预编译 + 双架构镜像 + manifest 合并
│   ├── reusable-release.yml   5 平台二进制 + 版本注入 + 校验和
│   ├── base-image.yml         公共基镜构建发布 + 触发各应用重建
│   └── self-test.yml          本仓库门禁（actionlint + 重复块一致性检查）
├── docs/                      跨仓库契约：写进任一项目都只有那一个项目看得到
│   ├── PWA.md                 PWA 实现规范（图标 / head / manifest / SW）
│   ├── docker.md              容器镜像（装配式 / 非 root / 基镜像 pin / 探活）
│   ├── backup.md              SQLite 备份契约（应用自导出 / BACKUP_SQLITE_* / exec 身份）
│   ├── api-contract.md        Go 服务 HTTP 契约（命名 / 健康检查 / 错误体 / 鉴权 / 删除生命周期）
│   ├── mcp-contract.md        MCP 服务端契约（官方 SDK / 无状态传输 / 鉴权 / 工具注解与测试）
│   ├── p1-changes.md          跨仓库统一治理变更说明（P1：错误脱敏 / 环境变量前缀 / AGENTS.md / Go 基线）
│   ├── repo-baseline.md       仓库基线（README / LICENSE / CI / 三件套 / 忽略规则）
│   ├── dependabot.md          依赖更新配置与合并策略
│   ├── frontend.md            前端契约：工具链 / 产物位置 / HTTP 与组件交互预设（Confirm/Modal/Toast/Banner）
│   ├── project-structure.md   项目结构（目录树 / 职责 / 差异矩阵 / 迁移 SOP）
│   ├── release.md             发布规范（版本注入 / tag / CHANGELOG）
│   ├── build-script.md        构建脚本（build.sh 骨架 / 工具链解析 / 产物内嵌）
│   ├── code-style.md          格式基线（editorconfig / gitattributes / golangci / swift-format）
│   ├── makefile.md            命令入口（七目标 build/dev/test/lint/fmt/docker/clean）
│   └── cpu-baseline.md        CPU 指令集基线（CGO 编译环境 / AVX 门控 / 基线实测值）
├── templates/                 格式基线 / 新项目脚手架的来源（格式模板由 sync 脚本分发，禁手改）
│   ├── AGENTS.md              Go 服务 AGENTS.md 模板（目录 / 命令 / HTTP 契约 / 5xx 脱敏）
│   ├── AGENTS.swift.md        Swift 客户端 AGENTS.md 模板（目录 / 命令 / 并发 / 强解包约定）
│   ├── editorconfig
│   ├── gitattributes
│   ├── golangci.yml
│   └── swift-format.json      Swift 格式化 + lint 基线（swift-format 配置）
├── preset/
│   └── dependabot.yml         组织统一的依赖更新配置模板（整份覆盖，别手改副本）
├── pwa-preset/                PWA 预设：图标生成器、head 片段、manifest / SW 模板
├── web-presets/               前端预设：HTTP 客户端、Tailwind v4 token、React/Svelte 组件参考集（Confirm/Modal/Toast/Banner）
├── docker/
│   └── base/                  公共运行时基镜（alpine / debian 两版 + 通用降权入口）
└── scripts/
    ├── check-pm-blocks.sh         前端解析/安装重复块逐字节一致性
    ├── check-reusable-inputs.py   调用方 input 契约校验（本地跑）
    ├── check-pwa.py               PWA 契约自检（本地跑）
    ├── check-docker.py            容器镜像自检（本地跑）
    ├── check-api-contract.py      Go 服务契约自检（/healthz 免鉴权入口 / AGENTS.md / Go 基线）
    ├── check-repo-baseline.py     仓库基线自检（本地跑）
    ├── check-repo-hygiene.py      仓库卫生自检（Agent 目录 / 产物 / build.sh / 格式）
    ├── check-embed.py             前端交付形态自检（内嵌 / 登记例外 / 文档声称）
    ├── sync-format-baseline.py    把 templates/ 分发到各仓（--check 只比对）
    ├── sync-web-preset.py         分发 HTTP 客户端副本并校验组件参考集在位（--check 只比对）
    └── check-cpu-baseline.py      CPU 指令集自检（本地跑；产物扫描需 objdump）
```

> 前端解析与安装两块代码在三个 reusable workflow 里有 4 份物理副本（release 有
> `static` 与 `glibc` 两个 job），由 `scripts/check-pm-blocks.sh` 逐字节钉住。
> 本地改完先 `bash scripts/check-pm-blocks.sh`。

---

## 一、接入

在目标仓库建 `.github/workflows/ci.yml`：

```yaml
name: CI

on:
  push:
    branches: [main]
    tags: ['v*']
  pull_request:
    branches: [main]
  release:
    types: [published]
  # 公共基镜更新后由 base-image.yml 触发即时重建（可选，但推荐加上）
  repository_dispatch:
    types: [base-image-updated]
  schedule:
    - cron: '0 3 * * 1'
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  test:
    uses: Felix2yu/.github/.github/workflows/reusable-test.yml@v1
    secrets:
      CODECOV_TOKEN: ${{ secrets.CODECOV_TOKEN }}
    with:
      go-dir: .
      test-packages: ./...

  image:
    needs: test
    permissions:
      contents: read
      packages: write
    uses: Felix2yu/.github/.github/workflows/reusable-image.yml@v1
    with:
      go-dir: .
      main-package: ./cmd/shenshi
      binary-name: shenshi
      image-name: ghcr.io/felix2yu/shenshi

  release:
    if: github.event_name == 'release'
    permissions:
      contents: write
    uses: Felix2yu/.github/.github/workflows/reusable-release.yml@v1
    with:
      go-dir: .
      main-package: ./cmd/shenshi
      binary-name: shenshi
```

**四条必须遵守的规则**：

1. **引用必须 pin tag**，不能写 `@main`。`v1` 是移动 tag，`v1.0.0` 起是不可变 release tag。
2. **权限只能向下收紧**——被调 workflow 里写了 `packages: write` 不等于真的拿到。
   调用方 job 必须自己声明，否则 GHCR push 会 403。
3. **不要写 `secrets: inherit`**。`GITHUB_TOKEN` 由平台自动授予被调 workflow；
   只有 `CODECOV_TOKEN` 需要显式传。
4. **有前端就交三件套**：`<web-dir>/package.json` 里的 `packageManager` 字段、
   `<web-dir>/pnpm-lock.yaml`、仓库根的 `.nvmrc`。缺任何一项 CI 直接失败——
   这是有意的：以前靠 lockfile 是否存在来猜包管理器，`bun.lock` 与
   `package-lock.json` 并存时就把 CI 猜偏过（见第七节）。

---

## 二、参数契约

### reusable-test.yml

| input | 类型 | 默认 | 说明 |
|---|---|---|---|
| `go-dir` | string | `.` | `go.mod` 所在目录。**留空 = 本仓库没有 Go 后端**（如 WebMonitor 的 Python 后端），此时跳过 setup-go / vet / test / Go 覆盖率，只跑前端部分。默认值保持 `.` 是有意的：宁可让漏传的 Go 仓库报错，也不要静默不测。**仅 `reusable-test.yml` 支持空值**，image / release 仍要求有 Go 目录 |
| `test-packages` | string | `./...` | `go test` 目标包；main 包带 `//go:embed` 时改 `./internal/...` |
| `test-flags` | string | `-covermode=atomic` | 追加参数，如 `-race` |
| `test-cgo` | string | `''`（沿用 runner 的 1） | 显式覆盖 `CGO_ENABLED`。`-race` 与 CGO 依赖都要求 1——测试产物不发布、静态与否无意义，所以默认不关掉它；确需关闭填 `0` |
| `build-tags` | string | `''` | 传给 `go vet` / `go test` 的 `-tags`。ntfy = `sqlite_omit_load_extension osusergo netgo` |
| `docs-command` | string | `''` | 仓库根执行，`go vet` 之前。生成 npm 之外的前置产物（如 ntfy 的 mkdocs 文档 → `server/docs`）。命令须保证无缓存时也能跑通 |
| `docs-cache-path` / `docs-cache-key-files` | string | `''` / `requirements.txt` | 对该路径做 `actions/cache`，纯加速用 |
| `docs-python` | string | `python3` | 注入给 `docs-command` 的 `$PYTHON` |
| `vet` | boolean | `true` | |
| `pre-test-command` | string | `''` | 在 `go-dir` 内执行，生成 `go:embed` 依赖物 |
| `web-dir` | string | `''` | 空 = 无前端 |
| `node-version-file` | string | `.nvmrc` | 相对仓库根。读不到就失败，**不设兜底版本** |
| `web-build-command` | string | `''` | 非空则替换默认的 `pnpm run build`；依赖仍由本流程统一 `pnpm install --frozen-lockfile` 安装 |
| `web-test-command` | string | `''` | 如 huozhi 的 `pnpm run test:coverage` |
| `web-lint-command` | string | `''` | 非空则在依赖装好后跑前端 lint，一般写 `pnpm run lint`。**开启前先本地验证 lint 是绿的** |
| `coverage-file` | string | `coverage.out` | 相对 `go-dir` |
| `frontend-coverage-file` | string | `''` | 相对仓库根 |
| `codecov-flag-go` / `codecov-flag-web` | string | `backend` / `frontend` | |
| `codecov-disable-search` | boolean | `false` | qiansi = true |
| `runs-on` | string | `ubuntu-26.04` | |

secrets：`CODECOV_TOKEN`（`required: false`）

> **为什么单独有 `web-lint-command`**：本仓群的 test job 一度完全没有 lint 步骤，
> major 升级只有「构建侧」被验证过。实测 `typescript-eslint@8.71` 在 `typescript@7.0.2`
> 下是**加载期硬失败**（`Error: typescript-eslint does not support TS 7.0.`，退出码 2），
> 而 pnpm 默认 `strict-peer-dependencies=false`，连 `pnpm install --frozen-lockfile`
> 都拦不住（peer 要求 `>=4.8.4 <6.1.0` 只降级成警告）。这类问题只在跑 lint 时露头。
>
> 现状（2026-10-23 本地逐个 `pnpm install --frozen-lockfile` + `pnpm run lint` 实测）：
> 已开启 13 个 —— feixi、shenshi、guanfu、qiansi、qingye、siwu、tuqie、zhichang、
> diarum、mujian、bili-history、ntfy、huozhi，全部 exit=0（warning 最多的 qiansi 45 条、
> diarum 41 条、huozhi 211 条，都不失败；bili-history 是 0 problems）。
> 未开启：**WebMonitor** —— 即将废弃，不再纳入。
>
> **huozhi 的整改记录**（模板仓，也是唯一需要动代码的）：83 个不符合自家 prettier
> 配置的文件用 `pnpm run format` 重排（+2367/−1854）；过去 `prettier --check && eslint`
> 在 prettier 处就短路，**356 个 eslint error 从没露过面**。根因是模板仓的 rules 段
> 没和派生仓对齐，对齐后剩 140 个，按类修完：
> `no-navigation-without-resolve` ×51 → 全走 `resolve()`（本仓开了 typed routes，
> 路由 id 要带 `/(auth)` 分组前缀，动态段用 `resolve('/(auth)/accounts/[id]', { id })`）；
> `require-each-key` ×33 → 按元素结构补 key；`no-unused-vars` ×31、`no-empty` ×15
> （补「为什么可以忽略」的注释）、失效的 `svelte-ignore` ×1。
> 其中 `no-constant-binary-expression` ×7 是真 bug：`` `Bearer ${getToken()}` || '' ``
> 的反引号永远非空，`|| ''` 是死代码，未登录时会发出 `Authorization: Bearer null`。
> 复验：lint exit=0，svelte-check 0 errors / 10 warnings 与改动前一致，
> vitest 19 files / 212 passed 与改动前一致，build 成功。
>
> 默认关闭的原因就在这里：这一项一开就是把主干判红，必须先有本地实测。

> **包管理器不是入参**：读 `<web-dir>/package.json` 的 `packageManager`，只接受 `pnpm@<版本>`。
> 写成 `npm@` / `bun@` 或缺字段都会让 job 直接失败，并打印可复制的修复行。

### reusable-image.yml

| input | 类型 | 默认 | 说明 |
|---|---|---|---|
| `go-dir` | string | `.` | |
| `main-package` | string | `.` | 相对 `go-dir` |
| `binary-name` | string | **必填** | |
| `image-name` | string | **必填** | 如 `ghcr.io/felix2yu/shenshi` |
| `cgo` | string | `off` | `off \| glibc \| static` |
| `build-tags` | string | `''` | 传给 `go build` 的 `-tags` |
| `static-ldflags` | string | `-linkmode=external -extldflags=-static` | `cgo=static` 时追加的链接选项 |
| `static-verify-command` | string | `''` | 非空则以它替代默认的「无 INTERP 段」校验 |
| `dockerfile` | string | `Dockerfile` | |
| `context` | string | `.` | |
| `prebuilt-dest` | string | `bin` | 二进制落到 Docker 上下文的位置 |
| `build-ldflags` | string | `-s -w` | |
| `web-dir` / `node-version-file` / `web-build-command` / `frontend-stage-command` | | | 同 test |
| `frontend-stage-command` | string | `''` | 仓库根执行：把前端产物摆到 `go:embed` 位置和/或 `dist/` |
| `runner-amd64` / `runner-arm64` | string | `ubuntu-26.04` / `ubuntu-26.04-arm` | |
| `build-args` | string | `''` | |
| `push-images` | boolean | `true` | |

### reusable-release.yml

| input | 类型 | 默认 | 说明 |
|---|---|---|---|
| `go-dir` / `main-package` / `binary-name` | | | 同上 |
| `cgo` | string | `off` | `off` 走单 runner 交叉编译；非 `off` 走各平台原生 runner |
| `build-tags` | string | `''` | CGO 平台（linux）的 `-tags` |
| `cgo-off-platforms` | string | `''` | 逗号分隔的 goos，强制 `CGO_ENABLED=0`。ntfy = `darwin,windows` |
| `build-tags-cgo-off` | string | `''` | 上述平台追加的 `-tags`。ntfy = `noserver` |
| `static-ldflags` | string | `-linkmode=external -extldflags=-static` | `cgo=static` 时追加的链接选项 |
| `extra-version-vars` | string | `''` | 额外 `-X` 注入。ntfy = `main.commit={{sha8}} main.date={{date}}`（占位符在 shell 里展开） |
| `docs-*` 组 | | | 同 image |
| `version-var` | string | `main.version` | 被注入的符号；diarum = `main.Version` |
| `release-platforms` | string | `linux/amd64,linux/arm64,darwin/amd64,darwin/arm64,windows/amd64` | |
| `build-ldflags` | string | `-s -w` | |
| `web-dir` / `node-version-file` / `web-build-command` / `frontend-stage-command` | | | 同 image |
| `pre-build-command` | string | `''` | 编译前在仓库根执行 |
| `extra-files` | string | `''` | 额外挂到 release 的文件 |

---

## 三、镜像 tag 策略（统一）

`docker/metadata-action` 统一产出，不再手写拼装：

| 场景 | 产出的 tag |
|---|---|
| 推到默认分支 | `latest`、`sha-<40hex>` |
| 推 `v1.2.3` tag | `v1.2.3`、`1.2`、`sha-<40hex>`、`latest` |
| `release published` | 同「推 tag」——版本化镜像在发布事件也会构建（与 tag push 同一 ref 下幂等，不会产生重复镜像） |
| PR | 只构建不推送 |

多架构 manifest 由 `docker buildx imagetools create` 合并 amd64 + arm64。

> 消费端的 `image` job **不再**用 `if: github.event_name != 'release'` 排除发布事件。
> 这样「发布」既出二进制（release job）也出版本化镜像（image job），二者同时跑；
> 新 tag 同时触发 push 与 release 两条流水线时，因 `concurrency.group` 共用 `refs/tags/vX` 会自动串行，不会并发写 GHCR。

### 公共运行时基镜

应用镜像不再各自 `apk add` / `apt install`，而是统一 `FROM ghcr.io/felix2yu/base:<variant>`：

| 基镜 tag | 基底 | 内含 |
|---|---|---|
| `alpine-3.24` | `alpine:3.24` | ca-certificates、tzdata、su-exec、`app` 用户、降权入口 |
| `debian-13` | `debian:13-slim` | 同上，降权用 gosu（glibc，供 CGO 的 mujian） |

定义在 `docker/base/`，由 `.github/workflows/base-image.yml` 构建：双 runner 出 amd64/arm64
→ `imagetools create` 合并 manifest → 向 `docker/base-repos.txt` 列出的每个应用仓库发
`repository_dispatch(base-image-updated)`。应用 `ci.yml` 加 `on.repository_dispatch`
即即时重建；各应用原有的每周 `schedule` 是兜底。

> **什么改动会触发基镜重建**：只有 `docker/base/**` 下的构建输入（Dockerfile / entrypoint）。
> 目录里的 README 和这份订阅清单都被排除在外 —— 登记新仓库不该顺手重建一次镜像再向全量
> 仓库发一轮 dispatch（2026-10-18 与 10-24 各踩过一次，每次白跑 4 个 build job + 17 次下游重建）。

> **为什么不 pin digest**：基镜一变就主动触发重建，`pull: true` 会重新解析 tag，各应用
> 不必手改 digest。这也是唯一豁免 digest 的 `FROM`（见 [docs/docker.md](docs/docker.md) 第三节）。
>
> **需要的 secret**：`DISPATCH_TOKEN` —— 一个对各应用仓库有写权限的 token：
> fine-grained PAT 用 `Contents: Read and write`（Repository access 要覆盖
> `docker/base-repos.txt` 里的全部仓库），或 classic PAT 带 `repo` scope。未配置时 `notify` 只告警不失败，
> 靠各应用的每周 `schedule` 兜底（基镜更新最多延迟 7 天才带进应用镜像）。

---

## 四、CGO 形态（off / glibc / static）

| 值 | 适用 | 做法 |
|---|---|---|
| `off` | 12 个仓库 | `CGO_ENABLED=0` 静态链接，单runner 交叉编译 |
| `glibc` | **幕间（mujian）** | 在 `golang:1.27-bookworm`（glibc 2.36）容器内编译 + `readelf` 校验 glibc 下限 |
| `static` | **ntfy** | 在 `golang:1.27-alpine` 容器内 `apk add build-base` 后编译，追加 `-extldflags=-static`；再用 `readelf` 断言**无 INTERP 段** |

**为什么幕间要在容器里编**：CGO 把二进制绑死在编译机的 glibc 上。若直接在 runner 上编，
glibc 下限就成了 GitHub runner 轮换的属性——`ubuntu-latest` 从 24.04（glibc 2.39）滚到
26.04（2.42）时不会改任何一行 workflow，却会让已发布的镜像在启动时报
`GLIBC_2.43 not found`，而 CI 全程是绿的。放进固定 glibc 的容器，下限变回仓库自己的属性。

配套的 `Verify glibc floor` 步骤从 Dockerfile 读运行镜像版本自动比对，
升基镜像时会自动放宽这条检查。

**为什么 ntfy 走 `static`**：它的运行镜像是 alpine（musl），而 go-sqlite3 必须开 CGO。
`CGO_ENABLED=1` 默认产出的是 glibc 动态链接二进制，扔进 alpine 会在启动时
`Error loading shared library libc.musl-x86_64.so.1`，且 CI 全程是绿的。
所以既要在 alpine 里编（避免 glibc 依赖），又要 `-extldflags=-static`（连 musl 也不依赖），
最后用「无 INTERP 段」把这件事钉死——`readelf -l | grep INTERP` 是唯一能证明「真静态」的手段。

> `golang:*-alpine` **不含 gcc**，必须先 `apk add --no-cache build-base`，
> 否则报 `C compiler "gcc" not found`。这一步已内置在 workflow 里。

---

## 五、版本号：不需要手写

| 版本 | 来源 |
|---|---|
| Go | 读 `<go-dir>/go.mod` |
| Node | 读仓库根的 `.nvmrc`；缺文件直接失败，**没有兜底版本** |
| pnpm | 读 `<web-dir>/package.json` 的 `packageManager`；`pnpm/action-setup` 自己解析 |
| 发布版本 | git tag → `-X main.version=<tag>` 注入二进制 |
| 镜像 tag | metadata-action 从 ref / semver / sha 自动推导 |

**各仓库需要加的代码**（main 包新增 `version.go`）：

```go
package main

// version 由 CI 注入：-ldflags "-X main.version=v1.2.3"；本地 go build 时为 "dev"。
var version = "dev"
```

该变量**必须被真正引用**（接 `-version` flag 或启动日志即可），否则链接器会优化掉符号，
`-X` 静默失效。

---

## 六、升级流程

1. 在本仓库改 workflow → `self-test.yml`（actionlint + `scripts/check-pm-blocks.sh`）必须绿
2. 跑 `scripts/check-reusable-inputs.py`（需 `pip install pyyaml`）——
   它比对全部调用方 `ci.yml` 传的 input 与本仓库声明的是否一一对应。
   **这一步不能省**：传了未声明的 input，GitHub 只给 `startup_failure`，
   没有 job、没有日志，actionlint 也推不出远端契约。
3. 若改了 input 契约：新增可选参数（向后兼容）或同步更新全部 13 个调用方。
   **删参数尤其危险**——调用方多传未声明的 input 会让 job 直接 `startup_failure`。
4. 打不可变 tag：`git tag v1.1.0 && git push origin v1.1.0`
5. 移动 `v1` 到新提交：`git tag -f v1 && git push -f origin v1`
6. 批量升级调用方时开 PR，逐个验证（Dependabot **不会**更新 reusable workflow 的 ref）

---

## 七、已知坑

- `.github` 仓库的路径是双重的：`Felix2yu/.github/.github/workflows/x.yml@v1`
- `github.repository` 在 reusable workflow 里指向**本仓库**而非调用方——所以 `image-name` 必填
- `needs` 一个被 `if` 跳过的 job 会连带跳过下游，`publish` job 已用 `if: ${{ !cancelled() }}` 兜底
- fork / Dependabot PR 的 token 只读、secrets 为空，login / push / codecov 都需 `if` 守卫
- `download-artifact@v8` 必须配 `digest-mismatch: warn`（upload 用 v7，无 digest 元数据）
- GHA 缓存 scope 带 `binary-name` 维度，避免跨仓库撞车；仓库上限 10GB
- runner 必须写死版本（如 `ubuntu-26.04`），用 `ubuntu-latest` 会在大版本轮换时静默改 glibc
- **调用方传了被调 workflow 未声明的 input 会直接 `startup_failure`**：没有 job、没有日志，
  只能看到 conclusion。排查时第一件事是比对两边 input 名是否一一对应
- **装配式 Dockerfile 要求 `.dockerignore` 不得排除 `bin/` 与 `dist/`**：
  否则 `COPY bin/<binary>` 报 `CopyIgnoredFile: ... excluded by .dockerignore`。
  同时本地 `docker build` / `docker compose build` 前必须先编译出二进制
- 若仓库原有「校验 Dockerfile 基镜像版本 == .nvmrc / go.mod」这类脚本，
  改为装配式后 Dockerfile 不再声明工具链版本，该校验失去对象，需一并调整
- **包管理器只用 pnpm，且只读声明、不探 lockfile**。解析块在 4 处（test / image / release×2）
  物理存在，由 `scripts/check-pm-blocks.sh` 逐字节校验——改一处必须四处一起改。
- **npm 风格写在 package.json 顶层的 `overrides` 不会被 pnpm 读取**（pnpm 认 `pnpm-workspace.yaml`
  的 `overrides:`，或 package.json 的 `pnpm.overrides`）。迁移前它很可能一直是空转的，
  迁完用 `pnpm why <包名>` 逐条核实是否真的生效。
- **`--legacy-peer-deps` 在 pnpm 没有对应物**，该入参已废除。peer 冲突写进各仓
  `pnpm-workspace.yaml` 的 `peerDependencyRules.allowedVersions`
  （例：qiansi 的 `typescript ^6` 与 `@typescript/native`＝TS 7 并存）。
- **pnpm 10+ 默认不执行依赖的构建脚本**。本仓群唯一带 install script 的包是 macOS-only 的
  `fsevents`，CI 跑 linux 不受影响；本地需要时在该仓 `pnpm-workspace.yaml` 写
  `onlyBuiltDependencies: [fsevents]`。
- `binaries-matrix` job 会落在 macos / windows runner 上，因此解析与安装块**必须写 `shell: bash`**
  （默认 pwsh 下 `case`、`[ -f ]` 直接语法失败），并用 `sed` 而非 `jq` 取 `packageManager`
  ——windows runner 不保证有 jq，而此刻 `setup-node` 还没跑。

---

## 八、已接入仓库参数表

套用时**需要按仓库调整的只有 6 类键**：`go-dir`、`main-package`、`binary-name`、
`image-name`、`web-dir` + `frontend-stage-command`、`test-packages`。

> 本表随 [project-structure.md](docs/project-structure.md) 的迁移批次更新：目录改名
> （`frontend`→`web`、`site`→`web`、`internal/web`→`web`）与模块回根
> （`server`/`backend`→`.`）都会动这里的 `go-dir` / `web-dir` 两列。

带前端的仓库另外要各交一份三件套（见第一节规则 4），`packageManager` **全组织统一**：
`"packageManager": "pnpm@11.22.0"`——它是 pnpm 版本的唯一来源，workflow 里不再有 `version: 11`。
Node 同样拉平到一个版本：8 个前端仓库的仓库根 `.nvmrc` 现在都是 `26`，
与 `qingye/Dockerfile`、`WebMonitor/Dockerfile.slim` 的 `node:26-alpine` 对齐；
新增仓库必须交 `.nvmrc`，否则 `setup-node` 的 `node-version-file` 直接读不到而失败（这是设计，不是 bug）。

> 选 11.22.0 而不是更新的 12：现有 `pnpm-lock.yaml` 全是 `lockfileVersion: 9.0`，
> 由 pnpm 11 生成、CI 也一直在装 11。升 pnpm 大版本等于同时赌一次 lock 格式与
> `--frozen-lockfile` 的匹配，应作为独立一次 PR：先在 canary 仓库清缓存跑通再铺开。
> 本机装的 pnpm 若比声明新，pnpm 会自己按 `packageManager` 切到 11.22.0（需要联网解析一次）。
>
> **canary 已就位**：司寤 `siwu`（2026-10-22 接入）声明 `pnpm@12.14.0`，实测仍产出
> `lockfileVersion: 9.0`，`pnpm install --frozen-lockfile` 26ms 通过，Vite 8 构建正常。
> 即「12 会改 lock 格式」这个假设在当前版本不成立。但铺开仍应是独立一次 PR：
> 12 的新行为（安装时校验供应链策略、自动写入 `minimumReleaseAgeExclude`）需要逐个仓库确认。

| 仓库 | go-dir | main-package | binary-name | image-name | web-dir | cgo | 需额外设置 |
|---|---|---|---|---|---|---|---|
| feixi | `.` | `./cmd/feixi` | `feixi` | `ghcr.io/felix2yu/feixi` | `web` | off | `frontend-stage-command` 拷 `web/dist` → `internal/web/dist`（go:embed；npm 工程 2026-10-16 从 `internal/web` 迁至 `web/`，原「就地构建即 embed 位」的免 stage 写法随之失效） |
| shenshi | `.` | `./cmd/shenshi` | `shenshi` | `ghcr.io/felix2yu/shenshi` | `web` | off | `frontend-stage-command` 拷 `web/dist` → `internal/web/dist`（go:embed，占位 `.gitkeep` 已提交）；`test-packages: ./...` |
| guanfu | `.` | `./cmd/guanfu` | `guanfu` | `ghcr.io/felix2yu/guanfu` | `web` | off | `web-build-command: pnpm run check && pnpm run build`（SvelteKit 带类型）；`frontend-stage-command` 拷 `web/build` → `internal/web/dist`（go:embed，仓库里只有 `.gitkeep` 占位）；`test-packages: ./...` |
| qiansi | `.` | `./cmd/server` | `qiansi` | `ghcr.io/felix2yu/qiansi` | `web` | off | `codecov-disable-search: true`；前端另打 `web-dist.zip`；TS 6/7 并存的 peer 规则写在 `web/pnpm-workspace.yaml` |
| mujian | `.` | `./cmd/mujian` | `mujian` | `ghcr.io/felix2yu/mujian` | `web` | **glibc** | `test-cgo: '1'`；`frontend-stage-command` 拷 `web/dist` → `internal/web/dist`（go:embed），并另拷一份到根 `dist/` 供 Dockerfile COPY |
| huozhi | `.` | `./cmd/huozhi-server` | `huozhi-server` | `ghcr.io/felix2yu/huozhi` | `web` | off | `web-test-command: pnpm run test:coverage` + `frontend-coverage-file` |
| qingye | `.` | `./cmd/qingye` | `qingye` | `ghcr.io/felix2yu/qingye` | `web` | off | `web-build-command: pnpm run check && pnpm run build` + `web-test-command: pnpm run test`（原来自有的 web-check job 已删，SvelteKit 的 check 走这里） |
| diarum | `.` | `./cmd/diarum` | `diarum` | `ghcr.io/felix2yu/diarum` | `web` | off | `version-var: main.Version`（本仓库变量是大写） |
| bili-history | `.` | `./cmd/bili-history` | `bili-history` | `ghcr.io/felix2yu/bili-history` | `web` | off | `web-build-command: pnpm run generate`；`test-packages: ./internal/config/... ./internal/utils/... ./internal/models/... ./internal/database/...` |
| liuying-engine | `.` | `.` | `liuying-engine` | —（无 Dockerfile，删掉 image job） | — | off | — |
| WebMonitor | `''`（后端是 Python） | — | — | —（自有 Docker 流程） | `frontend` | — | 只套用 `reusable-test.yml`：`go-dir: ''` 让 Go 步骤全部跳过；镜像仍由 `Dockerfile.slim` / `frontend/Dockerfile` 自己构建，它们的 Node 阶段用 `node -p "...packageManager.slice(5)"` 解析 pnpm 版本 |
| qbhive | `.` | `./cmd/server` | `qbhive` | `ghcr.io/felix2yu/qbhive` | — | off | — |
| zhichang | `.` | `./cmd/zhichangd` | `zhichangd` | `ghcr.io/felix2yu/zhichang` | `web` | off | `web-build-command: pnpm run check && pnpm run build`；**不需要** `frontend-stage-command`（`web/embed.go` 的 `//go:embed all:build` 直读 `web/build`）；`test-packages: ./internal/...`（入口带 embed，`./...` 在前端未构建时会报 no matching files） |
| siwu | `.` | `./cmd/siwu` | `siwu` | `ghcr.io/felix2yu/siwu` | `web` | off | `web-build-command: pnpm run check && pnpm run build`；`frontend-stage-command: bash scripts/build.sh --stage-only`（同步逻辑只存在于 build.sh，不写第二份 `cp`）；`test-packages: ./internal/...`（`cmd/siwu` 带 `//go:embed`，前端未构建时 `./...` 报 no matching files）；`packageManager` 为 **pnpm@12.14.0**（见上节 canary 说明） |
| chuanyan | `.` | `./cmd/chuanyan` | `chuanyan` | `ghcr.io/felix2yu/chuanyan` | `web` | off | `frontend-stage-command: bash scripts/build.sh --stage-only`（embed 位 `internal/static/dist`）；`test-flags: -race -covermode=atomic`；`BACKUP_SQLITE_CMD=/app/chuanyan backup` + `BACKUP_SQLITE_EXT=zip`（备份产物是「数据库 + 附件」的 zip，按 zip 魔数校验）；release 用 `version-var: github.com/Felix2yu/chuanyan/internal/buildinfo.Version` + `extra-version-vars` 注入 Commit/BuildTime |
| fengyue | `.` | `./cmd/fengyue` | `fengyue` | `ghcr.io/felix2yu/fengyue` | `web` | off | `web-build-command: pnpm run check && pnpm run build`；`web-lint-command: pnpm run lint`；`web-test-command: ''`（无前端测试）；`frontend-stage-command: mkdir -p internal/web/dist && cp -R web/dist/. internal/web/dist/`（go:embed 位 `internal/web/dist`，仅 `.gitkeep` 入库）；test 与 image 两个 reusable job 的构建/stage 参数对齐；CI 已接 `repository_dispatch(base-image-updated)` 与每周一 03:00 `schedule` 兜底（`0 3 * * 1`） |
| whoami | `.` | `./cmd/whoami` | `whoami` | `ghcr.io/felix2yu/whoami` | — | off | `test-flags: -race -covermode=atomic`；无 compose（单容器 + 装配式 Dockerfile，已登记变体）；Go 模板型 |
| yuexi | `.` | `./cmd/yuexi` | `yuexi` | `ghcr.io/felix2yu/yuexi` | — | off | `test-flags: -race -covermode=atomic` |
| chaxin | `.` | `./cmd/server` | `chaxin` | `ghcr.io/felix2yu/chaxin` | — | off | 前端非 npm：`frontend-stage-command: sh web/build.sh` |
| liuxia | `.` | `./cmd/liuxia` | `liuxia` | `ghcr.io/felix2yu/liuxia` | — | off | `test-flags: -race -covermode=atomic`；Go 模板型（内嵌在 `internal/web`，无 Node 链） |
| docker-db-auto-backup | `.` | `.` | `db-auto-backup` | `ghcr.io/felix2yu/docker-db-auto-backup` | — | off | 保留 lint / e2e 两个仓库自有 job |
| ntfy | `.` | `.` | `ntfy` | `ghcr.io/felix2yu/ntfy` | `web` | **static** | 见下方专项说明 |

### ntfy 的特殊参数（唯一用到全部新input 的仓库）

| input | 值 | 为什么 |
|---|---|---|
| `build-tags` | `sqlite_omit_load_extension osusergo netgo` | 去掉 `sqlite3_load_extension`、切 osusergo / netgo，与上游 goreleaser 一致 |
| `cgo` | `static` | go-sqlite3 必须 CGO，运行镜像是 alpine →必须完全静态 |
| `prebuilt-dest` | `.` | 上游 `Dockerfile` 是 `COPY ntfy /usr/bin`，二进制须落仓库根；改 `COPY` 路径会打断 `.goreleaser.yml` 的 `dockers` 段（本地 `make cli` 仍在用）。P2 只追加了基镜 pin、`TZ` 与 `HEALTHCHECK`，未动 `COPY` |
| `docs-command` | mkdocs 三行 | `server/server.go` 有 `//go:embed docs`，而 `server/docs` 在 `.gitignore` 里。**干净 clone 上 `go build ./...` 直接失败**，必须先`mkdocs build` |
| `frontend-stage-command` | 搬 `web/build` → `server/site` | 对应 `//go:embed site`。含 `index.html → app.html` 改名与删 `config.js`，与上游 Makefile `web-build` 逐步对齐 |
| `cgo-off-platforms` / `build-tags-cgo-off` | `darwin,windows` / `noserver` | 这两个平台不需要 sqlite，用纯 Go + `noserver`（纯客户端），与上游 goreleaser 分档一致 |
| `extra-version-vars` | `main.commit` / `main.date` | ntfy 的 `--version` 展示三段信息，共享流程只注入 `main.version` |

> **`docs-command` 不是可选装饰**：ntfy 是本仓群里唯一有「npm 之外的前置产物」的仓库。
> `server/site` 与 `server/docs` 都不在版本库里，CI 必须自己生成，
> 否则 `go vet ./...` / `go build` 在第一步就报 `pattern docs: no matching files found`。

**版本号不需要手写**：Go 版本读 `go.mod`、Node 版本读 `.nvmrc`、发布版本来自 git tag、
镜像 tag 由 metadata-action 推导。

---

## 九、PWA 接入自检

前端仓库接入 PWA 时按 [`docs/PWA.md`](docs/PWA.md) 走。契约是**跨仓库**的（图标命名、
manifest 字段、SW 行为），写进任何一个项目里都只有那一个项目看得到，所以放在共享仓库。

**接入只需三步**

1. 生成图标：`python3 pwa-preset/gen-icons.py --src <源图> --out <静态目录>`
   （会自动做满幅填底、去背、安全圆校验）
2. 按 [`pwa-preset/head.html`](pwa-preset/head.html) 补 `<head>`，
   按 [`pwa-preset/manifest.template.json`](pwa-preset/manifest.template.json) 补 manifest
3. 自检：`python3 scripts/check-pwa.py <仓库名>`

**自检清单**（脚本覆盖前 7 条，后 4 条人工）

- [x] 图标七件套齐全，`maskable` 为独立位图、满幅、主体在 80% 安全圆内
- [x] `<head>` 含静态 light/dark `theme-color` + `manifest` link + iOS meta + 四档 icon 声明
- [x] manifest 含 `id` / `scope` / `categories`，`any` 与 `maskable` 分离
- [x] SW 缓存名版本化、`activate` 清旧、离线条目有上限、有离线兜底（或按规范 §四登记 `sw_none` 豁免）
- [ ] manifest 以 `application/manifest+json` 响应（Go 侧要显式设，见规范第三节）
- [ ] 敏感路径（`/api/**`、认证）不被导航回落吞掉
- [ ] 主题色在浅/深两种外观下都正确（A 案两条 / B 案单条 + JS 覆盖，别混用）
- [ ] 真实浏览器验证：DevTools → Application → Manifest 无警告 / Service Workers 已激活（登记了 `sw_none` 的仓库只验前者，另需确认安装入口真的出现）

> 脚本的 Pillow 是**可选**依赖：没装也能跑完，只是跳过位图深度校验，此时资产列会标 `*`
> 提醒「这一列没验到底」。透明底图标在浏览器里看不出来，只在 iOS 主屏渲染成黑底，
> 所以**装了 Pillow 再跑一次**才算自检完成：`python3 -m venv /tmp/.pwa-venv && /tmp/.pwa-venv/bin/pip install pillow`。

**现状**：登记 16 个 Web 应用，**16 个全绿**（`python3 scripts/check-pwa.py`，已装 Pillow 实测）。
本轮收口三条：观复补满幅 maskable 并接 manifest、司寤补 head iOS meta 与 manifest 四字段、牵丝重出不透明的 apple-touch。
司寤与观复按 §四登记 `sw_none`（自托管面板离线无内容可服务）。
飞檄的 SW 只 precache 壳与静态资源、数据接口不缓存也不兜底（满足 §四但不承诺离线，见 §五脚注）。
RSSRob / WebMonitor / QBHive / whoami / healthchecks 明确不做 PWA，不在范围内。

---

## 十、其它契约：容器 / 仓库基线 / 依赖 / 前端 / 发布 / CPU 指令集

PWA 之外还有一批东西同样是「跨仓库契约」——放进任何一个项目里，只有那一个项目
看得到，而且会以「静默缺陷」的形式腐烂：**不做也不报错**。

| 主题 | 契约文档 | 自检命令 | 不做的后果 |
|---|---|---|---|
| 容器镜像 | [`docs/docker.md`](docs/docker.md) | `python3 scripts/check-docker.py` | 以 root 跑、`:latest` 漂移、`.dockerignore` 埋雷、`HEALTHCHECK` 探在鉴权端点上 |
| HTTP 契约 | [`docs/api-contract.md`](docs/api-contract.md) | `python3 scripts/check-api-contract.py` | 探针各写 `/api/health`、`/api/v1/health`；5xx 把 SQL/路径回给前端；新接口命名三种拼法 |
| 仓库基线 | [`docs/repo-baseline.md`](docs/repo-baseline.md) | `python3 scripts/check-repo-baseline.py` | 缺 LICENSE 别人不能用、缺 dependabot 依赖停更、缺 CI 无人验证分支 |
| 仓库卫生 | [`docs/repo-baseline.md`](docs/repo-baseline.md) 第六节 | `python3 scripts/check-repo-hygiene.py` | AI Agent 目录、编辑器状态与密钥混进版本库，review 被噪音淹没 |
| 构建脚本 | [`docs/build-script.md`](docs/build-script.md) | `python3 scripts/check-repo-hygiene.py`（build.sh 列） | 每仓一套方言，换台机器或过三个月就得重读一遍 |
| 命令入口 | [`docs/makefile.md`](docs/makefile.md) | `python3 scripts/check-repo-hygiene.py`（Make 列） | 同上一行：`make build` 在 A 仓能用、B 仓不存在 |
| 格式基线 | [`docs/code-style.md`](docs/code-style.md) | `python3 scripts/check-repo-hygiene.py`（格式列）+ `scripts/sync-format-baseline.py --check` | 缩进与换行靠自觉；CRLF 进仓库后脚本报 `bad interpreter`、`go:embed` 哈希漂移；Go 侧一行 lint 都没有；Swift 强解包与 `try!` 无人拦 |
| 项目结构 | [`docs/project-structure.md`](docs/project-structure.md) | `python3 scripts/check-embed.py` + 该文第五节人工清单 | 目录名分裂使 CI 输入、dependabot directory、REPOS 三处重复维护同一份事实 |
| 前端交付形态 | [`docs/frontend.md`](docs/frontend.md) 第四节 | `python3 scripts/check-embed.py` | AGENTS 写「单文件」、实现却运行时读盘；stage 拷错目录导致 embed 空壳；缺 `.gitkeep` 新克隆编译失败 |
| 依赖更新 | [`docs/dependabot.md`](docs/dependabot.md) | 同上「依赖更新」列 | 每周十几个 PR，最后没人看；CVE 半年无人知 |
| 前端工具链 | [`docs/frontend.md`](docs/frontend.md) | 同上「前端基线」列（三件套 + eslint/prettier 接线） | CI 猜 Node 版本；`overrides` 在 pnpm 下空转；格式与静态检查靠自觉 |
| 发布 | [`docs/release.md`](docs/release.md) | —（人工核对） | 二进制里写着 `dev`；容器里 `GLIBC_2.43 not found` |
| CPU 指令集 | [`docs/cpu-baseline.md`](docs/cpu-baseline.md) | `python3 scripts/check-cpu-baseline.py` | 产物在老 CPU 上启动即 SIGILL（构建与测试全程绿灯） |

### 新仓库接入一次跑完

```bash
bash scripts/check-pm-blocks.sh              # 改过 workflow 才需要
python3 scripts/check-reusable-inputs.py     # 调用方 input 契约（需 pip install pyyaml）
python3 scripts/check-pwa.py                 # PWA 契约
python3 scripts/check-docker.py              # 容器契约
python3 scripts/check-api-contract.py        # 契约（/healthz 免鉴权入口 / AGENTS.md / Go 基线）
python3 scripts/check-repo-baseline.py       # 仓库基线
python3 scripts/check-repo-hygiene.py        # 仓库卫生（Agent 目录 / 产物入库 / build.sh）
python3 scripts/check-embed.py               # 前端交付形态（内嵌 / 例外 / 文档声称）
python3 scripts/check-cpu-baseline.py        # CPU 指令集基线
```

九个脚本都遵循两条约定：

1. **零/可选依赖**。只有 `check-reusable-inputs.py` 需要 `pyyaml`（它要解析 YAML），
   `check-pwa.py` 的 Pillow 是可选的（缺了只跳过位图深度校验），
   `check-cpu-baseline.py` 的 `objdump` 是可选的（缺了只跳过产物扫描）。
   它们都能在系统自带的Python 上直接跑，不要求建 venv。
2. **豁免要显式登记**。不是所有容器都该降权、不是所有仓库都要 CI——要豁免就在脚本
   顶部的 `REPOS` 里写明理由，脚本会把它打印成「已登记的例外」而不是沉默。
   **不要为了迎合脚本改掉一个更好的实现**（这事儿发生过：有人为满足「换缓存名」检查，
   差点把按构建名单精确增删缓存的等价实现改坏）。

### 现状快照（2026-12-30 刷新）

| 报告 | 结论 |
|---|---|
| PWA 契约 | 16 个登记仓库 16/16 通过（`check-pwa.py`）；位图深度校验因缺 Pillow 跳过，`*` 项仅查文件存在 |
| 容器镜像 | 24 个仓库 24/24 全绿（含 ntfy：基镜 pin `alpine:3.24` + `TZ` + `HEALTHCHECK /healthz`） |
| 仓库基线 | 35 个登记仓库 34 个全绿（含 2026-12-30 新增 `juanshu`、`chuanyanX`、`huaxing`、`liuying`、`qBittorrentX`、`zhongmiao` 与更正为 Swift 的 `GoldPrice`）；唯一待修为 `ntfy`（上游 v2.38.4 merge 中，`web/package.json` 冲突）；各仓标签已补齐；`healthchecks` 未 checkout 显示 `--`（`--all` 共 36 个） |
| 仓库卫生 | `--all` 33 个仓库 32/33 全绿（`ntfy` 上游 merge 中暂 NG，其余全绿；`EXEMPT` 已清空；10 个 Swift 仓全部纳入） |
| 格式基线 | `sync-format-baseline.py --check` 全部一致（2026-12-30 两批分发：各仓 `.editorconfig`、10 个 Swift 仓的 `.swift-format`、`whoami/.golangci.yml`） |
| CPU 指令集 | 18 个仓库 0 提示（`--build` 产物扫描未在本机执行） |
| HTTP 契约 | 22 个 HTTP 仓库全部注册 `/healthz`（含 fork ntfy，旧 `/v1/health` 保留别名）；A 层与老项目 4xx/5xx 错误脱敏；全部 Go 仓库 1.27（含 ntfy）；`AGENTS.md` 齐备；应用配置 env `<APP>_` 前缀并保留旧名兼容回退 |
| 构建 / 前端 | `check-embed.py` 23/23 通过；`check-pm-blocks.sh` 全过；`check-reusable-inputs.py` 需 `pyyaml`（本机缺，未跑） |

> 2026-12-30：新增 Swift 格式基线（`templates/swift-format.json` → `.swift-format`，契约见 `docs/code-style.md` 第五节），`templates/editorconfig` 增补 `[*.swift]` 4 空格；已完成跨仓分发（`--check` 全部一致）。`顾曲` 登记 `lang="swift"`（`REPOS` / `NO_DOCKER`），补齐 `AGENTS.md`、`LICENSE`、`.github/dependabot.yml`、`.github/workflows/build.yml`、`Makefile` 与 `.gitignore` 基线块，基线与卫生自检均全绿。
> 同日随后补齐全部 Swift 项目：`juanshu`、`chuanyanX`、`huaxing`、`liuying`、`qBittorrentX`、`zhongmiao` 登记 `lang="swift"`，`GoldPrice` 从 `lang="python"` / `fork=True` 更正为自研 Swift 仓；七个仓补齐缺失的 `AGENTS.md`、`LICENSE`、`Makefile`（`dev`/`lint`/`fmt` 等目标）、`.github/dependabot.yml`、`.gitignore` 基线块与格式基线文件，并在 GitHub 创建 `dependencies` 标签，`juanshu/scripts/build.sh` 按构建脚本约定修正。10 个 Swift 仓现全部通过基线与卫生自检。
