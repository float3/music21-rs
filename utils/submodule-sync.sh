#!/usr/bin/env bash
# Fast-forwards the music21 and hexatone submodules to the heads of the
# branches they track, and opens one pull request per changed submodule.
# Run by .github/workflows/submodule-sync.yml on a schedule, and locally
# with DRY_RUN=1 to only report what would change.
set -euo pipefail

DRY_RUN="${DRY_RUN:-0}"
BASE_BRANCH="${BASE_BRANCH:-origin/master}"

# A submodule path paired with the branch its .gitmodules entry tracks.
submodules=("music21" "hexatone")

changed=0

for path in "${submodules[@]}"; do
    branch="$(git config -f .gitmodules "submodule.${path}.branch")"
    old_sha="$(git submodule status "${path}" | awk '{print $1}' | tr -d '+-')"
    new_sha="$(git -C "${path}" rev-parse "origin/${branch}")"

    if [ "${old_sha}" = "${new_sha}" ]; then
        echo "::notice title=${path}::${path} is already at ${branch}'s head (${new_sha:0:10})"
        continue
    fi

    if ! git -C "${path}" merge-base --is-ancestor "${old_sha}" "${new_sha}"; then
        echo "::warning title=${path}::${branch} is not a fast-forward of the pinned ${old_sha:0:10}; leaving ${path} alone"
        continue
    fi

    range="${old_sha:0:10}..${new_sha:0:10}"
    log="$(git -C "${path}" log --format='- %s (%h)' "${old_sha}..${new_sha}" | head -20)"
    changed=1

    if [ "${DRY_RUN}" = "1" ]; then
        echo "would open a PR fast-forwarding ${path}: ${range}"
        echo "${log}"
        continue
    fi

    branch_name="vibe/submodule-sync/${path}"
    git checkout -B "${branch_name}" "${BASE_BRANCH}"
    git -C "${path}" checkout --detach "${new_sha}"
    git add "${path}"

    if git diff --cached --quiet; then
        echo "::notice title=${path}::nothing to commit for ${path}"
        continue
    fi

    git commit -m "Fast-forward the ${path} submodule to ${branch}@${new_sha:0:10}"
    git push -f origin "${branch_name}"

    existing_pr="$(gh pr list --head "${branch_name}" --state open --json number --jq 'length')"
    if [ "${existing_pr}" = "0" ]; then
        gh pr create \
            --title "Fast-forward the ${path} submodule" \
            --body "## Summary

- Fast-forwards the \`${path}\` submodule to the head of \`${branch}\`: \`${old_sha:0:10}\` → \`${new_sha:0:10}\`

\`\`\`
${log}
\`\`\`

- Opened by the weekly submodule-sync workflow" \
            --base master \
            --head "${branch_name}"
    else
        echo "::notice title=${path}::updated the existing ${path} sync PR"
    fi
done

if [ "${changed}" = "0" ]; then
    echo "every submodule is up to date"
fi
