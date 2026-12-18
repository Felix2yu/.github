#!/usr/bin/env python3
"""把 web-presets/ 下的前端参考实现逐字节同步到试点仓。

与 sync-format-baseline.py 的分工：
- 格式基线（.editorconfig/.gitattributes/.golangci.yml）是全仓强制、逐字节一致；
- web 预设是「标准仓参考副本 + 各仓自己适配」：只有显式登记在 TARGETS 里的仓与目标路径
  才会被写入或检查。应用仓中的副本是只读同步产物，后端 envelope 适配写在各仓自有的
  api.ts（或等价模块）里，**不要直接改同步副本**；要演进先改 .github/web-presets/。

组件参考集（web-presets/react、web-presets/svelte）与 tailwind-theme.css 一样属于
REFERENCE_FILES：各仓 token、路径别名（#lib/$lib）、Svelte/React 版本习惯不同，
无法逐字节分发，只保证标准仓里的参考件在位。参考件均来自试点仓真实通过
lint/类型/构建的文件，落地时允许改 import 说明符与 className，不允许删改交互契约
（Promise<boolean> 确认、危险焦点保护、Esc/焦点陷阱、Toast TTL）。

用法：
    python3 scripts/sync-web-preset.py            # 写入/覆盖登记的副本
    python3 scripts/sync-web-preset.py --check    # 只比对，漂移/缺失则退出码 1
    python3 scripts/sync-web-preset.py feixi      # 只处理指定仓库
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # Felix2yu/.github
WORKSPACE = ROOT.parent  # 工作区根
PRESETS = ROOT / "web-presets"

# 预设文件名 -> {仓库名: 仓内目标相对路径}。
# 2026-12 批次 2 试点：feixi（React）与 guanfu（Svelte），目标均为各自 web/src/lib。
# 批次 4 起逐仓推广：fengyue/siwu/tuqie 为扁平 src 布局（web/src/http-client.ts）；
# youlv/qiansi 与 feixi 同为 web/src/lib 布局。
# 新仓接入流程：复制副本 → 在自有 api 模块完成 envelope/鉴权适配 → 本地
# `pnpm lint` 与构建/类型检查实测通过 → 再把目标路径登记到这里，使漂移可被 --check 发现。
TARGETS: dict[str, dict[str, str]] = {
    "http-client.ts": {
        "feixi": "web/src/lib/http-client.ts",
        "guanfu": "web/src/lib/http-client.ts",
        "fengyue": "web/src/http-client.ts",
        "siwu": "web/src/http-client.ts",
        "youlv": "web/src/lib/http-client.ts",
        "tuqie": "web/src/http-client.ts",
        "qiansi": "web/src/lib/http-client.ts",
        "qingye": "web/src/lib/http-client.ts",
        # mujian 是纯 JS/Svelte 5 工程；Vite/esbuild 可直接消费这份无运行时依赖的 TS 副本，
        # ESLint 不配置 TS parser，因此在应用仓 eslint.config.js 中忽略该同步副本。
        "mujian": "web/src/lib/http-client.ts",
        # shenshi 的传输适配与既有 api/client.ts 同目录，保留其本地 ApiError/offline 分流。
        "shenshi": "web/src/api/http-client.ts",
        # chuanyan（传言）同样落在 web/src/api/：保留 {data,error:{code,message}} envelope、
        # 本地 ApiError 与按状态码的 i18n 文案映射；ingress POST / 与附件 arrayBuffer 保留裸 fetch。
        "chuanyan": "web/src/api/http-client.ts",
        # huozhi（货殖）落在 web/src/lib/api/：标准核心负责超时/信号/错误形状，
        # 旧 http.ts 收敛为 Bearer token、/api 前缀、离线队列与 {code,message,data} 兼容层。
        "huozhi": "web/src/lib/api/http-client.ts",
        # diarum（吾身）同样落在 web/src/lib/api/：先作为 JSON API 传输核心与确认框宿主，
        # 96 处历史分散 fetch（Blob/NDJSON/FormData 等）按专项迁移逐步收敛。
        "diarum": "web/src/lib/api/http-client.ts",
        # bili-history（拾帧集）是 Nuxt/Vue 工程：标准核心落在 web/utils，
        # 与 axios 兼容层并存，先迁移图片状态/停止/清空等首批 JSON 接口。
        "bili-history": "web/utils/http-client.ts",
    },
}

# 仅作参考、不逐字节分发的文件：复制后必须按产品改 token / import 别名，天然无法
# 跨仓保持一致。--check 只确认标准仓里的参考件在位（误删/漏提交会被发现）。
# 2026-12 批次 3：react/ 4 件来自 feixi 试点，svelte/ 6 件来自 guanfu 试点
# （Toast 状态层源自 qiansi 生产实现）。
REFERENCE_FILES = [
    "tailwind-theme.css",
    "react/components/ui.tsx",
    "react/components/ConfirmProvider.tsx",
    "react/components/Banner.tsx",
    "react/lib/confirm.ts",
    "svelte/lib/confirm.svelte.ts",
    "svelte/lib/toast.svelte.ts",
    "svelte/lib/components/ConfirmDialog.svelte",
    "svelte/lib/components/Modal.svelte",
    "svelte/lib/components/Toaster.svelte",
    "svelte/lib/components/Banner.svelte",
    "vue/composables/useConfirm.ts",
    "vue/components/ConfirmHost.vue",
]


def sync_one(source: Path, target: Path, check: bool) -> str:
    """返回状态：ok / drift（内容不一致，check 模式不修）/ created / updated / missing。"""
    if target.exists():
        if target.read_text(encoding="utf-8") == source.read_text(encoding="utf-8"):
            return "ok"
        if check:
            return "drift"
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        return "updated"
    if check:
        return "missing"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return "created"


def main() -> int:
    check = "--check" in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("-")]

    for name in REFERENCE_FILES:
        if not (PRESETS / name).is_file():
            print(f"参考文件缺失：web-presets/{name}")
            return 2

    changed: list[str] = []
    checked = 0
    for preset_name, repo_targets in sorted(TARGETS.items()):
        source = PRESETS / preset_name
        if not source.is_file():
            print(f"预设源文件缺失：web-presets/{preset_name}")
            return 2
        for repo_name, rel_target in sorted(repo_targets.items()):
            if only and repo_name not in only:
                continue
            repo = WORKSPACE / repo_name
            if not (repo / ".git").exists():
                # 未克隆到本机的仓不参与（与其他 workspace 检查脚本同口径）。
                continue
            checked += 1
            status = sync_one(source, repo / rel_target, check)
            if status != "ok":
                changed.append(f"{repo_name}/{rel_target} ({status})")

    if changed:
        verb = "不一致" if check else "已写入"
        print(f"{verb} {len(changed)} 处（共核对 {checked} 个目标）：")
        for line in changed:
            print(f"  {line}")
        if check:
            print("修复：python3 scripts/sync-web-preset.py")
        return 1 if check else 0

    print(f"全部与 web-presets 一致（{checked} 个同步目标；参考文件 {len(REFERENCE_FILES)} 个在位）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
