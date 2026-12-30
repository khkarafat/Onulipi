#!/bin/bash
# Onulipi: নতুন Mac-এ সবকিছু বসানো। বারবার চালালেও ক্ষতি নেই; যা আছে তা আবার নামে না।
# "--yes" দিলে বড় ডাউনলোডের আগে আর জিজ্ঞেস করে না (আগে মানুষটির অনুমতি নিতে হবে)।
cd "$(dirname "$0")" || exit 1
YES=""; [ "$1" = "--yes" ] && YES=1
say()  { printf '\n==> %s\n' "$1"; }
stop() { printf '\nথেমে গেল: %s\n' "$1"; [ -t 0 ] && read -r -p "জানালা বন্ধ করতে Enter চাপুন " _; exit 1; }

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || stop "এই অ্যাপ শুধু Apple Silicon (M1 বা নতুন) Mac-এ চলে।"

BREW=/opt/homebrew/bin/brew
if [ ! -x "$BREW" ]; then
  say "Homebrew বসানো হচ্ছে (Mac-এর পাসওয়ার্ড চাইবে)"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || stop "Homebrew বসেনি।"
fi

for pkg in python@3.12 tesseract llama.cpp; do
  "$BREW" list --versions "$pkg" >/dev/null 2>&1 || { say "$pkg বসানো হচ্ছে"; "$BREW" install "$pkg" || stop "$pkg বসেনি।"; }
done

SOFFICE=/Applications/LibreOffice.app/Contents/MacOS/soffice
if [ ! -x "$SOFFICE" ]; then
  say "LibreOffice বসানো হচ্ছে (প্রায় ৩০০ MB, Word-এর পাতা যাচাইয়ের জন্য)"
  "$BREW" install --cask libreoffice || echo "LibreOffice নিজে থেকে বসেনি। https://www.libreoffice.org/download থেকে বসিয়ে আবার setup.command চালান।"
fi

say "Python-এর অংশগুলো বসানো হচ্ছে"
[ -x .venv/bin/python ] || /opt/homebrew/bin/python3.12 -m venv .venv || stop "Python পরিবেশ তৈরি হয়নি।"
.venv/bin/python -m pip install -q -r requirements.txt || stop "Python-এর অংশ নামেনি। ইন্টারনেট দেখে আবার চালান।"

say "ফন্ট"
mkdir -p "$HOME/Library/Fonts"
for f in fonts/*.ttf; do [ -e "$HOME/Library/Fonts/$(basename "$f")" ] || cp "$f" "$HOME/Library/Fonts/"; done

# fetch FILE URL SHA256
fetch() {
  local file="$1" url="$2" sum="$3"
  [ -f "$file" ] && [ "$(shasum -a 256 "$file" | cut -d' ' -f1)" = "$sum" ] && return 0
  mkdir -p "$(dirname "$file")"
  curl -fL --retry 3 -C - -o "$file.part" "$url" || stop "নামানো যায়নি: $file। আবার চালালে যেখানে থেমেছে সেখান থেকে নামবে।"
  if [ "$(shasum -a 256 "$file.part" | cut -d' ' -f1)" != "$sum" ]; then
    # tessdata changes rarely; a changed Arabic model must never be used unchecked
    case "$file" in
      *.gguf) rm -f "$file.part"; stop "$file যাচাইয়ে মেলেনি। আবার চালান; বারবার হলে Claude-কে দেখান।";;
      *) echo "খেয়াল করুন: $file আগের পরীক্ষিত সংস্করণ থেকে আলাদা।";;
    esac
  fi
  mv "$file.part" "$file"
}

say "বাংলা ও ইংরেজি পড়ার ফাইল (২৭ MB)"
T=https://github.com/tesseract-ocr/tessdata_best/raw/main
fetch models/tessdata/ben.traineddata "$T/ben.traineddata" 1cd0129288d1f74f6661c35e638e487bd146a66bb732ecd9e011e48dcb0df623
fetch models/tessdata/eng.traineddata "$T/eng.traineddata" 8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba

H=https://huggingface.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF/resolve/main
if [ ! -f models/nuqta-ocr-0.8b-Q8_0.gguf ] || [ ! -f models/nuqta-ocr-0.8b-mmproj-f16.gguf ]; then
  say "আরবী পড়ার মডেল: প্রায় ১.১ GB নামবে"
  if [ -z "$YES" ]; then
    read -r -p "নামাব? (হ্যাঁ হলে y লিখে Enter) " answer
    [ "$answer" = "y" ] || [ "$answer" = "Y" ] || stop "মডেল ছাড়া আরবী পড়া যাবে না। পরে আবার চালাতে পারেন।"
  fi
fi
fetch models/nuqta-ocr-0.8b-Q8_0.gguf "$H/nuqta-ocr-0.8b-Q8_0.gguf" 9e668a31aaaa0262134737262298d53f8240f390004f5ff72270334acc90532c
fetch models/nuqta-ocr-0.8b-mmproj-f16.gguf "$H/nuqta-ocr-0.8b-mmproj-f16.gguf" ca24aaf3a572147676411ba661f754eeadb66aa1daf8d133dc001e556370ed41

# a guard that stops private files from ever reaching GitHub (only in the owner's copy)
[ -d .githooks ] && [ -d .git ] && git config core.hooksPath .githooks
# the app's own repair tool needs a history it can undo
if [ ! -d .git ] && command -v git >/dev/null; then
  git init -q && git config user.name Onulipi && git config user.email onulipi@localhost && git add -A && git commit -qm "install"
fi

say "পরীক্ষা"
.venv/bin/python -m unittest discover -s tests -t . >/tmp/onulipi-test.log 2>&1 || { tail -20 /tmp/onulipi-test.log; stop "পরীক্ষা ফেল করেছে।"; }

# an icon in the Applications folder that starts the app
mkdir -p "$HOME/Applications"
if osacompile -o "$HOME/Applications/Onulipi.app" -e "do shell script \"open \" & quoted form of \"$PWD/Start.command\"" 2>/dev/null; then
  cp branding/onulipi.icns "$HOME/Applications/Onulipi.app/Contents/Resources/applet.icns"
  rm -f "$HOME/Applications/Onulipi.app/Contents/Resources/Assets.car"
  codesign --force --deep -s - "$HOME/Applications/Onulipi.app" 2>/dev/null
  touch "$HOME/Applications/Onulipi.app"
fi

say "সব তৈরি। অ্যাপ চালাতে Start.command-এ ডাবল-ক্লিক করুন।"
[ -x "$HOME/.local/bin/claude" ] || command -v claude >/dev/null || echo "(Claude চ্যাট চাইলে আলাদা করে Claude Code বসিয়ে লগইন করুন: https://claude.com/claude-code । বাকি সব এটা ছাড়াই চলে।)"
