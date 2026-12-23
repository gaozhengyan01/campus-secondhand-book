# 校园二手书交易助手

《人工智能导论》课程设计 · 陇东学院 数学与信息工程学院 · 人工智能 1 班 · 高正艳 2026741135 · 任课教师 陈杰虎

与课程设计报告《校园二手书交易助手系统设计与实现》一一对应：第 4 章结构、第 4.4 节提示词、第 6 章测试用例、附录 A 提示词记录，都能在本仓库里找到对应文件。

## 一、它解决什么

校内教材循环长期靠班级群和线下跳蚤市场，信息散、描述随性，买家要反复追问书况。本项目不做一个"交易平台"，而把力气放在**把一条随手写的消息变成可检索的结构**：

| 环节 | 输入举例 | 系统做什么 | 输出 |
|---|---|---|---|
| 发布 | 卖家："高数上册 第 7 版 同济 九成新 笔记不多 20 出" | 一次模型调用抽八个字段 + 校验 | 结构化书目，入 SQLite |
| 检索 | 买家："有没有高数上册，笔记少的，20 以内" | 一次模型调用解析意图 | 查询条件 → SQL → 候选书目 |
| 追问 | "答案册还在吗" | 只读该条记录的字段 | 字段值或"卖家未说明" |

两条链路都只调一次模型：模型负责**理解语言**，数据库负责**查事实**，避免模型凭空编造书目。

## 二、环境与运行

- Python 3.10+，Flask 3.x（`openai`、`python-dotenv` 仅在使用真实模型时需要）
- 无需数据库服务：首次启动自动建 `books.db` 并写入 6 条演示书目

```bash
unzip campus-secondhand-book.zip && cd campus-secondhand-book
python -m venv venv && source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # 可选：填 API_KEY / BASE_URL / MODEL
python app.py               # 打开 http://127.0.0.1:5000
```

**不填 API Key 也能完整跑通**：`llm.has_model()` 为假时自动退化为正则抽取 + 关键词检索（含"高数→高等数学""线代→线性代数"同义词展开），页面与四个接口行为一致，方便评阅时不依赖付费密钥。

## 三、目录结构（代码合计 799 行）

```
campus-secondhand-book/
├── app.py                  331 行  Flask 路由、提示词、校验、SQLite 访问
├── llm.py                   51 行  模型调用封装（超时 15s、JSON 容错解析、无密钥降级）
├── schema.sql               19 行  books 表：12 个业务字段 + 描述原文 + 发布时间
├── templates/
│   ├── index.html           58 行  首页：口语检索 + 在售列表
│   ├── market.html          42 行  全部在售：按成色/册次/价格筛选
│   ├── publish.html         55 行  发布：一句话 → 字段表预览 → 入库
│   └── book.html            68 行  详情：字段表 + 卖家原话 + 追问
├── static/
│   ├── app.js              123 行  四个页面共用的 fetch 与渲染
│   └── style.css            52 行  移动优先的暖色样式
├── prompts/prompt_log.md           关键提示词记录（对应报告附录 A）
├── requirements.txt / .env.example / .gitignore
└── README.md
```

> 关于"页面与接口数量"：报告第 4.2 节写"三个静态页面、五个接口"，指三个核心页面（首页 / 发布 / 详情）与四个数据接口加一个详情页；工程里多出的 `market.html` 是"全部在售"列表页，属首页列表的展开，不改变整体结构。

## 四、接口

| 方法 | 路径 | 请求 | 说明 |
|---|---|---|---|
| POST | `/api/extract` | `{description}` | 只抽取不入库，返回八字段 + `source`（`llm`/`rule`）；认不出书名返回 422 |
| POST | `/api/publish` | `{description, seller, contact}` | 抽取 + 校验 + 入库，返回新记录 |
| POST | `/api/search` | `{question}` | 返回 `intent`（keyword / volume / note_max / price_max）与命中的书目 |
| POST | `/api/ask` | `{id, question}` | 单本追问，字段没有的值答"卖家未说明" |
| GET | `/` `/market` `/publish` `/book/<id>` | — | 四个页面 |

八字段（第 4.4 节）：`title` 书名、`course` 课程、`edition` 版次（整数）、`publisher` 出版社、`condition` 成色（全新 / 九成新 / 八成新 / 七成新 / 有笔记 / 有划线）、`note` 笔迹（无 / 少量 / 较多）、`attachment` 附件（答案册、光盘）、`price` 价格（元，正数）。

## 五、关键设计

1. **提示词当接口文档写**：字段名、取值范围、缺省值、示例输出四件套固定；解析失败重试一次，仍失败则字段置空并提示卖家补充，宁可少字段也不猜。
2. **校验优先于生成**：`normalize()` 把越界值置空、价格必须为正、缺书名直接 422；`condition` 只认枚举。
3. **检索不交给模型执行**：模型只输出 `{keyword, volume, note_max, price_max}`，SQL 由代码拼，避免"模型编一条不存在的书"。
4. **合规**：密钥只在服务端环境变量；联系方式脱敏展示；生成内容标注"由 AI 整理，请与卖家核实"，对应《生成式人工智能服务管理暂行办法》的标识要求。

## 六、已知边界

- 测试样本 42 条，规模小；未做真机弱网与多用户并发（报告 T10 记录的弱网无提示问题仍在）；
- 只处理文字描述，封面照片里的版次仍需人工填；
- 收藏、议价、成交标记只有字段，界面未开放；
- 规则兜底的同义词表只覆盖十余种常见教材，冷门书名需配置 API Key 走模型。

## 七、与报告的对应关系

| 报告位置 | 本仓库对应 |
|---|---|
| 4.3 数据库设计 / 表 4-1 | `schema.sql`（12 业务字段 + `raw` + `created_at`） |
| 4.4 抽取提示词（原文） | `app.py` 的 `EXTRACT_PROMPT`、附录 A `prompts/prompt_log.md` |
| 代码 4-1 核心实现 | `app.py` 中 `extract_fields()` 与 `normalize()` |
| 6.2 测试用例 T1–T12 | 四个接口可直接复现；T8（价格 −5）在当前版本已补非负校验，属报告记录之后的修复 |
| 图 6-1 ~ 6-4 | 四个页面运行界面 |
