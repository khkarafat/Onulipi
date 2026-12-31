<p align="center"><img src="docs/images/thumbnail.png" alt="Onulipi turns Bangla, Arabic and English PDF books into editable Word files" width="100%"></p>

# Onulipi

**Turn a PDF book into a Word file you can edit.** Onulipi reads Bangla, Arabic (including vowel marks) and English, even when all three are on the same page. It works on scanned books too.

The reading happens on your own Mac. Your book is not uploaded anywhere.

[**Download for Mac**](https://github.com/khkarafat/Onulipi/releases/latest/download/Onulipi.dmg) · [User guide](docs/USER_GUIDE.md) · [Changelog](docs/CHANGELOG.md) · [বাংলায় পড়ুন](#বাংলায়-সংক্ষেপে)

## How it works

![Three steps: add your PDF, check and correct the text, get your Word file](docs/images/how-it-works.png)

1. **Add your PDF.** Drag the file into the app and choose which pages to read.
2. **Check and correct.** The original page and the text appear side by side. Words the app is unsure about are marked in red.
3. **Get your Word file.** Choose the page size and fonts, then download it.

## What you need

| | |
|---|---|
| **Computer** | A Mac with Apple Silicon (M1 or newer). Windows and Intel Macs are not supported. |
| **Browser** | Google Chrome |
| **Free space** | About 4 GB |
| **Internet** | Needed for installing (about 1.5 GB). Not needed for reading books. |

To check your Mac, open the Apple menu and choose **About This Mac**. The chip should be an Apple M1 or newer.

> [!NOTE]
> The app's buttons and menus are in Bangla. If you don't read Bangla, the numbered pictures below and the [user guide](docs/USER_GUIDE.md) explain every main button in English.

## Install

Choose **one** of these three ways. They all install the same app.

### Option 1: Download the installer

1. [Download **Onulipi.dmg**](https://github.com/khkarafat/Onulipi/releases/latest/download/Onulipi.dmg) and open it.
2. Double-click **Install Onulipi**.
3. The first time, your Mac will block it, because the app is not registered with Apple. Open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**. Then double-click **Install Onulipi** again.

### Option 2: Paste one line

Press <kbd>Command</kbd> + <kbd>Space</kbd>, type `Terminal` and press <kbd>Return</kbd>. Paste this line and press <kbd>Return</kbd>:

```bash
curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash
```

### Option 3: Ask an AI assistant

If you use Claude Code, or another AI assistant that can run commands on your Mac, tell it:

> Install https://github.com/khkarafat/Onulipi on my Mac and start it.

### What happens during installation

- A Terminal window shows the progress. Leave it open until it says **Done**.
- If your Mac doesn't have [Homebrew](https://brew.sh) (a common tool for installing software), it is installed first and asks for your Mac password. Nothing appears while you type the password. That is normal.
- You are asked before the largest download, the 1.1 GB Arabic model. Type `y` and press <kbd>Return</kbd>.
- If it stops halfway, run it again. Finished parts are skipped.

When it is done, open **Onulipi** from the **Applications** folder inside your home folder (in Finder: **Go → Home → Applications**). The app opens in Chrome.

## A look inside

### Home: add a book and start reading

![The home screen with six numbered parts](docs/images/home-guide.png)

| | Button | What it does |
|---|---|---|
| **1** | PDF ফাইল বাছুন | Choose a PDF, or drag one here |
| **2** | কোন পাতা | Pages to read, for example `1-20, 25` |
| **3** | পড়া শুরু / বাকিটা পড়ুন | Start reading / read the remaining pages |
| **4** | দেখুন ও ঠিক করুন | Open the book to check and correct it |
| **5** | রিস্টার্ট | Read the book again from the start. **This removes your corrections.** |
| **6** | ক্যাশ ক্লিয়ার | Delete this book from the app. **Download your Word file first.** |

### Review: compare and correct

![The review screen with nine numbered parts](docs/images/editing-guide.png)

| | Part | What it does |
|---|---|---|
| **1** | Original page | The page from your PDF |
| **2** | Text | What the app read. Click any line to edit it; changes save by themselves. |
| **3** | সন্দেহ / পরেরটা ↓ | How many doubtful places there are / go to the next one |
| **4** | Close-up and Arabic keys | The selected line, enlarged, with keys for vowel marks |
| **5** | ঠিক আছে, পরেরটা | "This is correct, next" |
| **6** | এই পাতার সন্দেহ | All doubtful lines on this page |
| **7** | 🔍 | Find and replace in the whole book |
| **8** | Word বানান | Make the Word file |
| **9** | Claude চ্যাট | Optional AI help ([see below](#optional-help-from-claude)) |

<details>
<summary><b>More pictures</b>: find and replace, Word settings, Claude chat</summary>

**Find and replace.** Preview every match before changing anything.
![Find and replace window](docs/images/find.png)

**Word settings.** Page size, margin, fonts and letter sizes.
![Word settings window](docs/images/word.png)

**Claude chat.** Optional.
![Claude chat panel](docs/images/chat.png)

</details>

<sub>The book in these pictures is a sample made for this project.</sub>

## What it can do

- **Read three languages together**, including Arabic with its vowel marks (harakat)
- **Keep the page's structure:** tables, headings, footnotes and simple diagrams stay editable in Word
- **Show its doubts.** Uncertain words are marked. Text it cannot read becomes `[অস্পষ্ট]` ("unclear") instead of a guess
- **Match page for page.** Each PDF page starts on a new Word page
- **Continue after a stop.** Every finished page is saved, even if the Mac shuts down

## What to expect

Onulipi saves you a lot of typing, but **it does make mistakes, so always check the result**.

- **Arabic vowel marks** are the weakest part. Compare Quran verses and hadith with the original, letter by letter.
- **Speed:** a scanned page can take 1 to 1½ minutes, so a long book takes hours. Keep the Mac plugged in and the lid open.
- **Not handled well:** pages with several columns, decorative borders and calligraphy.
- **Old Bijoy fonts** (such as SutonnyMJ) are read from the page image, not converted directly.

## Privacy

- Reading, correcting and making the Word file all happen on your Mac.
- Your original PDF is never changed.
- Only the optional Claude chat sends anything out: the lines or page you choose to check or, when you ask it to repair the app, your description of the problem with the app's code and error messages.

## Optional: help from Claude

Claude can check doubtful lines and help repair the app. You decide whether to accept each suggestion.

You need [Claude Code](https://claude.com/claude-code) and **your own Anthropic API key**, set as `ANTHROPIC_API_KEY`. Anthropic charges your account for what you use. Everything else in Onulipi works without it.

## Update, back up or remove

The app lives in the `Onulipi` folder inside your home folder. Close the app before you start.

| To… | Do this |
|---|---|
| **Update** | Double-click `update.command`. Your books and corrections stay. |
| **Back up** | Double-click `backup.command`. A zip file appears on your Desktop. |
| **Remove** | Back up first. Then delete the `Onulipi` folder and the `Onulipi` app in your home folder's Applications. |

## If something goes wrong

| Problem | Try this |
|---|---|
| The Mac blocks the installer | **System Settings → Privacy & Security → Open Anyway** |
| Installation stopped | Run it again; it skips finished parts |
| The app says it has lost its connection | Open Onulipi again |
| Some pages were not read | Click **বাকিটা পড়ুন** (read the rest) |

Still stuck? [Open an issue](https://github.com/khkarafat/Onulipi/issues) in English or Bangla. Describe what you did and what you saw.

<details>
<summary><b>For developers</b></summary>

| Part | Built with |
|---|---|
| App | Python, FastAPI and SQLite, with a plain JavaScript interface on `127.0.0.1` |
| Bangla and English | Tesseract with `tessdata_best` |
| Arabic | Nuqta-Arabic-OCR 0.8B, run by llama.cpp |
| Word files | python-docx; page checks with LibreOffice |

`engine/` reads pages and writes Word files, `app/` is the server and interface, and `tests/` holds the tests:

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

AI assistants should start with [AGENTS.md](AGENTS.md).

</details>

## License

**Copyright © 2026 Khaled Hasan Khan Arafat.** Free to use, copy and change under the [GNU AGPL-3.0](LICENSE). Fonts, models and tools made by others are listed in [NOTICE](NOTICE.md).

The books you convert belong to their owners. Please don't publish or share them without permission.

---

## বাংলায় সংক্ষেপে

**Onulipi (অনুলিপি) PDF বইকে এমন Word ফাইলে রূপ দেয়, যা সম্পাদনা করা যায়।** বাংলা, আরবী (হরকতসহ) ও ইংরেজি পড়তে পারে, স্ক্যান করা বইও। পড়ার কাজ আপনার Mac-এই হয়, বই কোথাও আপলোড হয় না।

**যা লাগবে:** Apple Silicon Mac (M1 বা নতুন), Google Chrome, প্রায় ৪ GB খালি জায়গা। Windows ও Intel Mac-এ চলে না।

**বসানো:**
1. [**Onulipi.dmg নামান**](https://github.com/khkarafat/Onulipi/releases/latest/download/Onulipi.dmg), খুলে **Install Onulipi**-তে ডাবল-ক্লিক করুন।
2. Mac আটকালে **System Settings → Privacy & Security → Open Anyway** চাপুন, তারপর আবার ডাবল-ক্লিক করুন।
3. Terminal জানালায় যা জিজ্ঞেস করে উত্তর দিন। প্রায় ১.৫ GB নামবে। মাঝপথে থামলে আবার চালান।
4. শেষ হলে Home ফোল্ডারের **Applications** থেকে **Onulipi** খুলুন।

**ব্যবহার:**
1. PDF দিন, কোন পাতা পড়বেন লিখে **পড়া শুরু** চাপুন।
2. **দেখুন ও ঠিক করুন** চেপে মূল পাতার সাথে মিলিয়ে নিন। সন্দেহের শব্দে লাল দাগ থাকে।
3. **Word বানান** চেপে ফাইল নামিয়ে নিন।

**মনে রাখুন:** যন্ত্র ভুল করে, বিশেষ করে হরকতে। আয়াত ও হাদিস অক্ষরে অক্ষরে মিলিয়ে নিন। স্ক্যান করা প্রতি পাতায় এক-দেড় মিনিট লাগতে পারে।

**Claude চ্যাট** ঐচ্ছিক; এতে নিজের Anthropic API key লাগে, আর যাচাইয়ে পাঠানো লেখা Mac থেকে বাইরে যায়। এটা ছাড়া বাকি সব চলে।

বিস্তারিত: [বাংলা ব্যবহারবিধি](docs/USER_GUIDE.bn.md) · [ভার্সনের তালিকা](docs/CHANGELOG.bn.md)
