# Onulipi user guide

[Back to the main page](../README.md) · [বাংলায় পড়ুন](USER_GUIDE.bn.md)

The app's buttons are in Bangla. This guide shows each button's Bangla name with its meaning in English.

## Open and close the app

- **Open:** double-click **Onulipi** in the Applications folder inside your home folder. A Terminal window opens, then the app appears in Chrome.
- **Close:** close the Terminal window, or press <kbd>Control</kbd> + <kbd>C</kbd> in it.

Keep the Terminal window open while you work. The app runs inside it.

## 1. Read a book

![The home screen with six numbered parts](images/home-guide.png)

1. Click **PDF ফাইল বাছুন** (choose a PDF) or drag a file onto it **(1)**. Your original file is never changed.
2. Type the pages you want **(2)**, for example `1-20, 25`.
3. Click **পড়া শুরু** (start reading) **(3)**.

A scanned page can take 1 to 1½ minutes, so a long book takes hours. While it reads:

- Keep the charger connected.
- **Keep the lid open.** Closing it puts the Mac to sleep and reading pauses.
- Close other heavy apps, especially if your Mac has 8 GB of memory.

**To pause,** click **পড়া থামান** (stop reading). The app finishes the current page first. **To continue,** click **বাকিটা পড়ুন** (read the rest). Finished pages are kept even if the app or the Mac shuts down.

## 2. Check and correct

Click **দেখুন ও ঠিক করুন** (review and correct) on the home screen.

![The review screen with nine numbered parts](images/editing-guide.png)

The original page **(1)** is beside the text **(2)**. A red wavy line means the app is not sure about a word. Compare it with the picture.

| To… | Do this |
|---|---|
| Edit a line | Click it and type. It saves by itself. |
| Go to the next doubt | Click **পরেরটা ↓** (next) **(3)** or press <kbd>Option</kbd> + <kbd>↓</kbd> |
| Add an Arabic vowel mark | Click where it belongs, then use the keys in the panel **(4)** |
| Mark a line as correct | Click **ঠিক আছে, পরেরটা** (correct, next) **(5)** or press <kbd>Return</kbd> |
| See every doubt on the page | Look at **এই পাতার সন্দেহ** (doubts on this page) **(6)** |
| Fix a repeated mistake | Click 🔍 **(7)**. Click **আগে দেখুন** (preview) first, then **সব বদলান** (replace all) |
| Go back to what the app first read | Click **↺** |
| Hide or show the side panel | Click **▯** at the top |
| Make the page wider | Click **⛶** at the top |

`[অস্পষ্ট]` means "unclear": the app could not read that part. Type it in from the original page.

> [!IMPORTANT]
> Always compare Quran verses and hadith with the original yourself, letter by letter. The app often gets vowel marks wrong.

## 3. Make the Word file

1. Click **Word বানান** (make Word) **(8)**.
2. Check the settings:

   | Setting | Meaning |
   |---|---|
   | সেভ করা সেটিং | Saved settings |
   | পাতা চওড়া / পাতা লম্বা | Page width / page height, in inches |
   | মার্জিন | Margin, in inches |
   | বাংলা ফন্ট / বাংলা অক্ষরের মাপ | Bangla font / letter size |
   | আরবী ফন্ট / আরবী অক্ষরের মাপ | Arabic font / letter size |
   | First checkbox | Use ﷺ in place of the full Bangla phrase |
   | Second checkbox | Keep doubtful words highlighted in yellow in Word |
   | এই সেটিং নাম দিয়ে সেভ | Save these settings under a name (optional) |

3. Click **Word বানাও** (create). A long book can take a while.
4. Click **Word নামান** (download Word).
5. Open the file in Word and look through it. If the app listed any page numbers, check those pages first.

## Restart or delete a book

Both buttons are on the home screen, and both ask you to confirm.

- **রিস্টার্ট** (restart) **(5)** reads the chosen pages again from the start. **Your corrections to that book are deleted.**
- **ক্যাশ ক্লিয়ার** (clear cache) **(6)** removes the book and everything the app saved about it. **This cannot be undone, so download the Word file first.**

Your original PDF and the Word files you downloaded are not touched.

## Notifications

The Mac tells you when reading finishes or gets stuck, and when a Word file is ready. If you see nothing, open **System Settings → Notifications → Script Editor** and allow notifications.

## Claude chat (optional)

This needs [Claude Code](https://claude.com/claude-code) and your own Anthropic API key. What you send for checking leaves your Mac.

Click the yellow **Claude চ্যাট** button. It has two tabs.

**ফাইলের সমস্যা** (problems in the book)

- **সন্দেহের লাইন যাচাই** checks doubtful lines, and **এই পাতা যাচাই** checks this page. You see how many lines will be sent before they go.
- For each suggestion, choose **এটা নাও** (accept) or **বাদ দাও** (reject).
- **বইয়ের হিসাব** (book report) shows the pages read and the doubts left. It sends nothing out.
- Up to 10% of a book's lines can be sent. You can change this limit.

**অ্যাপের সমস্যা** (problems in the app)

- Describe the problem and send it. Nothing changes until you click **ঠিক আছে, বদলাও** (OK, change it). Click **থাক** to leave things as they are.
- **শেষ মেরামত ফিরিয়ে নিন** undoes the last repair.

## If something goes wrong

- **The app does not start, or says it has lost its connection:** close the Terminal window and open Onulipi again.
- **Some pages were not read:** click **বাকিটা পড়ুন** (read the rest) to try them again.
- **It still does not work:** run the installation again. Your books and corrections stay. If that doesn't help, [open an issue](https://github.com/khkarafat/Onulipi/issues).

## Known limits

- Some Bangla spelling mistakes remain, and more in Arabic vowel marks.
- Decoration, calligraphy and very small drawings in scanned books do not come through well.
- Text on two-column pages may come out in the wrong order.
- Text in old Bijoy fonts (SutonnyMJ) is read from the page image, not converted.
