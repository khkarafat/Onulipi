#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! .venv/bin/python -m app.server; then
  echo
  echo "Onulipi did not start. Close this window and try again, or run the installation again."
  echo "If you use Claude Code, open it in this folder and write: The app does not start, fix it."
  echo
  echo "অ্যাপ চালু হলো না।"
  echo "Claude Code এই ফোল্ডারে খুলে লিখুন: অ্যাপ চালু হচ্ছে না, ঠিক করো।"
  read -r -p "Press Return to close / বন্ধ করতে Return চাপুন "
fi
