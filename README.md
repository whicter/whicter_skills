**中文** | [English](README.en.md)

# whicter_skills

Claude Code 与 Codex 共用的技能仓库。

## 有哪些技能

| 技能 | 做什么 | 发什么给它 | 文档 |
|---|---|---|---|
| `douyin-reader` | 把抖音视频、图文变成文字：语音转写 + 读画面，可出要点或带时间轴的完整脚本 | 抖音分享文案或作品链接 | [README](skills/douyin-reader/README.md) |
| `xhs-reader` | 把小红书图文、视频笔记变成文字：逐页读图、语音转写 + 读画面，可出带时间轴的完整脚本 | 小红书笔记链接或 `xhslink` 短链 | [README](skills/xhs-reader/README.md) |

示例提示词：

- `总结一下这个视频：<粘贴分享文案>`
- `整理成完整脚本，带画面：<粘贴分享文案>`

每个技能自成一个目录 `skills/<名称>/`：README.md 给人看（用途、依赖、用法、验证范围），
SKILL.md 给 agent 执行，有代码的放在 `scripts/`。

## 安装

### 获取仓库

```bash
git clone https://github.com/whicter/whicter_skills.git ~/Documents/whicter_skills
cd ~/Documents/whicter_skills
```

### 安装全部技能

| 客户端 | 命令 | 用户技能位置 |
|---|---|---|
| Claude Code | `bash install.sh` | `~/.claude/skills` |
| Codex | `bash install-codex.sh` | `~/.agents/skills` |

Claude 的默认安装保留原来的方式：将整个 `~/.claude/skills` 链接到仓库 `skills/`。
目标已是非空真实目录时拒绝覆盖；已有链接指向别处时会询问是否改指向。
Codex 逐个创建技能目录链接，保留已安装的其它技能，遇到同名冲突拒绝覆盖。

两种安装都使用同一份技能内容。修改技能后无需重新复制；仓库位置要保持不变。
Claude 的整个目录链接会自动包含新增技能；Codex 新增技能后重新运行安装命令。

### 只安装一个技能

把下面的 `xhs-reader` 换成 `skills/` 下需要的技能目录名：

```bash
# Claude Code
bash install.sh --skill xhs-reader

# Codex
bash install-codex.sh --skill xhs-reader
```

单个技能安装只创建对应目录的链接，不替换整个技能目录，不覆盖同名的现有内容。

### 只在一个项目中使用

将目标设为那个项目的技能目录；省略 `--skill` 会安装全部技能。

```bash
# Claude Code
bash install.sh --skill xhs-reader --dest /absolute/path/to/project/.claude/skills

# Codex
bash install-codex.sh --skill xhs-reader --dest /absolute/path/to/project/.agents/skills
```

指定 `--dest` 时，两端都逐个链接技能，保留目标目录中的其它内容。
Codex 的发现目录及软链接支持见[官方技能文档](https://learn.chatgpt.com/docs/build-skills)。

### Claude plugin 安装

保留原来的 marketplace 安装方式，无需 clone：

```text
/plugin marketplace add whicter/whicter_skills
/plugin install xhs-reader@whicter-skills
```

这里的安装单元由 `.claude-plugin/marketplace.json` 列出，目前只有 `xhs-reader`；
名称为兼容已有安装而保留，它包含 `skills/` 下的全部技能。
若提示重新加载，按提示运行 `/reload-plugins`；更新使用 `/plugin marketplace update`。
同一客户端不要同时通过软链接和 plugin 安装同名技能。

### 确认安装

Claude Code 中使用 `/<技能名>`，Codex 中使用 `$<技能名>`；也可按技能描述自动触发。
如果技能没出现，重新打开客户端。每个技能的依赖和使用方式见其 README，
安装脚本只创建技能链接，不安装外部程序或模型。

仓库一致性检查（不安装）：

```bash
bash install.sh --check
```

## 目录

```text
whicter_skills/
├── README.md                 # 技能介绍与安装说明（英文版 README.en.md，各技能同）
├── AGENTS.md                 # 共享仓库维护说明
├── CLAUDE.md                 # 导入同一份 AGENTS.md
├── install.sh                # Claude 安装及共用自检
├── install-codex.sh           # Codex 安装
├── .claude-plugin/           # 原 Claude plugin 配置
├── LICENSE
└── skills/
    ├── douyin-reader/
    │   ├── README.md
    │   ├── SKILL.md
    │   └── scripts/          # 取数、转写与抽帧脚本
    └── xhs-reader/
        ├── README.md         # 技能介绍、依赖、使用方式
        ├── SKILL.md          # Claude / Codex 共用执行流程
        └── scripts/          # 取数、转写与抽帧脚本
```
