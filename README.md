---
title: Neural
emoji: 🧠
colorFrom: purple
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Neural (trial_AI)

A small language model (SLM) **trained completely from scratch**: its own
tokenizer, its own transformer and every weight learned here. No Ollama, no
downloaded model. It comes with a chat app that runs in your browser and
**learns from the chats people send it**.

- Chat app in the browser: saved chats, dark/light mode, works on phones
- Each browser gets its own cookie, so your chats are saved and still there next time
- Fixes spelling and chat-speak ("waht is teh sun", "hru", "r u ok")
- 👍 / 👎 on every answer, and you can **teach it** the right answer
- One-click **Retrain**, and model sizes from 5 million to 1.3 billion parameters

## 📓 Notebooks (NotebookLM-style)

Click **Notebooks** in the sidebar (or go to `/notebooks`). It's a free, private take on NotebookLM, with three panels: **Sources**, **Chat** and **Studio**.

- **Sources:** upload PDF, Word, EPUB, text or Markdown files, add websites or pasted text, or use **Discover** to search the web. There's no limit on how many. Each source gets a summary guide, and the checkboxes pick which sources answers use.
- **Chat with citations:** answers come only from your ticked sources. Click a citation number to see the exact passage. You can set the chat's style and answer length.
- **Studio:** Audio Overview (Deep Dive, Brief, Critique or Debate, plus **Join** to ask the hosts a question), Video Overview, an interactive Mind Map, Reports (or write your own), Flashcards and Quiz (progress is saved), Infographic (10 styles), Slide Deck (revise slides, download as PowerPoint or PDF) and Data Table (CSV).
- **Needs Ollama** (free): Notebooks uses a bigger AI than Neural's own small model. Install it from [ollama.com](https://ollama.com), open it, then run `ollama pull qwen3:8b` once (about 5 GB). Optionally, run `ollama pull nomic-embed-text` for smarter search. Neural's own model and chat are unchanged.
- Each browser only sees its own notebooks. They're stored in `saved/notebooks.db`. Audio and video use your computer's built-in voices.

## Agents, files, voice

- **🫧 Agents:** Neural is the main agent. For each question it asks a team of
  subject agents (English, History, Science, Geography, Math, Tech, Life,
  Friend, Memory and Files) and the one that knows best answers. Each answer
  is tagged with the agent that gave it. If two agents both think they know,
  Neural asks you with tap-to-answer options. Open **🫧 Agents** in the sidebar
  to see them as bubbles (drag them around), or pick one under the message box
  (or type `@history ...`) to ask it directly. Add agents in `agents.py`.
- **＋ menu:** Upload or add files (⌘U / Ctrl+U), Agents, Style (casual or
  textbook, read aloud), and Research (look up your next question online).
- **Attach files:** text, PDF, Word (.docx) and code files. The Files agent
  answers questions from them ("when is my test?", "what is the file about?").
- **🎤 Talk to text** (Chrome or Edge; that part needs internet) and **🔊 read
  aloud** (your computer's built-in voice; works offline). Turn on "Read
  answers out loud" in the Brain panel to hear every answer.
- **🔎 Looks things up:** when Neural doesn't know the answer to a question,
  it says so, searches Wikipedia in the background, and gets back to you in
  the same chat a few seconds later. It also remembers the answer, so next
  time it just knows. Offline? The question waits and is looked up once you're
  online again. Personal questions ("what's my dog's name") are never sent
  anywhere. Turn it off in the Brain panel ("Look things up when I don't know").
- **▶ Run code:** code blocks have a Run button. Python runs on your computer
  (only from the computer running Neural, with a 10-second limit), JavaScript
  runs in a sandbox in your browser, and HTML opens a preview. Paste your own
  code between ``` marks and Neural gives it a Run button too.
- **🔌 MCP tools:** open **🔌 Tools (MCP)** to connect MCP servers (the same
  kind Claude Desktop uses) and run their tools; results show up in your chat.
  Neural is also an MCP server itself (`mcp_server.py`), so apps like Claude
  Desktop can ask it questions and teach it. The Tools window shows the exact
  config to paste.
- **Install as an app:** in Chrome or Edge, click the install icon in the
  address bar to give Neural its own window and icon.
- **Shortcuts:** Ctrl/⌘ + Shift + O new chat, Ctrl/⌘ + K search chats,
  Ctrl/⌘ + U attach a file, / to start typing.
- **Code and files:** code shows with colors and **Copy** / **Save file**
  buttons. Say "save that as a file" to download the last code as a file.

## Start it

**Windows:** double-click `start.bat`
**Mac (no admin needed):** open Terminal and paste:

    curl -fsSL https://raw.githubusercontent.com/ninjasam111411/trial_AI/main/install-mac.sh | bash

It installs Neural into `~/Neural` and starts it. After that, double-click `~/Neural/start.command`.
It gets its own Python with **uv** (in your user folder), so you don't need Python or an admin password.
Already downloaded the ZIP? In Terminal type `bash `, drag `start.command` into the window, and press Enter.
On Apple Silicon Macs, training uses the Mac's GPU automatically.
**Linux:** run `./start.sh`

The first run installs everything (a few minutes) and opens Neural at
http://127.0.0.1:5000. If there's no model yet, it starts training a tiny one
in the background (you can chat with its built-in knowledge meanwhile). Watch
progress in **🧠 Brain & training**.

## Works offline, updates itself

After the first run installs everything, Neural needs **no internet**: the
model, tokenizer, spell checker and app all run on your computer.

When you are online, it checks this GitHub repo (the `main` branch) every
few hours. If anything changed, a banner asks **"An update is ready. Update
now?"**. Say yes and Neural:

1. downloads the new version,
2. backs up every file it's about to replace (`saved/backups/`),
3. replaces only the files that changed (and installs new packages if needed),
4. restarts itself and reloads the page.

It compares the actual file contents, not a version number, so no change is
missed. Your chats, learned data, trained model and downloaded training text
are never touched. If you edited a file and GitHub didn't change it, your
edit stays. If both changed, GitHub's version is used and yours is kept in
the backup. Changed your mind? **🧠 Brain & training → Undo last update**.

Settings (optional): `NEURAL_UPDATES=0` turns updates off,
`NEURAL_UPDATE_REPO` / `NEURAL_UPDATE_BRANCH` point at a different repo or
branch. Copies made with `git clone` skip this (use `git pull`).

## 📒 Notebooks + Google Drive

**New notebook** in the sidebar opens a NotebookLM-style notebook that works like a chat: sources on the left,
chat with citations in the middle, Studio (audio, video, mind map, flashcards, quiz, slides...) on the right.
It uses Ollama if it's installed, otherwise Neural's own Smart model (Settings → Smart model).

**Three ways it answers** (Auto picks for each message, or choose above the chat box):
📚 **Facts**: only from your ticked sources, with citations ("your sources don't cover that" otherwise).
💭 **Opinion**: opinions, essays, arguments and reviews, labeled as opinion; any facts in them come from your sources.
💬 **Talk**: normal chatting ("hi", "thanks", "make that simpler"), but it never states new facts.

**Add sources → Google Drive** works two ways, with no Google sign-in setup:
- Paste a Google Docs, Sheets, Slides or Drive file link (the file must be shared as "Anyone with the link").
- Pick files from your Google Drive folder if **Google Drive for desktop** is installed. PDFs, Word files and
  text files work even when private. Google Docs/Sheets/Slides in the folder are read through their link, so
  those still need link sharing (or download them as PDF first).

## 📓 Classes

Tell Neural what's happening in class and give it your notes (📓 **Classes** in the sidebar, or just chat):
"in history we're learning about the civil war", "math notes: test friday on fractions", or attach a
file and say "these are my science notes". Then ask "what are we doing in history?" or "when is the
math test?". Notes stay with your browser, like your chats.

## ⌨️ Live typing, 🗣️ voice mode, 📱 phone

- **Live typing:** with the Smart model on, answers appear word by word while they're written.
- **Voice mode:** the 🗣️ button next to the mic. Talk hands-free; Neural answers out loud, then listens again.
  Tap the orb to interrupt, **End voice mode** to stop.
- **Phone:** Settings → **📱 Use on your phone** → Turn on. Scan the code (or type the address) on your phone on the same
  Wi-Fi and enter the PIN once. Your phone sees the same chats, notes and notebooks. Over Wi-Fi it can't change
  training, updates or settings, control the screen, or use apps. Turn it off any time.

## 📸 Photos of notes + 📅 Planner

- **Photos:** attach a photo or screenshot of notes, a worksheet or a whiteboard (in chat, Classes or Notebooks) and
  Neural reads the text. On a Mac it uses Apple's own text recognition (handles handwriting, offline).
- **Planner:** Classes → **📅 Planner** shows a calendar of tests and homework found in your notes ("test on
  friday") plus anything you add. Tick things off, turn on **🔔 Remind me** (the day before and the morning of, while
  Neural is open), or **Add to my calendar** to import into Apple/Google Calendar.

## 🎯 Personalize + 💡 About you

- **Settings → Smart model → 🎯 Personalize it** trains the Smart model on answers you taught Neural and chats you
  gave a 👍 (a small LoRA add-on, minutes on a laptop). Run it again any time; **Undo** removes it.
- **About you:** tell Neural "my name is ...", "my favorite color is ...", "i love soccer", "my birthday is march 3",
  "my dog's name is ...". Ask "what do you know about me?". It greets you by name. See or delete it all in
  Settings → Memory. "forget my birthday" forgets one thing.

## ✍️ Humanizer

"humanize this: <text>" (or pick the **Humanizer** agent and paste text) rewrites it so it sounds like you.
It learns your style from the messages you send Neural: sentence length, lowercase, periods, apostrophes,
slang like "idk" and "gonna". It strips AI-sounding phrases ("it's important to note", "furthermore", em dashes),
then rewrites round after round, scoring each version (0-100% "sounds like you") until it reaches 90% or can't
get closer. With the Smart model on, it also tries its own rewrites using your messages as examples. It never
adds typos. Say "here's how i write: <something you wrote>" to give it more examples.

It keeps two styles, **👔 formal you** and **💬 chat you**, and picks one from context (who it's for, "Dear...",
"email to my teacher", "lol"...). Teach it as you talk: "emails to my teacher are formal", "texts to my friends
are casual". Every result asks "Was formal right?": tap **Make it casual instead** (redoes it and remembers) or
**Formal is right**. Force one with "humanize formal: ..." / "humanize casual: ...", and give formal examples with
"here's how i write formally: <an email or essay>".

## ⚡ Focus mode (ADHD-friendly)

Settings (or ＋ → style) → **⚡ Focus mode**. Answers lead with the answer, "first/then/finally" becomes
numbered steps, long paragraphs become short lines, and filler like "Great question!" or "Hope this helps!"
is cut. The smart base model gets matching instructions. Based on the rules in
[i-have-adhd](https://github.com/ayghri/i-have-adhd) by Ayoub Ghriss (MIT License).

## ☁️ Cloud backup (Supabase): no retraining on a new computer

Brain panel → **☁️ Cloud backup**. Make a free project at supabase.com, paste its **Project URL** and a
**secret key** (Project Settings → API Keys, starts with `sb_secret_`). Neural backs up your trained model and
everything it learned (taught answers, memories, class notes, chats, apps, settings) every 30 minutes, uploading
only what changed. On a new or loaner computer, connect the same project and press **Restore**: the model and
your chats and notes come back, with no retraining. The key is saved only on that computer (`saved/cloud.json`).

## 🎞️ Slides, ❓ question cards and 🖥️ screen control

- **Slides:** "make slides about volcanoes" or "make slides from my history notes" builds a deck in the chat.
  Flip through it, pick a theme, **Present** it full screen, or download it for **PowerPoint**.
  Content comes from Wikipedia when you're online, and the offline encyclopedia or your notes when you're not.
- **Question cards:** when Neural needs to know something ("help me study", "quiz me" with several classes,
  "make me a presentation"), it asks with tap-to-pick choices. Number keys work too.
- **Screen control (this computer only):** "open youtube", "open roblox studio", "take a screenshot",
  "type hello world", "press ctrl+c". Everything except screenshots asks first with a **Do it** button.
  Mac: allow Screen Recording and Accessibility for Terminal/Python in System Settings.
- **Apps in the picker:** connected MCP apps (like Roblox Studio) show up in the agent picker. Pick one and
  just talk to it: Neural picks the right tool, runs pasted code, or asks which tool with a question card.

## ✨ Fast updates

Neural asks GitHub "anything new?" every 2 minutes (a tiny request that doesn't use up GitHub's limits)
and downloads only the files that changed. Turn on **✨ Update automatically** (Brain panel, or in the
update bar) and it installs new versions by itself when you're not chatting or training, then shows
"✨ Neural updated". **Undo last update** always works. Claude can also make it update right away
with the `update_neural` MCP tool.

## 🔌 Auto-connect MCP (Roblox Studio and more)

Neural finds MCP servers on your computer by itself and keeps them connected: Roblox Studio's built-in
server, plus anything set up in Claude Desktop, Claude Code or Cursor (Blender, for example). For Roblox,
turn on **Assistant settings → MCP Servers → Enable Studio as MCP server** in Studio once.

Then just chat: "what tools do you have?", "run in roblox: print(workspace.Name)", "what's open in roblox
studio?", or "use get_studio_state". Chat tools only run for someone on the same computer. Turn off
auto-connect with `NEURAL_MCP_AUTO=0`. Removing a found server keeps it removed.

## 🎯 Study tools

From your class notes: **"quiz me on history"** (a quiz you tap through, with a score and confetti for
100%), **"flashcards for science"** (tap to flip), **"summarize my history notes"**, and **"what's due?"**.
Tests and homework in your notes ("test on friday") show up on the home screen under 📅 Coming up.

## 🛠️ Quick tools

"what day is it", "how many days until christmas", "convert 5 miles to km", "100 f to c",
"flip a coin", "roll two dice", "random number between 1 and 100", "pick pizza, tacos or sushi".

## 💡 Neural controls its own memory

Say "forget that" or "remove this memory" (or paste the answer) and it forgets it. A 👎 on something it
remembered makes it forget that too. It also cleans out its own mistakes, like a looked-up article
saved as the answer to "hi". See and delete everything in 🧠 Brain → 💡 What I remember.

## 🧠 Smart model

**Settings → Smart model** (or **Get it** on the home screen). Neural picks the best one for your computer.
Each downloads once, then runs offline. If the download drops, it carries on where it stopped.

| Option | Model | Download (Mac) | Best for |
|---|---|---|---|
| Genius Max | Qwen3.5 9B | ~6.0 GB | Apple chip, 24 GB+ memory |
| Genius | Qwen3.5 4B | ~3.1 GB | Apple chip, 12 GB+ memory |
| Genius Mini | Qwen3.5 2B | ~1.8 GB | Apple chip, 8 GB memory |
| Medium / Small / Tiny | SmolLM2 | 3.4 GB / 725 MB / 270 MB | older computers |

With a **Genius** model on (`smart.py`), Neural:
- reads your class notes, attached files, what you taught it and earlier chats before it answers
- works out what to search for and reads Wikipedia (or the offline encyclopedia) first, then says what it looked up
- thinks step by step on math, logic and code
- remembers much more of the chat, so "why?" and "make it shorter" work
- writes real quizzes and flashcards from your notes, and learns from 👍 and corrections right away

Only short search words go to Wikipedia, never your name or facts about you. ■ stops an answer.
On other computers, Genius Mini and Genius run full size (a much bigger download, and slower without a graphics card).

- `python smarttest.py` scores how smart it is on your computer (20 questions).
- `python test_smart.py` checks the logic without a download.

## 🤖 Ultron

**➕ → Enable Ultron** (or Settings, or the 🤖 button in Notebooks). Uses a thinking model from [Ollama](https://ollama.com)
on this computer. It looks for an "abliterated" Qwen, like `ollama pull huihui_ai/qwen3.5-abliterated:9b`; pick a different one in
Settings. Works on Windows, Mac and Linux. Neural still reads your notes, files and lookups; Ultron thinks and writes.
Its safety limits were removed by its makers, so double-check what it says. It's off until you turn it on, in each browser.

## ⌨️ Neural in the terminal (builds Roblox games)

1. Open Ollama. Your model needs to support tools, like `ollama pull qwen3.5:9b`.
2. Open Roblox Studio with a game in it. Turn on **Assistant → … → Manage MCP Servers → Enable Studio as MCP server** (once).
3. Double-click `neural.bat` (Windows) or `neural.command` (Mac). Run `start` once first, so Python is set up.
4. Say what to build: `make a coin that gives 10 points when I touch it`.

It looks at your game, writes the scripts, playtests for 6 seconds, and fixes errors it finds (up to 3 tries). It asks first
before it runs code that looks like it deletes things, adds store assets, or uses another MCP server. That check looks for known
commands, so save your place before a big job. **Ctrl+C** stops it. `/mcp add NAME COMMAND` connects any other MCP server, and
`/help` lists the rest. `NEURAL_TERMINAL_CONTEXT=32768` gives it a longer memory if your computer has room.

Check it without Ollama or Studio: `python test_cli.py`.

## 🖥️ One window runs everything

Open `start.bat` (Windows) or `start.command` (Mac). That one terminal starts the app, Ollama and Docker, with no other windows to manage.

- Type to Neural right there, or use the app window that opens.
- `/exit`, **Quit Neural** in the app, or closing the terminal ends all of it: the app, the VM, and Ollama and Docker if Neural started them.
  If they were already running before, or another container is running, they're left on.
- Opening it twice just shows the window you already have. A window left open from last time reconnects by itself.
- `/status` shows what's on and how to fix what isn't.
- `/app` opens the window again, `/log` shows the app's messages, `/help` lists the rest.
- Set `NEURAL_TERMINAL=0` for the old plain window, `NEURAL_DOCKER=0` to leave Docker alone, `NEURAL_WINDOW=0` for a normal browser tab.

On Windows there's also a Neural icon on the desktop that does the same with no terminal.

## 🧪 Terminal page and VM

**Terminal** in the sidebar opens real terminals (PowerShell on Windows, zsh or bash on Mac). Only you type in them.

The **VM** is a small sealed Linux computer with its own screen. Neural writes code there, runs it, reads the errors and fixes them.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) once.
2. On the Terminal page, press **Set up the VM** (about 1.5 GB, needs internet once).
3. Ask on the right: `make a snake game and run it`. Needs an Ollama model that supports tools.

**VM screen** shows its desktop live. You can click and type in it, open it in its own window, and move files in and out with **Files**.
The VM can't see your files or use any network, and it's limited to 3 GB of memory and 2 processor cores. Reset or Turn off wipes it.
It can't run Roblox Studio, but it can check Luau for typing mistakes. All of this works only on the computer running Neural, never from
your phone, and hosted copies have it off (`NEURAL_RUN_CODE=0`). Check it with `python test_box.py`.

## ✅ Steps

Ask how to do something and the answer comes as steps, one big one at a time.

- **Done, next step** moves on. Your place is saved with the chat, on every device.
- **I'm stuck** asks about the step you're on. Anything you type also tells Neural which step that is.
- Click any step to open it. **Show it all at once** gives the whole answer, and **Do it step by step** turns another numbered list into steps.
- "About 3 minutes left" shows only when the model gave a time for every step. It's the model's guess.

The icons on the left are new chat, chats, notebooks, terminal, classes, agents, settings and quit.

## 🎨 Colors

**Settings → Colors** has six looks: Graphite, Mono, Ocean, Forest, Rose and Ember. Each is a few grays and one accent. They're in `static/looks.css`.

## 💭 See the steps

Click **Thought for 12s** (or **See the steps**) above any answer to see what Neural did: what it read, what it looked up, the exact
math, and its thinking. You can open it while it's still thinking. Chats from before this update don't have steps saved.

Code always goes in a box with **Copy** and **Save file**, in every chat, even when the model forgets to format it.

## 📖 Offline encyclopedia

**🧠 Brain & training → 📖 Offline encyclopedia → Download it** gets all of
Simple English Wikipedia (about 250 MB) and builds a search index on your
computer. After that, the 📖 Encyclopedia agent answers questions about almost
anything straight from the articles, with no internet. That's real facts from a
small download, instead of hoping a small neural network memorized them.

## Make it smarter (bigger model + real training data)

**Easy way:** open **🧠 Brain & training → 🚀 Make Neural smarter** and pick
**Smarter (33M parameters)** or **Much smarter (110M)**. Neural downloads the
training text, learns English, learns to chat, then switches to the new model
(the old one is kept as `saved/chatbot_previous.pt`). Keep chatting while it
trains; if you close Neural, press the button again and it continues where it
stopped.

**By hand** (same steps):

The tiny starter model only learns from Neural's own Q&A, so it's good at those
and weak at everything else. To get a model that writes real sentences:

```bash
python download_data.py                                     # free public text, ~400 MB
python train.py --preset small --stage pretrain --steps 20000   # learns English
python train.py --stage chat --resume --steps 4000              # learns to answer
```

Then restart the app. Pretraining reads stories and Wikipedia to learn grammar
and facts. The chat stage teaches it to answer questions (from Neural's
knowledge plus ~65k human-written Q&A pairs). Big AI models are made the same
way.

### Picking a size

| Preset | Parameters | What you need | Training time (rough) |
|---|---|---|---|
| `tiny` | ~5M | any computer | minutes |
| `small` | ~34M (16 layers, deep and narrow) | Mac with an M chip, or a GPU | a few hours |
| `medium` | ~119M (20 layers) | NVIDIA gaming GPU (8GB+) | overnight |
| `large` | ~335M | strong GPU (12-16GB+) | days |
| `xl` | ~1.3B | 24GB GPU | weeks |

Rule of thumb: a model needs about **20 tokens of text per parameter** to
train well. `small` wants ~700M tokens (about 3 GB of text:
`python download_data.py --stories-mb 1500 --wiki-mb 1500`). A bigger model on
too little text won't be smarter. Useful flags: `--batch-size`, `--grad-accum`
(if your GPU runs out of memory, halve batch size and double grad-accum),
`--compile` (faster on Linux GPUs). Training uses NVIDIA GPUs (CUDA) and Apple
Silicon (MPS) automatically. On Windows with an NVIDIA card, install the GPU
version of PyTorch first (pick your setup at pytorch.org → Get Started); the
default install is CPU-only.

### Why not 8 billion parameters?

An 8B model trained from scratch isn't possible on a home computer:

- **Memory:** training needs about 16 bytes per parameter (weights, gradients
  and optimizer state), so ~130 GB of GPU memory, which means a rack of data-center GPUs.
- **Data:** it needs trillions of words of training text to be good (~20 tokens per parameter
  is the bare minimum; modern 8B models use far more).
- **Time and cost:** big labs train 8B models on thousands of GPUs, using more
  than a million GPU-hours. On one gaming GPU that would take centuries.

Even *running* an 8B model needs 16 GB of memory. Small models trained well
are surprisingly capable for their size, so start with `small` or `medium`.
The code scales: `--preset xl` or custom `--dim/--layers/--heads` if you ever
get access to big hardware.

## Put it online (a website anyone can use)

Free option: **Hugging Face Spaces**.

1. Make an account at huggingface.co, then **New Space** → SDK **Docker** → Blank.
2. Upload this repo's files to the Space. The settings at the top of this
   README tell it how to run.
3. Under **Settings → Variables and secrets**, add a secret `NEURAL_ADMIN_KEY`
   with a password, so only you can teach or retrain it.

It builds and trains a starter model automatically, then gives you a link.
Each visitor's chats are kept separately by their own cookie. On the free tier,
saved data resets when the Space restarts. With persistent storage, set
`NEURAL_DATA_DIR=/data` to keep it.

## How it answers

1. **Spelling** - fixes typos and chat-speak, answers "how do you spell ___?"
2. **Calculator** - exact math like `48 * 12`
3. **Knowledge** - 140+ built-in topics plus everything people taught it
4. **Neural network** - its own language model writes a reply

Each answer in the app shows which one it came from.

## How it learns from chats

| What happens | What Neural learns |
|---|---|
| Someone types a word a lot | It becomes a known word (slang, names, game words) |
| A misspelled message gets understood | It remembers that misspelling |
| 👎 + teach an answer | It knows that answer **right away** |
| 👍 | That chat goes into the next training run |
| **Retrain** | Taught answers, 👍 chats and real typos go into the training data; the model keeps learning from where it left off |

It never trains on its own unrated replies, so it doesn't learn its own mistakes.

## Your data

Chats, learned words and the model are saved in `saved/` on the computer
running Neural (not uploaded to GitHub). Your browser keeps a cookie
(`neural_uid`) so it knows which chats are yours, plus your theme setting.
**⬇️ Download my chats** saves all your chats as a file.

## Files

| File | What it does |
|---|---|
| `app.py`, `templates/`, `static/` | The chat app |
| `brain.py` | Neural, the main agent: spelling, calculator, files, agents, neural network |
| `agents.py` | The subject agents and which topics each one owns |
| `files.py` | Reading attached files and finding the right passage |
| `encyclopedia.py` | The offline Wikipedia search |
| `research.py` | Looking up unknown questions on Wikipedia and getting back to you |
| `mcp_server.py`, `mcp_client.py` | Neural as an MCP server, and connecting other MCP servers |
| `neural_cli.py` | Neural in the terminal, building with MCP tools |
| `terminal.py`, `box.py`, `boxagent.py` | The Terminal page, the test box, and the AI that works in it |
| `model.py` | The transformer (RoPE, SwiGLU, RMSNorm, KV cache) and size presets |
| `tokenizer.py` | Neural's own byte-level BPE tokenizer |
| `train.py` | Pretraining and chat training (`--resume` keeps learning) |
| `download_data.py` | Free public training text |
| `build_dataset.py` | Chat data from knowledge, learned chats and typos |
| `learning.py`, `memory.py` | Spell checker, ratings, taught answers, saved chats |
| `data/intents.json` | Built-in knowledge |
| `services.py` | Starts Ollama and Docker with no windows, and ends them with Neural |
| `window.py`, `neural_app.pyw` | The app window, the desktop icon and what it starts |
| `updater.py`, `launcher.py` | Update checks from GitHub, restarting after an update |
| `Dockerfile` | Runs it as a website |

## 🎮 Study games
In Notebooks, open **Studio → Games**. Neural builds term/answer pairs from your sources. Then pick a game:
- **🧩 Match-up**: pair each term with its answer as fast as you can. Each miss adds 2 seconds.
- **⚡ Speed round**: 60 seconds of quick multiple choice. Every 3 in a row earns bonus points.
Your best scores are saved for each notebook.

## 🩺 Self-check after updates
After Neural installs an update, it tests itself (pages, Notebooks, a few chat questions) before you use it.
If something broke, it puts the previous version back on its own, tells you, and skips that update until a fixed one comes out.
If an update stops Neural from starting at all, the launcher undoes it instead.

## ✏️ Write your notes in Neural
Open **Classes → ✏️ Write**. Each page belongs to a class and saves as you go.
- **Type**: use headings, bullets, highlights and to-do checkboxes. Shortcuts: `# ` for a heading, `- ` for bullets, `[] ` for a to-do.
- **Write by hand**: click ✏️ to add a lined box, then write with your finger, a stylus or the trackpad. Pick a pen color or size, or use the eraser, undo or "more room". When you pause, Neural reads your handwriting and shows what it read underneath.
Everything on a page becomes a class note. Ask *"what did I write in science?"*, and dates like *"test friday"* show up in your Planner.

### 📷 Scan your paper notebook
Write in any notebook. Then, on your phone (paired with Neural), open **Classes → 📷 Scan my notebook** and take a photo of the page.
Neural reads the page, names it after the first line, files it under your class, and puts any dates ("quiz next tuesday") in your Planner. You can snap several pages at once, and you can write on top of a scanned page.
