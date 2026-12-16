#!/bin/sh
# Publish only the tested public guide. Never stage the server's state volume.
set -eu
cd "$(dirname "$0")/.."
test -e web/guide/.nojekyll
test -s web/guide/directory.json
test -s web/guide/index.html
repo=$(git rev-parse --absolute-git-dir)
temp=$(mktemp -d)
export GIT_INDEX_FILE="$temp/index"
export GIT_DIR="$repo"
export GIT_WORK_TREE="$PWD/web/guide"
cd "$GIT_WORK_TREE"
git read-tree --empty
git add -- .nojekyll index.html assets art directory.json phone.svg licenses guide-sw.js manifest.webmanifest brand
tree=$(git write-tree)
prior=$(git ls-remote origin refs/heads/gh-pages | cut -f1)
if [ -n "$prior" ]; then
  git fetch origin refs/heads/gh-pages
  set -- -p "$prior"
else
  set --
fi
commit=$(git -c user.name=Codex -c user.email=codex@localhost commit-tree "$tree" "$@" -m 'Publish the device-only Tablecall project guide')
git push origin "$commit:refs/heads/gh-pages"
