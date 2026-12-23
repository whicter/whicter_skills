[中文](README.md) | **English**

# whicter_skills

A collection of skills shared by Claude Code and Codex.

## Skills

| Skill | What it does | What to send it | Docs |
|---|---|---|---|
| `douyin-reader` | Turns Douyin (抖音) videos and image posts into text, using speech-to-text plus on-screen content. Gives key points or a timestamped full script with images | Douyin share text or a post link | [README](skills/douyin-reader/README.en.md) |
| `xhs-reader` | Turns Xiaohongshu (小红书 / RedNote) image and video notes into text, by reading every page, or with speech-to-text plus on-screen content. Gives key points or a timestamped full script with images | A note link or an `xhslink` short link | [README](skills/xhs-reader/README.en.md) |

Example prompts:

- `Summarize this video: <paste the share text>`
- `Turn this into a full script with images: <paste the share text>`

Each skill lives in its own folder, `skills/<name>/`: README for people, SKILL.md for the agent, and code in `scripts/`.

## Installation

### Get the repository

```bash
git clone https://github.com/whicter/whicter_skills.git ~/Documents/whicter_skills
cd ~/Documents/whicter_skills
```

### Install every skill

| Client | Command | Skill location |
|---|---|---|
| Claude Code | `bash install.sh` | `~/.claude/skills` |
| Codex | `bash install-codex.sh` | `~/.agents/skills` |

For Claude Code, the whole `~/.claude/skills` folder becomes a link to this repository's `skills/`.
The installer refuses to replace a non-empty real folder, and asks before changing a link that points elsewhere.
For Codex, each skill is linked separately, other installed skills are kept, and name conflicts are refused.

Both use the same files, so edits take effect without copying. Keep the repository where it is.
New skills appear in Claude Code automatically; for Codex, run the installer again.

### Install one skill

Replace `xhs-reader` with any folder name under `skills/`:

```bash
# Claude Code
bash install.sh --skill xhs-reader

# Codex
bash install-codex.sh --skill xhs-reader
```

### Install into one project

Omit `--skill` to install every skill.

```bash
# Claude Code
bash install.sh --skill xhs-reader --dest /absolute/path/to/project/.claude/skills

# Codex
bash install-codex.sh --skill xhs-reader --dest /absolute/path/to/project/.agents/skills
```

### Install as a Claude plugin

No clone needed:

```text
/plugin marketplace add whicter/whicter_skills
/plugin install xhs-reader@whicter-skills
```

The plugin keeps the name `xhs-reader` for existing users, but includes every skill under `skills/`.
Run `/reload-plugins` if prompted, and `/plugin marketplace update` to update.
Do not install the same skill through both a link and the plugin.

### Check the installation

Call a skill with `/<name>` in Claude Code or `$<name>` in Codex, or just describe the task.
If a skill does not appear, restart the client. The installers do not install external tools or models;
each skill's README lists what it needs.

To check the repository without installing anything:

```bash
bash install.sh --check
```

## License

See [LICENSE](LICENSE).
