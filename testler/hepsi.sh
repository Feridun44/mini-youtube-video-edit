#!/bin/sh
# Bütün testleri sınıf sınıf aynı anda çalıştırır: sh testler/hepsi.sh
cd "$(dirname "$0")/.." || exit 1
g=$(mktemp -d); trap 'rm -rf "$g"' EXIT
for t in test_sunucu test_video.HesapTesti test_video.MotorTesti test_video.SarsintiTesti test_video.KesTesti test_video.LinkTesti test_video.SecenekTesti; do
  (PYTHONPATH=testler python3 -m unittest "$t" >"$g/$t" 2>&1 || touch "$g/hata") &
done
wait
for t in "$g"/test_*; do echo "$(basename "$t"): $(tail -1 "$t") ($(grep '^Ran' "$t"))"; grep -q '^OK' "$t" || cat "$t"; done
[ ! -e "$g/hata" ]
