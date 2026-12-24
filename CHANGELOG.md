# Changelog

Versions follow [Semantic Versioning](https://semver.org): MAJOR.MINOR.PATCH.

## 1.0.0 (2026-12-24)

The first desktop release.

### Desktop app (Windows installer)

- Home page with the author's note, "What is the Bitcoin Puzzle?" (the story of the puzzle) and
  "Choose a puzzle".
- #71 brute force on the CPU or GPU, #140 Pollard's kangaroo on the GPU, each with GPU detection,
  self-test, speed test and a live dashboard (speed, keys checked, odds, GPU temperature).
- **Beginner / Expert mode:** plain-language explanations of every step, or the raw program
  output and all GPU settings.
- **Languages:** English (default), 简体中文, 繁體中文 and Français. Switching keeps every result
  and works even during a search.
- **Day / night themes**, switchable at any time.
- **Prize check:** whether the #71 / #140 prizes are still there, being moved, or claimed.
- **After Stop:** a summary of the search (time, keys or jumps) and a word of encouragement.
- **Key found:** a fanfare, and step-by-step advice for claiming the coins safely.
- "Message the author" form with ticket numbers (the e-mail relay is set up separately) and
  "Tip the author" (Solana address and QR code).

### Command line

- New `prize` command and `--version`.
- Console output in the four languages (`BTCPUZZLE_LANG`).
- Machine-readable events and stop-on-request for the desktop app (`BTCPUZZLE_GUI=1`).

## 0.1.0 (2026-12-24)

The first upload: the command-line searchers `brute-cpu`, `brute-gpu` and `kangaroo`, with
self-tests, benchmarks, kangaroo progress saving and optional e-mail reports.
