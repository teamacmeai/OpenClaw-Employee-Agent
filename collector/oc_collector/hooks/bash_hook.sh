#!/usr/bin/env bash
# OpenClaw Collector Bash Hook
# Appends allow-listed commands to local spool file.
# Allowlist: npm, pnpm, yarn, pytest, go, cargo, make, dotnet, mvn, gradle

openclaw_preexec() {
    local cmd="$1"
    local exit_code="${2:-0}"
    local cwd="${3:-$(pwd)}"

    if [[ -z "$cmd" ]]; then
        return
    fi

    # Extract first token
    read -r first_word _ <<< "$cmd"
    local base_cmd
    base_cmd=$(basename "$first_word" | tr '[:upper:]' '[:lower:]')
    base_cmd="${base_cmd%.*}"

    case "$base_cmd" in
        npm|pnpm|yarn|pytest|go|cargo|make|dotnet|mvn|gradle)
            local spool_path="${OPENCLAW_TERMINAL_SPOOL:-$HOME/.openclaw/terminal_spool.jsonl}"
            local spool_dir
            spool_dir=$(dirname "$spool_path")
            mkdir -p "$spool_dir" 2>/dev/null || true

            local ts
            ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

            # Escape quotes/backslashes in cmd
            local escaped_cmd
            escaped_cmd=$(printf '%s' "$cmd" | sed 's/\\/\\\\/g; s/"/\\"/g')
            local escaped_cwd
            escaped_cwd=$(printf '%s' "$cwd" | sed 's/\\/\\\\/g; s/"/\\"/g')

            printf '{"ts":"%s","cmd":"%s","exit_code":%d,"cwd":"%s"}\n' "$ts" "$escaped_cmd" "$exit_code" "$escaped_cwd" >> "$spool_path"
            ;;
        *)
            ;;
    esac
}
