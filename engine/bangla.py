"""Is this a Bangla word we know? Used only to mark doubts, never to change a word.
The list is the one inside Tesseract's Bangla model (tessdata_best, Apache-2.0)."""
import functools
import re
from pathlib import Path

from .text import nfc

LIST = Path(__file__).resolve().parent / "bangla_words.txt"
WORD = re.compile(r"[\u0981-\u09E3\u09F0-\u09F1\u200c\u200d]+")
ENDINGS = sorted(map(nfc, ["টি", "টা", "টির", "টার", "টিকে", "টাকে", "টিতে", "গুলো", "গুলি", "গুলোর", "গুলোকে", "র",
                           "ের", "য়ের", "এর", "কে", "তে", "েতে", "ে", "য়", "রা", "েরা", "দের", "েদের", "ও", "ই"]),
                 key=len, reverse=True)


@functools.lru_cache(maxsize=1)
def words():
    return frozenset(LIST.read_text().split())


def known(word, depth=2):
    if word in words() or len(word) < 2:
        return True
    return depth > 0 and any(word.endswith(e) and len(word) > len(e) + 1 and known(word[:-len(e)], depth - 1)
                             for e in ENDINGS)


def doubtful(text):
    return any(not known(w) for w in WORD.findall(nfc(text)))
