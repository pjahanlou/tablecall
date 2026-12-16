#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cd web
npm exec -- tsc --noEmit
npm exec -- vite build --mode guide --base=/tablecall/ --outDir guide
cd ..
python -m ops.guide
touch web/guide/.nojekyll
