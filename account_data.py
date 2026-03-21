"""
账户持仓、订单与资金信息获取模块
"""
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional

import pandas as pd
from ib_insync import IB, Trade, Position

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 账户摘要
# ---------------------------------------------------------------------------

def fetch_account_summary(ib: IB, account: str = "") -> pd.DataFrame:
    """
    获取账户资金摘要（净值、现金、保证金等）。
    返回 DataFrame，index 为 tag（字段名）。

    常用字段:
      NetLiquidation      账户净值
      TotalCashValue      总现金
      AvailableFunds      可用资金
      BuyingPower         购买力
      GrossPositionValue  持仓总市值
      UnrealizedPnL       未实现盈亏
      RealizedPnL         已实现盈亏
    """
    tags = (
        "NetLiquidation,TotalCashValue,SettledCash,AccruedCash,"
        "BuyingPower,EquityWithLoanValue,GrossPositionValue,"
        "RegTMargin,SMA,InitMarginReq,MaintMarginReq,"
        "UnrealizedPnL,RealizedPnL"
    )
    summary_list = ib.reqAccountSummary(groupName="All", tags=tags)
    ib.sleep(1)

    rows = []
    for item in summary_list:
        if account and item.account != account:
            continue
        rows.append({
            "account":  item.account,
            "tag":      item.tag,
            "value":    item.value,
            "currency": item.currency,
        })
    ib.cancelAccountSummary()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    logger.info("获取账户摘要 %d 条字段。", len(df))
    return df


# ---------------------------------------------------------------------------
# 持仓
# ---------------------------------------------------------------------------

def fetch_positions(ib: IB, account: str = "") -> pd.DataFrame:
    """
    获取当前所有持仓，返回 DataFrame。

    列: account, symbol, secType, exchange, currency, position, avgCost, marketPrice, unrealizedPnL, realizedPnL
    """
    positions: List[Position] = ib.positions(account=account)

    if not positions:
        logger.info("当前无持仓。")
        return pd.DataFrame()

    rows = []
    for p in positions:
        c = p.contract
        rows.append({
            "account":       p.account,
            "symbol":        c.symbol,
            "secType":       c.secType,
            "expiration":    getattr(c, "lastTradeDateOrContractMonth", ""),
            "strike":        getattr(c, "strike", ""),
            "right":         getattr(c, "right", ""),
            "exchange":      c.exchange,
            "currency":      c.currency,
            "position":      p.position,
            "avgCost":       p.avgCost,
        })

    df = pd.DataFrame(rows)
    logger.info("共 %d 个持仓。", len(df))
    return df


# ---------------------------------------------------------------------------
# 订单与成交
# ---------------------------------------------------------------------------

def fetch_open_orders(ib: IB) -> pd.DataFrame:
    """获取当前所有挂单，返回 DataFrame。"""
    trades: List[Trade] = ib.reqAllOpenOrders()
    if not trades:
        logger.info("当前无挂单。")
        return pd.DataFrame()

    rows = []
    for trade in trades:
        c = trade.contract
        o = trade.order
        s = trade.orderStatus
        rows.append({
            "orderId":       o.orderId,
            "symbol":        c.symbol,
            "secType":       c.secType,
            "action":        o.action,
            "orderType":     o.orderType,
            "totalQty":      o.totalQuantity,
            "lmtPrice":      o.lmtPrice,
            "auxPrice":      o.auxPrice,
            "tif":           o.tif,
            "status":        s.status,
            "filled":        s.filled,
            "remaining":     s.remaining,
            "avgFillPrice":  s.avgFillPrice,
        })

    df = pd.DataFrame(rows)
    logger.info("共 %d 个挂单。", len(df))
    return df


def fetch_executions(ib: IB, days: int = 1) -> pd.DataFrame:
    """
    获取近期成交记录，返回 DataFrame。

    参数
    ----
    days: 向前查询的天数（IB 最多支持 7 天）
    """
    from ib_insync import ExecutionFilter
    exec_filter = ExecutionFilter(time=f"{days} D")
    fills = ib.reqExecutions(exec_filter)

    if not fills:
        logger.info("无成交记录。")
        return pd.DataFrame()

    rows = []
    for fill in fills:
        c = fill.contract
        e = fill.execution
        comm = fill.commissionReport
        rows.append({
            "execId":      e.execId,
            "time":        e.time,
            "symbol":      c.symbol,
            "secType":     c.secType,
            "side":        e.side,
            "shares":      e.shares,
            "price":       e.price,
            "exchange":    e.exchange,
            "commission":  comm.commission if comm else None,
            "currency":    comm.currency   if comm else None,
            "realizedPnL": comm.realizedPNL if comm else None,
        })

    df = pd.DataFrame(rows)
    logger.info("共 %d 条成交记录。", len(df))
    return df


# ---------------------------------------------------------------------------
# 数据导出
# ---------------------------------------------------------------------------

def save_all(
    positions_df: pd.DataFrame,
    orders_df: pd.DataFrame,
    executions_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    output_dir: str = "data",
) -> None:
    """将所有账户数据保存为 CSV 文件。"""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    for name, df in [
        ("positions",   positions_df),
        ("orders",      orders_df),
        ("executions",  executions_df),
        ("summary",     summary_df),
    ]:
        if not df.empty:
            path = str(Path(output_dir) / f"{name}_{ts}.csv")
            df.to_csv(path, index=False)
            logger.info("已保存: %s", path)
