#!/bin/bash
# Onulipi: download the latest version and set it up. Also used for updates.
#   curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash
# Add "-s -- --yes" after "bash" to skip the question before the large download (get the person's OK first).
set -e
main() {
  REPO=khkarafat/Onulipi
  DIR="${ONULIPI_DIR:-$HOME/Onulipi}"
  stop() { printf '\nথেমে গেল (stopped): %s\n' "$1"; exit 1; }
  [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "শুধু Apple Silicon Mac (M1 বা নতুন)। Apple Silicon Macs only."
  [ -e "$DIR" ] && [ ! -f "$DIR/app/version.py" ] && stop "$DIR নামে অন্য একটি ফোল্ডার আছে।"
  pgrep -f 'app[.]server' >/dev/null && stop "আগে অ্যাপ বন্ধ করুন (Control + C)। Close the app first."
  printf '\n==> Onulipi নামানো হচ্ছে\n'
  tmp=$(mktemp -d)
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$tmp" --strip-components=1
  mkdir -p "$DIR"
  cp -R "$tmp"/. "$DIR"/     # your books (data), models and .venv are not in the download, so they stay
  rm -rf "$tmp"
  cd "$DIR"
  chmod +x ./*.command
  if (: </dev/tty) 2>/dev/null; then bash setup.command "$@" </dev/tty; else bash setup.command "$@" </dev/null; fi
  if [ -d .git ]; then git add -A && git commit -qm "update" 2>/dev/null || true; fi
  printf '\nহয়ে গেছে (done). Applications ফোল্ডার থেকে Onulipi খুলুন, বা: open "%s/Start.command"\n' "$DIR"
}
main "$@"
