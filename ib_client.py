"""
IB TWS 连接管理模块
"""
import logging
from ib_insync import IB, util

import config

logger = logging.getLogger(__name__)


class IBClient:
    """封装 ib_insync 的 IB 连接，提供上下文管理器支持。"""

    def __init__(
        self,
        host: str = config.TWS_HOST,
        port: int = config.TWS_PORT,
        client_id: int = config.CLIENT_ID,
    ):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.ib = IB()

    # ------------------------------------------------------------------
    # 连接 / 断开
    # ------------------------------------------------------------------

    def connect(self) -> "IBClient":
        """连接到 TWS / Gateway。"""
        if self.ib.isConnected():
            return self
        logger.info("正在连接 TWS  %s:%s (clientId=%s)…", self.host, self.port, self.client_id)
        self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=config.TIMEOUT)
        logger.info("连接成功。服务器版本: %s", self.ib.client.serverVersion())
        return self

    def disconnect(self) -> None:
        if self.ib.isConnected():
            self.ib.disconnect()
            logger.info("已断开 TWS 连接。")

    # ------------------------------------------------------------------
    # 上下文管理器
    # ------------------------------------------------------------------

    def __enter__(self) -> "IBClient":
        return self.connect()

    def __exit__(self, *_) -> None:
        self.disconnect()

    # ------------------------------------------------------------------
    # 便捷属性
    # ------------------------------------------------------------------

    @property
    def connected(self) -> bool:
        return self.ib.isConnected()
