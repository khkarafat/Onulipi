#!/bin/bash
# Downloads the latest version. Your books and corrections stay as they are.
cd "$(dirname "$0")" || exit 1
ONULIPI_DIR="$PWD" bash -c "$(curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh)" install
read -r -p "Press Return to close / বন্ধ করতে Return চাপুন "
