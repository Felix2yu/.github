#!/usr/bin/env python3
"""按 docs/api-contract.md 自检各 Go 仓库是否提供免鉴权 GET /healthz。

为什么需要它：容器 HEALTHCHECK、compose healthcheck 与外部监控都只认
`/healthz` 这个固定入口；没有它时各仓各写 `/api/health`、`/api/v1/health`、
`/health`，新接入监控或探针只能逐仓查 README，漏配一个就是容器永远 unhealthy。
这不报错、不崩，只在真正扩容/迁移时暴露。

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
#   r.URL.Path == "/healthz"            switch 式分发（chuanyan）
ROUTE_RE = re.compile(
    r'(?:GET\s+/healthz["\']'
    r'|\.(?:GET|Get|POST|Post|HandleFunc|Handle|Any)\(\s*"/healthz["\']'
    r'|case\s+r\.URL\.Path\s*==\s*"/healthz")'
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


def check_repo(repo: str, cfg: dict) -> tuple[str, str]:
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
        status, note = check_repo(repo, cfg)
        if status == "N/A" and not show_all:
            continue
        if status == "NG":
            failed = True
        display = cfg.get("display", repo)
        rows.append((display, status, note))
    width = max((len(r[0]) for r in rows), default=4)
    print(f"{'repo'.ljust(width)}  status  note")
    for name, status, note in rows:
        print(f"{name.ljust(width)}  {status:<6}  {note}")
    if not show_all and not failed:
        print("\n全部 HTTP 仓库均已注册 /healthz（无 HTTP 仓自动跳过，--all 可显示）。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
