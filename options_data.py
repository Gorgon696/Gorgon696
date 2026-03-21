"""
期权链数据获取与分析模块
"""
import logging
from typing import List, Optional

import pandas as pd
from ib_insync import IB, Stock, Option, Contract

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 期权链结构数据
# ---------------------------------------------------------------------------

def fetch_option_chain(ib: IB, underlying: Stock) -> pd.DataFrame:
    """
    获取标的的期权链（到期日 + 行权价列表），返回 DataFrame。
    列: exchange, underlyingConId, tradingClass, multiplier, expirations, strikes
    """
    ib.qualifyContracts(underlying)
    chains = ib.reqSecDefOptParams(
        underlying.symbol, "", underlying.secType, underlying.conId
    )
    if not chains:
        logger.warning("未获取到 %s 的期权链数据。", underlying.symbol)
        return pd.DataFrame()

    rows = []
    for chain in chains:
        rows.append({
            "exchange":        chain.exchange,
            "underlyingConId": chain.underlyingConId,
            "tradingClass":    chain.tradingClass,
            "multiplier":      chain.multiplier,
            "expirations":     sorted(chain.expirations),
            "strikes":         sorted(chain.strikes),
        })
    df = pd.DataFrame(rows)
    logger.info("获取到 %d 个期权序列。", len(df))
    return df


def get_expirations(chain_df: pd.DataFrame, exchange: str = "SMART") -> List[str]:
    """从期权链 DataFrame 中提取指定交易所的所有到期日列表（排序）。"""
    sub = chain_df[chain_df["exchange"] == exchange]
    if sub.empty:
        sub = chain_df.iloc[:1]
    return sub.iloc[0]["expirations"]


def get_strikes(chain_df: pd.DataFrame, exchange: str = "SMART") -> List[float]:
    """从期权链 DataFrame 中提取指定交易所的所有行权价列表（排序）。"""
    sub = chain_df[chain_df["exchange"] == exchange]
    if sub.empty:
        sub = chain_df.iloc[:1]
    return sub.iloc[0]["strikes"]


# ---------------------------------------------------------------------------
# 批量获取期权报价
# ---------------------------------------------------------------------------

def build_option_contracts(
    symbol: str,
    expiration: str,
    strikes: List[float],
    rights: List[str] = ("C", "P"),
    exchange: str = "SMART",
    currency: str = config.DEFAULT_CURRENCY,
    trading_class: str = "",
) -> List[Option]:
    """
    构建一批期权合约对象。

    参数
    ----
    expiration   : 到期日，格式 'YYYYMMDD'
    strikes      : 行权价列表
    rights       : ['C'] / ['P'] / ['C', 'P']
    trading_class: 可选，例如 'SPY' 或 'SPXW'
    """
    contracts = []
    for strike in strikes:
        for right in rights:
            opt = Option(
                symbol,
                expiration,
                strike,
                right,
                exchange,
                currency=currency,
                tradingClass=trading_class,
            )
            contracts.append(opt)
    return contracts


def fetch_option_quotes(
    ib: IB,
    contracts: List[Option],
    timeout: float = 10.0,
) -> pd.DataFrame:
    """
    批量获取期权报价（bid/ask/iv/delta/gamma/theta/vega）。
    返回 DataFrame，每行对应一个期权合约。
    """
    # 限定合约（过滤掉无效合约）
    valid = ib.qualifyContracts(*contracts)
    if not valid:
        logger.warning("没有有效的期权合约。")
        return pd.DataFrame()

    tickers = ib.reqTickers(*valid)

    rows = []
    for t in tickers:
        c = t.contract
        greek = t.modelGreeks or t.lastGreeks
        rows.append({
            "symbol":     c.symbol,
            "expiration": c.lastTradeDateOrContractMonth,
            "strike":     c.strike,
            "right":      c.right,
            "bid":        t.bid,
            "ask":        t.ask,
            "mid":        round((t.bid + t.ask) / 2, 4) if t.bid and t.ask else None,
            "last":       t.last,
            "volume":     t.volume,
            "openInterest": t.callOpenInterest if c.right == "C" else t.putOpenInterest,
            "impliedVol": greek.impliedVol if greek else None,
            "delta":      greek.delta      if greek else None,
            "gamma":      greek.gamma      if greek else None,
            "theta":      greek.theta      if greek else None,
            "vega":       greek.vega       if greek else None,
            "undPrice":   greek.undPrice   if greek else None,
        })

    df = pd.DataFrame(rows)
    logger.info("获取到 %d 个期权报价。", len(df))
    return df


# ---------------------------------------------------------------------------
# 期权链透视表（按行权价 × 到期日展示）
# ---------------------------------------------------------------------------

def pivot_iv(quotes_df: pd.DataFrame, metric: str = "impliedVol") -> pd.DataFrame:
    """
    将期权报价 DataFrame 转换为隐含波动率（或其他指标）的透视表。
    行 = strike，列 = expiration，子列 = C/P。
    """
    if quotes_df.empty:
        return pd.DataFrame()
    return quotes_df.pivot_table(
        index="strike",
        columns=["expiration", "right"],
        values=metric,
        aggfunc="mean",
    )


# ---------------------------------------------------------------------------
# 快速入口：一次性拉取某标的近月期权链
# ---------------------------------------------------------------------------

def fetch_nearest_chain(
    ib: IB,
    symbol: str,
    n_expirations: int = 3,
    atm_range: int = 10,
    exchange: str = "SMART",
    currency: str = config.DEFAULT_CURRENCY,
) -> pd.DataFrame:
    """
    获取标的最近 n 个到期日、ATM 附近 atm_range 个行权价的期权报价。

    参数
    ----
    symbol       : 标的代码，例如 'AAPL'
    n_expirations: 获取最近几个到期日
    atm_range    : ATM 上下各取几个行权价（共 2*atm_range+1 个）
    """
    underlying = Stock(symbol, exchange, currency)
    ib.qualifyContracts(underlying)

    # 获取当前价格（用于确定 ATM）
    snapshot = ib.reqMktData(underlying, "", snapshot=True)
    ib.sleep(2)
    spot = snapshot.last or snapshot.close or 0
    ib.cancelMktData(underlying)

    # 获取期权链元数据
    chain_df = fetch_option_chain(ib, underlying)
    if chain_df.empty:
        return pd.DataFrame()

    expirations = get_expirations(chain_df, exchange)[:n_expirations]
    all_strikes = get_strikes(chain_df, exchange)

    # 找 ATM 附近行权价
    if spot:
        all_strikes_sorted = sorted(all_strikes, key=lambda x: abs(x - spot))
        strikes = sorted(all_strikes_sorted[:2 * atm_range + 1])
    else:
        strikes = all_strikes[:2 * atm_range + 1]

    all_quotes = []
    for exp in expirations:
        contracts = build_option_contracts(
            symbol, exp, strikes, rights=["C", "P"],
            exchange=exchange, currency=currency,
        )
        quotes = fetch_option_quotes(ib, contracts)
        if not quotes.empty:
            all_quotes.append(quotes)

    if not all_quotes:
        return pd.DataFrame()

    result = pd.concat(all_quotes, ignore_index=True)
    logger.info("共获取到 %d 条期权报价记录。", len(result))
    return result
