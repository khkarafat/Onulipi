<p align="center"><img src="docs/images/thumbnail.png" alt="Onulipi: বাংলা, আরবী ও ইংরেজি PDF থেকে সম্পাদনা করা যায় এমন Word" width="100%"></p>

# Onulipi (অনুলিপি)

**বাংলা, আরবী (হরকতসহ) ও ইংরেজি বইয়ের PDF থেকে সম্পাদনা করা যায় এমন Word ফাইল।** পড়ার কাজ পুরোটা আপনার Mac-এ হয়, ইন্টারনেট লাগে না।

*Turn Bangla, Arabic and English PDF books into editable Word files. Reading (OCR) runs entirely on your Mac. The app's interface is in Bangla.*

**দরকার:** Apple Silicon Mac (M1 বা নতুন), Google Chrome, প্রায় ৪ GB খালি জায়গা। Windows ও Intel Mac-এ চলে না।

## বসানো (তিনটি পথ)

### ১. AI-কে বলুন (সবচেয়ে সহজ)
Claude Code বা টার্মিনাল চালাতে পারে এমন যেকোনো AI-কে লিখুন:

> https://github.com/khkarafat/Onulipi এটা আমার Mac-এ ইনস্টল করে চালু করে দাও।

### ২. এক লাইনের কমান্ড
**Terminal** খুলে (Command + Space, তারপর "Terminal") এই লাইনটি বসিয়ে Enter চাপুন:

```
curl -fsSL https://raw.githubusercontent.com/khkarafat/Onulipi/main/install.sh | bash
```

### ৩. DMG ফাইল
1. [**Onulipi.dmg নামান**](https://github.com/khkarafat/Onulipi/releases/latest/download/Onulipi.dmg)
2. ফাইলটি খুলে **Install Onulipi**-তে ডাবল-ক্লিক করুন।
3. প্রথমবার Mac আটকাবে, কারণ অ্যাপটি Apple-এ নিবন্ধিত নয়। **System Settings → Privacy & Security** খুলে নিচে **Open Anyway** চাপুন, তারপর আবার ডাবল-ক্লিক করুন।

যে পথেই যান, বাকি সব নিজে থেকে নামে (প্রায় ১.৫ GB)। বড় ডাউনলোডের আগে জিজ্ঞেস করবে। Homebrew না থাকলে Mac-এর পাসওয়ার্ড চাইবে। মাঝপথে থামলে আবার চালান।

শেষ হলে **Applications** (আপনার Home ফোল্ডারের) থেকে **Onulipi** খুলুন।

## অ্যাপটি দেখতে কেমন
![তিন ধাপে কাজ](docs/images/how-it-works.png)

**পাশাপাশি সংশোধন:** বাঁয়ে মূল পাতা, মাঝে পড়া লেখা, ডানে সম্পাদনা ও সন্দেহের তালিকা।
![সংশোধন](docs/images/editing.png)

| প্রথম পাতা | খুঁজে বদলান |
|---|---|
| ![](docs/images/home.png) | ![](docs/images/find.png) |
| **Word বানানো** | **Claude চ্যাট** |
| ![](docs/images/word.png) | ![](docs/images/chat.png) |

<sub>ছবির লেখাগুলো এই প্রকল্পের জন্য বানানো নমুনা।</sub>

## কী করতে পারে
- বাংলা ও ইংরেজি পড়ে Tesseract, আরবী পড়ে Nuqta মডেল, সব নিজের Mac-এ
- টেবিল ও সমতল নকশা ধরে রাখে
- সন্দেহের শব্দে দাগ দেয়; পড়া না গেলে `[অস্পষ্ট]` লেখে, আন্দাজে বসায় না
- পুরো বইতে খুঁজে বদলান, হরকতের বোতাম, নিজে থেকে সেভ
- PDF-এর পাতা অনুযায়ী Word; পাতার মাপ ও ফন্ট বদলানো যায়

## সীমা
নিখুঁত পড়ে না, বিশেষ করে হরকতে, তাই মিলিয়ে ঠিক করতে হয়। একাধিক কলাম, অলংকরণ ও ক্যালিগ্রাফি ধরে না। প্রতি পাতায় এক-দেড় মিনিট লাগতে পারে।

## Claude চ্যাট (ঐচ্ছিক)
সন্দেহের লাইন যাচাই ও অ্যাপ মেরামতের জন্য। লাগবে [Claude Code](https://claude.com/claude-code) আর **আপনার নিজের Anthropic API key** (`ANTHROPIC_API_KEY`); খরচ আপনার অ্যাকাউন্টে। যা পাঠানো হয় তা আপনার Mac থেকে বাইরে যায়। এটা ছাড়া বাকি সব চলে।

## আপডেট, ব্যাকআপ, মোছা
অ্যাপের ফোল্ডার `~/Onulipi`:
- **আপডেট:** অ্যাপ বন্ধ করে `update.command`
- **বই ও সংশোধনের কপি:** `backup.command`
- **মোছা:** আগে ব্যাকআপ, তারপর `~/Onulipi` ফোল্ডার ও `~/Applications/Onulipi.app`

ব্যবহার করার নিয়ম: [ব্যবহারবিধি](ব্যবহারবিধি.md) · [ভার্সন](ভার্সন.md)

## কপিরাইট ও লাইসেন্স
**Copyright © 2026 Khaled Hasan Khan Arafat.** [GNU AGPL-3.0](LICENSE) লাইসেন্সে প্রকাশিত। বিস্তারিত ও অন্যদের অংশের লাইসেন্স: [NOTICE](NOTICE.md)।

যে বই পড়াবেন, তার স্বত্ব বই-মালিকের; অনুমতি ছাড়া প্রকাশ বা বিতরণ করবেন না।
