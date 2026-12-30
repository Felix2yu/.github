# MCP 服务端契约（自研 Go 服务）

适用范围：内置 MCP（Model Context Protocol）服务端的自研 Go 仓库。HTTP 通用约定
（错误响应、鉴权优先级、Go 基线）见 [`api-contract.md`](api-contract.md)，本契约只写
MCP 特有部分。样板实现：`guanfu`（`internal/mcp/mcp.go`）。

---

## 一、SDK 与版本

1. 统一使用官方 SDK **`github.com/modelcontextprotocol/go-sdk`**，各仓固定**同一版本**
   （当前 `v1.9.1`）。升级由跨仓库统一 PR 完成，不在单个仓库里自行跳版本。
2. 禁止新增 `mark3labs/mcp-go` 等第三方 SDK 依赖；禁止继续手写 JSON-RPC 协议帧。
   存量手写实现迁移完成前只修 bug，不再新增方法或工具协议分支。
3. 迁移台账（迁移完成后更新本表）：

   | 仓库 | 状态 | 说明 |
   |---|---|---|
   | guanfu | ✅ 官方 SDK | 只读，5 工具，HTTP + stdio，样板 |
   | mujian | ✅ 官方 SDK | 56 工具 + 5 prompt，无状态 |
   | zhichang | ✅ 官方 SDK | 11 只读 + 1 清理工具，HTTP + stdio |
   | bili-history | ✅ 官方 SDK | 11 只读工具 + 3 resource，HTTP；Bearer 严格校验前缀 |
   | diarum | ✅ 官方 SDK | 45 工具 + 5 prompt，按用户鉴权，无状态 |
   | chuanyan | ✅ 官方 SDK | 10 工具 + 2 resource，stdio 桥接保留 |
   | huozhi | ✅ 官方 SDK | 13 工具，按密钥 scope 区分读写（读/写两个 SDK Server） |
   | qiansi | ✅ 官方 SDK | 28 工具，强制令牌、fail closed |

## 二、传输与端点

1. **路径统一 `/mcp`**（Streamable HTTP）。存量别名（如 huozhi 的 `/api/mcp`）保留，
   不为统一删除；反向代理须把 `/mcp` 原样转发到后端，透传 `Authorization`、
   `Content-Type`、`MCP-Protocol-Version`（如客户端发送）。
2. **默认无状态 + JSON 响应**：

   ```go
   mcp.NewStreamableHTTPHandler(getServer, &mcp.StreamableHTTPOptions{
       Stateless:    true, // 不分配 Mcp-Session-Id；GET/DELETE 返回 405
       JSONResponse: true, // 回 application/json，不强制 SSE
   })
   ```

   无状态模式下客户端可直接 `initialize` + `tools/list` / `tools/call`，不依赖会话。
   仅当确需服务端主动推送或长连接时才用有状态模式，并在该仓 README 写明理由与
   `Mcp-Session-Id` 用法。
3. **HTTP 与 stdio 共用一份注册表**：`NewServer(st, version)` 返回 `*mcp.Server`，
   HTTP、stdio 子命令与测试都从它取，禁止三处分别注册漂移。
4. **stdio 子命令**：`<app> mcp`（如 `guanfu mcp`、`zhichangd mcp`），直接
   `s.Run(ctx, &mcp.StdioTransport{})`，不起 HTTP、不启同步/调度任务。stdout 只承载
   JSON-RPC，日志一律走 stderr（Go `log` 默认即 stderr）。stdin 关闭即退出。
5. **唯一例外：HTTP 桥接**。`chuanyan mcp` 一类「只转发到运行中服务的 `/mcp`」的
   stdio 桥接保留，不改为直连数据库——桥接进程不打开存储，行为始终与运行中的服务一致。

## 三、鉴权与权限

1. 机器客户端统一 `Authorization: Bearer <token>`，定长时间比较，缺 `Bearer ` 前缀
   即拒；401 响应带 `WWW-Authenticate: Bearer realm="<app>-mcp"`。
2. **令牌非空时**才关闭 SDK 的环回 DNS rebinding 保护
   （`DisableLocalhostProtection: true`）：否则「反代 → 127.0.0.1 监听 + 公网 Host」
   会被 403，而门禁已由令牌承担。未配令牌时保持 SDK 默认保护。
3. **未配置令牌时的行为必须显式**（与 `api-contract.md` 第五节第 3 条一致）：
   - 带写工具（含新增/修改/删除）的 MCP：新实现**必须强制令牌**，未配置时端点关闭
     （如返回 503），不得静默放行；参考 `qiansi` 的 fail-closed 实现。
     存量豁免：`mujian`、`zhichang` 目前为可选令牌，登记为过渡项——两仓下一次改动
     鉴权/写工具时收紧，且 README 必须写明未配令牌时的暴露面。
   - 纯只读 MCP：可沿用本机默认放行，但该仓 README 的 MCP/安全段必须写明暴露面，
     且对外暴露（非环回监听或经反代公开）时必须配置令牌（`guanfu` 现状）。
4. **按令牌 scope 区分读写**时：鉴权中间件解析令牌并把身份/scope 注入 `context`，
   工具层校验失败关闭（取不到 scope 一律按只读）。不得只靠 `tools/list` 隐藏工具来
   限制权限——`tools/call` 必须独立校验。

## 四、工具注册

1. 一律用泛型 `mcp.AddTool[In, Out]`：输入用结构体 + `json` / `jsonschema` 标签，
   必填字段不带 `omitempty`（SDK 据此生成 schema 并在进入 handler 前校验）。
   不要手写 `map[string]any` 参数解析。
2. **命名**：snake_case；既有前缀（`guanfu_`、`qiansi_`、`health_` 等）保留不改名——
   工具名已进入各客户端配置与评测脚本。新增工具一律带本仓前缀。
3. **Description** 写清「什么时候用 / 什么时候不要用」，不只写功能名；输出字段的顺序、
   单位、口径尽量在返回体里自带说明（如金额单位、`totals_rule`）。
4. **Annotations 必填**：

   ```go
   Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true}, // 只读工具
   ```

   写工具 `ReadOnlyHint: false`，并按实际设置 `DestructiveHint`（删除/不可逆为
   `true`，纯新增可用 `false`）。授权判定以 `ReadOnlyHint` 为唯一依据时，缺注解
   按写工具处理。
5. **写工具安全约定**：
   - 修改类工具默认 `dry_run=true`：首次调用只读目标并返回 before/after 或将影响的
     条目，不落库；显式 `dry_run=false` 才执行（`mujian`、`qiansi` 现行）。
   - 不可逆操作（批量删除等）必须显式 `confirm=true` 才执行（`zhichang`
     `health_sleep_delete` 现行）。
   - 入参严格校验：日期只认一种格式并在错误文案里给出可照抄的示例；枚举非法值
     列出可选值，不静默回落默认值。
6. **错误与结果**：
   - 参数/业务错误以工具级 `isError` 返回（协议层仍是成功响应），文案面向模型可自纠；
     存储层异常统一前缀（如「查询失败」），堆栈与路径不进返回体。
   - 结果优先返回缩进 JSON 文本（`*mcp.TextContent`）或 SDK 结构化输出，同一仓保持
     一种形态；截断/分页必须如实标记（`returned`、`truncated`、`total_count`）。
7. **Prompt / Resource** 可选：prompt 用于固定分析模板，resource 用于只读目录类数据；
   与工具同一 server 注册，不另起进程。

## 五、测试要求

每个提供 MCP 的仓库必须覆盖：

1. **清单与注解**：`tools/list` 返回的工具名集合与预期完全一致；每个工具
   `Annotations != nil` 且 `ReadOnlyHint` 与是否写工具一致。
2. **工具行为**：经官方 SDK 内存传输（`mcp.NewInMemoryTransports()` +
   `mcp.NewClient(...).Connect`）调用，覆盖正常路径、非法入参（必须 `isError` 且
   文案含正确格式/可选值）、缺失必填参数、空库或空区间。
3. **HTTP 门**：无凭据 → 401；错令牌 → 401；裸令牌（缺 `Bearer `）→ 401；正确
   令牌放行。另测无状态模式下不带 `Mcp-Session-Id` 的 `initialize` / `tools/list`。
4. **stdio 冒烟**：向 `<app> mcp` 的 stdin 送入 `initialize` + `tools/list`，
   stdout 只出现合法 JSON-RPC 帧（不能混入日志）。
5. 改动后自查沿用各仓 AGENTS.md（`gofmt` / `go vet` / `go test`）。

## 六、最小样板

```go
type input struct {
    Date string `json:"date" jsonschema:"日期，必须写成 YYYY-MM-DD（示例 2026-10-16）；其他格式一律拒绝"`
}

func NewServer(st *Store, version string) *mcp.Server {
    s := mcp.NewServer(&mcp.Implementation{Name: "app", Version: version},
        &mcp.ServerOptions{Instructions: "……服务定位与调用约定……"})
    mcp.AddTool(s, &mcp.Tool{
        Name:        "app_query",
        Description: "查询……；回答某类问题时用它。",
        Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
    }, func(ctx context.Context, _ *mcp.CallToolRequest, in input) (*mcp.CallToolResult, any, error) {
        if !dateRe.MatchString(in.Date) {
            return nil, nil, fmt.Errorf("参数 date 需为 YYYY-MM-DD，如 2026-10-16（收到 %q）", in.Date)
        }
        b, err := json.MarshalIndent(query(ctx, in.Date), "", "  ")
        if err != nil {
            return nil, nil, fmt.Errorf("结果序列化失败: %w", err)
        }
        return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: string(b)}}}, nil, nil
    })
    return s
}

func HTTPHandler(s *mcp.Server, token string) http.Handler {
    h := mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return s },
        &mcp.StreamableHTTPOptions{
            Stateless:                  true,
            JSONResponse:               true,
            DisableLocalhostProtection: token != "",
        })
    // 令牌门禁在外层包一层：Bearer 定长时间比较，401 带 WWW-Authenticate。
    return withBearer(h, token, "app-mcp")
}
```
