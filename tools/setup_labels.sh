#!/usr/bin/env bash
set -euo pipefail

repo=${1:?Usage: bash tools/setup_labels.sh OWNER/REPO}
gh label create 'good first issue' --repo "$repo" --color 7057ff --description 'Scoped work for a first contribution' --force
gh label create 'help wanted' --repo "$repo" --color 008672 --description 'Contributions welcome' --force
gh label create hardware --repo "$repo" --color 006b75 --description 'Hardware support or validation' --force
gh label create science --repo "$repo" --color 5319e7 --description 'Scientific measurement and analysis' --force
gh label create docs --repo "$repo" --color 0075ca --description 'Documentation' --force
