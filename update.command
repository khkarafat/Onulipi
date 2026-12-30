#!/bin/bash
# সর্বশেষ ভার্সন নামায়। আপনার বই ও সংশোধন যেমন আছে তেমনই থাকে।
cd "$(dirname "$0")" || exit 1
ONULIPI_DIR="$PWD" bash -c "$(curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh)" install
read -r -p "জানালা বন্ধ করতে Enter চাপুন "
