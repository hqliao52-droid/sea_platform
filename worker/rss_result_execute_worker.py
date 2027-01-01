import sys, json
import asyncio
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.config.rabbitMq_config import MQClient
from app.utils.log import logger
from app.utils.fetch_full_text import fetch_full_text
from app.tasks.ai_response import llm_check_outreach_news, llm_analyze_news
from app.services.news_service import NewsOperator
from app.services.news_detail_service import NewsDetailOperator
from app.services.category_service import CategoryOperator
from app.services.article_storage_service import ArticleStorageService
from app.utils.time_convert import to_datetime
from app.models.news_model import News
from app.models.news_details_model import NewsDetail
from app.models.article_storage import ArticleStorage as ArticleStorageModel
from app.schemas.category.category import categoryBase


async def news_execute(entry: dict, llm_result, llm_json):
    news_detail_operator = NewsDetailOperator()

    logger.info(f"是否政策：{llm_result}")
    logger.info(f"AI 输出：{llm_json}")

    # LLM 输出可能带换行/空格，也可能是 int 1，统一归一化后再判断，
    # 避免 is_policy 标记与“是否插入详情”的判断口径不一致
    is_policy = str(llm_result).strip() == "1"

    news = News()
    news_operator = NewsOperator()
    news_detail = NewsDetail()
    article_storage_model = ArticleStorageModel()
    article_storage_service = ArticleStorageService()
    obj = None

    # 每次都重新获取最新分类！！！
    category_operator = CategoryOperator()
    categories = await category_operator.get_category_is_active()
    tags = [categoryBase(**tag.__dict__) for tag in categories]
    logger.info(f"当前有效分类：{tags}")
    result = None
    article_result = None

    try:
        if entry:
            news.title = entry.get("title", "")
            news.url = entry.get("url") or entry.get("link")
            news.source = entry.get("source", "")
            # MQ 里的 published_at 是字符串（可能是 ISO 的 "2026-11-19T12:13:51.708549"），
            # 入库前必须转成 datetime，否则 timestamp 字段会按 VARCHAR 比较/写入而报错
            news.published_at = to_datetime(entry.get("published_at"))
            news.is_policy = 1 if is_policy else 0

            # 默认值
            news.category_name = "其他"
            news.category_id = 20
            # 默认 其他
            news_detail.category_id = 20
            news_detail.category_name = "其他"

            industry = (llm_json or {}).get("industry_category", "")

            if industry:
                for tag in tags:
                    if industry in tag.tag_name or industry in (tag.example or ""):
                        logger.info(f"匹配成功：{tag}, 匹配对象：{industry}")

                        news.category_id = tag.id
                        news.category_name = tag.tag_name

                        news_detail.category_id = tag.id
                        news_detail.category_name = tag.tag_name
                        # 匹配成功：找到就 break
                        break

            result = await news_operator.insert_news(news)

            if result.get("status") == "success":
                logger.info("news表插入成功")
                article_storage_model.article_name = entry.get("title", "")
                article_storage_model.origin_input = entry.get("origin_input", "")
                article_storage_model.news_id = result.get("id")
                article_result = await article_storage_service.insert_article(
                    article_storage_model
                )
            else:
                logger.error("news表插入失败")

        else:
            return

        if (
            is_policy
            and result is not None
            and result.get("status") == "success"
        ):
            logger.info("需求类数据，详情插入...")
            news_detail.news_id = result.get("id")
            news_detail.title = entry.get("title", "")

            news_detail.authors = entry.get("authors", "")
            news_detail.content = entry.get("content", "")
            news_detail.url = entry.get("url") or entry.get("link")
            news_detail.keywords = entry.get("keywords", "")
            news_detail.ai_origin_output = llm_json
            news_detail.summary = entry.get("summary", "")
            news_detail.origin_entry = entry
            news_detail.published_at = to_datetime(entry.get("published_at"))

            detail_url = entry.get("url") or entry.get("link")
            try:
                full_context = await fetch_full_text(detail_url)
            except Exception as e:
                # 全文抓取是增强信息，任何异常都不能阻断 news_detail 写入；
                # in_full_page 留空，后续可按 in_full_page IS NULL 补抓
                full_context = {"status": "fail", "content": str(e)}
                logger.warning(f"全文抓取异常，跳过正文写入详情：{detail_url} | {e}")

            if full_context.get("status") == "success":
                news_detail.in_full_page = full_context.get("content")
            else:
                news_detail.in_full_page = None
                logger.warning(
                    f"全文抓取失败，仍写入详情（in_full_page 置空）：{detail_url} | "
                    f"{full_context.get('content')}"
                )

            obj = await news_detail_operator.insert_news_detail(news_detail)

        if result and result.get("status") == "success":
            logger.info(
                {
                    "status": 200,
                    "msg": "插入成功",
                    "news_id": result["id"],
                    "news_detail": obj if obj else None,
                    "article_id": article_result.get("id") if article_result else None,
                }
            )
        else:
            logger.error(
                {
                    "status": 500,
                    "msg": "插入失败",
                    "error": (result or {}).get("error"),
                }
            )

    except Exception as e:
        logger.error({"status": 500, "msg": f"插入失败:{str(e)}"})


async def handle_message(message):
    try:
        news_operator = NewsOperator()

        url = message.get("url") or message.get("link")
        if not url:
            logger.error({"status": 400, "msg": "消息缺少 url，丢弃", "message": message})
            return

        logger.info(f"处理的数据 {message}")
        status = await news_operator.is_news_exits(url, message.get("published_at"))

        if status:
            logger.info("数据已存在，跳过...")
            return

        title = message.get("title", "")
        content = message.get("content", "")

        result = await llm_check_outreach_news(title, content)
        ai_json = None

        if str(result).strip() == "1":
            category_operator = CategoryOperator()
            tags = await category_operator.get_category_is_active()

            tags_description = "\n".join(f"{t.tag_name}: {t.example}" for t in tags)

            ai_json = await llm_analyze_news(title, content, tags_description)

        await news_execute(message, result, ai_json)
    except Exception as e:
        logger.error({"status": 500, "msg": f"处理失败:{str(e)}"})


async def worker():
    mq_client = MQClient()
    logger.info("Worker 启动成功，开始消费消息...")

    async def handle(message):
        await handle_message(message)

    # 消息处理
    await mq_client.consume(handle)


if __name__ == "__main__":
    asyncio.run(worker())
