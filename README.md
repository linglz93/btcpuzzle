# btcpuzzle: Bitcoin puzzle #71 / #140 searcher

**Version 1.0.0** (2026-12-24): the first desktop release. See [CHANGELOG.md](CHANGELOG.md).

Python + OpenCL tools for searching the private keys of the Bitcoin "puzzle transaction" addresses:

| Command | Puzzle | Method | Hardware |
|---|---|---|---|
| `brute-cpu` | #71 | brute force over hash160 | CPU, pure Python, no extra packages |
| `brute-gpu` | #71 | brute force over hash160 | GPU (OpenCL) |
| `kangaroo`  | #140 | Pollard's kangaroo on the public key | GPU (OpenCL) |
| `prize`     | both | online check: are the #71 / #140 prizes still unclaimed? | |
| `gui`       | both | desktop app (English, 简体中文, 繁體中文, Français) for all of the above | |

There is also a Windows desktop app with an installer, in English, 简体中文, 繁體中文 and Français,
with a beginner mode that explains every step: see [Desktop app](#desktop-app).

> **Be realistic.** This is a lottery with terrible odds and a learning project for elliptic-curve
> cryptography and GPU programming. Do not expect to win, and do not buy hardware or pay for
> electricity or cloud time expecting a return. See [Reality check](#reality-check).

---

## Background

In 2015 someone published a transaction that funds a series of addresses whose private keys were
chosen to be deliberately small. **The private key of puzzle #N lies in the range `[2^(N-1), 2^N)`**.
Each unsolved puzzle #N now holds about **N / 10 BTC** (#71 holds 7.1 BTC, #140 holds 14 BTC).
`python -m btcpuzzle prize` checks online whether they are still unclaimed.

The method you can use depends on what is public:

- **#71: only the address (hash160) is known.** Nobody has ever spent from it, so its public key
  has never appeared on chain. The only way is to try keys one by one, compute
  `hash160(pubkey(k))` for each and compare. That means about 2^70 keys on average.
- **#140: the public key is known.** For every fifth puzzle (#65, #70, ... #160) the creator made
  outgoing transactions that reveal the public key. With a public key and a known range of width
  W, **Pollard's kangaroo** finds the key in about `2·sqrt(W)` steps instead of `W/2`. For #140
  that is about 2^70.5.

## Reality check

Measured on an RTX 4080 Laptop GPU:

| | Search space | Speed | Expected time |
|---|---|---|---|
| #71 brute force (`brute-gpu`) | 2^70 ≈ 1.18 × 10^21 keys | ~1.0 billion keys/s | ~19,000 years on average (37,000 to sweep everything) |
| #140 kangaroo (`kangaroo`) | ~2^70.5 ≈ 1.67 × 10^21 jumps expected | ~51 million jumps/s | ~1,000,000 years |

- **#71 really is a lottery.** Every key you check has the same small chance of being the right
  one, so a lucky early hit is possible. At 1 billion keys/s a full day of searching gives roughly
  a **1 in 14 million** chance, about the same as one ticket in a national lottery.
- **#140 is not a lottery.** Kangaroo collisions almost never happen before a sizeable fraction of
  the expected work is done. Running it on one machine is purely educational.

## Project layout

```
btcpuzzle/
├── btcpuzzle/                  Python package (run with: python -m btcpuzzle <command>)
│   ├── __main__.py             command dispatcher
│   ├── config.py               puzzle definitions (#20 test, #71, #140) and output paths
│   ├── crypto.py               pure-Python secp256k1, hash160, Base58, WIF
│   ├── report.py               console formatting, nvidia-smi telemetry, saving found keys
│   ├── notify.py               optional SMTP progress e-mails
│   ├── opencl.py               OpenCL device selection, kernel loading, data layout helpers
│   ├── brute_cpu.py            #71 brute force, CPU (multiprocessing)
│   ├── brute_gpu.py            #71 brute force, GPU
│   ├── kangaroo.py             #140 Pollard's kangaroo, GPU
│   ├── control.py              stop requests and machine-readable events for the desktop app
│   ├── i18n.py                 languages: picks the text, formats numbers, durations and odds
│   ├── chain.py                prize check: balance of a puzzle address from a public explorer
│   ├── feedback.py             "Message the author" client (talks to packaging/feedback/apps_script.gs)
│   ├── gui/                    desktop app (PySide6)
│   │   ├── app.py              pages, top bar (mode / language / theme), main window
│   │   ├── runner.py           runs a CLI command in a child process, reads its events
│   │   ├── style.py            day / night themes, style sheet, icon
│   │   ├── i18n.py, story.py   remembered choices; long texts (story, key-found message)
│   │   ├── feedback_dialog.py  "Message the author" form
│   │   ├── donate.py           "Tip the author" (Solana address + QR code)
│   │   ├── sound.py            the key-found fanfare, synthesized at run time
│   │   └── assets/             solana_qr.png
│   └── kernels/                OpenCL C sources
│       ├── field.cl            arithmetic mod p (shared)
│       ├── hash160.cl          SHA-256 + RIPEMD-160 of a compressed public key
│       ├── brute.cl            brute-force search kernel
│       └── kangaroo.cl         kangaroo hop kernel
├── packaging/                  Windows installer: PyInstaller spec, Inno Setup script, build.ps1;
│                               feedback/apps_script.gs is the e-mail relay for the feedback form
├── tests/test_crypto.py        unit tests (known vectors, puzzle data consistency)
├── tests/test_control.py       end-to-end tests of the desktop-app protocol
├── tests/test_feedback.py      feedback client against a fake relay
├── tests/test_chain.py         prize check against a fake block explorer
├── tests/test_i18n.py          languages: text choice, Traditional Chinese wording, numbers
├── tests/test_donate.py        the tip address is a well-formed Solana address
├── output/                     created at runtime, git-ignored (found keys, DP store)
├── .github/workflows/ci.yml    CI: unit tests + CPU self-test
├── requirements.txt            pip dependencies
├── environment.yml             conda environment (same packages as requirements.txt)
├── CHANGELOG.md                what changed in each version
├── LICENSE                     MIT
└── README.md
```

## Installation

You need Python 3.8 or newer. For the GPU commands you also need an OpenCL-capable GPU driver.
NVIDIA drivers include OpenCL, so you don't need the CUDA toolkit. AMD and Intel GPU drivers
work as well.

```bash
git clone https://github.com/linglz93/btcpuzzle.git
cd btcpuzzle

# Option A: conda / Anaconda (creates an environment named "btcpuzzle")
conda env create -f environment.yml
conda activate btcpuzzle

# Option B: venv
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt  # numpy + pyopencl (GPU commands), PySide6 + opencc (desktop app)
```

Tested with Python 3.11, numpy 2.4 and pyopencl 2026.1 on Windows 11 with an NVIDIA driver.

If you see `This Python build has no RIPEMD-160`, run `pip install pycryptodome`.

Run every command from the project root. `python -m btcpuzzle --version` prints the version.

**Just want the app?** Download `BTCPuzzle-Setup-<version>.exe` from the Releases page (when
available) or [build it yourself](#building-the-installer).

## Usage

Recommended order: **list devices → self-test → benchmark → real run.**

### #71 on the GPU

```bash
python -m btcpuzzle brute-gpu --list        # list OpenCL devices
python -m btcpuzzle brute-gpu --test        # 3 self-tests, all must say PASS
python -m btcpuzzle brute-gpu --bench       # tries GRP/thread combinations, prints the best command
python -m btcpuzzle brute-gpu --threads 131072 --grp 512    # real run with the benchmarked settings
```

| Option | Default | Meaning |
|---|---|---|
| `--device N` | biggest NVIDIA GPU | device index from `--list` |
| `--threads N` | 65536 | parallel GPU threads |
| `--grp N` | 256 | keys per group per thread (one modular inversion shared by the group) |

Every 10 seconds the search prints its speed, GPU temperature, clock and power (from
`nvidia-smi`, if available) and the odds so far. It also runs a **spot check**: one thread's
current point is read back and recomputed on the CPU. If you ever see `CHECK FAILED`, the GPU is
computing wrong results (usually overheating or an unstable overclock).

Each run starts at a new random key, so restarting doesn't waste anything: every run is a new,
independent ticket. Stop with **Ctrl+C**.

### #71 on the CPU

```bash
python -m btcpuzzle brute-cpu --test        # solves the public puzzle #20 in a few seconds
python -m btcpuzzle brute-cpu               # real run on all cores
python -m btcpuzzle brute-cpu --workers 4   # use 4 processes
```

This is thousands of times slower than the GPU version. It's useful as a readable reference
implementation and for machines without a GPU.

### #140 with Pollard's kangaroo

```bash
python -m btcpuzzle kangaroo --test         # solves planted keys in 28- and 36-bit ranges
python -m btcpuzzle kangaroo --bench        # jump speed
python -m btcpuzzle kangaroo                # real run
python -m btcpuzzle kangaroo --email        # real run + hourly e-mail reports
```

Distinguished points are appended to `output/dp_140.dat`. After a restart they are loaded
automatically, so work is never lost. **Keep that file if you want to keep your progress.**

### Are the prizes still there?

```bash
python -m btcpuzzle prize
# #71   1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU  prize still there: 7.10198782 BTC  (mempool.space)
# #140  1QKBaU6WAeycb3DbKbLBkX7vJiaS8r42Xo  prize still there: 14.0000288 BTC  (mempool.space)
```

It asks mempool.space (or, if that fails, blockstream.info) for the balance of the two public
addresses. Only those addresses are sent. "Moving" means a spend is waiting in the mempool: the
puzzle has most likely just been solved.

## Desktop app

`python -m btcpuzzle gui` (needs `pip install PySide6`), or install `BTCPuzzle-Setup-<version>.exe`
and start "比特币谜题 BTCPuzzle" from the Start menu.

The bar at the top right of every page holds:

- **Beginner / Expert:** in beginner mode (default) the log explains each step in plain words
  in the app's language: which GPUs were found, whether each self-test check passed, how fast each
  setting was in the speed test and which one won, then a progress line every 10 seconds. Expert
  mode shows the program's raw output (in English) and the GPU settings (threads, GRP). Both logs
  are recorded all the time, so switching loses nothing.
- **Language:** English (default), 简体中文, 繁體中文 or Français. Traditional Chinese is converted
  from the Simplified texts with OpenCC (`opencc-python-reimplemented`, Taiwan wording); without
  that package it shows Simplified Chinese. Switching keeps every result, the logs and the settings,
  and works even while a search runs.
- **Day / night switch:** a light theme (default) and a dark theme with Bitcoin orange. It can be
  flipped at any time, also during a search.

All three choices are remembered. The command line uses `BTCPUZZLE_LANG` (`en`, `zh_CN`, `zh_TW`, `fr`;
default `en`), for example `$env:BTCPUZZLE_LANG = "zh_CN"` in PowerShell.

1. **Home.** A note from the author with a "Message the author" form, and three buttons:
   "What is the Bitcoin Puzzle?" (the history of the puzzle and a reality check),
   "Choose a puzzle" and "Quit".
2. **Choose a puzzle.** #71 (brute force) or #140 (kangaroo). **Check the prizes** looks up both
   addresses on mempool.space (fallback blockstream.info) and shows, per puzzle, whether the prize
   is still there, is being moved right now (an unconfirmed spend: probably just solved), or has
   been claimed. Only the public addresses are sent; nothing is looked up unless you click.
3. **#71.** Pick CPU or GPU. CPU: press start, it runs on all cores (adjustable). GPU: ① detect
   the GPU, ② self-test, ③ optional benchmark (fills in the fastest threads/GRP), then start.
4. **#140.** ① detect the GPU, ② self-test, ③ optional speed test, then start or resume.

While a search runs, the dashboard (speed, keys checked, odds, GPU temperature, spot check)
refreshes every 10 seconds and the log is shown next to it. **Stop** asks the search to finish its
current batch, exactly like Ctrl+C, and then shows a summary (time searched, keys checked or
kangaroo jumps, share of the search space) with a reminder that this is a learning tool.

If a key is found, the app plays a short fanfare (synthesized by `gui/sound.py`) and explains how
to claim the coins safely: never share the key, don't broadcast the spend publicly, submit it
privately to a mining pool. The finder may contact the author through the message form for help;
the key itself is never needed, and the form warns if a message looks like it contains a key.

**Tip the author** (home page) shows a Solana address with its QR code for voluntary tips in SOL
or USDC.

The app doesn't compute anything itself. It runs the same CLI commands in a child process
(`btcpuzzle-cli.exe` in the installed app) with `BTCPUZZLE_GUI=1`. In that mode the commands
also print events as `@@{json}` lines, and they stop when they read `stop` on stdin or when stdin
closes, so a search never outlives the app. A GPU driver crash can't take the window down.

The installed app keeps its output (found keys, `dp_140.dat`) in `%LOCALAPPDATA%\BTCPuzzle\output`,
because the program folder may not be writable. Set `BTCPUZZLE_OUTPUT` to use a different folder.

Uninstall from Settings → Apps or the Start menu. It removes the program, its shortcuts and its
settings, and asks you to close the app first if it is running. The output folder is kept on
purpose (it may hold a found key or months of kangaroo progress); the uninstaller says where it is.

### Feedback form

The home page has a "Message the author" form (name, e-mail, optional phone, message). Each
message gets a ticket number made of the local date and time plus four random characters, for
example `BP-20261224-153012-K7QF`. The sender sees it, a copy is saved in `output/feedback/`,
and it is the subject of the e-mail you receive.

**Your e-mail address is not in the app or in this repository.** The app posts the message over
HTTPS to a small Google Apps Script web app that you deploy under your own Google account. The
script reads the address from its Script Properties and forwards the message with
`MailApp.sendEmail`. It sets Reply-To to the sender, so you can just press "Reply" in Gmail.
Replying does show the sender the address you reply from, so you may want a separate address
for support.

1. Open <https://script.google.com>, create a project, and replace its code with
   [packaging/feedback/apps_script.gs](packaging/feedback/apps_script.gs).
2. Project Settings → Script Properties: add `FEEDBACK_TO` = your address and `FEEDBACK_TOKEN` = a
   long random string.
3. Deploy → New deployment → type "Web app", Execute as "Me", Who has access "Anyone" → Deploy,
   allow the permissions it asks for, and copy the web app URL.
4. Create `btcpuzzle/feedback.json` (git-ignored, never commit it):
   `{"url": "https://script.google.com/macros/s/.../exec", "token": "<the same random string>"}`
5. Rebuild the installer. `build.ps1` bundles the file; without it the form is disabled.

The URL and token can be extracted from the installed app, so anyone determined could send you
messages outside the app. The script accepts at most 20 messages per hour in total and checks the
token and the field lengths. If it's ever abused, create a new deployment and a new token.

### Building the installer

```powershell
pip install -r requirements.txt -r packaging/requirements.txt   # + PyInstaller, PySide6
winget install JRSoftware.InnoSetup                             # once
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Python <path to python.exe>
```

The script runs the unit tests, builds `build\dist\BTCPuzzle\` with PyInstaller (the app and
the CLI share one folder), self-tests the bundled CLI and then writes
`dist\BTCPuzzle-Setup-<version>.exe` (about 30 MB). Without Inno Setup it stops after the
folder, which already runs as is. The installer is not code-signed, so Windows SmartScreen
will warn on first run ("More info" → "Run anyway").

## E-mail notifications (kangaroo only)

Credentials are read from environment variables. **Never put them in the code or commit them.**
For Gmail, create an [App password](https://myaccount.google.com/apppasswords) (requires 2-step
verification).

| Variable | Required | Default |
|---|---|---|
| `PUZZLE_SMTP_USER` | yes | |
| `PUZZLE_SMTP_PASS` | yes | |
| `PUZZLE_EMAIL_TO` | no | same as `PUZZLE_SMTP_USER` |
| `PUZZLE_SMTP_HOST` | no | `smtp.gmail.com` |
| `PUZZLE_SMTP_PORT` | no | `465` (SSL) |

```powershell
# Windows PowerShell (current session)
$env:PUZZLE_SMTP_USER = "you@gmail.com"
$env:PUZZLE_SMTP_PASS = "your-app-password"
python -m btcpuzzle kangaroo --email-test
```

```bash
# Linux / macOS
export PUZZLE_SMTP_USER="you@gmail.com"
export PUZZLE_SMTP_PASS="your-app-password"
python -m btcpuzzle kangaroo --email-test
```

E-mails never contain a private key.

## How it works

**Brute force (`brute_gpu.py`, `kernels/brute.cl`).** Each GPU thread owns a contiguous slice of
2^40 keys. A thread starts from point `P = k·G` and computes the next `GRP` points
`P+1G … P+GRP·G` with affine additions against a precomputed table. All `GRP` additions share
**one** field inversion (Montgomery's batch-inversion trick). Each point is compressed and hashed
(SHA-256 then RIPEMD-160) and compared with the target hash160. The SHA-256 message schedule is
specialised for the fixed 33-byte input. Each launch is sized to take about 0.25 s, which keeps
the desktop responsive and avoids the Windows GPU watchdog (TDR).

**Kangaroo (`kangaroo.py`, `kernels/kangaroo.cl`).** Half the threads are *tame* kangaroos that
start at known keys `a + d`. The other half are *wild* kangaroos that start at `Q + d·G`, where
`Q` is the target public key. Each step jumps by `2^i · G`, with `i` taken from the current x
coordinate, so two kangaroos that land on the same point follow the same path from then on.
Points whose x has 30 low zero bits are *distinguished*: the GPU reports them, and the host stores
them together with the distance travelled. When a tame and a wild kangaroo hit the same DP,
`k = a + d_tame − d_wild`. The key is then verified with `k·G == Q` before it's reported.

Every GPU result is re-checked on the CPU with the pure-Python implementation in `crypto.py`.

## If you ever find a key

The program writes it **only** to `output/FOUND_KEY_<N>.txt` and never prints it on screen.

1. **Don't tell anyone, don't paste it anywhere** (no chat, no AI assistant, no website, no
   GitHub issue). Anyone who has the key can take the coins.
2. **Don't commit the file.** The `output/` folder is in `.gitignore`. Keep it that way.
3. **Don't broadcast the sweep transaction through a normal wallet or the public mempool.**
   Spending reveals the public key. A 71-bit key can then be recovered with a kangaroo search in
   seconds, and bots watching the mempool will race you with a higher-fee replacement
   transaction. Submit the transaction privately and directly to a miner, for example
   through MARA Slipstream.
4. Move the coins to a fresh wallet that you control and that has never been exposed.

If you trust the author, you can ask for help through the app's "Message the author" form. Help
never requires the private key: the transaction is signed on your own computer. Until it is
mined, anyone who sees the signed transaction can recover a #71 key too, so share it only with
someone you trust.

## Can this run on GitHub (Actions)?

**Not for the search itself. Use GitHub only to store the code and run CI.**

- **It's against GitHub's terms.** GitHub's Actions terms forbid using runners for
  cryptocurrency mining and for heavy compute unrelated to building and testing the project.
  Running a key search there can get your account suspended.
- **It's pointless.** Free runners have no GPU and a 6-hour job limit. Pure-Python CPU speed
  there is millions of times slower than one gaming GPU.
- **It's dangerous.** In a public repository the workflow logs and artifacts are public. A found
  key could leak to anyone watching.

What the included workflow does: on every push it runs the unit tests and the CPU self-test
(solving the already-public puzzle #20) to make sure nothing is broken. To run the real search,
use your own computer.

## Development

```bash
python -m unittest discover -s tests -v     # unit tests (no GPU needed)
python -m btcpuzzle brute-cpu --test        # end-to-end CPU check
python -m btcpuzzle brute-gpu --test        # end-to-end GPU check
python -m btcpuzzle kangaroo --test
python -m btcpuzzle prize                   # online prize check
```

Bump `__version__` in `btcpuzzle/__init__.py` for a new version (the installer takes its version
from there), add a section to [CHANGELOG.md](CHANGELOG.md), and tag the commit `v<version>`.

Ideas for improvement:

- Kangaroo: batch the inversions across kangaroos. Right now each jump does a full inversion,
  which makes it much slower than brute force per operation.
- Brute force: use the curve's endomorphism and symmetry to check more keys per inversion.
- Brute force: use `--puzzle N` to target other unsolved puzzles.

## Tip the author

btcpuzzle is free. If it helped you and you'd like to say thanks, tips in **SOL or USDC on the
Solana network** are welcome (entirely voluntary):

```
6Uh6YXj1VqJuDPhCnDoQzwVaJqnAvgSED9iCSX3Geii6
```

Send on **Solana** only. When withdrawing from an exchange, pick the Solana network, not ERC-20,
TRC-20 or any other, or the funds are lost. The app's home page shows the same address as a QR
code ("Tip the author").

## License

[MIT](LICENSE) © 2026 linglz93

## Disclaimer

For educational purposes. The puzzle addresses were funded by their creator as a public challenge
of key-search ability. Never use these techniques against keys or addresses that aren't part of
such a public challenge.
