"""
盈透证券 (IB) 图表数据分析主入口

用法示例
--------
# 获取 AAPL 近 1 年日线并绘图
python main.py --mode hist --symbol AAPL

# 获取多个标的实时快照
python main.py --mode snapshot --symbol AAPL MSFT TSLA

# 获取账户持仓与订单
python main.py --mode account

# 获取 AAPL 近月期权链
python main.py --mode options --symbol AAPL

# 订阅实时 5 秒 K 线（Ctrl-C 退出）
python main.py --mode realtime --symbol SPY
"""

import argparse
import logging
import sys

from ib_insync import Stock, util

import config
from ib_client import IBClient
from historical_data import (
    make_stock, fetch_bars, add_indicators, plot_candlestick, save_to_csv
)
from realtime_data import get_snapshots, subscribe_realtime_bars, RealtimeSubscriber
from options_data import fetch_nearest_chain
from account_data import (
    fetch_account_summary, fetch_positions,
    fetch_open_orders, fetch_executions, save_all
)

# ---------------------------------------------------------------------------
# 日志配置
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 子命令处理函数
# ---------------------------------------------------------------------------

def cmd_historical(args) -> None:
    """获取历史 K 线、计算技术指标、绘图并保存。"""
    with IBClient() as client:
        ib = client.ib
        for sym in args.symbol:
            contract = make_stock(sym, currency=args.currency)
            df = fetch_bars(
                ib, contract,
                duration=args.duration,
                bar_size=args.bar_size,
                what_to_show=args.what_to_show,
                use_rth=not args.extended_hours,
            )
            if df.empty:
                continue

            df = add_indicators(df)

            csv_path = save_to_csv(df, sym)
            print(f"[{sym}] 已保存 {len(df)} 根 K 线 → {csv_path}")
            print(df.tail(5).to_string())

            if not args.no_plot:
                plot_candlestick(df, symbol=sym, save_path=f"data/{sym}_chart.png")


def cmd_snapshot(args) -> None:
    """获取多个标的实时行情快照。"""
    with IBClient() as client:
        ib = client.ib
        contracts = [make_stock(sym, currency=args.currency) for sym in args.symbol]
        df = get_snapshots(ib, contracts)
        print("\n=== 实时行情快照 ===")
        print(df.to_string())
        df.to_csv("data/snapshot.csv")
        print("\n已保存至 data/snapshot.csv")


def cmd_realtime(args) -> None:
    """持续订阅实时 5 秒 K 线（Ctrl-C 退出）。"""
    def on_bar(bars, has_new_bar):
        if has_new_bar:
            bar = bars[-1]
            print(f"[{args.symbol[0]}] {bar.time}  O={bar.open}  H={bar.high}  "
                  f"L={bar.low}  C={bar.close}  V={bar.volume}")

    with IBClient() as client:
        ib = client.ib
        contract = make_stock(args.symbol[0], currency=args.currency)
        subscribe_realtime_bars(ib, contract, callback=on_bar)
        print(f"正在订阅 {args.symbol[0]} 实时 5 秒 K 线，按 Ctrl-C 退出…")
        try:
            ib.run()
        except KeyboardInterrupt:
            print("\n已停止订阅。")


def cmd_options(args) -> None:
    """获取期权链报价。"""
    with IBClient() as client:
        ib = client.ib
        for sym in args.symbol:
            df = fetch_nearest_chain(
                ib, sym,
                n_expirations=args.n_exp,
                atm_range=args.atm_range,
                currency=args.currency,
            )
            if df.empty:
                print(f"[{sym}] 未获取到期权数据。")
                continue
            path = f"data/{sym}_options.csv"
            df.to_csv(path, index=False)
            print(f"[{sym}] 获取到 {len(df)} 条期权记录 → {path}")
            print(df.head(10).to_string(index=False))


def cmd_account(args) -> None:
    """获取账户持仓、挂单、成交与资金摘要。"""
    with IBClient() as client:
        ib = client.ib
        import time; time.sleep(1)  # 等待账户数据就绪

        summary_df    = fetch_account_summary(ib)
        positions_df  = fetch_positions(ib)
        orders_df     = fetch_open_orders(ib)
        executions_df = fetch_executions(ib, days=args.days)

        print("\n=== 账户资金摘要 ===")
        print(summary_df.to_string(index=False) if not summary_df.empty else "无数据")

        print("\n=== 当前持仓 ===")
        print(positions_df.to_string(index=False) if not positions_df.empty else "无持仓")

        print("\n=== 当前挂单 ===")
        print(orders_df.to_string(index=False) if not orders_df.empty else "无挂单")

        print(f"\n=== 近 {args.days} 天成交记录 ===")
        print(executions_df.to_string(index=False) if not executions_df.empty else "无成交")

        save_all(positions_df, orders_df, executions_df, summary_df)
        print("\n所有数据已保存至 data/ 目录。")


# ---------------------------------------------------------------------------
# 命令行解析
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="盈透证券 (IB) 图表数据分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument("--mode", required=True,
                        choices=["hist", "snapshot", "realtime", "options", "account"],
                        help="运行模式")
    parser.add_argument("--symbol", nargs="+", default=["AAPL"],
                        help="标的代码列表（空格分隔），例如 AAPL MSFT")
    parser.add_argument("--currency", default=config.DEFAULT_CURRENCY,
                        help="货币，默认 USD")

    # 历史数据参数
    hist = parser.add_argument_group("历史数据参数 (--mode hist)")
    hist.add_argument("--duration",      default=config.DEFAULT_DURATION,
                      help="时间跨度，例如 '1 Y' '6 M' '30 D'")
    hist.add_argument("--bar-size",      default=config.DEFAULT_BAR_SIZE,
                      help="K 线周期，例如 '1 day' '1 hour' '5 mins'")
    hist.add_argument("--what-to-show",  default=config.DEFAULT_WHAT_TO_SHOW,
                      help="数据类型：TRADES / MIDPOINT / BID / ASK")
    hist.add_argument("--extended-hours", action="store_true",
                      help="包含盘前盘后数据")
    hist.add_argument("--no-plot",       action="store_true",
                      help="不绘制 K 线图")

    # 期权参数
    opt = parser.add_argument_group("期权参数 (--mode options)")
    opt.add_argument("--n-exp",    type=int, default=3,
                     help="获取最近几个到期日，默认 3")
    opt.add_argument("--atm-range", type=int, default=10,
                     help="ATM 上下各取多少个行权价，默认 10")

    # 账户参数
    acct = parser.add_argument_group("账户参数 (--mode account)")
    acct.add_argument("--days", type=int, default=1,
                      help="向前查询的成交天数，默认 1")

    # TWS 连接参数
    conn = parser.add_argument_group("TWS 连接参数")
    conn.add_argument("--host",      default=config.TWS_HOST,
                      help=f"TWS/Gateway IP，默认 {config.TWS_HOST}")
    conn.add_argument("--port",      type=int, default=config.TWS_PORT,
                      help=f"端口，实盘 7497 / 模拟 7496 / Gateway 4001，默认 {config.TWS_PORT}")
    conn.add_argument("--client-id", type=int, default=config.CLIENT_ID,
                      help=f"客户端 ID，默认 {config.CLIENT_ID}")

    return parser


def main() -> None:
    import os
    os.makedirs("data", exist_ok=True)

    parser = build_parser()
    args = parser.parse_args()

    # 允许从命令行覆盖连接参数
    config.TWS_HOST = args.host
    config.TWS_PORT = args.port
    config.CLIENT_ID = args.client_id

    dispatch = {
        "hist":     cmd_historical,
        "snapshot": cmd_snapshot,
        "realtime": cmd_realtime,
        "options":  cmd_options,
        "account":  cmd_account,
    }
    dispatch[args.mode](args)


if __name__ == "__main__":
    main()
