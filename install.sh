#!/bin/bash
# Onulipi: download the latest version and set it up. Also used for updates.
#   curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash
# Add "-s -- --yes" after "bash" to skip the question before the large download (get the person's OK first).
set -e
main() {
  REPO=khkarafat/Onulipi
  DIR="${ONULIPI_DIR:-$HOME/Onulipi}"
  stop() { printf '\nStopped / থেমে গেল: %s\n' "$1"; exit 1; }
  [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "Onulipi needs an Apple Silicon Mac (M1 or newer). / শুধু Apple Silicon Mac-এ চলে।"
  [ -e "$DIR" ] && [ ! -f "$DIR/app/version.py" ] && stop "Another folder named $DIR already exists. / এই নামে অন্য একটি ফোল্ডার আছে।"
  pgrep -f 'app[.]server' >/dev/null && stop "Close Onulipi first (Control + C in its window), then try again. / আগে অ্যাপ বন্ধ করুন।"
  printf '\n==> Downloading Onulipi / Onulipi নামানো হচ্ছে\n'
  tmp=$(mktemp -d)
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$tmp" --strip-components=1
  mkdir -p "$DIR"
  cp -R "$tmp"/. "$DIR"/     # your books (data), models and .venv are not in the download, so they stay
  rm -rf "$tmp"
  cd "$DIR"
  chmod +x ./*.command
  if (: </dev/tty) 2>/dev/null; then bash setup.command "$@" </dev/tty; else bash setup.command "$@" </dev/null; fi
  if [ -d .git ]; then git add -A && git commit -qm "update" 2>/dev/null || true; fi
  printf '\nDone. Open Onulipi from the Applications folder in your home folder, or run: open "%s/Start.command"\nহয়ে গেছে। Home ফোল্ডারের Applications থেকে Onulipi খুলুন।\n' "$DIR"
}
main "$@"
