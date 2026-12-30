# 仓库基线规范

业务代码写得再好，仓库本身可以更替握不了——缺 `.gitignore` 会提交 `node_modules`、
缺 dependabot 配置依赖就永远停更、缺 CI 接入就没人验证分支能不能编译、缺 LICENSE
别人想复用还得先发封邮件。这些全部「不做也不会报错」，属于典型的静默缺陷。

本文把「每个自研仓库都该有的东西」列成一张表，`scripts/check-repo-baseline.py`
负责检查。新仓库接入时照着勾，老仓库欠了什么一眼能看到。

---

## 一、清单总表

| 类别 | 项 | 判据 | 缺失后果 |
|---|---|---|---|
| 文档 | `README.md` | 存在且 > 400 字节（避免只有仓库名） | 三个月后自己都忘了怎么跑起来 |
| 文档 | `LICENSE` | 自研仓库必须有（fork 沿用上游） | 别人不能合法复用 |
| 依赖更新 | `.github/dependabot.yml` | 见 [dependabot.md](dependabot.md) | 依赖停更、CVE 无人知 |
| 依赖更新 | `labels` 真实存在 | 每个 ecosystem 都声明 `labels`，且声明出的标签在该仓库确实存在（`gh api repos/<owner>/<repo>/labels/<name>`） | GitHub 对缺失标签**静默跳过**：配置没报错、PR 全是裸标签，按标签筛依赖 PR 的流程整套失灵 |
| CI | `.github/workflows/ci.yml` | 调用共享 reusable workflow 且 pin `@v1` 或 `@vX.Y.Z` | 分支能不能编译没人知道 |
| 前端三件套 | `.nvmrc` | 仓库根 | CI 无版本来源，直接失败而非兜底 |
| 前端三件套 | `packageManager` | `pnpm@<版本>`，写在**前端目录**的 `package.json` | 同上 |
| 前端三件套 | `pnpm-lock.yaml` | 与 `package.json` 同级 | `--frozen-lockfile` 直接失败 |
| 前端 lint 基线 | `eslint.config.js`（flat）+ Prettier 配置（`prettier.config.js` / `.prettierrc*` / `package.json` 的 `"prettier"` 键）+ `lint`/`format` 脚本 | 均在前端目录；规则基线与脚本约定见 [frontend.md](frontend.md) 第六节；`check-repo-baseline.py` 对缺失项判 NG | 格式与静态检查靠自觉，存量问题随迭代持续累积 |
| 前端交付 | 内嵌 / 登记例外 | Go+Node 前端仓：`//go:embed` 与 `frontend-stage-command` 目标一致；文档声称「单文件」须与实现一致；磁盘交付/双写/免 stage 须登记（见 [frontend.md](frontend.md) 交付形态不变量、[project-structure.md](project-structure.md) 例外表） | AGENTS 写单文件、实现却运行时读盘——发版才发现；新克隆缺 `.gitkeep` 直接编译失败 |
| 忽略规则 | `.gitignore` | 覆盖 `node_modules`、`dist`/`build`、Go 产物 | 把依赖和产物提交进仓库 |
| 忽略规则 | `.gitignore` 的基线块 | 见[第六节](#六忽略规则ai-agent-目录编辑器状态与系统垃圾文件) | 会话记忆、编辑器状态与密钥混进版本库 |
| 忽略规则 | 产物不入库 | 无 tracked `coverage.out`、`package-lock.json`、`yarn.lock` | 构建产物与 npm 残留污染 diff |
| 忽略规则 | 系统垃圾文件 | `.gitignore` 含 `.DS_Store`；无 tracked `.DS_Store` / `Thumbs.db` | Finder 逛一圈就多一条假改动，还会把图标位置之类的二进制混进 diff |
| 覆盖率 | `codecov.yml` | `project` 与 `patch` **都是** `informational: true` | 覆盖率几点波动就把无关 PR 判红，最后所有人集体无视红灯 |
| 忽略规则 | `.dockerignore` | 不得排除 CI 产物（见 [docker.md](docker.md)） | `CopyIgnoredFile` |
| 格式基线 | `.editorconfig` | 与 [templates/editorconfig](../templates/editorconfig) 逐字节相同 | 缩进与换行靠自觉，diff 里全是空白噪音 |
| 格式基线 | `.gitattributes` | 与 [templates/gitattributes](../templates/gitattributes) 逐字节相同 | CRLF 进仓库：脚本报 `bad interpreter`、`go:embed` 哈希漂移 |
| 格式基线 | `.golangci.yml` | 有 `go.mod` 的仓库才有（见 [code-style.md](code-style.md)） | Go 侧除 `go vet` 外没有任何静态检查 |
| 格式基线 | `.swift-format` | 登记 `lang=swift` 或含 `Package.swift` / `*.xcodeproj` 的仓库才有（见 [code-style.md](code-style.md) 第五节） | Swift 侧缩进 2/4 空格混用，强解包与 `try!` 无人拦 |
| 命令入口 | `Makefile` | 七个必备目标 build / dev / test / lint / fmt / docker / clean（见 [makefile.md](makefile.md)） | 每个仓库一套方言，换个仓就得重读一遍怎么构建 |

---

## 二、README 该写什么

不需要长篇文档，但至少能回答四个问题：

```markdown
# 项目名 —— 一句话说清它解决什么问题

## 功能
（三五条，不是 changelog）

## 快速开始
docker compose up -d        # 或本地怎么跑

## 配置
| 环境变量 | 默认 | 说明 |

## 部署
（镜像名、数据目录、需要挂载什么）
```

**反面教材**：一份只有标题和徽章的 README。徽章告诉你 CI 是绿的，但没告诉你服务监听
哪个端口、数据落在哪、升级时该注意什么——真正要用它的时候还是得读源码。

---

## 三、LICENSE

自研仓库统一用 **MIT**：

```
MIT License

Copyright (c) 2026 Felix2yu
```

与 mujian / qiansi 现有的一致——复制它们的 LICENSE 即可，不要手写协议正文
（手写容易漏掉最后的「AS IS」免责段落，那一段才是真正起作用的）。

**fork 的第三方仓库沿用上游，不要覆盖**：ntfy / healthchecks 是 Apache 2.0、
docker-db-auto-backup 是 BSD 3-Clause，改掉会在下次 merge 上游时变成永久冲突。

> 顺带一提：`CC BY-NC` 这类知识共享协议**不适合用在源代码上**（它没有专利条款，
> 且 NC 条款会禁止商业使用，包括「公司内网跑一个」这种）。看到某个仓库用了它，
> 值得回头确认是不是当初随手选的。

---

## 四、CI 接入

见 [README 第一节](../README.md#一接入)。脚本检查两件事：有没有调用共享 reusable
workflow，以及有没有写 `@main`。

> `@main` 是移动分支：本仓库一改，全部 13 个调用方同时跟着变，**没有任何一个仓库
> 做过验证**。正确的做法是 pin `@v1`（移动 tag）或 `@v1.0.0`（不可变 release tag），
> 升级时走 README 第六节的流程逐个验证。

---

## 五、前端三件套

`.nvmrc` + `packageManager` + `pnpm-lock.yaml`，缺任何一项 CI 直接失败，
**不设兜底版本**。这是有意的（详见 [frontend.md](frontend.md)）。

三个文件的位置也要注意：

```
仓库根/.nvmrc                 ← Node 版本，在根
/web/package.json             ← packageManager，在前端目录
/web/pnpm-lock.yaml           ← lockfile，跟 package.json 同级
```

`.nvmrc` 放前端目录里是常见错误——CI 读的是 `node-version-file: .nvmrc`（相对仓库根），
放错位置等于没放，而且报错信息是「读不到文件」，容易误以为是没写。

另外：`package-lock.json` / `yarn.lock` / `bun.lockb` **不要留在仓库里**。
它们会让包管理器识别产生歧义，历史上已经因此把 CI 猜错过一次。

### lint 与格式化基线

三件套保证「能装、能构建」，lint 基线保证「风格与正确性有统一出口」：每个走 npm 的
前端工程都要有 flat `eslint.config.js`、Prettier 配置（独立 `prettier.config.js` /
`.prettierrc*`，或 `package.json` 的 `"prettier"` 键——都是 Prettier 官方解析位置），以及
`"lint": "prettier --check . && eslint ."` 与 `"format": "prettier --write ."` 两个脚本，
规则口径见 [frontend.md 第六节](frontend.md#六lint-与格式化)。自检脚本会核对四个要件是否存在并接线（只判存在与接线，不判配置内容/风格数值）；
首次接入的仓库跑一次 `pnpm format` 产生的全量机械重排属于预期 diff（见该节「首次接入的 diff 会很大」）。

ESLint 大版本不做一刀切：使用 `eslint-plugin-react` 的 React 仓受其 peer 上限约束停在
ESLint 9（上游支持 10 后再统一），不使用该插件的仓库可以在 10 线上。

---

## 六、忽略规则：AI Agent 目录、编辑器状态与系统垃圾文件

各家 AI 编程工具都会在仓库里落一个自己的目录（会话记忆、skills、规则缓存、索引）。
它们**不是项目内容**，混进版本库的后果是：别人的 clone 里出现一堆自己用不上的
`.md`、每次 review diff 都要跳过它们、`git status` 长期噪音。同一类问题还有编辑器
本地状态（`.idea/`、`.vscode/`、`*.swp`）、系统垃圾文件（`.DS_Store`、`Thumbs.db`）
和密钥 / 签名文件（`.env`、`secrets/`、`*.p8`）——这些都不该进版本库。

统一在 `.gitignore` 末尾加下面这一块（**逐仓都要有，不靠全局 gitignore**）：

```gitignore
# ---- AI Agent 生成目录（不进版本库，本地保留）----
# 各家 AI 编程工具落盘的会话记忆、规则缓存与索引。规则是目录级：
# 想共享的项目级配置请放 docs/ 或仓库根具名单文件，不要只忽略子目录。
.workbuddy/
.trae/
.trea/
.qoder/
.opencode/
.cursor/
.claude/
.codex/
.gemini/
.continue/
.windsurf/
.aider*
.zcode/
.mimocode/
.codebuddy/
.roo/
.cline/
.clinerules/
.kilocode/
.kilocodemodes
.kiro/
.junie/
.amazonq/
.spec-gen/
.openlore/
.bmad/
_bmad/
_bmad-output/
.sourcegraph/
.devin/
.factory/
.firebender/

# ---- 编辑器 / IDE 本地状态（不进版本库）----
.idea/
.vscode/
.vscode-test/
.history/
.fleet/
*.iml
*.swp
*.swo
*~

# ---- 系统垃圾文件（macOS / Windows / Linux 都会生成）----
.DS_Store
.DS_Store?
._*
.Spotlight-V100/
.Trashes/
.fseventsd/
.AppleDouble
.LSOverride
Thumbs.db
ehthumbs.db
desktop.ini
$RECYCLE.BIN/
*.lnk
*.tmp
*.temp
*.bak
*.orig
*.rej
*.pid

# ---- 通用本地缓存 / 测试产物（各仓再按技术栈补充）----
.cache/
.tmp/
node_modules/
.pnpm-store/
*.log
*.test
*.tsbuildinfo
.eslintcache
.stylelintcache
*.o
*.lo
*.la
*.a
*.so
*.dylib
*.dll
*.exe
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/

# ---- 密钥 / 签名文件（绝不入库）----
.env
.env.local
.env.*.local
secrets/
*.p8
*.p12
*.pfx
*.jks
*.keystore
*.mobileprovision
*.provisionprofile

# ---- Swift / Xcode 本地状态 ----
.build/
.swiftpm/
DerivedData/
xcuserdata/
*.xcuserstate
```

`liuxia` 的根目录曾提交进一个 `.DS_Store`（`31c97ac`，与 `coverage.out` 同批误入库）——
它 6KB、内容是 Finder 的图标坐标，每次打开访达都可能变。这类文件加 ignore 不够，
**已经被跟踪的要 `git rm --cached` 摘掉**。

六个要点：

1. **已经入库的要摘除索引**，不是只加 ignore —— ignore 对已跟踪文件无效：
   `git rm -r --cached .workbuddy`（`--cached` 保留本地文件），然后单独提交。
2. **Trae 的目录名是 `.trae`，不是 `.trea`**。清单里的 `.trea/` 只是防手滑
   拼错的兜底行，永不匹配时零成本；想精简可以删掉，判断依据是磁盘上的实名。
3. **规则是目录级（带尾斜杠）**：`.claude/settings.json` 这类想共享的项目级配置，
   真要版本化就挪到 `docs/` 或仓库根具名文件，别指望「只忽略一部分子目录」。
4. **系统垃圾文件不分平台全写**：仓库在 macOS 和 Windows 上都可能被 clone，
   多写几行成本为零，漏一行就得在下一次 review 里发现一个二进制 diff。
5. **密钥 / 签名文件永远不靠「记得删」**：`.env`、`secrets/`、`*.p8`、
   `*.mobileprovision` 一旦入库，历史里就永远留着；忽略规则是最后一道闸。
6. **fork 仓库按登记套用最小基线块**（见第七节）：`ntfy`、`ntfyx`、`Manping` 已对齐本块，
   合并上游时保留这些定制；仅登记未 checkout 的 `healthchecks` 不套用。
   自研 Swift 仓（`顾曲`、`juanshu`、`chuanyanX`、`huaxing`、`liuying`、`qBittorrentX`、`zhongmiao`、
   `GoldPrice`）同样按本块补齐。

> 例外：`.cursorrules`、`AGENTS.md`、`CLAUDE.md` 这类**单文件**约定通常是想共享的，
> 不在本规则范围内。判断标准：这个文件是给我自己看的，还是给协作者看的。

> 维护方式：本块是唯一事实来源。新增条目时同步
> `scripts/check-repo-hygiene.py` 的 `AGENT_DIRS` / `REQUIRED_IGNORES`，
> 再跑一遍自检，否则漏掉的仓库不会被发现。

---

## 七、fork / 第三方仓库

`healthchecks` 这类以跟踪上游为主、且本工作区未 checkout 的仓库仅登记在
脚本表中：README / LICENSE 沿用上游即可，不参与本仓群契约，脚本默认跳过（`--all` 可见）。

2026-12 P2 起，工作区内的 fork 仓（**`apprise` 除外**）也已纳入契约治理：

- **`ntfy`**（Go，上游 binwiederhier/ntfy）：新增免鉴权 `GET /healthz`（旧 `/v1/health`
  保留）、Go 基线 1.27、5xx 脱敏沿用通用文案、`AGENTS.md` 契约段、dependabot 各 ecosystem
  补 `labels`、`.gitignore` 基线块、Makefile 补 `dev`/`lint`/`docker` 与 `.PHONY`、Dockerfile
  基镜 pin `alpine:3.24` + `TZ` + `HEALTHCHECK`。路由与目录布局仍随上游。
- **`ntfyx` / `Manping`**（Swift 客户端）：补 `AGENTS.md`、`.editorconfig` / `.gitattributes`
  模板（`Manping` 自有 `linguist` 规则经 `format_keep` 保留）、`dependabot.yml`、`.gitignore`
  基线块与 Makefile 统一目标；`NO_DOCKER` 豁免 `docker` 目标，`ci_exempt` 登记
  「xcode-27 runner，无 Go/Web reusable 入口」。
- **`顾曲`**（自研 SwiftUI 客户端，XcodeGen 工程）：2026-12-30 登记进 `REPOS`（`lang="swift"`），
  补齐 `AGENTS.md`、`LICENSE`、`.github/dependabot.yml`（swift + github-actions）、
  `.gitignore` 基线块、`Makefile` 统一目标、`.editorconfig` / `.gitattributes` / `.swift-format`
  与自建 `build.yml`（`xcode-27` runner）；`NO_DOCKER` 豁免 `docker` 目标，`ci_exempt` 登记
  「XcodeGen + xcode-27 runner，无 Go/Web reusable 入口」。
- **其余 7 个 Swift 仓**（2026-12-30 同批纳管）：`juanshu`（卷舒，XcodeGen + 三个本地包）、
  `chuanyanX`（传言，`ntfyx` 的继任者，SwiftPM + Yams/GRDB）、`huaxing`（化形，SwiftPM + App 子包）、
  `liuying`（留影，SwiftPM + 分享扩展）、`qBittorrentX`（qb 客户端，SwiftPM 核心包 + App 子包）、
  `zhongmiao`（众妙，XcodeGen iOS/macOS 双端 + ZhongmiaoCore）、`GoldPrice`（菜单栏金价监控，
  从「`lang=python`、`fork=True`」更正为 `lang="swift"` 的自研仓）。统一补齐：`REPOS` 登记与
  `ci_exempt`（均自建 CI）、`NO_DOCKER` 豁免 `docker` 目标、`.editorconfig` / `.gitattributes` /
  `.swift-format`、`AGENTS.md`、`LICENSE`、`Makefile`（七目标去 docker，含 `dev`/`lint`/`fmt`）、
  缺失的 `.github/dependabot.yml` 与 `.gitignore` 基线块，并创建 GitHub `dependencies` 标签。
  `juanshu/scripts/build.sh` 按 `build-script.md` 补齐 `#!/usr/bin/env bash`、`set -euo pipefail`、
  `ROOT` 定位、`step()`/`die()` 日志函数。
- **`ntfy` 不再走 `EXEMPT` 卫生豁免**：`check-repo-hygiene.py` 的 `EXEMPT` 已清空。

> `whoami` 早先被归入此类，2026-10-16 经确认为**自研仓库**（只是早期借鉴了上游
> 形态），已移出本名单：按清单补 LICENSE 与 dependabot，纳入契约检查
> （迁移批次见 [project-structure.md](project-structure.md) 第三节）。

**判断标准**：如果你打算定期 merge 上游，`upstream/main` 改到的文件就是你的禁区；
如果只是借来部署，那它就是自研仓库，按清单补齐。fork 仓只做「不与上游语义冲突」的
增量补齐（健康检查、探针、忽略块、Makefile 入口），合上游时保留本地定制即可。

---

## 八、自检

```bash
python3 scripts/check-repo-baseline.py            # 全部自研仓库
python3 scripts/check-repo-baseline.py shenshi    # 单个仓库
python3 scripts/check-repo-baseline.py --all      # 含 fork
python3 scripts/check-embed.py                    # 前端交付形态（内嵌 / 例外 / 文档声称）
```
