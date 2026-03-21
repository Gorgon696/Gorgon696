# IB TWS / Gateway 连接配置
TWS_HOST = "127.0.0.1"
TWS_PORT = 7497          # TWS 实盘端口；模拟账户用 7496；IB Gateway 实盘用 4001
CLIENT_ID = 1

# 默认合约设置
DEFAULT_CURRENCY = "USD"
DEFAULT_EXCHANGE = "SMART"

# 历史数据默认参数
DEFAULT_BAR_SIZE = "1 day"   # 1 secs, 5 secs, 10 secs, 15 secs, 30 secs,
                              # 1 min, 2 mins, 3 mins, 5 mins, 10 mins, 15 mins, 20 mins, 30 mins,
                              # 1 hour, 2 hours, 3 hours, 4 hours, 8 hours,
                              # 1 day, 1 week, 1 month
DEFAULT_DURATION = "1 Y"     # 时间跨度: S=秒, D=天, W=周, M=月, Y=年
DEFAULT_WHAT_TO_SHOW = "TRADES"  # TRADES, MIDPOINT, BID, ASK, BID_ASK, HISTORICAL_VOLATILITY,
                                  # OPTION_IMPLIED_VOLATILITY

# 实时数据 generic ticks
GENERIC_TICKS = "233,236,258"  # 233=RTVolume, 236=shortable shares, 258=fundamental ratios

# 超时设置（秒）
TIMEOUT = 30
