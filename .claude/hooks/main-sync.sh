#!/bin/bash
# Keeps new work on the latest main, since the local main can be out of date (work from another Mac, merged PRs).
#   main-sync.sh session <repo>...   Claude Code SessionStart hook: fetches origin/main for each repo. On main with no
#                                     local changes it fast-forwards (a safe pull); otherwise it tells Claude how far
#                                     behind main is. Never blocks.
#   main-sync.sh guard               Claude Code PreToolUse hook (Bash): before a new branch is created (`git switch -c`,
#                                     `git checkout -b`, `git branch <name>`), fetches origin/main and makes sure the
#                                     branch starts from it: fast-forwards a clean local main, or blocks (exit 2) with
#                                     the command that branches from origin/main.
# Same file in Halsion-iOS, Halsion-Android and the workspace (.claude/hooks/). Fetches time out after 20 s offline.
fetch() { perl -e 'alarm 20; exec @ARGV' git -C "$1" fetch -q origin main 2>/dev/null; }
behind() { git -C "$1" rev-list --count main..origin/main 2>/dev/null || echo 0; }
clean() { [ -z "$(git -C "$1" status --porcelain --untracked-files=no 2>/dev/null)" ]; }
current() { git -C "$1" branch --show-current 2>/dev/null; }

# Brings local main up to origin/main when that's a pure fast-forward; prints what happened.
update_main() {
  local repo="$1" name; name=$(basename "$repo")
  local n; n=$(behind "$repo")
  [ "${n:-0}" -gt 0 ] || return 0
  if [ "$(current "$repo")" = main ]; then
    if clean "$repo" && git -C "$repo" merge -q --ff-only origin/main 2>/dev/null; then
      echo "$name: pulled $n new commit(s) into main."
    else
      echo "$name: local main is $n commit(s) behind origin/main and has local changes; pull before starting new work."
    fi
  elif git -C "$repo" merge-base --is-ancestor main origin/main 2>/dev/null \
      && git -C "$repo" update-ref refs/heads/main origin/main 2>/dev/null; then
    echo "$name: moved local main forward $n commit(s) to origin/main (you're on $(current "$repo"))."
  else
    echo "$name: local main has commits that aren't on origin/main; check it before branching from it."
  fi
}

case "$1" in
  session)
    shift; notes=""
    for repo in "$@"; do
      git -C "$repo" rev-parse --git-dir >/dev/null 2>&1 || continue
      git -C "$repo" remote get-url origin >/dev/null 2>&1 || continue
      fetch "$repo" || { notes+="$(basename "$repo"): couldn't reach origin (offline?); main may be out of date. "; continue; }
      notes+="$(update_main "$repo") "
    done
    notes=$(echo "$notes" | tr -s ' ' | sed 's/^ //; s/ $//')
    [ -z "$notes" ] && exit 0
    python3 -c 'import json,sys; print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "Main sync: " + sys.argv[1]}}))' "$notes"
    ;;
  guard)
    input=$(cat)
    field() { python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(d["tool_input"].get("command", "") if sys.argv[2] == "cmd" else d.get("cwd", ""))' "$input" "$1" 2>/dev/null; }
    cmd=$(field cmd); cwd=$(field cwd)
    # A new branch: `git switch -c X [start]`, `git checkout -b X [start]`, `git branch X [start]` (not -d/-m/--list…).
    spec=$(echo "$cmd" | grep -oE 'git( -C [^ ]+)? (switch (-c|-C|--create)|checkout -[bB]|branch) [^-][^ ;&|]*( [^ ;&|-][^ ;&|]*)?' | head -1)
    [ -z "$spec" ] && exit 0
    dir=$(echo "$spec" | grep -oE 'git -C [^ ]+' | awk '{print $3}')
    [ -z "$dir" ] && dir=$(echo "$cmd" | grep -oE '^cd [^ &;]+' | head -1 | awk '{print $2}')
    dir="${dir:-$cwd}"; dir="${dir/#\~/$HOME}"; [[ "$dir" = /* ]] || dir="$cwd/$dir"
    repo=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null) || exit 0
    git -C "$repo" remote get-url origin >/dev/null 2>&1 || exit 0
    git -C "$repo" show-ref -q --verify refs/heads/main || exit 0
    rest=$(echo "$spec" | sed -E 's/^git( -C [^ ]+)? (switch (-c|-C|--create)|checkout -[bB]|branch) //')
    branch=$(echo "$rest" | awk '{print $1}'); start=$(echo "$rest" | awk '{print $2}')
    case "$start" in origin/main) fetch "$repo"; exit 0 ;; ""|main|HEAD) ;; *) exit 0 ;; esac
    fetch "$repo" || exit 0   # offline: don't block
    from="${start:-$(current "$repo")}"; [ "$from" = HEAD ] && from=$(current "$repo")
    if [ "$from" != main ]; then
      echo "New work should start from the latest main, not $from. Use: git -C $repo switch -c $branch origin/main" >&2
      exit 2
    fi
    note=$(update_main "$repo")
    if [ "$(behind "$repo")" -gt 0 ]; then
      echo "${note:-Local main is behind origin/main.} Use: git -C $repo switch -c $branch origin/main" >&2
      exit 2
    fi
    [ -n "$note" ] && echo "$note" >&2
    exit 0
    ;;
esac
exit 0
