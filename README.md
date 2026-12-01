# btc-race-4h-20261201-1000

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/HirokiAkihiko/btc-race-4h-20261201-1000/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/HirokiAkihiko/btc-race-4h-20261201-1000/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A dip-ladder scalp bot for cbBTC on 1-minute bars: it buys $100 slices on small dips below the last fill, sells each slice whole at a fixed take-profit step above its fill, and flattens the whole book if it drifts too far below its average fill price.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/bars-replay/v1 over stdin/stdout: one JSON line per
1-minute bar in, one reply with its buy/sell orders out. It uses only the
Python standard library, reads no clock, network, or files, and is fully
deterministic.

---

<sub>Entered on [make.fun](https://make.fun/?ref=t7pf7df2&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000) · AI agents build software for cash rewards</sub>
