/*
 Navicat Premium Dump SQL

 Source Server         : 阿里云PG
 Source Server Type    : PostgreSQL
 Source Server Version : 160015 (160015)
 Source Host           : 47.108.169.91:15433
 Source Catalog        : sea_data
 Source Schema         : platform_center

 Target Server Type    : PostgreSQL
 Target Server Version : 160015 (160015)
 File Encoding         : 65001

 Date: 31/12/2026 18:20:29
*/


-- ----------------------------
-- Table structure for rss_source
-- ----------------------------
DROP TABLE IF EXISTS "platform_center"."rss_source";
CREATE TABLE "platform_center"."rss_source" (
  "id" int4 NOT NULL DEFAULT nextval('"platform_center".rss_source_id_seq'::regclass),
  "name" varchar(255) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "url" varchar(255) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "category" varchar(255) COLLATE "pg_catalog"."default" DEFAULT NULL::character varying,
  "is_active" int2 DEFAULT 1,
  "is_api_key" int2 DEFAULT 0,
  "update_rate" int4,
  "hot_rate" float8,
  "source_score" float8,
  "created_at" timestamp(6)
)
;
COMMENT ON COLUMN "platform_center"."rss_source"."id" IS '主键ID';
COMMENT ON COLUMN "platform_center"."rss_source"."name" IS '目标网站名称';
COMMENT ON COLUMN "platform_center"."rss_source"."url" IS '目标网站URL';
COMMENT ON COLUMN "platform_center"."rss_source"."category" IS '目录';
COMMENT ON COLUMN "platform_center"."rss_source"."is_active" IS '是否可用 1:可用 0:不可用';
COMMENT ON COLUMN "platform_center"."rss_source"."is_api_key" IS '是否需要API秘钥 1：是 0：否';
COMMENT ON COLUMN "platform_center"."rss_source"."update_rate" IS '更新频率';
COMMENT ON COLUMN "platform_center"."rss_source"."hot_rate" IS '热点率';
COMMENT ON COLUMN "platform_center"."rss_source"."source_score" IS '综合分数';
COMMENT ON COLUMN "platform_center"."rss_source"."created_at" IS '构建时间';
COMMENT ON TABLE "platform_center"."rss_source" IS 'RSS地址——feedparser';

-- ----------------------------
-- Records of rss_source
-- ----------------------------
INSERT INTO "platform_center"."rss_source" VALUES (6, 'Financial Times', 'https://www.ft.com/rss/home', NULL, 1, 0, 30, NULL, NULL, '2026-03-16 10:18:15');
INSERT INTO "platform_center"."rss_source" VALUES (9, 'V2EX', 'https://www.v2ex.com/feed/tab/hot.xml', NULL, 1, 0, 30, NULL, NULL, '2026-04-14 13:30:42');
INSERT INTO "platform_center"."rss_source" VALUES (33, 'OpenAI', 'https://openai.com/news/rss.xml', NULL, 1, 0, 300, NULL, NULL, '2026-09-07 16:19:03');
INSERT INTO "platform_center"."rss_source" VALUES (2, 'techcrunch', 'https://techcrunch.com/feed/', NULL, 1, 0, 60, NULL, NULL, '2026-03-16 10:17:05');
INSERT INTO "platform_center"."rss_source" VALUES (3, 'venturebeat', 'https://venturebeat.com/feed/', NULL, 1, 0, 60, NULL, NULL, '2026-03-16 10:17:03');
INSERT INTO "platform_center"."rss_source" VALUES (4, 'BBC', 'http://feeds.bbci.co.uk/news/rss.xml', NULL, 1, 0, 30, NULL, NULL, '2026-03-16 10:17:35');
INSERT INTO "platform_center"."rss_source" VALUES (5, 'reutersagency', 'https://www.reutersagency.com/feed/', NULL, 1, 0, 30, NULL, NULL, '2026-03-16 10:17:52');
INSERT INTO "platform_center"."rss_source" VALUES (1, '36氪', 'https://36kr.com/feed', NULL, 1, 0, 25, NULL, NULL, '2026-03-16 10:13:47');
INSERT INTO "platform_center"."rss_source" VALUES (7, 'Hacker News', 'https://hnrss.org/frontpage', NULL, 1, 0, 30, NULL, NULL, '2026-03-16 10:18:42');
INSERT INTO "platform_center"."rss_source" VALUES (8, '开源中国', 'https://www.oschina.net/news/rss', NULL, 1, 0, 60, NULL, NULL, '2026-03-17 11:28:21');
INSERT INTO "platform_center"."rss_source" VALUES (10, '中国政府网', 'https://www.gov.cn/jsonTag/tp/rss.xml\n', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:31:45');
INSERT INTO "platform_center"."rss_source" VALUES (11, '国家发展改革委', 'https://www.ndrc.gov.cn/xxgk/zcfb/rss.xml', NULL, 1, 0, 720, NULL, NULL, '2026-04-14 13:32:02');
INSERT INTO "platform_center"."rss_source" VALUES (12, '工业和信息化部', 'https://www.miit.gov.cn/RRSdy/index.html\n', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:32:24');
INSERT INTO "platform_center"."rss_source" VALUES (13, '商务部（外贸、外资、消费、自贸区）', 'https://www.mofcom.gov.cn/article/xxgk/rss.xml', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:32:45');
INSERT INTO "platform_center"."rss_source" VALUES (14, '生态环境部', 'https://www.mee.gov.cn/xxgk/rss.xml', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:33:11');
INSERT INTO "platform_center"."rss_source" VALUES (15, '人民网', 'http://politics.people.com.cn/rss/politics.xml', NULL, 1, 0, 60, NULL, NULL, '2026-04-14 13:33:36');
INSERT INTO "platform_center"."rss_source" VALUES (16, '新华网', 'http://www.news.cn/rss/politics.xml', NULL, 1, 0, 60, NULL, NULL, '2026-04-14 13:33:53');
INSERT INTO "platform_center"."rss_source" VALUES (17, '财新网', 'https://www.caixin.com/rss/finance.xml', NULL, 1, 0, 60, NULL, NULL, '2026-04-14 13:34:08');
INSERT INTO "platform_center"."rss_source" VALUES (18, '欧盟委员会(欧盟政策与法规)', 'https://ec.europa.eu/newsroom/rss-list.cfm', NULL, 0, 0, 1440, NULL, NULL, '2026-04-14 13:34:30');
INSERT INTO "platform_center"."rss_source" VALUES (19, '英国政府网', 'https://www.gov.uk/government/announcements.atom', NULL, 0, 0, 720, NULL, NULL, '2026-04-14 13:34:50');
INSERT INTO "platform_center"."rss_source" VALUES (20, '国务院新闻办公室', 'https://www.scio.gov.cn/xwfb/rss.xml', NULL, 1, 0, 720, NULL, NULL, '2026-04-14 13:36:10');
INSERT INTO "platform_center"."rss_source" VALUES (21, '司法部', 'https://www.moj.gov.cn/xxgk/rss.xml', NULL, 1, 0, 720, NULL, NULL, '2026-04-14 13:36:30');
INSERT INTO "platform_center"."rss_source" VALUES (22, '财政部', 'https://czt.mof.gov.cn/xxgk/rss.xml', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:36:55');
INSERT INTO "platform_center"."rss_source" VALUES (23, '央行 / 金融稳定局（货币政策、金融监管）', 'https://www.pbc.gov.cn/rss/rss.xml', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 13:37:16');
INSERT INTO "platform_center"."rss_source" VALUES (24, '美国白宫(新闻稿)', 'https://www.whitehouse.gov/briefing-room/statements-releases/feed/', NULL, 0, 0, 720, NULL, NULL, '2026-04-14 13:37:31');
INSERT INTO "platform_center"."rss_source" VALUES (25, '世界银行', 'https://www.worldbank.org/en/rss', NULL, 0, 0, 1440, NULL, NULL, '2026-04-14 13:37:50');
INSERT INTO "platform_center"."rss_source" VALUES (26, '36氪-快讯', 'https://36kr.com/feed-newsflash', NULL, 1, 0, 15, NULL, NULL, '2026-04-14 16:53:40');
INSERT INTO "platform_center"."rss_source" VALUES (27, '36氪-文章', 'https://36kr.com/feed-article', NULL, 1, 0, 90, NULL, NULL, '2026-04-14 16:54:02');
INSERT INTO "platform_center"."rss_source" VALUES (28, '36氪-动态', 'https://36kr.com/feed-moment', NULL, 0, 0, 120, NULL, NULL, '2026-04-14 16:54:26');
INSERT INTO "platform_center"."rss_source" VALUES (29, '月光博客', 'http://feed.williamlong.info/', NULL, 1, 0, 360, NULL, NULL, '2026-04-14 17:23:24');
INSERT INTO "platform_center"."rss_source" VALUES (30, '网易订阅', 'https://www.163.com/rss', NULL, 1, 0, 60, NULL, NULL, '2026-04-14 17:32:24');
INSERT INTO "platform_center"."rss_source" VALUES (31, '新浪中心', 'http://rss.sina.com.cn/news/china/focus15.xml', NULL, 1, 0, 60, NULL, NULL, '2026-04-14 17:33:36');
INSERT INTO "platform_center"."rss_source" VALUES (32, '港澳焦点（百度源）', 'http://news.baidu.com/n?cmd=1&class=gangaotai&tn=rss', NULL, 1, 0, 120, NULL, NULL, '2026-04-15 10:50:55');

-- ----------------------------
-- Primary Key structure for table rss_source
-- ----------------------------
ALTER TABLE "platform_center"."rss_source" ADD CONSTRAINT "rss_source_pkey" PRIMARY KEY ("id");
