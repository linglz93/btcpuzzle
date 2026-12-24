# btcpuzzle: Bitcoin puzzle #71 / #140 searcher

Python + OpenCL tools for searching the private keys of the Bitcoin "puzzle transaction" addresses:

| Command | Puzzle | Method | Hardware |
|---|---|---|---|
| `brute-cpu` | #71 | brute force over hash160 | CPU, pure Python, no extra packages |
| `brute-gpu` | #71 | brute force over hash160 | GPU (OpenCL) |
| `kangaroo`  | #140 | Pollard's kangaroo on the public key | GPU (OpenCL) |

> **Be realistic.** This is a lottery with terrible odds and a learning project for elliptic-curve
> cryptography and GPU programming. Do not expect to win, and do not buy hardware or pay for
> electricity or cloud time expecting a return. See [Reality check](#reality-check).

---

## Background

In 2015 someone published a transaction that funds a series of addresses whose private keys were
chosen to be deliberately small. **The private key of puzzle #N lies in the range `[2^(N-1), 2^N)`**.
Each unsolved puzzle #N now holds about **N / 10 BTC** (#71 holds 7.1 BTC, #140 holds 14 BTC).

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
│   └── kernels/                OpenCL C sources
│       ├── field.cl            arithmetic mod p (shared)
│       ├── hash160.cl          SHA-256 + RIPEMD-160 of a compressed public key
│       ├── brute.cl            brute-force search kernel
│       └── kangaroo.cl         kangaroo hop kernel
├── tests/test_crypto.py        unit tests (known vectors, puzzle data consistency)
├── output/                     created at runtime, git-ignored (found keys, DP store)
├── .github/workflows/ci.yml    CI: unit tests + CPU self-test
├── requirements.txt            pip dependencies
├── environment.yml             conda environment (same packages as requirements.txt)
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
pip install -r requirements.txt  # numpy + pyopencl (only needed for the GPU commands)
```

Tested with Python 3.11, numpy 2.4 and pyopencl 2026.1 on Windows 11 with an NVIDIA driver.

If you see `This Python build has no RIPEMD-160`, run `pip install pycryptodome`.

Run every command from the project root.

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
```

Ideas for improvement:

- Kangaroo: batch the inversions across kangaroos. Right now each jump does a full inversion,
  which makes it much slower than brute force per operation.
- Brute force: use the curve's endomorphism and symmetry to check more keys per inversion.
- Brute force: use `--puzzle N` to target other unsolved puzzles.

## License

[MIT](LICENSE) © 2026 linglz93

## Disclaimer

For educational purposes. The puzzle addresses were funded by their creator as a public challenge
of key-search ability. Never use these techniques against keys or addresses that aren't part of
such a public challenge.
