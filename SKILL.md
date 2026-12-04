---
name: midcode-videogen
description: 使用 MIDCODE 视频 API 生成 Seedance 或 MiniMax 视频，支持文生视频、参考素材、费用预估、任务续查和 MP4 下载。
---

使用本目录 scripts/generate.py（Python 3.11+，需要 curl）。Windows 若 python 命令指向 Store 占位程序，使用 Codex 随附的 Python 运行。鉴权默认复用本机 Codex 当前 MIDCODE 提供商的 API Key；可通过 MIDCODE_API_KEY 覆盖，使用绑定对应视频分组的 MIDCODE Key。命令在用户指定的输出目录运行。

- models 查询 MIDCODE 渠道目录；实际 Key 权限和价格用 estimate 配合同一组生成参数检查。
- 默认 480p、5 秒、16:9。Seedance 支持 seedance-2.0-fast、seedance-2.0-mini、seedance-2.5-flash-x、seedance-2.5。均支持 720p，其中 seedance-2.5 还支持 1080p。可重复传 --image-url、--video-url 指定公网 HTTPS 素材。MiniMax 的 minimax-h3-hq 支持 480p、768p、1088p、1440p，5–15 秒。--image-url 用作首帧，可选横屏或竖屏。
- 用户只问费用时运行 estimate。用户要求生成时使用 generate，按请求选择型号。为每次任务选新的 --job 和 --out 路径；轮询超时或下载失败时用原 job 执行 poll。提交响应不明确时先查任务历史，避免重复扣费。
- 返回任务编号后跟进到终态。只有下载并检查文件后才交付本地 MP4。图美渠道可能返回需要上游鉴权的相对路径，遇到这种情况报告任务号和交付状态，保留任务文件。

示例（脚本路径相对于技能目录）：

    python scripts/generate.py estimate --model seedance-2.0-mini --resolution 720p --duration 5 --prompt "雨后街头，镜头缓慢向前"
    python scripts/generate.py generate --model seedance-2.0-mini --resolution 720p --duration 5 --prompt "雨后街头，镜头缓慢向前" --job output/street.json --out output/street.mp4
    python scripts/generate.py poll --job output/street.json --out output/street.mp4

--dry-run 可离线预览请求。poll 退出码 3 表示仍在进行，可继续轮询。
