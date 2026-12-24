#!/bin/bash
# Sarsıntı bulanıklığı gidermeyi kurar (yalnızca macOS 15+). NAFNet modelini (136 MB, MIT) indirir,
# doğrular ve küçük Swift programını derler. Yer: ~/.local/nafnet
set -e
cd "$(dirname "$0")"
[ "$(uname)" = Darwin ] || { echo "Bu özellik yalnızca Mac'te çalışır."; exit 1; }
xcrun --find swiftc >/dev/null 2>&1 || { echo "Önce Apple geliştirici araçlarını kur: xcode-select --install"; exit 1; }
HEDEF="${KURGU_NAFNET:-$HOME/.local/nafnet}"
KAYNAK="https://huggingface.co/singletonstudio/NAFNet-REDS-CoreML/resolve/eb4d06cc78ec2b4aee0bb5901ed8aaaa5157c100/NAFNet_REDS.mlpackage"
G=$(mktemp -d); trap 'rm -rf "$G"' EXIT
al() {
  mkdir -p "$G/NAFNet_REDS.mlpackage/$(dirname "$1")"
  curl -fL --progress-bar -o "$G/NAFNet_REDS.mlpackage/$1" "$KAYNAK/$1"
  echo "$2  $G/NAFNet_REDS.mlpackage/$1" | shasum -a 256 -c - >/dev/null || { echo "İndirilen dosya doğrulanamadı: $1"; exit 1; }
}
echo "Model indiriliyor (136 MB)…"
al Manifest.json 685f5f58243f8977419b7f091cceba05f7e3ad7df177ab9ba89ecb40add63ad5
al Data/com.apple.CoreML/model.mlmodel c23876489e18475c1950e4288340f3b927119592bdf9d92499517902dceaf4c2
al Data/com.apple.CoreML/weights/weight.bin 594d5eb689ee6cf0688d755fbe44f50c10b1aba91adf3a14c45e752cf8b5fc30
echo "Program derleniyor…"
mkdir -p "$HEDEF"
xcrun swiftc -O araclar/netlestir.swift -o "$HEDEF/netlestir"
"$HEDEF/netlestir" --derle "$G/NAFNet_REDS.mlpackage"
echo "Kuruldu: $HEDEF. Siteyi yeniden başlat."
