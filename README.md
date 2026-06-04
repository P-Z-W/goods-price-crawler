# 商品价格爬虫 (Goods Price Crawler)

## 项目目标与适用场景

**核心目标**
- 定期抓取指定商品在多个电商平台的实时价格
- 持久化存储价格历史，追踪价格变化趋势
- 触发降价通知（邮件 / Webhook）
- 支持价格走势可视化分析

**适用场景**
- 个人消费者监控目标商品降价，等最低价下手
- 比价分析：同一商品跨平台价格对比（京东 / 淘宝 / 拼多多）
- 竞品价格监控（商家运营）
- 数据分析研究（促销规律、价格波动等）

---

## 文件夹结构

```
goods-price-crawler/
│
├── config/
│   ├── settings.yaml          # 全局配置（DB路径、调度间隔、通知开关）
│   └── sites/                 # 各平台爬虫配置（选择器、URL模板）
│       ├── jd.yaml
│       ├── taobao.yaml
│       └── amazon.yaml
│
├── crawler/
│   ├── __init__.py
│   ├── base.py                # 爬虫抽象基类，定义 fetch/parse 接口
│   ├── browser.py             # Playwright 浏览器管理（启动、复用、关闭）
│   └── sites/
│       ├── __init__.py
│       ├── jd.py              # 京东爬虫实现
│       ├── taobao.py          # 淘宝/天猫爬虫实现
│       └── amazon.py          # 亚马逊爬虫实现
│
├── middleware/
│   ├── __init__.py
│   ├── proxy.py               # 代理池管理（IP轮换）
│   ├── headers.py             # UA随机伪装、Cookie注入
│   └── retry.py               # 失败重试、指数退避
│
├── storage/
│   ├── __init__.py
│   ├── models.py              # ORM 数据模型（Product、PriceRecord）
│   ├── database.py            # 数据库连接与会话管理
│   └── repository.py          # 数据访问层（增删查）
│
├── scheduler/
│   ├── __init__.py
│   └── tasks.py               # APScheduler 定时任务定义与注册
│
├── notifier/
│   ├── __init__.py
│   ├── base.py                # 通知抽象基类
│   ├── email_notifier.py      # 邮件通知（SMTP）
│   └── webhook_notifier.py    # DingTalk / 企业微信 / Telegram Webhook
│
├── analysis/
│   ├── __init__.py
│   ├── tracker.py             # 价格趋势分析（最低价、均价、降幅计算）
│   └── chart.py               # 生成价格走势图（Matplotlib）
│
├── utils/
│   ├── __init__.py
│   ├── logger.py              # 全局日志配置（loguru）
│   └── helpers.py             # 通用工具（URL标准化、时间格式等）
│
├── data/
│   └── prices.db              # SQLite 数据库文件（git ignore）
│
├── logs/
│   └── crawler.log            # 运行日志（git ignore）
│
├── tests/
│   ├── test_crawler.py
│   ├── test_storage.py
│   └── test_notifier.py
│
├── main.py                    # CLI 主入口（add/run/list/chart 子命令）
├── .env                       # 密钥配置（邮箱密码等，git ignore）
├── .env.example               # 密钥配置模板（提交到 git）
├── CLAUDE.md                  # AI 协作规范
└── requirements.txt
```

---

## 技术方案

| 层级 | 选型 | 原因 |
|------|------|------|
| **页面渲染** | Playwright | 京东/淘宝价格由 JS 动态渲染，Playwright 支持真实浏览器执行 JS；比 Selenium 更快、原生支持 async、API 更现代 |
| **HTTP 客户端** | httpx | 部分平台有非渲染的 API 接口，httpx 支持 async/sync 双模式，比 requests 更强 |
| **HTML 解析** | BeautifulSoup4 | 成熟稳定，与 lxml 配合解析速度快 |
| **数据库 ORM** | SQLAlchemy 2.0 + SQLite | SQLite 零运维成本，适合单机部署；ORM 层保证后续无缝迁移到 PostgreSQL |
| **配置管理** | Pydantic v2 + python-dotenv | 类型安全的配置校验，`.env` 管理密钥，避免硬编码 |
| **定时调度** | APScheduler 3.x | 纯 Python、进程内调度，无需额外服务，支持 cron / interval 两种模式 |
| **日志** | loguru | 一行初始化、自动轮转、彩色输出，远优于 stdlib logging |
| **通知** | smtplib + httpx Webhook | 标准库发邮件，Webhook 覆盖钉钉/企业微信/Telegram，无额外依赖 |
| **可视化** | Matplotlib | 生成本地价格趋势图，无需运行 Web 服务 |

---

## 依赖库

```
# 核心爬虫
playwright==1.44.0
httpx==0.27.0
beautifulsoup4==4.12.3
lxml==5.2.2

# 数据存储
sqlalchemy==2.0.30
aiosqlite==0.20.0

# 配置与环境
pydantic==2.7.4
pydantic-settings==2.3.4
python-dotenv==1.0.1
pyyaml==6.0.1

# 调度
apscheduler==3.10.4

# 日志
loguru==0.7.2

# 分析与可视化
matplotlib==3.9.0

# 开发与测试
pytest==8.2.2
pytest-asyncio==0.23.7
```

安装命令：

```bash
pip install playwright httpx beautifulsoup4 lxml sqlalchemy aiosqlite \
  pydantic pydantic-settings python-dotenv pyyaml apscheduler loguru \
  matplotlib pytest pytest-asyncio
playwright install chromium
```

---

## 开发阶段规划

### 阶段 1 — 基础骨架
- `utils/logger.py` 日志初始化
- `config/settings.yaml` 全局配置文件
- `.env.example` 密钥模板
- `main.py` CLI 框架（argparse 子命令占位）

### 阶段 2 — 数据层
- `storage/models.py` Product 表、PriceRecord 表
- `storage/database.py` 建表、Session 管理
- `storage/repository.py` 增/查/最新价接口

### 阶段 3 — 爬虫核心
- `crawler/browser.py` Playwright 浏览器单例
- `crawler/base.py` 抽象基类 fetch(url) / parse(html)
- `middleware/headers.py` UA 随机化
- `middleware/retry.py` 重试装饰器
- `crawler/sites/jd.py` 第一个真实爬虫（验证整个链路）

### 阶段 4 — 调度与运行
- `scheduler/tasks.py` 注册定时抓取任务
- `main.py` 接通 add-product / run-now 命令

### 阶段 5 — 通知模块
- `notifier/base.py`
- `notifier/email_notifier.py`
- `notifier/webhook_notifier.py`

### 阶段 6 — 扩展爬虫
- `crawler/sites/taobao.py`
- `crawler/sites/amazon.py`

### 阶段 7 — 分析与可视化
- `analysis/tracker.py` 最低价/均价/降幅
- `analysis/chart.py` 输出 PNG 走势图

### 阶段 8 — 测试与完善
- `tests/` 单元测试、集成测试

---

## 关键设计决策

- `crawler/base.py` 定义统一接口，新增平台只需继承并实现 `parse()`，调度层无感
- `storage/repository.py` 隔离业务逻辑与 SQL，后续换库只改这一层
- 通知触发条件写在 `analysis/tracker.py`（如"当前价 < 历史最低价的 95%"），与发送渠道解耦
