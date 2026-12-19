#!/usr/bin/env python3
"""按 docs/api-contract.md 自检各 Go 仓库的三项契约事实：

1. HTTP 服务仓必须提供免鉴权 GET /healthz（容器探针 / 监控固定入口）；
2. 所有自研仓库必须具备 AGENTS.md（目录 / 命令 / 契约摘要）；
3. go.mod 的 Go 基线不低于 1.27。

为什么需要它：容器 HEALTHCHECK、compose healthcheck 与外部监控都只认
`/healthz`；没有它时各仓各写 `/api/health`、`/api/v1/health`、`/health`，
新接入监控只能逐仓查 README。AGENTS.md 与 Go 基线同理，靠人工记忆必然漂移。

用法：
    python3 scripts/check-api-contract.py                # 全部仓库
    python3 scripts/check-api-contract.py shenshi        # 只看指定仓库
    python3 scripts/check-api-contract.py --all          # 含无 HTTP 的 CLI / 库（会标 N/A）
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent

# repo -> 说明；http=False 表示该仓没有 HTTP 服务（不适用本契约）
REPOS: dict[str, dict] = {
    # A 新契约
    "shenshi": dict(http=True),
    "qiansi": dict(http=True),
    "zhichang": dict(http=True),
    "mujian": dict(http=True),
    "fengyue": dict(http=True),
    "guanfu": dict(http=True),
    "chuanyan": dict(http=True),
    "siwu": dict(http=True),
    "youlv": dict(http=True),
    "tuqie": dict(http=True),
    # B 存量信封 / 兼容
    "huozhi": dict(http=True),
    "qingye": dict(http=True),
    "qbhive": dict(http=True),
    "bili-history": dict(http=True),
    "chaxin": dict(http=True),
    "feixi": dict(http=True),
    "diarum": dict(http=True),
    "liuxia": dict(http=True),
    "yuexi": dict(http=True),
    "whoami": dict(http=True),
    "zhongmiao/server/push-relay": dict(http=True, display="zhongmiao/push-relay"),
    # fork 跟踪上游（除 apprise 外也纳入契约）：只增 /healthz 与通用错误文案，不改上游路由语义
    "ntfy": dict(http=True),
    # C 无 HTTP
    "apprise": dict(http=False),
    "docker-db-auto-backup": dict(http=False),
    "liuying-engine": dict(http=False),
    "zero-report": dict(http=False),
}

# 只认路由注册 / 分发行，不认鉴权白名单里的路径字面量；且路径必须是精确 /healthz，
# 不能是 /api/healthz 的子串。
#   HandleFunc("GET /healthz" ...)      ServeMux / chi 方法模式
#   r.Get("/healthz", ...)              chi
#   r.GET("/healthz", ...)              gin / echo
#   HandleFunc("/healthz", ...)         老式 mux
#   r.URL.Path == "/healthz"            if/switch 式分发（chuanyan、ntfy）
ROUTE_RE = re.compile(
    r'(?:GET\s+/healthz["\']'
    r'|\.(?:GET|Get|POST|Post|HandleFunc|Handle|Any)\(\s*"/healthz["\']'
    r'|(?:case\s+)?r\.URL\.Path\s*==\s*"/healthz")'
)


def iter_go_files(repo: str) -> list[pathlib.Path]:
    base = WORKSPACE / repo
    out: list[pathlib.Path] = []
    for p in base.rglob("*.go"):
        parts = p.parts
        if any(x in parts for x in ("node_modules", ".gomodcache", "vendor")):
            continue
        if p.name.endswith("_test.go"):
            continue
        out.append(p)
    return out


GO_MIN = (1, 27)


def check_healthz(repo: str, cfg: dict) -> tuple[str, str]:
    base = WORKSPACE / repo
    if not base.is_dir():
        return "MISS", "目录不存在"
    if not cfg.get("http"):
        return "N/A", "无 HTTP 服务"
    hits: list[str] = []
    for p in iter_go_files(repo):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            # 只认路由注册行，排除注释与文档字符串
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("*"):
                continue
            if ROUTE_RE.search(stripped):
                hits.append(f"{p.relative_to(base)}")
                break
    if not hits:
        return "NG", "未找到 /healthz 路由注册"
    return "OK", ", ".join(sorted(hits)[:3])


def check_agents(repo: str) -> tuple[str, str]:
    base = WORKSPACE / repo
    if not base.is_dir():
        return "MISS", "目录不存在"
    p = base / "AGENTS.md"
    if not p.is_file():
        return "NG", "缺少 AGENTS.md"
    return "OK", "AGENTS.md"


def check_go_version(repo: str) -> tuple[str, str]:
    base = WORKSPACE / repo
    if not base.is_dir():
        return "MISS", "目录不存在"
    gomod = base / "go.mod"
    if not gomod.is_file():
        return "NG", "缺少 go.mod"
    try:
        text = gomod.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return "NG", "go.mod 不可读"
    m = re.search(r"^go\s+(\d+)\.(\d+)", text, re.MULTILINE)
    if not m:
        return "NG", "go.mod 未声明 go 版本"
    ver = f"{m.group(1)}.{m.group(2)}"
    if (int(m.group(1)), int(m.group(2))) < GO_MIN:
        return "NG", f"Go {ver} < 1.27"
    return "OK", f"go {ver}"


def check_repo(repo: str, cfg: dict) -> tuple[str, str]:
    status, note = check_healthz(repo, cfg)
    if status == "NG":
        return "NG", f"/healthz: {note}"
    return status, note


def main(argv: list[str]) -> int:
    show_all = "--all" in argv
    wanted = [a for a in argv if not a.startswith("-")]
    selected = {k: v for k, v in REPOS.items() if not wanted or k in wanted}
    if wanted:
        missing = [w for w in wanted if w not in REPOS]
        for m in missing:
            print(f"未知仓库: {m}")
        if missing:
            return 2
    rows = []
    failed = False
    for repo, cfg in selected.items():
        health, hnote = check_healthz(repo, cfg)
        agents, anote = check_agents(repo)
        gover, gnote = check_go_version(repo)
        if health == "N/A" and not show_all:
            pass
        if "NG" in (health, agents, gover):
            failed = True
        display = cfg.get("display", repo)
        if health == "MISS" or agents == "MISS" or gover == "MISS":
            rows.append((display, "MISS", "/healthz: 目录不存在", anote, gnote))
            continue
        rows.append((display, health, hnote, anote, gnote))
    width = max((len(r[0]) for r in rows), default=4)
    hwidth = max((len(r[1]) for r in rows), default=6)
    print(f"{'repo'.ljust(width)}  {'healthz'.ljust(hwidth)}  {'agents'.ljust(6)}  {'go':<8}  note")
    for name, health, hnote, anote, gnote in rows:
        print(f"{name.ljust(width)}  {health.ljust(hwidth)}  {anote:<6}  {gnote:<8}  {hnote}")
    if failed:
        print("\n存在未满足的契约项（NG 行）。")
    elif not show_all:
        print("\n全部 HTTP 仓库均已注册 /healthz，AGENTS.md 与 Go 1.27 基线齐备（无 HTTP 仓自动跳过，--all 可显示）。")
    else:
        print("\n全部契约项通过。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
