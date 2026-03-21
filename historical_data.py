"""
历史 K 线数据获取与可视化模块
"""
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import mplfinance as mpf
import ta
from ib_insync import IB, Stock, Forex, Future, Contract

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 合约构建辅助函数
# ---------------------------------------------------------------------------

def make_stock(symbol: str, currency: str = config.DEFAULT_CURRENCY,
               exchange: str = config.DEFAULT_EXCHANGE) -> Stock:
    return Stock(symbol, exchange, currency)


def make_forex(pair: str) -> Forex:
    """pair 格式: 'EURUSD'"""
    base, quote = pair[:3], pair[3:]
    return Forex(pair, currency=quote)


def make_future(symbol: str, last_trade_date: str,
                exchange: str = "CME", currency: str = config.DEFAULT_CURRENCY) -> Future:
    """last_trade_date 格式: 'YYYYMM'"""
    return Future(symbol, lastTradeDateOrContractMonth=last_trade_date,
                  exchange=exchange, currency=currency)


# ---------------------------------------------------------------------------
# 历史数据获取
# ---------------------------------------------------------------------------

def fetch_bars(
    ib: IB,
    contract: Contract,
    duration: str = config.DEFAULT_DURATION,
    bar_size: str = config.DEFAULT_BAR_SIZE,
    what_to_show: str = config.DEFAULT_WHAT_TO_SHOW,
    end_date: str = "",
    use_rth: bool = True,
) -> pd.DataFrame:
    """
    获取历史 K 线数据，返回 DataFrame (index=datetime, columns=open/high/low/close/volume)。

    参数
    ----
    ib          : 已连接的 IB 实例
    contract    : IB 合约对象
    duration    : 时间跨度，例如 '1 Y', '6 M', '30 D'
    bar_size    : K 线周期，例如 '1 day', '1 hour', '5 mins'
    what_to_show: 数据类型，例如 'TRADES', 'MIDPOINT'
    end_date    : 结束时间，空字符串表示当前时间
    use_rth     : 是否只取正常交易时段数据
    """
    logger.info("请求 %s 历史数据  duration=%s  bar_size=%s", contract.symbol, duration, bar_size)
    ib.qualifyContracts(contract)

    bars = ib.reqHistoricalData(
        contract,
        endDateTime=end_date,
        durationStr=duration,
        barSizeSetting=bar_size,
        whatToShow=what_to_show,
        useRTH=use_rth,
        formatDate=1,
    )

    if not bars:
        logger.warning("未获取到数据，请检查合约或参数设置。")
        return pd.DataFrame()

    df = pd.DataFrame(
        {
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars],
        },
        index=pd.DatetimeIndex([b.date for b in bars], name="datetime"),
    )
    logger.info("共获取 %d 根 K 线。", len(df))
    return df


# ---------------------------------------------------------------------------
# 技术指标计算
# ---------------------------------------------------------------------------

def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """在 DataFrame 上添加常用技术指标列（原地修改后返回）。"""
    close = df["close"]
    high  = df["high"]
    low   = df["low"]
    volume = df["volume"]

    # 均线
    df["ma5"]   = ta.trend.sma_indicator(close, window=5)
    df["ma10"]  = ta.trend.sma_indicator(close, window=10)
    df["ma20"]  = ta.trend.sma_indicator(close, window=20)
    df["ma60"]  = ta.trend.sma_indicator(close, window=60)
    df["ema12"] = ta.trend.ema_indicator(close, window=12)
    df["ema26"] = ta.trend.ema_indicator(close, window=26)

    # MACD
    macd_obj = ta.trend.MACD(close)
    df["macd"]        = macd_obj.macd()
    df["macd_signal"] = macd_obj.macd_signal()
    df["macd_hist"]   = macd_obj.macd_diff()

    # RSI
    df["rsi14"] = ta.momentum.rsi(close, window=14)

    # Bollinger Bands
    bb = ta.volatility.BollingerBands(close, window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_mid"]   = bb.bollinger_mavg()
    df["bb_lower"] = bb.bollinger_lband()

    # ATR
    df["atr14"] = ta.volatility.average_true_range(high, low, close, window=14)

    # Volume MA
    df["vol_ma20"] = volume.rolling(20).mean()

    return df


# ---------------------------------------------------------------------------
# 可视化
# ---------------------------------------------------------------------------

def plot_candlestick(
    df: pd.DataFrame,
    symbol: str = "",
    show_volume: bool = True,
    add_mas: bool = True,
    save_path: Optional[str] = None,
) -> None:
    """
    使用 mplfinance 绘制 K 线图（含均线与成交量）。

    参数
    ----
    df         : 含 open/high/low/close/volume 列的 DataFrame，index 为 DatetimeIndex
    symbol     : 标题中显示的品种名称
    show_volume: 是否显示成交量子图
    add_mas    : 是否叠加均线
    save_path  : 若提供则保存到该路径，否则弹窗显示
    """
    if df.empty:
        logger.warning("DataFrame 为空，跳过绘图。")
        return

    plot_df = df[["open", "high", "low", "close", "volume"]].copy()

    add_plots = []
    if add_mas and "ma5" in df.columns:
        add_plots = [
            mpf.make_addplot(df["ma5"],   color="blue",   width=0.8, label="MA5"),
            mpf.make_addplot(df["ma10"],  color="orange", width=0.8, label="MA10"),
            mpf.make_addplot(df["ma20"],  color="green",  width=0.8, label="MA20"),
            mpf.make_addplot(df["ma60"],  color="red",    width=0.8, label="MA60"),
        ]

    kwargs = dict(
        type="candle",
        volume=show_volume,
        style="yahoo",
        title=f"{symbol} K线图",
        ylabel="价格",
        ylabel_lower="成交量",
        addplot=add_plots if add_plots else None,
        figsize=(16, 10),
        tight_layout=True,
    )
    if save_path:
        kwargs["savefig"] = save_path
        logger.info("图表已保存至: %s", save_path)

    mpf.plot(plot_df, **kwargs)


# ---------------------------------------------------------------------------
# 数据导出
# ---------------------------------------------------------------------------

def save_to_csv(df: pd.DataFrame, symbol: str, output_dir: str = "data") -> str:
    """将 DataFrame 保存为 CSV，返回文件路径。"""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = str(Path(output_dir) / f"{symbol}_{ts}.csv")
    df.to_csv(path)
    logger.info("数据已保存: %s", path)
    return path
