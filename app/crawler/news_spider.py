from app.utils.log import logger
import feedparser
from app.utils.time_convert import parse_rss_date
from app.config.rabbitMq_config import MQClient
from app.utils.html_cleaner import clean_html_for_all_platform

mq_client = MQClient()


async def crawl_all_rss_sources(url):
    feed = feedparser.parse(url)
    entries = feed.entries
    news_list = []

    for entry in entries:
        title = entry.get("title", "")
        content = entry.get("summary", "")

        safe_content = await clean_html_for_all_platform(content)

        news = {
            "title": title,
            "url": entry.get("link", ""),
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
        logger.info("获取到的信息：%s", entry[:50])
        news_list.append(news)
        await mq_client.publish(news)
    return news_list
