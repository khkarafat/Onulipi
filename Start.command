#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! .venv/bin/python -m app.server; then
  echo
  echo "অ্যাপ চালু হলো না।"
  echo "Claude Code এই ফোল্ডারে খুলে লিখুন: অ্যাপ চালু হচ্ছে না, ঠিক করো।"
  read -r -p "জানালা বন্ধ করতে Enter চাপুন "
fi
