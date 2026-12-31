#!/bin/bash
# Puts a copy of your books and corrections on the Desktop. Run it before deleting the folder.
cd "$(dirname "$0")" || exit 1
end() { printf '\n%s\n' "$1"; [ -t 0 ] && read -r -p "Press Return to close / বন্ধ করতে Return চাপুন " _; exit "${2:-0}"; }
[ -d data ] || end "There are no books yet. / এখনো কোনো বই নেই।"
pgrep -f 'app[.]server' >/dev/null && end "Close Onulipi first (Control + C in its window), then try again. / আগে অ্যাপ বন্ধ করুন, তারপর আবার চালান।" 1
out="$HOME/Desktop/Onulipi-backup-$(date +%Y-%m-%d-%H%M).zip"
zip -qr "$out" data -x 'data/app.url' 'data/*.log*' '*/llama.log' || end "The backup failed. / ব্যাকআপ হলো না।" 1
end "Backup saved / ব্যাকআপ হয়েছে: $out
To restore: double-click the zip and move the data folder inside it into the Onulipi folder.
ফেরাতে: zip-এ ডাবল-ক্লিক করুন, ভেতরের data ফোল্ডারটা অ্যাপের ফোল্ডারে টেনে রাখুন।"
