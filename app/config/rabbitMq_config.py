import json
import aio_pika
import asyncio
import contextlib
from datetime import datetime, date

from aio_pika import Message, connect_robust

from app.config.settings import settings
from app.utils.log import logger

class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        return super().default(obj)

class MQClient:
    _instance = None

    # 首次连接失败后的退避重试参数（秒）
    RETRY_MIN_DELAY = 1.0
    RETRY_MAX_DELAY = 30.0

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MQClient, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "initialized"):
            return

        self.connection = None
        self.channel = None
        self.queue_name = settings.RABBITMQ_NAME
        self.initialized = True

    async def _connect_once(self):
        """真正建立连接、通道并声明队列；失败时把异常抛给调用方。"""
        connection = await connect_robust(
            host=settings.RABBITMQ_HOST or "localhost",
            port=settings.RABBITMQ_PORT or 5672,
            login=settings.RABBITMQ_DEFAULT_USER,
            password=settings.RABBITMQ_DEFAULT_PASSWORD,
            virtualhost="/",
            heartbeat=600,
            timeout=10,
        )
        try:
            channel = await connection.channel()
            #  限制消费速度
            await channel.set_qos(prefetch_count=3)
            await channel.declare_queue(self.queue_name, durable=True)
        except BaseException:
            # 连接已建好但通道/队列初始化失败时，别把半开连接留在 self 上
            with contextlib.suppress(Exception):
                await connection.close()
            raise

        self.connection = connection
        self.channel = channel

    # connect
    async def connect(self, retry: bool = False):
        """建立 MQ 连接。

        aio_pika 的 connect_robust 只在“连上过之后断开”时自动重连；**首次**
        连接失败（DNS 未就绪、broker 正在重启、网络抖动）会 fail-fast 直接抛异常。
        常驻消费者传 retry=True：连接失败后按指数退避一直重试，而不是让进程退出
        被容器反复重启。
        """
        if (
            self.connection is not None
            and not self.connection.is_closed
            and self.channel is not None
            and not self.channel.is_closed
        ):
            return

        if not retry:
            await self._connect_once()
            return

        delay = self.RETRY_MIN_DELAY
        attempt = 0
        while True:
            attempt += 1
            try:
                await self._connect_once()
                if attempt > 1:
                    logger.info(
                        f"MQ 连接成功（第 {attempt} 次尝试）："
                        f"{settings.RABBITMQ_HOST}:{settings.RABBITMQ_PORT}"
                    )
                return
            except Exception as e:
                logger.warning(
                    f"MQ 连接失败（第 {attempt} 次尝试）"
                    f"{settings.RABBITMQ_HOST}:{settings.RABBITMQ_PORT} -> "
                    f"{type(e).__name__}: {e}；{delay:.0f}s 后重试"
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.RETRY_MAX_DELAY)

    # publish
    async def publish(self, message: dict):
        if self.channel is None or self.channel.is_closed:
            await self.connect()

        body = json.dumps(message, ensure_ascii=False, cls=DateTimeEncoder).encode()
        # 消息持久化
        msg = Message(body,delivery_mode=aio_pika.DeliveryMode.PERSISTENT)

        await self.channel.default_exchange.publish(msg, routing_key=self.queue_name)

    # consume
    async def consume(self, callback):
        """
        异步推模式消息
        """
        if self.channel is None or self.channel.is_closed:
            await self.connect(retry=True)

        queue = await self.channel.declare_queue(self.queue_name, durable=True)

        async def _handler(message: aio_pika.IncomingMessage):
            async with message.process(requeue=True, reject_on_redelivered=True):
                try:
                    body = message.body.decode()
                    msg_dict = json.loads(body)
                    await callback(msg_dict)
                except Exception as e:
                    logger.info(f"Error processing message: {e}")
                    # 重新入队
                    raise

        await queue.consume(_handler)
        logger.info("MQ consumer started...")

        try:
            await asyncio.Future()
        except Exception as e:
            logger.info(f"Error closing connection: {e}")
            await self.connection.close()
