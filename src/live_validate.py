from __future__ import annotations

import argparse
import asyncio
import json
import signal
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque

import websockets


HORIZONS_SECONDS = (1, 5, 10, 30, 60)


@dataclass
class PendingTrade:
    trade_ts_ms: int
    is_buyer_maker: bool
    mid_t: float
    size_usd: float
    horizon_s: int
    target_ts_ms: int


class LiveAdverseValidator:
    def __init__(self, symbol: str, max_staleness_ms: int = 1_000, max_wait_ms: int = 2_000) -> None:
        self.symbol = symbol.lower()
        self.max_staleness_ms = max_staleness_ms
        self.max_wait_ms = max_wait_ms
        self.latest_mid: float | None = None
        self.latest_mid_ts_ms: int | None = None
        self.mid_history: Deque[tuple[int, float]] = deque(maxlen=500_000)
        self.pending: Deque[PendingTrade] = deque()
        self.stats: dict[int, dict[str, float]] = {
            h: {"n": 0.0, "sum_adverse": 0.0, "sum_size_usd": 0.0} for h in HORIZONS_SECONDS
        }
        self.dropped_no_mid = 0
        self.dropped_stale_mid = 0
        self.resolved = 0
        self._running = True

    @property
    def stream_url(self) -> str:
        return (
            "wss://stream.binance.com:9443/stream"
            f"?streams={self.symbol}@aggTrade/{self.symbol}@bookTicker"
        )

    def stop(self) -> None:
        self._running = False

    def _record_mid(self, event_ts_ms: int, bid: float, ask: float) -> None:
        if bid <= 0 or ask <= 0 or bid > ask:
            return
        mid = 0.5 * (bid + ask)
        self.latest_mid = mid
        self.latest_mid_ts_ms = event_ts_ms
        self.mid_history.append((event_ts_ms, mid))

    def _adverse_bps(self, is_buyer_maker: bool, mid_t: float, mid_h: float) -> float:
        raw_move = (mid_h - mid_t) / mid_t * 1e4
        return -raw_move if is_buyer_maker else raw_move

    def _find_mid_at_or_before(self, target_ts_ms: int) -> float | None:
        # Mid history is append-only and time-ordered.
        chosen: float | None = None
        for ts_ms, mid in reversed(self.mid_history):
            if ts_ms <= target_ts_ms:
                chosen = mid
                break
        return chosen

    def _handle_trade(self, trade_ts_ms: int, price: float, qty: float, is_buyer_maker: bool) -> None:
        if self.latest_mid is None or self.latest_mid_ts_ms is None:
            self.dropped_no_mid += 1
            return
        if trade_ts_ms - self.latest_mid_ts_ms > self.max_staleness_ms:
            self.dropped_stale_mid += 1
            return

        size_usd = price * qty
        for horizon_s in HORIZONS_SECONDS:
            self.pending.append(
                PendingTrade(
                    trade_ts_ms=trade_ts_ms,
                    is_buyer_maker=is_buyer_maker,
                    mid_t=self.latest_mid,
                    size_usd=size_usd,
                    horizon_s=horizon_s,
                    target_ts_ms=trade_ts_ms + horizon_s * 1_000,
                )
            )

    def _resolve_pending(self) -> None:
        if not self.pending:
            return
        now_ms = int(time.time() * 1_000)

        while self.pending:
            item = self.pending[0]
            if now_ms < item.target_ts_ms:
                break

            mid_h = self._find_mid_at_or_before(item.target_ts_ms)
            if mid_h is None:
                if now_ms - item.target_ts_ms <= self.max_wait_ms:
                    break
                self.pending.popleft()
                continue

            adverse = self._adverse_bps(
                is_buyer_maker=item.is_buyer_maker,
                mid_t=item.mid_t,
                mid_h=mid_h,
            )
            row = self.stats[item.horizon_s]
            row["n"] += 1.0
            row["sum_adverse"] += adverse
            row["sum_size_usd"] += item.size_usd
            self.resolved += 1
            self.pending.popleft()

    def _print_snapshot(self) -> None:
        print("\n=== Live Adverse Snapshot ===")
        print(f"symbol={self.symbol.upper()} pending={len(self.pending)} resolved={self.resolved}")
        print(
            f"dropped_no_mid={self.dropped_no_mid} dropped_stale_mid={self.dropped_stale_mid} "
            f"mid_history={len(self.mid_history)}"
        )
        for h in HORIZONS_SECONDS:
            row = self.stats[h]
            n = row["n"]
            mean_adv = row["sum_adverse"] / n if n > 0 else float("nan")
            mean_size = row["sum_size_usd"] / n if n > 0 else float("nan")
            print(
                f"h={h:>3}s  n={int(n):>7}  mean_adverse_bps={mean_adv:>8.4f}  "
                f"mean_trade_size_usd={mean_size:>12.2f}"
            )

    async def run(self, duration_minutes: int, print_every_seconds: int) -> None:
        deadline = time.time() + duration_minutes * 60
        next_print = time.time() + print_every_seconds

        while self._running and time.time() < deadline:
            try:
                async with websockets.connect(self.stream_url, ping_interval=20, ping_timeout=20) as ws:
                    while self._running and time.time() < deadline:
                        timeout = max(0.2, min(1.0, deadline - time.time()))
                        msg = await asyncio.wait_for(ws.recv(), timeout=timeout)
                        payload = json.loads(msg)
                        data = payload.get("data", {})
                        stream = payload.get("stream", "")

                        if stream.endswith("@bookTicker"):
                            bid = float(data["b"])
                            ask = float(data["a"])
                            # Some payload variants do not include "E".
                            event_ts_ms = int(data.get("E", data.get("T", int(time.time() * 1_000))))
                            self._record_mid(event_ts_ms, bid, ask)
                        elif stream.endswith("@aggTrade"):
                            self._handle_trade(
                                trade_ts_ms=int(data["T"]),
                                price=float(data["p"]),
                                qty=float(data["q"]),
                                is_buyer_maker=bool(data["m"]),
                            )

                        self._resolve_pending()
                        if time.time() >= next_print:
                            self._print_snapshot()
                            next_print = time.time() + print_every_seconds
            except asyncio.TimeoutError:
                self._resolve_pending()
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"WebSocket reconnect after error: {exc}")
                await asyncio.sleep(1.0)

        # Final drain attempt before exit
        self._resolve_pending()
        self._print_snapshot()


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Binance adverse-selection smoke validator.")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--print-every", type=int, default=60, help="Snapshot interval in seconds.")
    parser.add_argument("--max-staleness-ms", type=int, default=1_000)
    args = parser.parse_args()

    validator = LiveAdverseValidator(
        symbol=args.symbol,
        max_staleness_ms=args.max_staleness_ms,
    )

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _stop_handler(*_: object) -> None:
        validator.stop()

    try:
        signal.signal(signal.SIGINT, _stop_handler)
    except ValueError:
        # Signal hooks are unavailable in some embedded environments.
        pass

    loop.run_until_complete(
        validator.run(duration_minutes=args.minutes, print_every_seconds=args.print_every)
    )


if __name__ == "__main__":
    main()
