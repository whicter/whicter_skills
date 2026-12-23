# 仓库维护说明（Claude Code / Codex 共用）

这是跨项目技能仓库。根目录维护平台安装、分发和仓库约定；
`skills/<名称>/` 维护具体技能，不把整个仓库写成某一个技能的项目。

## 文档分工

- 根 README 先介绍仓库里有哪些技能（一句话用途、输入、文档链接），再写两端如何安装。
  技能的细节不写在这里。
- 每个技能的文件都放在自己的 `skills/<名称>/`：README.md、SKILL.md，代码放 `scripts/`。
- 每个技能的 README 写用途、依赖、中英对照的示例提示词与验证范围。
- 所有 README 都有中文 `README.md` 和英文 `README.en.md` 两版，内容改动要同步。
- 每个技能的 SKILL.md 是执行流程的权威来源，两端共用，不复制成两套。
- 平台通用的工具差异写在本文件，不放进某个技能的 `references/codex.md`。
- 技能安装后不应依赖仓库根文件才能执行；必要的能力选择在 SKILL.md 简要说明。

## 两端入口

Codex 使用本文件。CLAUDE.md 只用 `@AGENTS.md` 导入同一份正文，兼容 Claude Code
的不同版本与加载方式。不要再维护另一份 Claude 仓库说明，也不修改用户全局指令。

## 工具差异

| 能力 | Claude Code | Codex |
|---|---|---|
| 本地文本 | Read 或 shell | 当前会话的文本／shell 工具 |
| 本地图片 | Read 的视觉能力 | 有 view_image 或等价能力时使用绝对路径查看 |
| 长任务 | 后台 shell 任务 | 当前执行工具提供的异步会话／yield，等待退出码与输出 |
| 子 agent | 当前可用 agent | 当前可用且获授权的 agent，不照抄 Claude 模型名 |
| 浏览器 | 当前可用浏览器工具 | 当前可用浏览器工具，不照抄 Claude 专用命令 |

按当前会话实际能力选择，不把缺少某个工具名当成平台永久限制。
没有视觉工具时，按具体技能的 OCR 路径处理并说明误差。
工作目录使用允许写入的位置；网络、共享缓存与安装遵循当前沙箱权限。
不可访问的内容直说，不假装完成；异步任务返回会话 ID 不等于完成。

## 维护安装与分发

- 同时维护 `install.sh`（Claude）和 `install-codex.sh`（Codex）。保留已有安装方式，
  单个技能安装不得覆盖用户现有技能，也不替换整个用户目录。
- `.claude-plugin/` 继续维护 Claude 分发，不为增加 Codex 支持删掉或改坏它。
- 新增技能时同步根 README 的清单和相应分发配置；给每个技能写 README。
- SKILL.md 的 YAML frontmatter 至少包含 `name` 和 `description`，名称与目录一致；
  description 写用途与触发条件。
- 两个 reader 的 `scripts/process.py` 是同一份文件的副本（技能要能单独安装），改一处要同步另一处。
- 不提交密钥、账号、模型、抓取缓存或其它大文件；持久模型放技能约定的缓存目录。
- 命令写入技能前实际验证；未验证的流程标明范围，保留重要的已观测行为。
- 修改后运行 `bash -n install.sh`、`bash -n install-codex.sh` 和
  `bash install.sh --check`。安装行为在临时目标目录验证，不改真实用户配置来测试。
