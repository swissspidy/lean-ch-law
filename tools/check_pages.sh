#!/usr/bin/env bash
# Check that a GitHub Pages deployment serves every file of docs/ in full.
#
# GitHub Pages once served 0-byte copies of the stylesheet and data files to
# browsers that ask for gzip, while plain requests got the full file: the
# explorer lost its styles and the Cantonal tab stayed empty. This fetches each
# file the way a browser does (gzip, with a query string that skips the CDN
# cache) and compares its size with the copy in the repository.
#
# Usage: tools/check_pages.sh <site-url> [docs-dir] [attempts] [delay-seconds]
set -uo pipefail

base="${1:?usage: check_pages.sh <site-url> [docs-dir] [attempts] [delay]}"
base="${base%/}"
docs="${2:-docs}"
attempts="${3:-6}"
delay="${4:-20}"

for i in $(seq 1 "$attempts"); do
  bad=0
  while IFS= read -r -d '' file; do
    rel="${file#"$docs"/}"
    want=$(wc -c < "$file")
    got=$(curl -sS --compressed -H 'Accept-Encoding: gzip' \
      "$base/$rel?check=$(date +%s%N)" | wc -c)
    if [ "$got" -ne "$want" ]; then
      echo "attempt $i: $rel served $got bytes, expected $want"
      bad=1
    fi
  done < <(find "$docs" -type f -print0)
  if [ "$bad" -eq 0 ]; then
    echo "All files of $docs are served in full at $base."
    exit 0
  fi
  [ "$i" -lt "$attempts" ] && sleep "$delay"
done
echo "::error::GitHub Pages serves incomplete files. Re-run this workflow to redeploy."
exit 1
