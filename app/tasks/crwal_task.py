from datetime import datetime

from app.services.rss_service import RssSourceOperator
from app.utils.log import logger
from app.core.scheduler import scheduler
from app.crawler.news_spider import crawl_all_rss_sources

rss_sources = RssSourceOperator()

# 数据库里 rss_source.update_rate 为空或非法时的兜底频率（分钟）
DEFAULT_UPDATE_RATE_MINUTES = 30


async def spider_rss():
    """同步数据库中的 RSS 源到调度器中。

    只做增量同步：
    - 新增的源立即抓一次；
    - 已存在且 url / 间隔没变的源保留原来的 next_run_time，不重置计时；
    - url 或间隔发生变化的源重建任务；
    - 已停用/删除的源移除对应任务。

    之前的实现每 30 分钟把所有任务删掉并以 next_run_time=now 重建，导致所有源
    每 30 分钟同时触发一次，update_rate 实际失效，并放大了事件循环阻塞。
    """
    rss_list = await rss_sources.get_active_rss_sources()

    active_job_ids = set()

    for rss in rss_list:
        rss_id = rss.id
        rss_name = rss.name
        url = (rss.url or "").strip()
        if not url:
            logger.warning("RSS 源 %s(%s) 地址为空，跳过调度", rss_name, rss_id)
            continue

        minutes = rss.update_rate
        if not isinstance(minutes, int) or minutes <= 0:
            logger.warning(
                "RSS 源 %s(%s) update_rate=%r 非法，改用默认 %d 分钟",
                rss_name,
                rss_id,
                minutes,
                DEFAULT_UPDATE_RATE_MINUTES,
            )
            minutes = DEFAULT_UPDATE_RATE_MINUTES

        job_id = f"rss_task_{rss_id}"
        active_job_ids.add(job_id)

        existing = scheduler.get_job(job_id)
        if existing is not None and existing.args:
            old_url = existing.args[0]
            old_interval = getattr(existing.trigger, "interval", None)
            old_minutes = (
                int(old_interval.total_seconds() // 60)
                if old_interval is not None
                else None
            )
            if old_url == url and old_minutes == minutes:
                # 没有变化：保留原任务和原 next_run_time
                continue
            logger.info(
                "RSS 源 %s(%s) 配置变更：%s/每 %s 分钟 -> %s/每 %s 分钟，重建任务",
                rss_name,
                rss_id,
                old_url,
                old_minutes,
                url,
                minutes,
            )
            scheduler.remove_job(job_id)

        try:
            scheduler.add_job(
                crawl_all_rss_sources,
                args=[url],
                trigger="interval",
                minutes=minutes,
                id=job_id,
                replace_existing=True,
                # 只有新建/变更的任务才立刻跑一次；已有任务不重置计时
                next_run_time=datetime.now(),
                coalesce=True,
                max_instances=1,
                # 事件循环偶发繁忙时允许延迟执行，而不是直接跳过整轮抓取
                misfire_grace_time=300,
            )
            logger.info("已调度：%s 每 %d 分钟爬取一次！", rss_name, minutes)
        except Exception as e:
            active_job_ids.discard(job_id)
            logger.exception(
                "调度 RSS 源 %s(%s) 失败：%s", rss_name, rss_id, e
            )

    # 清理已停用/删除的源对应的任务
    for job in scheduler.get_jobs():
        if job.id.startswith("rss_task_") and job.id not in active_job_ids:
            scheduler.remove_job(job.id)
            logger.info("已移除停用的 RSS 任务：%s", job.id)
