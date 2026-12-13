#!/usr/bin/env bash
# One-time: creates demo/ns-helper-config and demo/ns-helper in the lab GitLab from this repo.
# Usage: GITLAB_USER=<user> GITLAB_TOKEN=<token> ./scripts/seed-gitlab.sh
# After this, agent developers work in the GitLab repos; this repo stays the reference copy.
set -euo pipefail

GITLAB_HOST="${GITLAB_HOST:-40.60.0.17}"
GROUP="${GROUP:-demo}"
: "${GITLAB_USER:?set GITLAB_USER}"
: "${GITLAB_TOKEN:?set GITLAB_TOKEN}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

push() {  # <source dir> <project name> <commit message>
  local tmp
  tmp="$(mktemp -d)"
  cp -r "$1"/. "$tmp"/
  git -C "$tmp" init -q -b main
  git -C "$tmp" add -A
  git -C "$tmp" -c user.name="platform" -c user.email="platform@vks.example.com" commit -q -m "$3"
  git -C "$tmp" push -q "http://${GITLAB_USER}:${GITLAB_TOKEN}@${GITLAB_HOST}/${GROUP}/$2.git" main
  rm -rf "$tmp"
  echo "pushed ${GROUP}/$2"
}

# Config repo first: the build writes the new image tag into it.
push "$ROOT/config/ns-helper" ns-helper-config "ns-helper: initial manifests"
push "$ROOT/agents/ns-helper" ns-helper "ns-helper: initial agent"
