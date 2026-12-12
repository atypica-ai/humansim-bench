#!/usr/bin/env bash
# Download the Twin-2K-500 files the purchase tasks are built from, into a data directory
# outside git, and check every file's sha256. files.tsv pins each file to dataset revision
# f883165 (tab-separated: sha256, URL, local path).
#   extras/twin2k-purchase/fetch.sh .cache/twin-2k-500
set -euo pipefail
DATA=${1:?usage: fetch.sh <data-dir>}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$DATA"
cd "$DATA"
while IFS=$'\t' read -r want url path; do
  [ -n "$want" ] || continue
  if [ -s "$path" ] && [ "$(shasum -a 256 "$path" | cut -d' ' -f1)" = "$want" ]; then continue; fi
  mkdir -p "$(dirname "$path")"
  curl -fsSL "$url" -o "$path"
  if [ "$(shasum -a 256 "$path" | cut -d' ' -f1)" != "$want" ]; then
    rm -f "$path"; echo "checksum mismatch: $path" >&2; exit 1
  fi
done < "$HERE/files.tsv"
echo "done: $DATA"
