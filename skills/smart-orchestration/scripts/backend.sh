#!/usr/bin/env bash
# Unified backend adapter for smart-orchestration.
# Supports: detect, self-id, start, prompt, status, read, keys, close.
set -euo pipefail

PRIMARY_CONFIG_PATH="${HOME}/.config/smart-orchestration/config.json"
FALLBACK_CONFIG_PATH="${HOME}/.config/mandor-agent/config.json"
STATE_DIR="${DELEGATE_STATE_DIR:-${HOME}/.local/state/smart-orchestration}"

die() { echo "backend error: $*" >&2; exit 1; }

validate_name() {
  local name=${1:-}
  case "$name" in
    ""|"."|*..*|*/*|*[!A-Za-z0-9._-]*) die "invalid worker name '$name'" ;;
  esac
}

resolve_config_path() {
  if [ -n "${DELEGATE_CONFIG:-}" ]; then
    echo "$DELEGATE_CONFIG"
  elif [ -f "$PRIMARY_CONFIG_PATH" ]; then
    echo "$PRIMARY_CONFIG_PATH"
  elif [ -f "$FALLBACK_CONFIG_PATH" ]; then
    echo "$FALLBACK_CONFIG_PATH"
  fi
}

read_config_backend() {
  local cfg
  cfg=$(resolve_config_path)
  [ -n "$cfg" ] && [ -f "$cfg" ] || return 0
  tr -d '\r\n' < "$cfg" \
    | sed -n 's/.*"backend"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'
}

validate_backend() {
  case "$1" in
    hc|herdr|tmux|shell) ;;
    *) die "unsupported backend '$1' (expected hc, herdr, tmux, or shell)" ;;
  esac
  if [ "$1" != "shell" ] && ! command -v "$1" >/dev/null 2>&1; then
    die "backend '$1' selected but '$1' CLI is not installed"
  fi
}

cmd_detect() {
  local chosen="${DELEGATE_BACKEND:-}"
  if [ -z "$chosen" ]; then
    chosen=$(read_config_backend)
  fi
  if [ -n "$chosen" ] && [ "$chosen" != "auto" ]; then
    validate_backend "$chosen"
    echo "$chosen"
    return 0
  fi

  if [ -n "${HC_TERMINAL_ID:-}" ] || [ -n "${HC_TERMINAL_SOCKET:-}" ]; then
    chosen="hc"
  elif [ "${HERDR_ENV:-}" = "1" ]; then
    chosen="herdr"
  elif [ -n "${TMUX:-}" ] || command -v tmux >/dev/null 2>&1; then
    chosen="tmux"
  else
    chosen="shell"
  fi

  validate_backend "$chosen"
  echo "$chosen"
}

json_str() {
  sed -n "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p"
}

json_num() {
  sed -n "s/.*\"$1\"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p"
}

herdr_self_id() {
  local out pane_id
  out=$(herdr pane current --current 2>/dev/null) || die "herdr pane current failed"
  pane_id=$(printf '%s' "$out" | json_str "pane_id")
  [ -n "$pane_id" ] || die "could not parse pane_id from herdr pane current"
  echo "$pane_id"
}

herdr_start() {
  local name=${1:?worker name} cwd=${2:?worktree path} kind=${3:?worker kind}
  shift 3
  if [ "${1:-}" = "--" ]; then shift; fi
  local split_out pane_id
  split_out=$(herdr pane split --current --direction right --cwd "$cwd" --no-focus) \
    || die "herdr pane split failed"
  pane_id=$(printf '%s' "$split_out" | json_str "pane_id")
  [ -n "$pane_id" ] || die "could not parse pane_id from herdr pane split"
  if [ "$#" -gt 0 ]; then
    herdr agent start "$name" --kind "$kind" --pane "$pane_id" -- "$@" >/dev/null \
      || { herdr pane close "$pane_id" >/dev/null 2>&1 || true; die "herdr agent start failed"; }
  else
    herdr agent start "$name" --kind "$kind" --pane "$pane_id" >/dev/null \
      || { herdr pane close "$pane_id" >/dev/null 2>&1 || true; die "herdr agent start failed"; }
  fi
  echo "$pane_id"
}

herdr_prompt() {
  local name=${1:?worker name} text=${2:?prompt text} wait_flag=${3:-}
  if [ "$wait_flag" = "--wait" ]; then
    herdr agent prompt "$name" "$text" --wait --until working --until blocked --timeout 60000
  else
    herdr agent prompt "$name" "$text"
  fi
}

herdr_status() {
  local name=${1:?worker name} out status seq
  out=$(herdr agent get "$name" 2>/dev/null) || return 1
  status=$(printf '%s' "$out" | json_str "agent_status")
  seq=$(printf '%s' "$out" | json_num "state_change_seq")
  [ -n "$status" ] || return 1
  echo "$status ${seq:-1}"
}

herdr_read() {
  local name=${1:?worker name}
  herdr agent read "$name" --source visible
}

herdr_keys() {
  local target=${1:?pane or worker}
  shift
  herdr pane send-keys "$target" "$@"
}

herdr_close() {
  local name=${1:?worker name} out pane_id
  out=$(herdr agent get "$name" 2>/dev/null || true)
  pane_id=$(printf '%s' "$out" | json_str "pane_id")
  [ -n "$pane_id" ] || pane_id="$name"
  herdr pane close "$pane_id"
}

hc_self_id() {
  [ -n "${HC_TERMINAL_ID:-}" ] || die "HC_TERMINAL_ID is not set"
  echo "$HC_TERMINAL_ID"
}

hc_start() {
  local name=${1:?worker name} cwd=${2:?worktree path} kind=${3:?worker kind}
  shift 3
  if [ "${1:-}" = "--" ]; then shift; fi
  if [ "$#" -gt 0 ]; then
    hc run --bg --name "$name" --cwd "$cwd" "$kind" "$@" >/dev/null \
      || die "hc run failed"
  else
    hc run --bg --name "$name" --cwd "$cwd" "$kind" >/dev/null \
      || die "hc run failed"
  fi
  echo "$name"
}

hc_prompt() {
  local name=${1:?worker name} text=${2:?prompt text}
  hc send "$name" "$text"
}

hc_status() {
  local name=${1:?worker name} out flat st seq
  out=$(hc get "$name" --json 2>/dev/null) || return 1
  flat=$(printf '%s' "$out" | tr -d '\r\n')
  if printf '%s' "$flat" | grep -qE '"state"[[:space:]]*:[[:space:]]*"finished"'; then
    return 1
  fi
  st=$(printf '%s' "$flat" | sed -n 's/.*"status"[[:space:]]*:[[:space:]]*{[^}]*"state"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
  [ -n "$st" ] || st="idle"
  seq=$(printf '%s' "$flat" | json_num "status_ms")
  [ -n "$seq" ] || seq=$(printf '%s' "$flat" | json_num "turn")
  echo "$st ${seq:-1}"
}

hc_read() {
  local name=${1:?worker name}
  hc read --lines 0 "$name"
}

hc_keys() {
  local name=${1:?worker name}
  shift
  hc keys "$name" "$@"
}

hc_close() {
  local name=${1:?worker name}
  hc kill "$name" >/dev/null 2>&1 || true
  hc rm "$name"
}

tmux_session() {
  if [ -n "${TMUX:-}" ]; then
    tmux display-message -p '#S' 2>/dev/null || echo "${DELEGATE_TMUX_SESSION:-smart-orchestration}"
  else
    echo "${DELEGATE_TMUX_SESSION:-smart-orchestration}"
  fi
}

tmux_target() {
  echo "$(tmux_session):$1"
}

# A heuristic over the visible screen: tmux cannot report that a CLI waits for approval.
tmux_dialog() {
  tmux capture-pane -p -t "$1" 2>/dev/null | grep -v '^[[:space:]]*$' | tail -n 15 \
    | grep -qiE 'trust (this folder|the files|the contents)|one you trust|do you want to (proceed|make this edit|create|allow)|^[^[:alnum:]]*(>|❯|›) *1\. *yes|\[y/n\]|\(y/n\)|allow (this )?(command|tool|execution)\?'
}

# Epoch seconds of the last output in the worker's window.
tmux_activity() {
  tmux display-message -p -t "$1" '#{window_activity}' 2>/dev/null
}

# Wait until a new pane has drawn and gone quiet, so a late dialog is visible before typing.
tmux_settle() {
  local target=$1 limit=${DELEGATE_TMUX_SETTLE:-30} i=0 last
  while [ "$i" -lt "$limit" ]; do
    last=$(tmux_activity "$target") || return 0
    if tmux capture-pane -p -t "$target" 2>/dev/null | grep -q '[^[:space:]]' \
      && [ $(($(date +%s) - ${last:-0})) -ge 2 ]; then
      return 0
    fi
    sleep 1
    i=$((i + 1))
  done
  tmux capture-pane -p -t "$target" 2>/dev/null | grep -q '[^[:space:]]'
}

tmux_self_id() {
  if [ -n "${TMUX_PANE:-}" ]; then
    echo "$TMUX_PANE"
  elif [ -n "${TMUX:-}" ]; then
    tmux display-message -p '#{pane_id}'
  else
    echo "$(tmux_session):0"
  fi
}

tmux_start() {
  local name=${1:?worker name} cwd=${2:?worktree path} kind=${3:?worker kind}
  shift 3
  if [ "${1:-}" = "--" ]; then shift; fi
  local sess
  sess=$(tmux_session)
  if ! tmux has-session -t "$sess" 2>/dev/null; then
    tmux new-session -d -s "$sess" -c "$cwd" || die "tmux new-session failed"
  fi
  if [ "$#" -gt 0 ]; then
    tmux new-window -d -t "$sess" -n "$name" -c "$cwd" "$kind" "$@" >/dev/null \
      || die "tmux new-window failed"
  else
    tmux new-window -d -t "$sess" -n "$name" -c "$cwd" "$kind" >/dev/null \
      || die "tmux new-window failed"
  fi
  echo "$name"
}

tmux_prompt() {
  local name=${1:?worker name} text=${2:?prompt text} target
  target=$(tmux_target "$name")
  tmux_settle "$target" || die "worker '$name' has drawn nothing yet; nothing was sent"
  if tmux_dialog "$target"; then
    die "agent_blocked: '$name' shows an approval or trust dialog; nothing was sent"
  fi
  tmux send-keys -t "$target" -l -- "$text" || die "tmux send-keys failed"
  tmux send-keys -t "$target" Enter || die "tmux send-keys Enter failed"
}

tmux_status() {
  local name=${1:?worker name} dead
  dead=$(tmux list-panes -t "$(tmux_target "$name")" -F '#{pane_dead}' 2>/dev/null | head -n 1) || return 1
  [ -n "$dead" ] && [ "$dead" != "1" ] || return 1
  local target last
  target=$(tmux_target "$name")
  last=$(tmux_activity "$target")
  if tmux_dialog "$target"; then
    echo "blocked ${last:-1}"
  elif [ $(($(date +%s) - ${last:-0})) -lt "${DELEGATE_TMUX_IDLE:-30}" ]; then
    echo "working 1"
  else
    echo "idle 1"
  fi
}

tmux_read() {
  local name=${1:?worker name}
  tmux capture-pane -p -t "$(tmux_target "$name")"
}

tmux_keys() {
  local name=${1:?worker name}
  shift
  tmux send-keys -t "$(tmux_target "$name")" "$@"
}

tmux_close() {
  local name=${1:?worker name}
  tmux kill-window -t "$(tmux_target "$name")"
}

shell_wt() {
  local name=${1:?worker name} f
  validate_name "$name"
  f="$STATE_DIR/${name}.wt"
  [ -f "$f" ] || return 1
  cat "$f"
}

shell_self_id() {
  echo "shell-$$"
}

shell_start() {
  local name=${1:?worker name} cwd=${2:?worktree path} kind=${3:?worker kind}
  validate_name "$name"
  shift 3
  if [ "${1:-}" = "--" ]; then shift; fi
  local arg
  for arg in "$@"; do
    case "$arg" in
      acceptEdits|accept-edits)
        die "headless shell backend requires auto/non-interactive mode; accept-edits is not supported" ;;
    esac
  done
  mkdir -p "$STATE_DIR" "$cwd/.delegate"
  printf '%s\n' "$cwd" > "$STATE_DIR/${name}.wt"
  printf '%s\n' "$kind" > "$cwd/.delegate/worker.cmd"
  for arg in "$@"; do
    printf '%s\n' "$arg" >> "$cwd/.delegate/worker.cmd"
  done
  echo "$name"
}

shell_prompt() {
  local name=${1:?worker name} text=${2:?prompt text} wt kind old_pid
  wt=$(shell_wt "$name") || die "unknown shell worker '$name'"
  # Each headless prompt is a new process that remembers nothing, so follow-ups carry the brief.
  if [ -f "$wt/.delegate/brief.md" ]; then
    case "$text" in
      *.delegate/brief.md*) ;;
      *) text="Read .delegate/brief.md first; its rules still apply. Then: $text" ;;
    esac
  fi
  [ -f "$wt/.delegate/worker.cmd" ] || die "missing worker.cmd for '$name'"
  if [ -f "$wt/.delegate/worker.pid" ]; then
    old_pid=$(cat "$wt/.delegate/worker.pid" 2>/dev/null || true)
    [ -n "$old_pid" ] && kill "$old_pid" >/dev/null 2>&1 || true
  fi
  local -a lines=() args=()
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    lines+=("$line")
  done < "$wt/.delegate/worker.cmd"
  [ "${#lines[@]}" -gt 0 ] || die "empty worker.cmd for '$name'"
  kind="${lines[0]}"
  if [ "${#lines[@]}" -gt 1 ]; then
    args=("${lines[@]:1}")
  fi
  if [ "$kind" = "opencode" ]; then
    (
      cd "$wt"
      nohup "$kind" run "$text" ${args[@]+"${args[@]}"} >> "$wt/.delegate/worker.log" 2>&1 </dev/null &
      echo $! > "$wt/.delegate/worker.pid"
    )
  else
    (
      cd "$wt"
      nohup "$kind" -p "$text" ${args[@]+"${args[@]}"} >> "$wt/.delegate/worker.log" 2>&1 </dev/null &
      echo $! > "$wt/.delegate/worker.pid"
    )
  fi
}

shell_status() {
  local name=${1:?worker name} wt pid
  wt=$(shell_wt "$name") || return 1
  [ -f "$wt/.delegate/worker.pid" ] || return 1
  pid=$(cat "$wt/.delegate/worker.pid" 2>/dev/null || true)
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null || return 1
  # A headless worker has no idle prompt: while the process lives, it is working.
  echo "working 1"
}

shell_read() {
  local name=${1:?worker name} wt
  wt=$(shell_wt "$name") || die "unknown shell worker '$name'"
  [ -f "$wt/.delegate/worker.log" ] || return 0
  tail -n 100 "$wt/.delegate/worker.log"
}

shell_keys() {
  die "keys is not supported in headless shell backend"
}

shell_close() {
  local name=${1:?worker name} wt pid
  validate_name "$name"
  wt=$(shell_wt "$name" 2>/dev/null || true)
  if [ -n "$wt" ] && [ -f "$wt/.delegate/worker.pid" ]; then
    pid=$(cat "$wt/.delegate/worker.pid" 2>/dev/null || true)
    [ -n "$pid" ] && kill "$pid" >/dev/null 2>&1 || true
  fi
  rm -f "$STATE_DIR/${name}.wt"
}

main() {
  local cmd=${1:-}
  [ -n "$cmd" ] || die "usage: backend.sh <detect|self-id|start|prompt|status|read|keys|close> ..."
  shift

  if [ "$cmd" = "detect" ]; then
    cmd_detect
    return 0
  fi

  local backend
  backend=$(cmd_detect)
  case "${backend}:${cmd}" in
    herdr:self-id) herdr_self_id "$@" ;;
    herdr:start)   herdr_start "$@" ;;
    herdr:prompt)  herdr_prompt "$@" ;;
    herdr:status)  herdr_status "$@" ;;
    herdr:read)    herdr_read "$@" ;;
    herdr:keys)    herdr_keys "$@" ;;
    herdr:close)   herdr_close "$@" ;;
    hc:self-id)    hc_self_id "$@" ;;
    hc:start)      hc_start "$@" ;;
    hc:prompt)     hc_prompt "$@" ;;
    hc:status)     hc_status "$@" ;;
    hc:read)       hc_read "$@" ;;
    hc:keys)       hc_keys "$@" ;;
    hc:close)      hc_close "$@" ;;
    tmux:self-id)  tmux_self_id "$@" ;;
    tmux:start)    tmux_start "$@" ;;
    tmux:prompt)   tmux_prompt "$@" ;;
    tmux:status)   tmux_status "$@" ;;
    tmux:read)     tmux_read "$@" ;;
    tmux:keys)     tmux_keys "$@" ;;
    tmux:close)    tmux_close "$@" ;;
    shell:self-id) shell_self_id "$@" ;;
    shell:start)   shell_start "$@" ;;
    shell:prompt)  shell_prompt "$@" ;;
    shell:status)  shell_status "$@" ;;
    shell:read)    shell_read "$@" ;;
    shell:keys)    shell_keys "$@" ;;
    shell:close)   shell_close "$@" ;;
    *) die "command '$cmd' not implemented for backend '$backend'" ;;
  esac
}

main "$@"
