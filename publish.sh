#!/usr/bin/env bash
# Refresh the feeds from ceskyflorbal.cz on this machine and push when the content changed.
# Run it from a clone of the repo (needs python3, git, and push access). Pushing to main
# triggers Deploy.yml, which publishes site/ to GitHub Pages.
# Used because ceskyflorbal.cz blocks GitHub Actions runners (docs/Sources.md, "Why not an Action").
set -euo pipefail
cd "$(dirname "$0")"
git pull --ff-only -q
python3 generate.py
git add data site
if git diff --cached --quiet; then
  echo "No change."
else
  git -c user.name="${GIT_AUTHOR_NAME:-Sloperator}" -c user.email="${GIT_AUTHOR_EMAIL:-petrsima+sloperator@mail.grokbot.com}" \
    commit -q -m "Update feeds from ceskyflorbal.cz (scheduled refresh on the owner's box)"
  git push -q origin HEAD:main
  echo "Pushed."
fi
