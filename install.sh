#!/bin/sh
# Install the arkenforge-maps skill for Codex and/or Claude Code by symlinking it into
# their user skill folders. Re-run after `git pull` is not needed (symlinks follow the repo).
#   ./install.sh            both
#   ./install.sh codex      Codex only   (~/.codex/skills and ~/.agents/skills)
#   ./install.sh claude     Claude Code only (~/.claude/skills)
set -e
SRC="$(cd "$(dirname "$0")" && pwd)/skills/arkenforge-maps"
link() { mkdir -p "$1"; ln -sfn "$SRC" "$1/arkenforge-maps"; echo "linked $1/arkenforge-maps"; }
case "${1:-all}" in
  codex)  link "$HOME/.codex/skills"; link "$HOME/.agents/skills" ;;
  claude) link "$HOME/.claude/skills" ;;
  *)      link "$HOME/.codex/skills"; link "$HOME/.agents/skills"; link "$HOME/.claude/skills" ;;
esac
python3 -c "import PIL" 2>/dev/null || echo "note: previews need Pillow:  python3 -m pip install pillow"
echo "next: python3 -I \"$SRC/scripts/catalog.py\" build"
