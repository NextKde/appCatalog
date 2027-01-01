#!/usr/bin/env bash
# Fail closed if another invocation already began signing. Retain its artifact for review.
set -euo pipefail
test "$GITHUB_REPOSITORY" = NextKde/appCatalog
test "$GITHUB_EVENT_NAME" = workflow_dispatch
test "$GITHUB_REF" = refs/heads/main
test "$GITHUB_RUN_ATTEMPT" = 1
test "$(git ls-remote --refs origin refs/heads/main | cut -f1)" = "$GITHUB_SHA"
refs=$(git ls-remote --refs https://github.com/NextKde/NkMusic.git refs/heads/main refs/tags/v0.3.3)
test "$refs" = $'39dcd78f155dceba5ad09d1385abfd1a78bad9e7\trefs/heads/main'
api="repos/$GITHUB_REPOSITORY/actions"
runs=$(gh api --paginate "$api/workflows/sign-kmusic-033.yml/runs?per_page=100" --jq '.workflow_runs[].id')
grep -Fxq "$GITHUB_RUN_ID" <<< "$runs"
for id in $runs; do
    [[ "$id" =~ ^[0-9]+$ ]]
    [[ "$id" != "$GITHUB_RUN_ID" ]] || continue
    prior=$(gh api --paginate "$api/runs/$id/jobs?filter=all&per_page=100" --jq '
      .jobs[] | select(.name == "publisher") | .steps[]? |
      select(.name == "Sign two exact commits and the final combined manifest offline" and .conclusion != "skipped") |
      .name')
    if [[ -n "$prior" ]]; then
        echo "Refusing another signature. Review previous run $id."
        exit 1
    fi
done
