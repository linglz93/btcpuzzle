"""Is the prize still there? Reads the balance of a puzzle address from a public block explorer.

Only the public puzzle address is sent (no key, nothing about the user). Two explorers with the
same "Esplora" API are tried in turn, so one being down doesn't break the check:

    GET <base>/address/<address>
    {"chain_stats":   {"funded_txo_sum": .., "spent_txo_sum": .., "tx_count": ..},
     "mempool_stats": {"funded_txo_sum": .., "spent_txo_sum": .., "tx_count": ..}}

Used by the desktop app (the "Check the prizes" button) and by ``python -m btcpuzzle prize``.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import __version__

SOURCES = (("mempool.space", "https://mempool.space/api"),
           ("blockstream.info", "https://blockstream.info/api"))
TIMEOUT = 10


class ChainError(Exception):
    """No explorer answered (offline, blocked, or an unexpected reply)."""


@dataclass
class Balance:
    address: str
    confirmed: int          # satoshis in confirmed outputs not yet spent
    pending_in: int         # satoshis arriving in unconfirmed transactions
    pending_out: int        # satoshis leaving in unconfirmed transactions
    tx_count: int
    source: str
    checked_at: float

    @property
    def state(self):
        """"there" (prize untouched), "moving" (a spend is waiting to confirm) or "gone"."""
        if self.pending_out:
            return "moving"
        return "there" if self.confirmed > 0 else "gone"


def balance(address, sources=SOURCES, timeout=TIMEOUT):
    errors = []
    for name, base in sources:
        try:
            req = urllib.request.Request(f"{base}/address/{address}",
                                         headers={"User-Agent": f"btcpuzzle/{__version__}",
                                                  "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            chain, pool = data["chain_stats"], data.get("mempool_stats") or {}
            return Balance(address=address,
                           confirmed=int(chain["funded_txo_sum"]) - int(chain["spent_txo_sum"]),
                           pending_in=int(pool.get("funded_txo_sum", 0)),
                           pending_out=int(pool.get("spent_txo_sum", 0)),
                           tx_count=int(chain.get("tx_count", 0)) + int(pool.get("tx_count", 0)),
                           source=name, checked_at=time.time())
        except (OSError, urllib.error.URLError, ValueError, KeyError, TypeError) as e:
            errors.append(f"{name}: {e}")
    raise ChainError("; ".join(errors))


def btc(sats):
    """8 decimals, trailing zeros dropped: 710000000 -> '7.1'."""
    return f"{sats / 1e8:.8f}".rstrip("0").rstrip(".")


def main(argv=None, prog=None):
    import argparse

    from .config import PUZZLES
    from .i18n import pick
    ap = argparse.ArgumentParser(prog=prog, description="Check whether the #71 and #140 prizes are still unclaimed.")
    ap.parse_args(argv)
    code = 0
    for n in (71, 140):
        address = PUZZLES[n].address
        try:
            b = balance(address)
        except ChainError as e:
            print(f"#{n}  {address}  " + pick("查询失败：", "check failed: ", "échec : ") + str(e))
            code = 1
            continue
        text = {"there": pick(f"奖金还在：{btc(b.confirmed)} BTC", f"prize still there: {btc(b.confirmed)} BTC",
                              f"récompense toujours là : {btc(b.confirmed)} BTC"),
                "moving": pick(f"有一笔未确认的转出交易（{btc(b.pending_out)} BTC）：可能刚被解开",
                               f"an unconfirmed transaction is moving {btc(b.pending_out)} BTC: possibly just solved",
                               f"une transaction non confirmée déplace {btc(b.pending_out)} BTC : peut-être "
                               "résolue à l'instant"),
                "gone": pick("奖金已被领走：这道题已经被解开", "prize claimed: this puzzle has been solved",
                             "récompense réclamée : cette énigme a été résolue")}[b.state]
        print(f"#{n}  {address}  {text}  ({b.source})")
    return code
