import asyncio

import feedparser
import httpx

from app.config.rabbitMq_config import MQClient
from app.utils.html_cleaner import clean_html_for_all_platform
from app.utils.log import logger
from app.utils.time_convert import parse_rss_date

mq_client = MQClient()

# RSS 抓取超时：连接 10s，读取 30s。
# feedparser.parse(url) 内部是同步 urllib 请求且没有超时，直接在 async 任务里调用会
# 卡死整个事件循环（进而导致 APScheduler 任务 misfire、API 无响应），所以这里改用
# httpx.AsyncClient 异步拉取，再在线程里做 XML 解析。
RSS_FETCH_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)
RSS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "application/rss+xml, application/atom+xml, application/xml, "
        "text/xml;q=0.9, */*;q=0.8"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


async def _fetch_feed(url: str):
    """异步拉取 RSS 原始字节并交给 feedparser 解析（带超时）。"""
    async with httpx.AsyncClient(
        timeout=RSS_FETCH_TIMEOUT,
        follow_redirects=True,
        headers=RSS_HEADERS,
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        # feedparser.parse 支持 bytes，并会自动处理编码；XML 解析放到线程池避免占用事件循环
        return await asyncio.to_thread(feedparser.parse, resp.content)


async def crawl_all_rss_sources(url):
    url = (url or "").strip()
    if not url:
        logger.error("RSS 源地址为空，跳过抓取")
        return []

    logger.info("开始抓取 RSS：%s", url)
    try:
        feed = await _fetch_feed(url)
    except httpx.TimeoutException as e:
        logger.error("RSS 抓取超时：%s | %s", url, e)
        return []
    except httpx.HTTPStatusError as e:
        logger.error(
            "RSS 抓取失败：%s | HTTP %s", url, e.response.status_code
        )
        return []
    except Exception as e:
        logger.error("RSS 抓取失败：%s | %s: %s", url, type(e).__name__, e)
        return []

    entries = feed.entries or []
    if getattr(feed, "bozo", False):
        logger.warning(
            "RSS 解析告警（bozo）：%s | %s",
            url,
            feed.get("bozo_exception"),
        )
    logger.info("RSS 抓取完成：%s | 共 %d 条", url, len(entries))

    if not entries:
        return []

    news_list = []
    failed = 0
    for idx, entry in enumerate(entries):
        try:
            title = entry.get("title", "") or ""
            link = (entry.get("link", "") or "").strip()
            if not link:
                # 残缺 feed 可能解析出空条目；没有 url 的条目 worker 也会丢弃，这里直接跳过
                logger.warning("条目缺少链接，跳过：%s | 第 %d 条 | %r", url, idx, title)
                continue
            content = entry.get("summary", "") or ""

            safe_content = await clean_html_for_all_platform(content)

            news = {
                "title": title,
                "url": link,
                # feedparser 里没有 published_at 这个键，取 published/updated，
                # 否则永远拿到 None，发布时间会被兜底成“当前时间”
                "published_at": parse_rss_date(
                    entry.get("published") or entry.get("updated")
                ),
                "content": safe_content,
                "origin_msg": entry,
                "source": url,
                "is_policy": 0,
                "ai_json_output": "",
            }
            # 注意：entry 是 FeedParserDict，不支持切片（entry[:50] 会抛 KeyError），
            # 日志只打印标题，避免整条 entry 刷屏或触发异常
            logger.info("获取到的信息：%s | 标题：%s", url, title[:100])
            await mq_client.publish(news)
            news_list.append(news)
        except Exception as e:
            # 单条 entry 处理/入队失败不能中断整条 feed 的其余条目
            failed += 1
            logger.exception(
                "RSS 条目处理失败：%s | 第 %d 条 | %s", url, idx, e
            )
            continue

    logger.info(
        "RSS 入队完成：%s | 成功 %d 条，失败 %d 条",
        url,
        len(news_list),
        failed,
    )
    return news_list
