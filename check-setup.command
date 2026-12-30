#!/bin/bash
ok() { if out=$("$@" 2>&1); then echo "OK    $(echo "$out" | grep -m1 -iE 'version|[0-9]+\.[0-9]+')"; else echo "FAIL  $1"; fi; }
ok /opt/homebrew/bin/brew --version
ok /opt/homebrew/bin/python3.12 --version
ok /opt/homebrew/bin/tesseract --version
ok /opt/homebrew/bin/llama-server --version
ok /Applications/LibreOffice.app/Contents/MacOS/soffice --version
ok "$HOME/.local/bin/claude" --version
ok git --version
