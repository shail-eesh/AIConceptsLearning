#!/bin/sh
# Download any narration clips in the manifest that aren't on disk yet.
ep="$1"; cd "$(dirname "$0")/.."
while IFS="$(printf '\t')" read -r id hid url; do
  out="public/$ep/audio/$id.mp3"
  [ -s "$out" ] || curl -sS --fail -o "$out" "$url" || echo "FAILED $id"
done < "episodes/$ep/audio-manifest.tsv"
ls "public/$ep/audio" | wc -l
