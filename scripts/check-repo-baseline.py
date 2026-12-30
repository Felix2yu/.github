#!/usr/bin/env python3
"""按 docs/repo-baseline.md，自检每个仓库的「基础设施四件套」是否到位。

为什么需要它：一个仓库能不能被别人接手、能不能被 CI 正确地跑，取决于四件
与业务代码无关的事——文档、依赖更新配置、CI 接入、前端工具链声明。它们全都
「不写也不会报错」：没有 dependabot.yml，依赖就永远不更新，直到某天 CVE 上门；
缺 .nvmrc，CI 就会自己猜一个 Node 版本，猜错了还是绿的；没有 LICENSE，别人想
复用也得先发邮件问你。这些都是典型的「静默缺陷」——不红、不崩、随时间腐朽。

脚本把它们变成一张表，新仓库接入时照着勾，旧仓库可以一眼看到欠了哪几项。

用法：
    python3 scripts/check-repo-baseline.py                # 全部仓库
    python3 scripts/check-repo-baseline.py shenshi        # 只看指定仓库
    python3 scripts/check-repo-baseline.py --all          # 含明显是 fork 的仓库
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent

# ---------------------------------------------------------------- 配置

# lang: go / python —— 决定是否要求 gomod / pip 的 dependabot entry
# web:  前端根目录，None = 无前端；npm=False 表示前端不走 npm（chaxin 用 shell 构建）
# exempt: 不检查的项（写明理由）
REPOS: dict[str, dict] = {
    "shenshi": dict(lang="go", web="web"),
    "guanfu": dict(lang="go", web="web"),
    "feixi": dict(lang="go", web="web"),
    "qiansi": dict(lang="go", web="web"),
    "mujian": dict(lang="go", web="web"),
    "huozhi": dict(lang="go", web="web"),
    "qingye": dict(lang="go", web="web"),
    "diarum": dict(lang="go", web="web"),
    "bili-history": dict(lang="go", web="web"),
    "qbhive": dict(lang="go"),
    "chaxin": dict(lang="go", web="web", npm=False),
    "liuxia": dict(lang="go"),
    "yuexi": dict(lang="go"),
    "tuqie": dict(lang="go", web="web"),
    "liuying-engine": dict(lang="go"),
    "docker-db-auto-backup": dict(lang="go"),
    "ntfy": dict(lang="go", web="web"),
    "zhichang": dict(lang="go", web="web"),
    "siwu": dict(lang="go", web="web"),
    "youlv": dict(lang="go", web="web"),
    "chuanyan": dict(lang="go", web="web"),
    # 2026-12-17 补注册：该仓 2026-12 已在活跃维护（Go + React/Vite），此前漏入治理册
    "fengyue": dict(lang="go", web="web"),
    "WebMonitor": dict(lang="python", web="frontend"),
    # 纯 Python：reusable-test.yml 的契约是「go-dir 留空则只跑 web-dir」，
    # 本仓既无 Go 也无前端，硬接只会得到一个什么都不做的绿灯。
    # 已自建 ci.yml（setup-python + pytest），不再强求 reusable。
    "RSSRob": dict(
        lang="python",
        ci_exempt="纯 Python 仓库，reusable-test 的 go/web 两个入口都不适用，已自建 ci.yml 跑 pytest",
    ),
    # whoami 不是 fork（历史上被误登记为 fork=True，已按用户确认改为常规自研仓）
    "whoami": dict(lang="go"),
    # fork 跟踪上游：除 apprise 外（Swift 两个客户端 + Go 的 ntfy）也按本契约治理，
    # ntfy 已在上面按常规 Go 仓登记；下面的 ntfyx / Manping 两个 fork Swift 仓无 Go/Web
    # reusable 入口，走专用 xcode runner；自研的顾曲同样按 Swift 基线纳管（见下）。
    "ntfyx": dict(
        lang="swift",
        ci_exempt="SwiftUI 客户端（xcode-27 runner），无 Go/Web reusable 入口",
    ),
    "Manping": dict(
        lang="swift",
        ci_exempt="SwiftUI 客户端（xcode-27 runner），无 Go/Web reusable 入口",
        format_keep=[".gitattributes"],
    ),
    # 自研 SwiftUI 客户端（XcodeGen + xcodebuild，无 GitHub remote），按 Swift 基线纳管
    "顾曲": dict(
        lang="swift",
        ci_exempt="SwiftUI 客户端（XcodeGen + xcode-27 runner，自建 build.yml），无 Go/Web reusable 入口",
    ),
    # 自研 Swift 应用（XcodeGen + xcodebuild，App/Packages 分包），自建 ci.yml
    "juanshu": dict(
        lang="swift",
        ci_exempt="Swift 客户端（XcodeGen + xcode-27 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # 传言客户端：2026-12-13 从 ntfyx 分支出，是 ntfyx 的继任者（SwiftPM，自建 build.yml）
    "chuanyanX": dict(
        lang="swift",
        ci_exempt="Swift 客户端（xcode-27 runner，自建 build.yml），无 Go/Web reusable 入口",
    ),
    # 化形：SwiftPM 引擎 + CLI + SwiftUI App（xcode-27 runner，自建 ci.yml）
    "huaxing": dict(
        lang="swift",
        ci_exempt="Swift 客户端（xcode-27 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # 留影：SwiftPM 菜单栏应用 + 分享扩展（xcode-27 runner，自建 ci.yml）
    "liuying": dict(
        lang="swift",
        ci_exempt="Swift 客户端（xcode-27 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # qBittorrentX：SwiftPM 核心包 + SwiftUI App 子包（xcode-27 runner，自建 ci.yml）
    "qBittorrentX": dict(
        lang="swift",
        ci_exempt="Swift 客户端（xcode-27 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # 众妙：XcodeGen 工程（iOS/macOS）+ ZhongmiaoCore 包（xcode-27 runner，自建 ci.yml）
    "zhongmiao": dict(
        lang="swift",
        ci_exempt="Swift 客户端（xcode-27 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # GoldPrice：自研维护的 Swift 菜单栏金价监控（由 fork 演化为自研仓，按 Swift 基线纳管）
    "GoldPrice": dict(
        lang="swift",
        ci_exempt="Swift 客户端（macos-15 runner，自建 ci.yml），无 Go/Web reusable 入口",
    ),
    # 仅存在于登记表、工作区未 checkout 的 fork / 第三方：README 与 LICENSE 沿用上游
    "healthchecks": dict(lang="python", fork=True),
}

DEPENDABOT_EXPECTED = {
    "go": "gomod",
    "python": "pip",
}
# 所有仓库都该有的：github-actions（reusable workflow 的引用不会被自动更新，
# 但 ci.yml 里其它 action 会——不配置就等于放任它们腐烂）
ALWAYS_EXPECTED = ["github-actions"]

PHP = None


def read(repo: str, rel: str) -> str | None:
    p = WORKSPACE / repo / rel
    return p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else None


def exists(repo: str, rel: str) -> bool:
    return (WORKSPACE / repo / rel).exists()


# ---------------------------------------------------------------- 各项检查

def check_docs(repo: str, cfg: dict) -> tuple[bool, list[str]]:
    notes: list[str] = []
    if not exists(repo, "README.md"):
        notes.append("缺 README.md")
    if not cfg.get("fork") and not exists(repo, "LICENSE"):
        notes.append("缺 LICENSE（自研仓库请补 MIT 或你选定的协议）")
    if not notes:
        # README 里至少要有一段可用的「怎么跑起来」，否则等于没有
        body = read(repo, "README.md") or ""
        if len(body) < 400:
            notes.append(f"README 只有 {len(body)} 字节，可能没有安装/运行说明")
    return (not notes), notes


def _origin_slug(repo: str) -> str | None:
    """从 origin 远程地址解析 owner/repo，标签存在性要用它查 GitHub。"""
    url = subprocess.run(
        ["git", "-C", str(WORKSPACE / repo), "config", "--get", "remote.origin.url"],
        capture_output=True, text=True, timeout=20,
    ).stdout.strip()
    m = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _requested_labels(text: str) -> set[str]:
    """抓出 dependabot.yml 各 entry 在 labels: 下声明的标签名（块式与流式都支持）。"""
    out: set[str] = set()
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        m = re.match(r'^(\s+)labels:\s*(.*)$', ln)
        if not m:
            continue
        base, tail = len(m.group(1)), m.group(2).strip()
        if tail:  # 流式：labels: [dependencies, docker]
            out |= {t.strip().strip("\"'") for t in tail.strip("[]").split(",") if t.strip()}
            continue
        for nxt in lines[i + 1:]:
            if not nxt.strip():
                continue
            indent = len(nxt) - len(nxt.lstrip())
            stripped = nxt.strip()
            if indent <= base or not stripped.startswith("-"):
                break
            out.add(stripped[1:].strip().strip("\"'"))
    return out


def check_dependabot_labels(repo: str, text: str) -> list[str]:
    """dependabot.yml 声明的 labels 必须在该仓库真实存在。

    GitHub 对不存在的标签是静默跳过：配置看起来没毛病，PR 却一个标签都没有，
    靠标签筛依赖 PR 的流程整套失灵。2026-10-23 实测 8 个自研仓同时踩中，
    攒出 9 个裸标签 PR，没有任何一处报错。
    查不到（无 gh / 断网）时不判红——随机波动判红会让人集体无视红灯。
    """
    notes: list[str] = []
    n_eco = len(re.findall(r'package-ecosystem\s*:', text))
    n_lab = len(re.findall(r'^\s+labels:', text, re.M))
    if n_lab < n_eco:
        notes.append(f"{n_eco} 个 ecosystem 只有 {n_lab} 处 labels 声明")

    want = _requested_labels(text)
    if not want:
        return notes

    slug = _origin_slug(repo)
    if slug is None:
        return notes
    for name in sorted(want):
        try:
            proc = subprocess.run(
                ["gh", "api", f"repos/{slug}/labels/{name}", "--jq", ".name"],
                capture_output=True, text=True, timeout=60,
            )
        except Exception:
            break  # gh 缺失或超时：后面的结果同样不可信，停手不判红
        if proc.returncode != 0:
            # 只在确认 404 时记一笔；限流、断网属于无法核实，不判红。
            if "HTTP 404" in proc.stderr or "Not Found" in proc.stderr:
                notes.append(f"标签 {name} 在 {slug} 不存在（GitHub 静默跳过，PR 会裸标签）")
                continue  # 确认缺失的只管自己，其余标签还得核完
            break
    return notes


def check_dependabot(repo: str, cfg: dict) -> tuple[bool, list[str]]:
    text = read(repo, ".github/dependabot.yml")
    if text is None:
        return False, ["缺 .github/dependabot.yml（依赖不会自动更新）"]
    notes: list[str] = []
    ecos = set(re.findall(r'package-ecosystem\s*:\s*["\']?([a-z-]+)', text))
    dirs = set(re.findall(r'directory\s*:\s*["\']?([^"\'\n]+)', text))

    want = list(ALWAYS_EXPECTED)
    if cfg["lang"] in DEPENDABOT_EXPECTED:
        want.append(DEPENDABOT_EXPECTED[cfg["lang"]])
    if cfg.get("web") and cfg.get("npm", True):
        want.append("npm")
    if exists(repo, "Dockerfile") or exists(repo, "Dockerfile.slim"):
        want.append("docker")

    miss = [w for w in want if w not in ecos]
    if miss:
        notes.append(f"未覆盖的 ecosystem: {', '.join(miss)}")

    if "npm" in want and cfg.get("web"):
        if f"/{cfg['web']}" not in dirs:
            notes.append(f"npm entry 的 directory 未指向 /{cfg['web']}")

    if "open-pull-requests-limit" not in text:
        notes.append("未设 open-pull-requests-limit（默认 5，一周能攒满后静默停止提 PR）")
    if "groups" not in text:
        notes.append("未配 groups：patch/minor 会各自开一个 PR，一周能被刷屏")
    notes += check_dependabot_labels(repo, text)
    return (not notes), notes


def check_ci(repo: str, cfg: dict) -> tuple[bool, list[str]]:
    """CI 是否存在，以及 reusable workflow 的引用有没有 pin。"""
    wf_dir = WORKSPACE / repo / ".github/workflows"
    if not wf_dir.is_dir():
        return False, ["无 .github/workflows（未接入共享 CI）"]
    ymls = list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))
    if not ymls:
        return False, ["workflows 目录为空"]

    blob = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ymls)
    refs = re.findall(r"(Felix2yu/\.github/\.github/workflows/[\w-]+\.yml)@(\S+)", blob)
    notes: list[str] = []
    if not refs:
        # 不是所有仓库都该调 reusable：reusable-test.yml 的契约是
        # 「go-dir 留空则只跑 web-dir」，纯 Python 仓库两者都没有，硬接只会
        # 得到一个什么都不做的绿灯。这类例外必须显式登记并写明理由。
        if cfg.get("ci_exempt"):
            return True, [f"已登记例外：{cfg['ci_exempt']}"]
        return False, ["未调用 Felix2yu/.github 的 reusable workflow，且未登记例外（见 REPOS 的 ci_exempt）"]
    for name, ref in refs:
        ref = ref.strip().strip("'\"")
        if ref in ("main", "master"):
            notes.append(f"{name.split('/')[-1]} 引用了 @{ref} —— 移动分支，必须 pin 到 @v1 或 @vX.Y.Z")
    return (not notes), (notes or [])


def check_frontend(repo: str, cfg: dict) -> tuple[bool, list[str]] | None:
    web = cfg.get("web")
    if not web:
        return None
    notes: list[str] = []
    if not cfg.get("npm", True):
        return None      # 前端不走 npm（shell 手搓），三件套不适用

    if not exists(repo, ".nvmrc"):
        notes.append("缺仓库根 .nvmrc（CI 靠它定 Node 版本，没有就失败而非兜底）")
    pkg = read(repo, f"{web}/package.json") or ""
    m = re.search(r'"packageManager"\s*:\s*"([^"]+)"', pkg)
    if not m:
        notes.append(f"缺 {web}/package.json 的 packageManager 声明")
    elif not m.group(1).startswith("pnpm@"):
        notes.append(f"packageManager 为 {m.group(1)}，组织统一要求 pnpm@<版本>")
    if not exists(repo, f"{web}/pnpm-lock.yaml"):
        notes.append(f"缺 {web}/pnpm-lock.yaml（CI 用 --frozen-lockfile，缺会直接失败）")
    for stray in ("package-lock.json", "yarn.lock", "bun.lockb"):
        if exists(repo, f"{web}/{stray}"):
            notes.append(f"存在多余的 {web}/{stray}（会让包管理器识别产生歧义）")

    # lint 与格式化基线（契约见 docs/frontend.md 第六节）：flat eslint 配置、
    # prettier 配置、package.json 里的 lint/format 脚本，缺一不可。
    # 这里只校验「存在且接线正确」，不判 ESLint 大版本——React 群的
    # eslint-plugin-react@7 peer 只到 eslint ^9.7，升 10 会直接崩，属已登记的
    # 上游约束（见 frontend.md 第六节），不能靠自检脚本逼仓。
    web_dir = WORKSPACE / repo / web
    eslint_names = ("eslint.config.js", "eslint.config.mjs",
                    "eslint.config.cjs", "eslint.config.ts")
    if not any((web_dir / n).is_file() for n in eslint_names):
        notes.append(f"缺 {web}/eslint.config.js（flat config，契约见 frontend.md 第六节）")
    try:
        pkg_json = json.loads(pkg) if pkg else {}
    except json.JSONDecodeError:
        pkg_json = {}
        notes.append(f"{web}/package.json 不是合法 JSON，无法核对 lint/format 脚本")
    # Prettier 官方 cosmiconfig 解析位置：独立配置文件，或 package.json 的 "prettier" 键
    # （上游 fork ntfy 即此形态，printWidth 等风格差异不在自检判据内）。
    prettier_names = ("prettier.config.js", "prettier.config.mjs", "prettier.config.cjs",
                      "prettier.config.ts", ".prettierrc", ".prettierrc.json",
                      ".prettierrc.js", ".prettierrc.cjs", ".prettierrc.mjs")
    prettier_in_pkg = isinstance(pkg_json.get("prettier"), dict) and bool(pkg_json["prettier"])
    if not any((web_dir / n).is_file() for n in prettier_names) and not prettier_in_pkg:
        notes.append(f'缺 {web}/prettier.config.js（或 package.json 的 "prettier" 键，'
                     "契约见 frontend.md 第六节）")
    scripts = pkg_json.get("scripts") or {}
    if "eslint" not in str(scripts.get("lint", "")):
        notes.append(f'{web}/package.json 缺 scripts.lint（基线："prettier --check . && eslint ."）')
    if "prettier" not in str(scripts.get("format", "")):
        notes.append(f'{web}/package.json 缺 scripts.format（基线："prettier --write ."）')
    return (not notes), notes


def _has_ignore_entry(text: str, *names: str) -> bool:
    """gitignore 里是否有精确指向该目录/文件的条目。

    按行解析而不是子串搜索，也不是要求固定写法：`bin/`、`/bin/`、`bin` 都算，
    而 `binding/` 不该算。早期版本用 `/bin/` 正则，把写 `bin/` 的仓库全部误判成缺。

    `bin/*` 这种「忽略目录内所有内容、再用 `!bin/.gitkeep` 留占位」的写法同样有效，
    而且是保留空目录的**唯一**可行写法（`bin/` 会把目录一起排除，其后的取反规则失效）。
    2026-10-22 司寤 siwu 即为此形态，按此补上识别。
    """
    for raw in text.splitlines():
        line = raw.strip().lstrip("/").rstrip("/")
        if not line or line.startswith("#"):
            continue
        if line.endswith("/*"):
            line = line[:-2].rstrip("/")
        if line in names or line.startswith("**/") and line[3:] in names:
            return True
    return False


def check_ignore(repo: str, cfg: dict) -> tuple[bool, list[str], list[str]]:
    """返回 (是否通过, 硬缺口, 软提示)。

    「有没有忽略 Go 产物」只给软提示：写 `bin/` 是一种做法，写具体产物名
    （qbhive 的 `./bthive`、liuying-engine 的 `liuying-engine`）同样有效、还更精确。
    强制写成 `bin/` 是教条的，会逼人把本来正确的写法改掉。
    """
    text = read(repo, ".gitignore") or ""
    notes: list[str] = []
    soft: list[str] = []
    if not text.strip():
        return False, ["缺 .gitignore"], []
    web = cfg.get("web")
    if cfg.get("npm", True) and web and "node_modules" not in text:
        notes.append("未忽略 node_modules")
    if web and not (_has_ignore_entry(text, "dist", "build", "output", ".output")
                    or "dist/" in text or "build/" in text):
        notes.append("未忽略前端产物 dist/ 或 build/")
    if cfg["lang"] == "go" and not (_has_ignore_entry(text, "bin") or "*.exe" in text):
        has_bin = exists(repo, "Dockerfile") and bool(
            re.search(r"COPY\s+--chmod=\d+\s+bin/", read(repo, "Dockerfile") or ""))
        soft.append("未见 bin/ 或 *.exe —— 若已写具体产物名（如 ./liuying-engine）则无需改"
                    + ("；但 Dockerfile 会从 bin/ COPY，建议补上" if has_bin else ""))
    return (not notes), notes, soft


# ---------------------------------------------------------------- 主流程

def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    show_all = "--all" in sys.argv
    pools = REPOS if not args else {k: v for k, v in REPOS.items() if k in args}
    if not show_all:
        pools = {k: v for k, v in pools.items() if not v.get("fork")}
    for u in [t for t in args if t not in REPOS]:
        print(f"[warn] 未登记的仓库 {u}，跳过")

    print("=" * 100)
    print("仓库基线自检（契约见 docs/repo-baseline.md）")
    print("=" * 100)
    print(f"{'仓库':<24}{'文档':<8}{'依赖更新':<10}{'CI接入':<10}{'前端基线':<12}{'忽略规则':<10}")
    print("-" * 100)

    failed = 0
    details: list[tuple[str, list[str]]] = []
    for repo, cfg in pools.items():
        if not (WORKSPACE / repo).is_dir():
            print(f"{repo:<24}{'--':<8}{'--':<10}{'--':<10}{'--':<12}{'--':<10}")
            continue
        d_ok, d_notes = check_docs(repo, cfg)
        p_ok, p_notes = check_dependabot(repo, cfg)
        c_ok, c_notes = check_ci(repo, cfg)
        fe = check_frontend(repo, cfg)
        i_ok, i_notes, i_soft = check_ignore(repo, cfg)

        fe_mark = "--" if fe is None else ("OK" if fe[0] else "NG")
        fe_notes = [] if fe is None else fe[1]

        ok = d_ok and p_ok and c_ok and i_ok and (fe is None or fe[0])
        failed += 0 if ok else 1
        print(f"{repo:<24}{'OK' if d_ok else 'NG':<8}{'OK' if p_ok else 'NG':<10}"
              f"{'OK' if c_ok else 'NG':<10}{fe_mark:<12}{'OK' if i_ok else 'NG':<10}")

        notes = ([f"[文档] {n}" for n in d_notes] + [f"[依赖更新] {n}" for n in p_notes]
                 + [f"[CI] {n}" for n in c_notes] + [f"[前端] {n}" for n in fe_notes]
                 + [f"[忽略] {n}" for n in i_notes] + [f"[忽略·软提示] {n}" for n in i_soft])
        if notes:
            details.append((repo, notes))

    if details:
        print("\n明细")
        print("-" * 100)
        for repo, notes in details:
            print(f"\n{repo}")
            for n in notes:
                print(f"    - {n}")

    print("\n" + "-" * 100)
    print(f"共 {len(pools)} 个仓库，{len(pools) - failed} 个全绿，{failed} 个待修。")
    print("fork / 第三方仓库默认跳过（--all 可见）。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
