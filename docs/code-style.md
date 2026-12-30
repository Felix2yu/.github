# 代码风格与静态检查基线

目录结构与构建约定见 [`project-structure.md`](project-structure.md)、
[`build-script.md`](build-script.md)。这一份管的是**编辑器行为和静态检查**——
仓库里那几个"谁都该有、但谁都没写"的文件。

## 一、文件与它们的来源

模板放在本仓 [`templates/`](../templates)，各仓**内容逐字节相同**，改模板后用
[`scripts/sync-format-baseline.py`](../scripts/sync-format-baseline.py) 一键分发：

| 模板 | 落地文件 | 作用范围 |
|---|---|---|
| `templates/editorconfig` | `.editorconfig` | 全部仓库（含非 Go / Swift） |
| `templates/gitattributes` | `.gitattributes` | 全部仓库 |
| `templates/golangci.yml` | `.golangci.yml` | 有 `go.mod` 的仓库 |
| `templates/swift-format.json` | `.swift-format` | 登记 `lang=swift` 或含 `Package.swift` / `*.xcodeproj` 的仓库 |

不许逐仓手改这些文件——下次同步会被覆盖。要改就先改模板。

## 二、`.editorconfig`

```
[*.go]           indent_style = tab     # gofmt 只认 tab
[*.swift]        indent_size = 4        # 与 .swift-format 的 indentation 一致（Xcode 默认）
[{Makefile,*.mk}] indent_style = tab    # recipe 必须是 tab
[*.{md,markdown}] trim_trailing_whitespace = false   # 行尾两空格=硬换行
[*]              charset=utf-8 / eol=lf / insert_final_newline / trim_trailing_whitespace
```

其余语言（TS / Svelte / CSS / JSON / YAML）统一 2 空格。

## 三、`.gitattributes`

```
* text=auto eol=lf
```

**为什么强制 LF**：开发机是 macOS、CI 与容器是 Linux。CRLF 不进来时一切正常，
一旦进来就是两类幽灵故障——`scripts/*.sh` 报 `bad interpreter: /bin/bash^M`，
以及 `go:embed` 的内容哈希（如 liuxia 的 `SWVersion`）在不同机器上算出不同值。

配套的二进制标记（`*.png/gif/ico/woff2/db` 等）让 `git diff` 不再把图片当文本刷屏。
`**/dist/**` 与 `**/node_modules/**` 的 linguist 标注只是让 GitHub 的语言统计不被产物带偏。

## 四、`.golangci.yml` 基线

版本是 **golangci-lint v2 格式**（首行 `version: "2"`）。v1 的
`linters.enable` 直接写在顶层，v2 要包在 `linters:` 下，照抄 v1 配置会静默不生效。

启用的是六项低噪音检查，`default: none` 而非官方默认集合：

| linter | 抓什么 |
|---|---|
| `errcheck` | 未处理的 error 返回值 |
| `govet` | 官方 vet（printf、lock copy、unreachable…） |
| `ineffassign` | 赋值后从未读取 |
| `staticcheck` | 静态分析主力（含 gosimple/stylecheck 合并后的规则） |
| `unused` | 未使用的函数/变量/类型 |
| `misspell` | 代码注释里的拼写 |

`errcheck` 关掉 `check-type-assertions` 与 `check-blank`——`v, _ := m[k]` 这种
有意忽略很常见，开着只会制造噪音。

### `errcheck` 白名单的边界

`exclude-functions` 里只放**错误确实无处安放**的类别，三类，各有理由：

| 类别 | 例子 | 为什么不检查 |
|---|---|---|
| 写响应/流 | `(net/http.ResponseWriter).Write`、`(*json.Encoder).Encode`、`png.Encode`、`ExecuteTemplate` | 响应头一旦发出，失败只能断连，交给客户端重试；调用方没有第二次机会 |
| defer 收尾 | `(io.Closer).Close`、`(*sql.Tx).Rollback`、`(*sql.Rows).Close` | 函数即将返回，错误只能丢弃或覆盖主错误 |
| 恒成功 | `(*bytes.Buffer).Write`、`(*strings.Builder).WriteString` | 这些实现的 Write 恒返回 nil |

另有两条是「判断成本高于收益」的：

- `(*database/sql.Row).Scan` —— 单行查询的 `ErrNoRows` 由紧随其后的「没查到」分支处理，
  逐处再判一次只会得到同样的结论。**多行的 `(*sql.Rows).Scan` 不在白名单**，类型不匹配
  会静默读出脏数据，必须检查。
- `fmt.Fprint*` / `fmt.Print*` —— 输出到终端，没有调用方可以接收错误。

**业务方法一律不进去**：`store.UpsertRecord`、`repo.Create`、`os.MkdirAll`、
`json.Unmarshal` 这些漏检就是真缺陷，该加 `if err := ...; err != nil` 就加。

### 另外两条不放进基线的规则

- `govet` 的 `inline`：报的是「这次调用可以被编译器内联」，是优化提示不是缺陷，
  按它改只会让表达式更碎。已在 `govet.disable` 里关掉。
- `misspell` 的 `eles`：elevation（海拔）在 GPX 处理里的既有缩写，同时是数据库列名，
  改不了也不该改。已加进 `misspell.ignore-rules`。

本地跑：

```bash
golangci-lint run                       # 用仓里的 .golangci.yml
golangci-lint run --fix                 # 自动修可修项
golangci-lint config verify             # 改配置后先验语法
```

### 为什么现在不接进 CI

存量代码从来没 lint 过，直接把 `golangci-lint run` 设成阻断门禁，21 个仓会同时变红，
PR 无法推进。当前定位是**本地可跑、逐步收敛**：先让配置就位，等各仓 `run` 归零后
再在共享 workflow 里加一个 informational 的 lint job（与 Codecov 同样的处理思路）。

归零进度（2026-10-17）：

| 状态 | 仓库 |
|---|---|
| `0 issues` | liuying-engine、guanfu、tuqie、whoami、shenshi、docker-db-auto-backup、qbhive、qiansi、feixi、zhichang、yuexi |
| 待收敛 | ntfy、liuxia、chaxin、mujian、diarum、huozhi、bili-history、qingye |

收敛方式固定：`golangci-lint fmt` 先吃掉格式化类，然后按仓库逐条修。**不加仓库级
`exclude-rules` 把整类规则关掉**——那样只是把噪音挪到看不见的地方。

## 五、`.swift-format` 基线（Swift 仓）

工具用 **Xcode 工具链自带的 `swift-format`**（`xcrun swift-format`，Swift 6.4 实测 6.4.4），
不引 SwiftLint：后者要另装 brew 包、自带第二套规则与配置文件，两套同时存在时
「哪个是基线」会先分叉。`swift-format` 同时承担格式化（`format`）与 lint（`lint`），
对应 Go 侧的 `gofmt + goimports` 与 `golangci-lint`。

`templates/swift-format.json` → 各 Swift 仓根 `.swift-format`（JSON，不支持注释；
规则取舍的理由写在本节）。内容以 `xcrun swift-format dump-configuration` 的 6.4 默认值为底，
只改三处设置、加三条规则：

| 项 | 默认 | 基线 | 理由 |
|---|---|---|---|
| `indentation` / `tabWidth` | 2 | **4** | Xcode 默认 4 空格；顾曲、ntfyx 存量均为 4 空格。Manping 历史 2 空格，属待收敛 |
| `lineLength` | 100 | **120** | SwiftUI 链式调用与中文注释在 100 列会频繁折行 |
| `NeverForceUnwrap` | 关 | **开** | 强制解包崩溃是 Swift 最常见的线上事故，对应 Go 侧 `errcheck` 的定位 |
| `NeverUseForceTry` | 关 | **开** | `try!` 把可恢复错误变成崩溃 |
| `NeverUseImplicitlyUnwrappedOptionals` | 关 | **开** | `Foo!` 属性同理；新代码用 `let`/`guard`/可选绑定替代 |

其余 40 条规则沿用 6.4 默认（如 `OrderedImports`、`DoNotUseSemicolons`、
`OneVariableDeclarationPerLine`、`UseShorthandTypeNames` 等）。`OmitExplicitReturns`、
`UseEarlyExits`、`AllPublicDeclarationsHaveDocumentation` 保持关闭——前两者是风格偏好，
后者对存量代码噪音过大。

### `rules` 是整表替换，不是增量

这是移植 Go 基线时最容易踩的坑：**配置里只要出现 `rules` 字段，整张规则表就替换成
你列出的那些，没列出的规则一律视为关闭**（不是「其余保持默认」）。实测只写三条
`Never*` 时，ntfyx 的 `DoNotUseSemicolons` 告警从 307 条变 0——正好看着像"存量很干净"，
实际是规则被静默关掉了。因此模板把 43 条规则全部显式列出；增删规则只改模板。

### 命令

```bash
# 在仓库根运行，自动读取 .swift-format（无需 --configuration）
xcrun swift-format lint -r <源码目录>             # 只读检查；有告警退出码仍是 0
xcrun swift-format lint -r --strict <源码目录>    # 告警视为错误、退出码 1（lint-strict 用）
xcrun swift-format format -i -r <源码目录>        # 写回（make fmt）
```

源码目录按仓填写：SwiftPM 仓是 `Sources Tests`，XcodeGen 仓（顾曲）是 `Guqu GuquTests`。
统一写 `xcrun swift-format` 而不是 `swift-format`：工具链的 `usr/bin` 不在默认 PATH 里，
`which swift-format` / `command -v swift-format` 会返回空，旧 Makefile 里的判空分支会
误判成「未安装」并静默跳过。

### 为什么现在不接进 CI

与 Go 侧同一思路：存量代码从未按基线格式化过，直接设阻断门禁只会让所有 Swift 仓变红。
当前定位是**本地可跑、逐步收敛**：

- `make lint` 保持「编译期类型检查」（`swift build` / `xcodebuild`），必须绿；
- 格式与 lint 检查放 `lint-strict`（`xcrun swift-format lint -r --strict …`），出错就修，
  修不动的不阻断；
- 首次接入先跑一次 `xcrun swift-format format -i -r <源码目录>` 吃掉机械重排，属预期 diff；
  在此基础上手动处理 `Never*` 类真实缺陷后，再把 `lint-strict` 并回 `lint`。

2026-12-30 本地实测告警总量（模板配置、未格式化）：

| 仓库 | 告警数 | 备注 |
|---|---|---|
| Manping | 105874 | 2 空格历史缩进 + 大量单行分号写法；格式化一次后预计降一个量级 |
| ntfyx | 2131 | 4 空格，主要是 `Indentation`/`AddLines` 边角与分号 |
| 顾曲 | 527 | 4 空格，主要是折行与 import 顺序；仅 2 条 `NeverForceUnwrap`、1 条 `NeverUseForceTry` |

## 六、验证

```bash
python3 scripts/check-repo-hygiene.py     # 基线文件是否齐全（含 Swift 仓的 .swift-format）
python3 scripts/sync-format-baseline.py --check   # 内容是否与模板一致
```

`--check` 只比对不写；修偏差用不带参数的 `sync-format-baseline.py`。

## 七、例外

- **仅登记未 checkout 的 fork 仓**（`healthchecks`）不套用：改这些文件会在 merge 上游时变成冲突。
  `ntfy`、`ntfyx`、`Manping` 以及自研 Swift 仓自 2026-12 起纳入（模板随同步脚本分发；`Manping` 的
  `.gitattributes` 含自有 linguist 规则，登记在 `format_keep` 中保留原样）。`GoldPrice` 自 2026-12-30 起
  按自研 Swift 仓纳管（不再按未 checkout 的 fork 跳过）。
- **非 Go 仓**（RSSRob 是 Python、WebMonitor 是纯前端）不写 `.golangci.yml`；非 Swift 仓不写 `.swift-format`。
- **Swift 仓登记**：`ntfyx`、`Manping`、`顾曲`、`juanshu`、`chuanyanX`、`huaxing`、`liuying`、
  `qBittorrentX`、`zhongmiao`、`GoldPrice` 已在 `check-repo-baseline.py` 的 `REPOS` 登记
  `lang="swift"`，同步脚本会自动分发 `.swift-format`。新增 Swift 仓时同样先登记再跑
  `python3 scripts/sync-format-baseline.py <仓库名>`。
