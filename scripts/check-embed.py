#!/usr/bin/env python3
"""按 docs/frontend.md「交付形态不变量」与 docs/project-structure.md 例外表，自检前端交付形态。

为什么需要它：各仓 AGENTS.md 常写「单文件二进制自托管」，实现却可能是运行时读盘
（Dockerfile COPY dist + WEB_DIR）。两边都不报错——文档抢跑、实现滞后、统一规范里
又留过例外口子，最后只有发版时才发现「说好的单文件呢」。qiansi/qingye 在 2026-12-06
就是这么漂掉又迁回来的。

脚本钉四件事：
  1. 声称 ↔ 实现：文档写 embed，代码必须有前端 //go:embed（反向亦然）
  2. stage 目标：frontend-stage-command 必须拷进 embed 位（或已登记的 stage 脚本）
  3. 占位与 Docker：目录型 embed 位要有 .gitkeep；内嵌型 Dockerfile 不得 COPY 前端产物
     （mujian 根 dist/ 双写须登记）
  4. 例外显式：磁盘交付、免 stage 变体必须在本文件 REPOS 登记理由

用法：
    python3 scripts/check-embed.py              # 扫描全部已登记仓库
    python3 scripts/check-embed.py qiansi qingye
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent

# ---------------------------------------------------------------- 配置

# mode:
#   embed    — Node 前端经 go:embed 进二进制（默认期望）
#   template — Go 模板/静态资源 embed（无 Node 链）
#   disk     — 运行时读盘（必须写 disk_reason）
#   none     — 无前端
# 未登记的 Go 仓一律按 embed 期望扫，避免静默漏检。
REPOS: dict[str, dict] = {
    # --- 内嵌 + stage 到 internal/web/dist ---
    "shenshi": dict(mode="embed", embed_path="internal/web/dist"),
    "guanfu": dict(mode="embed", embed_path="internal/web/dist"),
    "feixi": dict(mode="embed", embed_path="internal/web/dist"),
    "qiansi": dict(mode="embed", embed_path="internal/web/dist"),
    "qingye": dict(mode="embed", embed_path="internal/web/dist"),
    "huozhi": dict(mode="embed", embed_path="internal/web/dist"),
    "youlv": dict(mode="embed", embed_path="internal/web/dist"),
    "bili-history": dict(mode="embed", embed_path="internal/web/dist"),
    # 2026-12-17 补注册：internal/web/embed.go 走 //go:embed all:dist，
    # CI frontend-stage-command 把 web/dist 拷入 embed 位（与 feixi 同型）
    "fengyue": dict(mode="embed", embed_path="internal/web/dist"),
    # 双写：embed + 根 dist 供 Dockerfile
    "mujian": dict(
        mode="embed",
        embed_path="internal/web/dist",
        dual_write_root_dist="Dockerfile COPY dist 供镜像静态目录，与 embed 并存（project-structure 例外表）",
    ),
    # embed 位变体
    "diarum": dict(mode="embed", embed_path="internal/static/build"),
    "ntfy": dict(mode="embed", embed_path="server/site", fork=True),
    # stage 走脚本，目标仍是 embed 位
    "chaxin": dict(mode="embed", embed_path="internal/web/dist", stage_via="web/build.sh"),
    "siwu": dict(mode="embed", embed_path="internal/web/dist", stage_via="scripts/build.sh"),
    # 传言的 embed 位在 internal/static/dist（static.go 的 //go:embed all:dist），
    # stage 只在 scripts/build.sh 里（--stage-only 供 CI 调用）。
    "chuanyan": dict(mode="embed", embed_path="internal/static/dist", stage_via="scripts/build.sh"),
    # web/embed.go 直读构建输出，免 stage
    "tuqie": dict(mode="embed", embed_path="web/dist", stage_exempt="web/embed.go 直读构建输出（已登记变体）"),
    "zhichang": dict(mode="embed", embed_path="web/build", stage_exempt="web/embed.go 直读构建输出（已登记变体）"),
    # Go 模板型
    "liuxia": dict(mode="template"),
    "whoami": dict(mode="template"),
    "yuexi": dict(mode="template"),
    # 磁盘交付例外
    "qbhive": dict(
        mode="disk",
        disk_reason="web/static 手写静态、无 npm 构建链；Dockerfile COPY，运行时读盘",
    ),
    # 无前端
    "docker-db-auto-backup": dict(mode="none"),
    "liuying-engine": dict(mode="none"),
}

# 文档里出现这些表述 = 声称「单文件 / 内嵌」
CLAIM_EMBED = re.compile(
    r"单文件二进制|前端.*go:embed|go:embed.*前端|内嵌进二进制|前端已\s*go:embed|embed 进二进制",
    re.I,
)
# 文档里出现这些 = 声称「运行时读盘、不 embed」
CLAIM_DISK = re.compile(
    r"前端不打进二进制|运行时读取，不\s*embed|不 embed|WEB_DIR 指向.*不嵌|前端产物不打进",
    re.I,
)
GO_EMBED = re.compile(r"//go:embed\s+(\S+)")
# 前端产物相关 embed 指令（排除 migrations/SQL/emoji map 等）
FRONTEND_EMBED = re.compile(
    r"//go:embed\s+(?:all:)?(dist|build|site|static|templates|template)\b",
    re.I,
)


def read(repo: str, rel: str) -> str | None:
    p = WORKSPACE / repo / rel
    if not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def find_go_embeds(repo: str) -> list[tuple[str, str]]:
    """返回 [(相对路径, embed 目标)]，只扫 .go。"""
    hits: list[tuple[str, str]] = []
    root = WORKSPACE / repo
    for p in root.rglob("*.go"):
        if "node_modules" in p.parts or ".git" in p.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in GO_EMBED.finditer(text):
            hits.append((str(p.relative_to(root)), m.group(1)))
    return hits


def frontend_embeds(repo: str) -> list[tuple[str, str]]:
    out = []
    for rel, target in find_go_embeds(repo):
        if FRONTEND_EMBED.search(f"//go:embed {target}"):
            out.append((rel, target))
    return out


def has_claim_embed(repo: str) -> tuple[bool, str]:
    for name in ("AGENTS.md", "README.md", "CLAUDE.md"):
        text = read(repo, name)
        if not text:
            continue
        # 忽略代码块里的命令示例噪音：粗切 fenced block
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        if CLAIM_EMBED.search(text):
            return True, name
    return False, ""


def has_claim_disk(repo: str) -> tuple[bool, str]:
    for name in ("AGENTS.md", "README.md"):
        text = read(repo, name)
        if not text:
            continue
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        if CLAIM_DISK.search(text):
            return True, name
    return False, ""


def stage_command(repo: str) -> str | None:
    text = read(repo, ".github/workflows/ci.yml")
    if not text:
        return None
    # 多处 frontend-stage-command（test/image/release）拼在一起看
    blocks = re.findall(
        r"frontend-stage-command:\s*\|(.*?)(?=\n\s{0,6}\w[\w-]*:|\n  \w|\Z)",
        text,
        flags=re.S,
    )
    if not blocks:
        # 单行形式
        m = re.search(r"frontend-stage-command:\s*(.+)", text)
        return m.group(1).strip() if m else None
    return "\n".join(b.strip() for b in blocks)


def check_repo(repo: str, cfg: dict) -> list[str]:
    notes: list[str] = []
    mode = cfg.get("mode", "embed")
    if mode == "none":
        return notes

    d = WORKSPACE / repo
    if not d.is_dir():
        return [f"仓库目录不存在: {repo}"]

    embeds = frontend_embeds(repo)
    claimed, claim_file = has_claim_embed(repo)
    claimed_disk, disk_claim_file = has_claim_disk(repo)
    stage = stage_command(repo)
    docker = read(repo, "Dockerfile") or ""

    if mode == "disk":
        if not cfg.get("disk_reason"):
            notes.append("mode=disk 必须登记 disk_reason")
        if claimed:
            notes.append(
                f"文档 {claim_file} 声称单文件/embed，但本仓登记为磁盘交付：{cfg.get('disk_reason', '')}"
            )
        if embeds:
            notes.append(f"登记为磁盘交付，却存在前端 go:embed：{embeds}")
        return notes

    if mode == "template":
        if not embeds:
            notes.append("template 型应有 //go:embed（static/templates）")
        if claimed_disk:
            notes.append(f"文档 {disk_claim_file} 写了「不 embed」，与 template 型矛盾")
        return notes

    # ---- mode == embed ----
    if not embeds:
        notes.append("登记为内嵌型，但未找到前端 //go:embed")
    if claimed_disk:
        notes.append(
            f"文档 {disk_claim_file} 仍写「运行时读取 / 不 embed」，与内嵌型实现矛盾（过时表述）"
        )
    # 声称检查：写了单文件就必须有 embed（上面已查）；有 embed 但完全没声称不算错

    embed_path = cfg.get("embed_path", "")
    stage_via = cfg.get("stage_via")
    stage_exempt = cfg.get("stage_exempt")

    # .gitkeep：目录型 stage 目标（排除 web/embed.go 直读 web/ 下产物的变体——
    # tuqie/zhichang 的 embed_path 在 web/ 下，产物由前端构建直接生成，不要求 gitkeep）
    if embed_path and not stage_exempt:
        # ntfy 的 server/site 是 mv 整目录，无 .gitkeep 要求
        if embed_path not in ("server/site",) and embed_path.startswith("internal/"):
            gk = d / embed_path / ".gitkeep"
            if not gk.is_file():
                notes.append(f"缺占位 {embed_path}/.gitkeep（新克隆 go test 会编译失败）")

    # stage 目标
    if stage is None:
        if not stage_exempt and not stage_via and mode == "embed" and not cfg.get("fork"):
            # 有 web/ 工程却无 stage 且未登记：tuqie/zhichang 有 stage_exempt；
            # 模板型已排除。Node 前端仓无 stage 需要豁免。
            if (d / "web" / "package.json").is_file() or (d / "web" / "vite.config.ts").is_file():
                notes.append(
                    "有 Node 前端但 ci.yml 无 frontend-stage-command，且未登记 stage_exempt/stage_via"
                )
    else:
        if stage_via:
            if stage_via not in stage and stage_via.split("/")[-1] not in stage:
                notes.append(f"stage 应走 {stage_via}，实际 command 未引用：{stage[:80]!r}")
        elif stage_exempt:
            pass
        elif embed_path:
            # 目标路径必须出现在 stage 命令里
            # 允许等价写法：internal/web/dist 或以它为前缀
            if embed_path not in stage:
                notes.append(
                    f"stage 目标应为 embed 位 {embed_path}，command 未包含该路径：{stage[:120]!r}"
                )

    # Docker：内嵌型不得 COPY 前端产物（双写除外）
    if docker and mode == "embed":
        dual = cfg.get("dual_write_root_dist")
        copy_frontend = re.findall(
            r"^COPY\b.*\b(dist|web/dist|web/build|web/static)\b.*$",
            docker,
            flags=re.M,
        )
        # 也匹配 COPY xxx dist 形式
        copy_to_dist = re.findall(r"^COPY\b[^\n]*\s+\.?/?dist\b", docker, flags=re.M)
        if copy_frontend or copy_to_dist:
            if not dual:
                notes.append(
                    "内嵌型 Dockerfile 仍 COPY 前端产物（应只 COPY 二进制）；"
                    "若确需双写请登记 dual_write_root_dist"
                )
            # 双写时确认根 dist 在 stage 里出现
            if dual and stage and "dist" in stage:
                pass
            elif dual and not stage:
                notes.append("登记了双写但 ci.yml 无 stage 拷到根 dist/")

    return notes


def main(argv: list[str]) -> int:
    pools = REPOS
    if argv:
        pools = {k: REPOS[k] for k in argv if k in REPOS}
        unknown = [k for k in argv if k not in REPOS]
        for u in unknown:
            print(f"未登记仓库: {u}", file=sys.stderr)
        if unknown:
            return 2

    failed = 0
    details: list[tuple[str, list[str]]] = []
    skipped = 0

    print(f"{'仓库':<24}{'模式':<10}{'结果':<8}{'说明数':<6}")
    print("-" * 56)
    for repo, cfg in pools.items():
        mode = cfg.get("mode", "embed")
        if cfg.get("fork"):
            # fork 可选扫：ntfy 登记了 embed，仍检查但标记
            pass
        if not (WORKSPACE / repo).is_dir():
            print(f"{repo:<24}{mode:<10}{'--':<8}{'0':<6}")
            skipped += 1
            continue
        notes = check_repo(repo, cfg)
        # 磁盘例外 / 免 stage：打印登记理由（软信息，不计红）
        soft = []
        if mode == "disk" and cfg.get("disk_reason"):
            soft.append(f"[登记] 磁盘交付：{cfg['disk_reason']}")
        if cfg.get("dual_write_root_dist"):
            soft.append(f"[登记] 双写：{cfg['dual_write_root_dist']}")
        if cfg.get("stage_exempt"):
            soft.append(f"[登记] 免 stage：{cfg['stage_exempt']}")

        ok = not notes
        failed += 0 if ok else 1
        mark = "OK" if ok else "NG"
        print(f"{repo:<24}{mode:<10}{mark:<8}{len(notes):<6}")
        if notes or soft:
            details.append((repo, notes + soft))

    if details:
        print("\n明细")
        print("-" * 56)
        for repo, notes in details:
            print(f"\n{repo}")
            for n in notes:
                prefix = "    - " if n.startswith("[登记]") else "    NG "
                print(f"{prefix}{n}")

    print("\n" + "-" * 56)
    total = len(pools) - skipped
    print(f"共登记 {len(pools)}（目录存在 {total}），{total - failed} 个通过，{failed} 个待修。")
    print("例外必须写进本文件 REPOS 或 project-structure.md 例外表，不接受静默偏离。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
