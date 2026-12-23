#!/bin/bash
# 逐个安装技能软链接，保留目标目录中已有的其它技能。
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/.agents/skills"
SELECTED=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --skill|--dest)
            [ "$#" -ge 2 ] && [ -n "$2" ] || { echo "❌ $1 需要参数" >&2; exit 2; }
            if [ "$1" = --skill ]; then SELECTED="$2"; else DEST="$2"; fi
            shift 2
            ;;
        *) echo '用法：bash install-codex.sh [--skill <名字>] [--dest <技能目录>]' >&2; exit 2 ;;
    esac
done
if [ -n "$SELECTED" ]; then
    [[ "$SELECTED" =~ ^[a-z0-9-]+$ ]] && [ -f "$REPO/skills/$SELECTED/SKILL.md" ] || {
        echo "❌ 找不到技能：$SELECTED" >&2; exit 2;
    }
fi
bash "$REPO/install.sh" --check

# 先检查全部同名目标，冲突时不覆盖，也不进行部分安装。
for source in "$REPO"/skills/*; do
    [ -f "$source/SKILL.md" ] || continue
    [ -z "$SELECTED" ] || [ "$(basename "$source")" = "$SELECTED" ] || continue
    target="$DEST/$(basename "$source")"
    if [ -e "$target" ] || [ -L "$target" ]; then
        if [ -L "$target" ] && [ "$target" -ef "$source" ]; then
            continue
        fi
        echo "❌ 同名技能已存在，未覆盖：$target" >&2
        exit 1
    fi
done

mkdir -p "$DEST"
for source in "$REPO"/skills/*; do
    [ -f "$source/SKILL.md" ] || continue
    [ -z "$SELECTED" ] || [ "$(basename "$source")" = "$SELECTED" ] || continue
    target="$DEST/$(basename "$source")"
    if [ -L "$target" ] && [ "$target" -ef "$source" ]; then
        echo "✅ 已就位：$target"
    else
        ln -s "$source" "$target"
        echo "✅ $target → $source"
    fi
done

echo '安装完成。Codex 若未发现技能，请重启后用 $<技能名> 调用。'
