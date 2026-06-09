#!/usr/bin/env bash
# Read only S3/path vars from config/.env for sync scripts (no GMAIL_QUERY, no passwords).
# Usage: source scripts/load_mailback_env.sh && _load_mailback_env "$ROOT"

_mailback_env_get() {
  local key="$1" file="$2"
  [[ -f "$file" ]] || return 1
  local line="${key}=" val
  line=$(grep -m1 -E "^[[:space:]]*${key}=" "$file" 2>/dev/null) || return 1
  val="${line#*=}"
  val="${val#"${val%%[![:space:]]*}"}"
  val="${val%"${val##*[![:space:]]}"}"
  if [[ ${#val} -ge 2 && ${val:0:1} == "${val: -1}" && (${val:0:1} == '"' || ${val:0:1} == "'") ]]; then
    val="${val:1:-1}"
  fi
  printf '%s' "$val"
}

_load_mailback_env() {
  local root="${1:?root directory required}"
  local env_file="${root}/config/.env"
  local v

  v="$(_mailback_env_get S3_BUCKET_NAME "$env_file" 2>/dev/null || true)"
  [[ -n "$v" ]] && export S3_BUCKET_NAME="$v"

  v="$(_mailback_env_get MAILBACK_S3_BUCKET "$env_file" 2>/dev/null || true)"
  [[ -n "$v" ]] && export MAILBACK_S3_BUCKET="$v"

  v="$(_mailback_env_get MAILBACK_DB_PATH "$env_file" 2>/dev/null || true)"
  [[ -n "$v" ]] && export MAILBACK_DB_PATH="$v"

  v="$(_mailback_env_get MAILBACK_DOWNLOAD_DIR "$env_file" 2>/dev/null || true)"
  [[ -n "$v" ]] && export MAILBACK_DOWNLOAD_DIR="$v"

  return 0
}
