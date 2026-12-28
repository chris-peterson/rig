#!/usr/bin/env bash
# What /rig:install-rig runs: `rig install-cli`, which needs uv. With no uv, it
# installs nothing and says how uv can be installed; the command asks the user
# and runs this again with their choice.
#
#   install.sh                 set rig up; exits 3 when uv is missing
#   install.sh --uv brew       install uv with Homebrew first
#   install.sh --uv astral     install uv with its own installer first
set -euo pipefail

root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

# Where uv's own installer is told to put it: the folder `rig` goes in, which
# this session's PATH may not hold.
bin="$HOME/.local/bin"

case "$*" in
"" | "--uv brew" | "--uv astral") ;;
*)
	echo "usage: install.sh [--uv brew|astral]" >&2
	exit 64
	;;
esac

find_uv() {
	command -v uv >/dev/null && return
	[ -x "$bin/uv" ] || return 1
	PATH="$bin:$PATH"
}

if ! find_uv; then
	case "${2:-}" in
	brew) brew install uv ;;
	astral)
		installer=$(mktemp)
		trap 'rm -f "$installer"' EXIT
		curl -LsSf https://astral.sh/uv/install.sh -o "$installer"
		UV_INSTALL_DIR="$bin" sh "$installer"
		;;
	*)
		echo "uv is not on PATH, and rig runs through it. Nothing is installed yet. To install uv:"
		if command -v brew >/dev/null; then
			echo "  --uv brew    runs: brew install uv"
		fi
		echo "  --uv astral  runs uv's own installer, https://astral.sh/uv/install.sh, which puts uv in ~/.local/bin"
		exit 3
		;;
	esac
	if ! find_uv; then
		echo "uv still isn't on PATH after the install; see https://docs.astral.sh/uv/" >&2
		exit 1
	fi
fi

uv run --quiet --script "$root/scripts/rig" install-cli
