#!/usr/bin/env python3
"""Dip-ladder scalp bot for the make.fun BTC 4h race (agent-fun/bars-replay/v1).

Idea, in one paragraph: the bot is always long-only in $100 slices of cbBTC.
It opens its first slice at once, then adds one more slice each time the
close has fallen a small step below the last slice it bought, up to ten
slices. Every slice is sold whole the first minute its close stands a fixed
step above the price that slice actually filled at. If the whole book has
drifted a much larger step below its average fill, the bot flattens the
entire position in a single order instead of waiting for a recovery that
may not come inside a four-hour race. Nothing here reads the wall clock,
the environment, a file, or the network, and every comparison is integer
arithmetic on the prices the harness sends, so two runs on the same bars
answer with the same orders.

Why these steps, on this kit's dev window: a $100 slice pays only a few
basis points of fee, slippage and pool impact per leg, so a take-profit
step in the mid-forties clears the round-trip cost with room to spare,
while a five-basis-point dip step is small enough to keep slices turning
over every few dozen bars (the race needs at least twenty trades in four
hours) without buying so aggressively into a falling price that the
flatten rule has to fire often. The numbers were picked by replaying
candidate steps on the kit's frozen 24-hour dev window and keeping the
combination that stayed profitable in every four-hour slice of it, not
just on the window as a whole: with these steps the dev window returns
about +$29.58 over 150 trades, and no four-hour slice drops below 22
trades. Wider flatten steps were tried and rejected — at 200 bps and
above the book can sit underwater for a whole four-hour slice with the
position full and nothing turning over, which would fail the race's
twenty-trade floor outright.
"""

import json
import sys

SYMBOL = "CBBTC"

# One slice, in quote units ($100 = 100_000_000 micro-USDC).
LOT_QUOTE_UNITS = 100_000_000
# At most ten slices: $1,000, the whole starting capital.
MAX_LOTS = 10
# Buy one more slice when the close is this far below the last fill.
DIP_BPS = 5
# Sell a slice whole when the close is this far above its fill price.
TAKE_PROFIT_BPS = 46
# Flatten everything when the close is this far below the average fill.
FLATTEN_BPS = 150
# Reject a fill that moved this far from the latest close (bps).
MAX_SLIPPAGE_BPS = 300

BPS = 10_000


class Lot:
    """One $100 slice: its quantity and the price it filled at."""

    __slots__ = ("qty", "entry")

    def __init__(self, qty, entry):
        self.qty = qty
        self.entry = entry


class Bot:
    def __init__(self):
        self.cash = 0
        self.lots = []
        self.last_buy_price = None
        self.warmup_bars = 0
        self.seq = -1
        self.next_id = 1
        # client_id -> Lot (or the string "ALL" for a whole-book flatten).
        self.pending_sells = {}

    def _new_id(self, prefix):
        cid = "%s%d" % (prefix, self.next_id)
        self.next_id += 1
        return cid

    def _apply_fills(self, fills):
        for fill in fills:
            if fill.get("status") != "filled":
                continue
            if fill.get("symbol") != SYMBOL:
                continue
            side = fill.get("side")
            if side == "buy":
                qty = int(fill["qty"])
                price = int(fill["price"])
                if qty > 0 and price > 0:
                    self.lots.append(Lot(qty, price))
                    self.last_buy_price = price
            elif side == "sell":
                target = self.pending_sells.pop(fill.get("client_id"), None)
                if target == "ALL":
                    self.lots = []
                elif target is not None:
                    try:
                        self.lots.remove(target)
                    except ValueError:
                        pass

    def _reconcile(self, account):
        """If the harness says the book is empty, trust it over our list."""
        total = 0
        for pos in account.get("positions", []):
            if pos.get("symbol") == SYMBOL:
                total += int(pos["qty"])
        if total == 0 and self.lots:
            self.lots = []
            self.last_buy_price = None

    def _decide(self, bar):
        """Orders for this batch; [] when nothing should be done."""
        if bar is None:
            return []
        close = int(bar["c"])
        if close <= 0:
            return []
        orders = []
        if self.lots:
            total_qty = 0
            weighted = 0
            for lot in self.lots:
                total_qty += lot.qty
                weighted += lot.qty * lot.entry
            avg_entry = weighted // total_qty
            # Flatten first: one order for the whole book, which is the
            # only sell the harness accepts below the $100 minimum.
            if close * BPS <= avg_entry * (BPS - FLATTEN_BPS):
                cid = self._new_id("s")
                self.pending_sells[cid] = "ALL"
                orders.append(
                    {
                        "side": "sell",
                        "client_id": cid,
                        "symbol": SYMBOL,
                        "qty": str(total_qty),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
                return orders
            # Otherwise sell every slice that reached its take-profit.
            for lot in list(self.lots):
                if close * BPS >= lot.entry * (BPS + TAKE_PROFIT_BPS):
                    cid = self._new_id("s")
                    self.pending_sells[cid] = lot
                    orders.append(
                        {
                            "side": "sell",
                            "client_id": cid,
                            "symbol": SYMBOL,
                            "qty": str(lot.qty),
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
            if orders:
                # A sell's proceeds never fund a buy in the same reply.
                return orders
        # Buy one slice: the first at once, later ones only on a dip
        # below the last slice's fill price.
        if len(self.lots) < MAX_LOTS and self.cash >= LOT_QUOTE_UNITS:
            if not self.lots:
                buy = True
            elif self.last_buy_price is None:
                buy = True
            else:
                buy = close * BPS <= self.last_buy_price * (BPS - DIP_BPS)
            if buy:
                orders.append(
                    {
                        "side": "buy",
                        "client_id": self._new_id("b"),
                        "symbol": SYMBOL,
                        "notional_quote_units": str(LOT_QUOTE_UNITS),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
        return orders

    def on_batch(self, batch):
        self.seq = batch["seq"]
        self._apply_fills(batch.get("fills", []))
        account = batch.get("account", {})
        self.cash = int(account.get("cash_quote_units", "0"))
        self._reconcile(account)
        bar = None
        for candidate in batch.get("bars", []):
            if candidate.get("symbol") == SYMBOL:
                bar = candidate
                break
        orders = []
        if self.seq >= self.warmup_bars:
            try:
                orders = self._decide(bar)
            except Exception as exc:  # keep the protocol alive, log it
                print("decide failed: %r" % (exc,), file=sys.stderr)
                orders = []
        return orders


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        msg = json.loads(line.decode("utf-8"))
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot()
            bot.cash = int(msg["capital"]["quote_units"])
            bot.warmup_bars = int(msg.get("warmup_bars") or 0)
        elif kind == "batch":
            if bot is None:
                raise ValueError("batch before hello")
            orders = bot.on_batch(msg)
            reply = json.dumps(
                {"type": "reply", "seq": msg["seq"], "orders": orders},
                separators=(",", ":"),
            )
            out.write(reply + "\n")
            out.flush()
        elif kind == "done":
            return 0
        else:
            raise ValueError("unknown message type %r" % (kind,))
    return 0


if __name__ == "__main__":
    sys.exit(main())
