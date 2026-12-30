#!/bin/bash
# আপনার বই ও ঠিক করা লেখার কপি Desktop-এ রাখে। এগুলো GitHub-এ যায় না, তাই ফোল্ডার মোছার আগে এটা চালান।
cd "$(dirname "$0")" || exit 1
end() { printf '\n%s\n' "$1"; [ -t 0 ] && read -r -p "জানালা বন্ধ করতে Enter চাপুন " _; exit "${2:-0}"; }
[ -d data ] || end "এখনো কোনো বই নেই।"
pgrep -f 'app[.]server' >/dev/null && end "আগে অ্যাপ বন্ধ করুন (অ্যাপের কালো জানালায় Control + C), তারপর আবার চালান।" 1
out="$HOME/Desktop/Onulipi-backup-$(date +%Y-%m-%d-%H%M).zip"
zip -qr "$out" data -x 'data/app.url' 'data/*.log*' '*/llama.log' || end "ব্যাকআপ হলো না।" 1
end "ব্যাকআপ হয়েছে: $out
ফেরাতে: zip-এ ডাবল-ক্লিক করুন, ভেতরের data ফোল্ডারটা অ্যাপের ফোল্ডারে টেনে রাখুন।"
