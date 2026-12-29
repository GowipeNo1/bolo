# Bolo

**Speak the way you actually talk, in any Windows app.** Hold a key, mix your languages as you like, let go.
Or tap the key twice and talk hands-free, until you tap it once more.
Or press **Talk hands-free** in Bolo's window: it listens all the time and does each thing while you go on talking.

![Bolo's window: the keys, a globe of letters that moves with your voice, and a transcript](bolo.png)

**[Watch the 2-minute demo](https://youtu.be/odp5nskETTM)** · **[Download for Windows](https://github.com/GowipeNo1/bolo/releases/latest/download/Bolo-Setup.exe)**

*Bolo* is Hindi for "speak". It runs on [Sarvam](https://www.sarvam.ai) models and was made for the Sarvam Year-End
Hackathon 2026 (Open Initiative).

| Hold | and Bolo | You say | You get |
|---|---|---|---|
| **Right Ctrl** | writes it down, without the "um" | Boss-க்கு சொல்லு, நாளைக்கு எனக்கு fever, office வர முடியாது | the same words, punctuated, at your cursor |
| **F8** | writes it in English | the same | Tell the boss, tomorrow I have a fever, I cannot come to the office. |
| **F9** | does what you ask | the same | *types:* I have a fever tomorrow, so I won't be able to come to the office. |

**Esc** stops it at any time. While it works in a window, so do the mouse, Alt, the Windows key and the talk keys.
You don't have to wait for it: speak the next sentence while it still writes the last one.

Minimize Bolo, and it becomes a small island at the top of the screen. It grows to show what Bolo hears and does, and a click
on it opens the window again.

![The island at rest, listening, working and done](island.png)

**It explains papers.** Press **Explain a paper**, pick a photo or PDF of a bill, a letter or a notice, and choose your
language. Bolo tells you what it says, in simple words, and lists the amounts and dates exactly as they stand on the paper.

**It works on your files.** Press **Work on a file**, pick a Word, Excel or text file, and say what you want: "Price-ல எது அதிகம்?",
"पहली line bold करो", "add a row, Fan, 2899", "make this polite". The file doesn't need to be open and your mouse stays free. Bolo shows you the
change and asks before it saves, and keeps the old version beside the file.

**It speaks ten Indian languages**, and English: Tamil (தமிழ்), Hindi (हिन्दी), Telugu (తెలుగు), Kannada (ಕನ್ನಡ), Malayalam (മലയാളം),
Bengali (বাংলা), Marathi (मराठी), Gujarati (ગુજરાતી), Punjabi (ਪੰਜਾਬੀ) and Odia (ଓଡ଼ିଆ). On 29 December 2026 I asked the same question about a price list
in each of the ten, in a generated voice, and Bolo found the right row all ten times.

**It learns your words.** When Bolo gets a name wrong, select it in the transcript, press **Correct** and write it the right way.

No microphone at hand? Type the request in the line at the bottom of Bolo's window and press Enter. Bolo then works in the
window behind its own.

## What F9 can do

Ask for anything you could do yourself with the mouse and keyboard. Some requests have a shortcut. For everything else Bolo
looks at the window in front and works through it step by step: it clicks, types, drags, draws, scrolls, uses menus and
keyboard shortcuts, and goes to other windows.

| You say | What happens |
|---|---|
| Brave खोलो और YouTube पर A R Rahman songs search करो | that YouTube search opens in Brave |
| WhatsApp-ல Amma-க்கு message பண்ணு, நான் ஒரு மணி நேரம் late-ஆ வருவேன் | the chat opens with "I will be an hour late." filled in. You press send |
| Send an email to Boss that I'm taking leave on Monday | the same, in Gmail |
| 28th December evening 6 மணிக்கு dentist appointment calendar-ல போடு | the event is filled in. You press save |
| T Nagar-க்கு எப்படி போறது, வழி காட்டு | directions open in Google Maps |
| இதை English-ல மாத்து, or "make this polite" | the text you selected is rewritten in place |
| What is this page about? | it looks at the window and answers, in the language you spoke |
| Name-ல Kavin போடு, city Madurai, அப்புறம் draft save பண்ணு | it fills in the form in front of you, clicking and typing |
| இந்த letter-ல Monday-க்கு பதிலா Wednesday-ன்னு மாத்தி save பண்ணு | it finds the word, replaces it and saves |
| Make a new folder called Photos here and move the two photos into it | it does that in File Explorer, and asks before it moves them |
| scan0001 file को invoice december नाम दे दो, और old draft delete कर दो | it renames one, and asks before it deletes the other |
| எந்த இடத்துல date போடணும்னு காட்டு | it draws a ring around the place, and you click yourself |
| 2350 का 18 percent कितना होता है | the answer, worked out by code and not by a model |
| என் resume-ஐ open பண்ணு | it finds the newest file with that name in your own folders and opens it |
| now make it bigger | it remembers your last three requests for ten minutes |
| scroll down · பின்னாடி போ · नीचे जाओ · undo · volume up · type it again | done at once, without asking a model |

What F9 writes for you is in English, unless you name another language. An app it can't find on your computer is looked up
on the web.

## Set it up

You need Windows 10 (2004) or 11 and a [Sarvam API key](https://dashboard.sarvam.ai). I tested it on Windows 11.

1. Download **[Bolo-Setup.exe](https://github.com/GowipeNo1/bolo/releases/latest/download/Bolo-Setup.exe)** and open it. It needs no
   administrator. Windows may warn about an unknown publisher, because the file isn't signed: choose **More info**, then **Run anyway**.
2. Start Bolo and paste your Sarvam key. It stays on your computer, in `%APPDATA%\Bolo`.
3. Click where you want to write, hold **Right Ctrl** and talk.

To run it from the code instead, you need [Python](https://www.python.org/downloads/) 3.10 or newer. I used 3.14.

1. Download this project and open its folder.
2. Double-click **Start Bolo.cmd**. The first time, it installs the packages in `requirements.txt`.
3. Paste your Sarvam key. Bolo keeps it in a file named `.env`, only on your computer.

Closing Bolo's window doesn't end it: the island stays at the top of the screen, and so do the keys. **Quit** ends it.

Or from a terminal:

```powershell
python -m pip install -r requirements.txt
```

```powershell
python bolo.py
```

Some things are optional, all under **Settings**:

- **Your microphone.** Bolo listens to the one Windows uses, or to the one you choose here. **Try it** shows whether it hears you.
- **Your keys.** Give each of the three things another key, for example when you need F9 in Excel. While Bolo runs, other apps
  don't get its keys, except Right Ctrl. Below, F9 means the key you chose for it.
- **Start with Windows.** Then only the island appears. It is off until you tick it.
- **Your names.** Press **Names and contacts**, and `names.txt` opens. A name there is spelled right, and one with a phone
  number or email address can be messaged by name. Save the file, and Bolo knows it.
- **It talks back.** After F9, Bolo says what it did, what it found or what is in the way, in a lively voice made by Sarvam's
  **Bulbul v4 Pro** (or Bulbul v4 Flash, when your account doesn't have Pro). It never reads your dictation or your messages
  aloud. Esc or a talk key ends it. Untick **Talk back to me** for silence,
  or choose another voice beside it: two lively ones, an energetic one and a calm one.
- **Hands-free, all the time.** After **Talk hands-free**, a short pause sends off each request, and the next one can already be
  spoken. Bolo stops listening when you say "stop listening", press Esc or the button, or say nothing for three minutes. It
  doesn't hear you while it speaks. Music and other people's talk count as speech, so use a headset or a quiet room.
- **It asks aloud too.** Say yes or no in your language, with F9 held or while Bolo listens all the time, and it goes on. Only a plain yes
  counts. Paying, ordering, installing and buttons without a clear name need your click.
- **Report a problem.** Opens Bolo's log and a page to write to us. The log has times, kinds of steps and names of errors. It never
  has what you said, wrote or saw, and it stays on your computer unless you send it.

## How it works

1. You hold a key. Bolo records, and shows what it is doing in its window or, over other apps, in its island.
2. For Right Ctrl and F8, Sarvam's **Dictate** returns finished text, and Bolo types it.
3. For F9, **Saaras v4** writes down what you said, in the languages you mixed.
4. Simple requests end here. `instant.py` knows "open", "scroll", "undo" and the like in ten Indian languages and English,
   so they need no model.
5. Otherwise **Sarvam 105B** turns the request into a few short lines, such as `open brave` and `search "cats"`. Code
   checks each line and builds the links.
6. Only when something has to be seen or clicked does Bolo take a picture of the window in front. It sends that to
   **GLM 5.3 Flash** on Sarvam with the list of buttons and fields Windows reports, gets the next few steps back, does
   them, and checks the result.
7. For a paper, Sarvam's **Document AI** reads it and GLM 5.3 Flash retells it. Code copies the amounts and dates from the paper
   itself, and warns when the retelling has a number that isn't on it.
8. When you talk for longer, Bolo cuts at your pauses, because Sarvam takes 30 seconds at a time, and puts the pieces back in
   order. Hands-free stops by itself after 20 silent seconds. Five minutes are the most, held or hands-free.
9. When Sarvam can't be reached, Bolo keeps what you said and tries again for about a minute. Esc ends that.

| File | What is in it |
|---|---|
| `bolo.py` | the keys, planning, and what happens with each request |
| `instant.py` | requests that need no model |
| `apps.py` | apps, sites, searches and filled-in links |
| `screen.py` | the look, act, check loop, and what needs your yes |
| `ui.py`, `win.py` | reading buttons and fields, the mouse, the keyboard and pictures, through Windows itself |
| `recorder.py` | the microphone, held or hands-free |
| `files.py` | works on a closed Word, Excel or text file, and keeps the old version |
| `paper.py` | explains a bill, a letter or a notice, and checks the numbers |
| `keys.py` | the three keys to talk with, and the ones to choose from |
| `about.py` | the version, the log, and the look for a newer version |
| `build.cmd`, `setup.iss` | make `Bolo-Setup.exe`. Bolo then runs without Python and keeps the key, names and log in `%APPDATA%\Bolo` |
| `window.py`, `island.py`, `overlay.py` | Bolo's window, its island, and what feeds them |
| `api.py` | every Sarvam call, and what it costs |
| `test_speech.py` | records 40 lines in your own voice once, then checks as often as you like what Bolo makes of them |
| `chat.py` | the smallest possible Sarvam call, to check your key |

## What leaves your computer

Everything below goes to Sarvam, and only while Bolo handles something you asked for.

- **Your voice**, while you hold the key or talk hands-free. With the **Talk hands-free** button that is every sound like speech
  until you stop it. The recording is deleted from your computer straight away.
- **Your request**, and the selected text when you ask to change it.
- **Pictures of the window in front**, when an F9 request needs Bolo to see it. One request can take several. With each go
  the window's title, the names of its buttons and fields, what is written in those fields, in Excel also in the cells on
  screen, and the steps done so far.
  Other programs' windows lying on top are blacked out. Other windows of the same program are not.
- **The title of the window in front**, with each F9 request that needs a model. The titles of your other open windows go only
  when a task needs another window. Password managers, terminals and windows that call themselves private are left out.
- **Your last three requests and how they ended**, for ten minutes, so that "make it bigger" makes sense. They are only in
  memory.
- **The names in `names.txt`**, so they are spelled right. The phone numbers and email addresses in it stay on your computer,
  except in the WhatsApp or Gmail link that opens in your browser. One that you say aloud, or that is visible in a picture,
  does go to Sarvam.
- **Bolo's answers and questions**, to be said aloud, unless you untick **Talk back to me**.
- **A paper you ask it to explain**, after it showed you the price and you said yes. The file's name stays on your computer.
- **What you ask about a file**, and the column names when it is an Excel file. The rest of the file stays on your computer. Only
  when you want a text file rewritten does its text go too, after you said yes.

Once at each start, Bolo asks GitHub which version is the latest. That request says nothing about you or what you do; GitHub sees
your internet address, as every site does. Bolo shows a button when there is a newer one, and never installs anything by itself.

Searches and links open in your browser, so those sites see them as usual.

Silence isn't sent, and neither is dictation into a password field. Bolo saves no history. The transcript in its
window is gone when you clear it or quit.

## What it won't do by itself

- WhatsApp messages, emails and calendar events are filled in. **You** press send or save.
- Before a click that could send, delete, pay, sign in, accept or install something, it asks you, and shows the name that
  Windows reports for that button. It also asks before it clicks a button without a name, opens a file in File Explorer, or
  goes to a web address. The same goes for moving or pasting files, and for keys that may close, send or delete something.
- It asks before it opens a web address or one of your files that you didn't name yourself, because a page could have asked
  for it. It also asks before it types several lines anywhere but in Notepad, WordPad, Word or a spreadsheet,
  and before it replaces or deletes everything in a document that it can read.
- After every 15 looks at the screen it tells you what the task has cost so far, and asks whether to go on.
- Before it presses Enter, it shows you the text and asks. It doesn't ask in search boxes, or on the page in Notepad, WordPad
  and Word, where Enter only starts a new line.
- It never types in password fields. F9 doesn't look at or work in the terminals, system tools and password
  managers it knows by name.

**Stay at the screen while it works.** The check goes by names and words, so it can miss an unusual one. In an app that
doesn't tell Windows about its buttons, it can only go by what the model sees. And a web page can contain text that tries to
mislead the model.

## What it costs

From Sarvam's price list on 25 December 2026, before tax:

| | About |
|---|---|
| Dictating for 10 seconds | ₹0.08 |
| "Open Brave", "scroll down" | ₹0.02 |
| A message, a search or an event | ₹0.05 |
| Each look at a window | ₹0.05 more |
| Explaining a paper, for each page | ₹0.55 |
| Saying a short reply aloud | about ₹0.10 (Sarvam doesn't list a price for Bulbul v4 Pro yet) |

Bolo's window shows what you have used since you started it.

## Limits

- **Work on a file** needs a plain file that is closed in other apps. In Excel it takes the sheet that was open last, with the column names in the first row.
  It doesn't change workbooks with charts, pictures or comments, because it could lose them.
- In an open Excel window, Bolo knows only the cells that are on screen, and gets the first 400. In other apps it reads numbers from a picture
  and can get one wrong, so check a number before you rely on it.
- Apps that don't tell Windows about their buttons still work, but Bolo then aims by the picture alone.
- Windows doesn't let Bolo type into programs that run as administrator.
- Some apps don't let it read what you selected, so "make this polite" can't work there.

## Tests

```powershell
python test_offline.py
```

This checks the logic with a pretend Sarvam: free, and done in seconds.

```powershell
python test_screen.py
```

This works real practice windows with the real mouse and keyboard, also free. Leave the mouse alone for two minutes.
With `--live`, Sarvam decides the steps.

```powershell
python test_bolo.py
```

This sends typed requests in several languages to Sarvam and checks the plans, for about ₹0.05. With `--speech`, it checks
the speech models instead.

## Credits

- [Freefall](https://github.com/walidboulanouar/freefall) (MIT) showed how to do this well: plans as short lines checked by
  code, instant commands, real controls before pixels, and looking again before believing it worked. Bolo is written
  from scratch in Python around those ideas.
- [Wispr Flow](https://wisprflow.ai) showed how good dictation can feel.
- The window took two ideas from others: one word for each state, from OpenAI's Skydive, and a dark cockpit around a moving
  core, from [Open Ultron](https://github.com/codeWithNitish01/OpenUltron). The island follows
  Apple's Dynamic Island. The globe of letters and all the code are Bolo's own.

MIT licence, see [LICENSE](LICENSE).
