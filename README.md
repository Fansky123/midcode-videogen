# midcode-videogen

在 Codex 里用自然语言调用 MIDCODE 视频 API，预估费用、提交 Seedance 或 MiniMax 任务、按任务号续查，并在服务返回可下载链接时保存 MP4。

## 安装

需要 Git、Python 3.11+ 和 curl。将仓库克隆到 Codex 的 skills 目录：

~~~sh
git clone https://github.com/Fansky123/midcode-videogen.git ~/.codex/skills/midcode-videogen
~~~

PowerShell 可将目标路径写为 "$env:USERPROFILE/.codex/skills/midcode-videogen"。自定义 CODEX_HOME 时请使用其下的 skills 目录。安装后打开新的 Codex 对话。

## 使用

如果 Codex 当前提供商是 MIDCODE，技能会读取本机已配置的 API Key。也可用环境变量 MIDCODE_API_KEY 指定自己的密钥。账号需拥有对应视频模型分组权限，生成按 MIDCODE 账户费率计费。

~~~text
用 $midcode-videogen 估算 seedance-2.0-mini 生成 5 秒 480p 视频的费用。
用 $midcode-videogen 和 minimax-h3-hq 生成 5 秒视频：红色木球缓缓滚过阳光下的桌面。
~~~

要离线检查请求，可在仓库目录执行：

~~~sh
python scripts/generate.py estimate --dry-run --model seedance-2.0-mini --prompt "雨后街头，镜头缓慢向前"
~~~

支持的型号、分辨率、参考素材和续查命令见 [SKILL.md](SKILL.md)。任务完成后，若服务返回需要上游鉴权的相对路径，技能会保留任务记录并报告下载状态。保存好原任务文件，可用 poll 续查。

## 许可证

[MIT](LICENSE)
