"""
实时行情数据订阅模块
"""
import asyncio
import logging
from typing import Callable, List, Optional

import pandas as pd
from ib_insync import IB, Contract, Ticker

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 单次快照
# ---------------------------------------------------------------------------

def get_snapshot(ib: IB, contract: Contract) -> dict:
    """
    获取单次行情快照（不持续订阅）。
    返回包含 bid/ask/last/volume 等字段的字典。
    """
    ib.qualifyContracts(contract)
    ticker = ib.reqMktData(contract, config.GENERIC_TICKS, snapshot=True, regulatorySnapshot=False)
    ib.sleep(2)  # 等待数据推送

    result = {
        "symbol":   contract.symbol,
        "bid":      ticker.bid,
        "bidSize":  ticker.bidSize,
        "ask":      ticker.ask,
        "askSize":  ticker.askSize,
        "last":     ticker.last,
        "lastSize": ticker.lastSize,
        "close":    ticker.close,
        "volume":   ticker.volume,
        "halted":   ticker.halted,
        "timestamp": pd.Timestamp.now(),
    }

    ib.cancelMktData(contract)
    return result


def get_snapshots(ib: IB, contracts: List[Contract]) -> pd.DataFrame:
    """批量获取多个合约的行情快照，返回 DataFrame。"""
    rows = [get_snapshot(ib, c) for c in contracts]
    return pd.DataFrame(rows).set_index("symbol")


# ---------------------------------------------------------------------------
# 持续订阅（基于回调）
# ---------------------------------------------------------------------------

class RealtimeSubscriber:
    """
    持续订阅一批合约的实时行情，通过回调函数处理每次 tick 更新。

    用法示例
    --------
    def on_tick(ticker):
        print(ticker.contract.symbol, ticker.last)

    with IBClient() as client:
        sub = RealtimeSubscriber(client.ib)
        sub.subscribe([contract1, contract2], callback=on_tick)
        client.ib.run()          # 进入事件循环直到 Ctrl-C
    """

    def __init__(self, ib: IB):
        self.ib = ib
        self._tickers: List[Ticker] = []

    def subscribe(
        self,
        contracts: List[Contract],
        callback: Optional[Callable[[Ticker], None]] = None,
    ) -> None:
        self.ib.qualifyContracts(*contracts)
        for contract in contracts:
            ticker = self.ib.reqMktData(contract, config.GENERIC_TICKS, snapshot=False)
            self._tickers.append(ticker)
            if callback:
                ticker.updateEvent += callback
            logger.info("已订阅: %s", contract.symbol)

    def unsubscribe_all(self) -> None:
        for ticker in self._tickers:
            self.ib.cancelMktData(ticker.contract)
            logger.info("已取消订阅: %s", ticker.contract.symbol)
        self._tickers.clear()

    def latest_df(self) -> pd.DataFrame:
        """返回当前所有已订阅合约的最新行情 DataFrame。"""
        rows = []
        for t in self._tickers:
            rows.append({
                "symbol":  t.contract.symbol,
                "bid":     t.bid,
                "ask":     t.ask,
                "last":    t.last,
                "volume":  t.volume,
                "close":   t.close,
            })
        return pd.DataFrame(rows).set_index("symbol")


# ---------------------------------------------------------------------------
# 实时 K 线（5 秒聚合）
# ---------------------------------------------------------------------------

def subscribe_realtime_bars(
    ib: IB,
    contract: Contract,
    callback: Optional[Callable] = None,
    what_to_show: str = "TRADES",
    use_rth: bool = True,
) -> object:
    """
    订阅 5 秒实时 K 线（reqRealTimeBars）。
    返回 RealTimeBarList 对象，可通过 updateEvent 注册回调。
    """
    ib.qualifyContracts(contract)
    bars = ib.reqRealTimeBars(contract, 5, what_to_show, use_rth)
    if callback:
        bars.updateEvent += callback
    logger.info("已订阅 %s 的实时 5 秒 K 线。", contract.symbol)
    return bars
