# For an AI assistant installing or maintaining Onulipi

Onulipi is a local web app for Apple Silicon Macs: PDF book to editable Word, Bangla + Arabic + English.
The person may not be technical: give one step at a time, in their language.
The app's interface is in Bangla; `docs/USER_GUIDE.md` explains the buttons in English.

## Install
1. Check `uname -m` is `arm64` and about 4 GB is free. Otherwise stop and say why. Windows and Intel Macs do not work.
2. Say that about 1.5 GB will be downloaded (Arabic model 1.1 GB, LibreOffice 300 MB) and get their OK.
3. If `/opt/homebrew/bin/brew` is missing, Homebrew's installer needs their Mac password, so ask them to paste this
   into Terminal themselves (it does the whole installation):
   `curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash`
   Otherwise run: `curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash -s -- --yes`
4. It is safe to run again; finished parts are skipped. It installs into `~/Onulipi` and ends with its tests.
5. Start: `open ~/Onulipi/Start.command` (or Onulipi in `~/Applications`). Chrome opens a `127.0.0.1` address.

## Maintain
- Update: close the app, run the install command again. `data/` (their books and corrections) is kept.
- Back up: `backup.command`. Uninstall: delete `~/Onulipi` and `~/Applications/Onulipi.app`, after a backup.
- Tests: `.venv/bin/python -m unittest discover -s tests -t .`
- The server listens on 127.0.0.1 only with a per-run token. Do not expose it to a network.
- Reading is local. The optional Claude chat needs the person's own `ANTHROPIC_API_KEY`; never ask them to paste
  a key into a chat, and never write it into a file in this folder.
