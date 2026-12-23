# 校园二手书交易助手

《人工智能导论》课程设计 · 陇东学院 数学与信息工程学院 · 人工智能 1 班
高正艳 2026741135 · 任课教师 陈杰虎

---

## 一、项目简介

校内教材循环长期靠班级群和线下跳蚤市场，信息散、描述随性，买家要反复追问"有没有划线""答案册还在不在"。本项目不做一个交易平台，而把力气放在**把一条随手写的消息变成可检索的结构**：

| 环节 | 输入举例 | 系统做什么 | 输出 |
|---|---|---|---|
| 发布 | 卖家："高数上册 第 7 版 同济 九成新 笔记不多 20 出" | 一次模型调用抽取八个字段 + 规则校验 | 结构化书目，写入 SQLite |
| 检索 | 买家："有没有高数上册，笔记少的，20 以内" | 一次模型调用解析查询意图 | 查询条件 → SQL → 候选书目 |
| 追问 | "答案册还在吗" | 只读该条记录的字段 | 字段值，或"卖家未说明" |

两条链路都只调一次模型：模型负责**理解语言**，数据库负责**查事实**，避免模型凭空编造书目。

四项核心功能：发布与字段抽取、口语化检索、单本详情问答、在售列表浏览。系统与课程设计报告《校园二手书交易助手系统设计与实现》一一对应，第 4 章结构、第 4.4 节提示词、第 6 章测试用例、附录 A 提示词记录都能在本仓库找到对应文件。

---

## 二、运行环境

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11、macOS、Linux 均可（开发与测试环境为 Windows 11） |
| Python | 3.10 及以上 |
| Web 框架 | Flask 3.x |
| 数据库 | SQLite（Python 自带，无需安装数据库服务，首次启动自动建 `books.db`） |
| 第三方包 | 见 `requirements.txt`：flask、openai、python-dotenv、gunicorn |
| 浏览器 | Chrome / Edge 等现代浏览器 |
| 大模型（可选） | 任意兼容 OpenAI 协议的服务（DeepSeek、通义千问等），不配置也能运行 |

---

## 三、安装与使用步骤

### 1. 获取代码

```bash
git clone https://github.com/gaozhengyan01/campus-secondhand-book.git
cd campus-secondhand-book
```

或在仓库首页点 `Code → Download ZIP`，解压后进入该文件夹。

### 2. 安装依赖

```bash
python -m venv venv
# Windows 激活：venv\Scripts\activate
# macOS / Linux 激活：
source venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置大模型（可选）

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

在 `.env` 中填写：

```
API_KEY=你的密钥
BASE_URL=https://api.deepseek.com/v1
MODEL=deepseek-chat
```

**不填也能完整跑通**：`llm.has_model()` 为假时自动降级为正则抽取 + 关键词检索（含"高数→高等数学""线代→线性代数"同义词展开），四个页面与四个接口行为一致，评阅时不必依赖付费密钥。

### 4. 启动

```bash
python app.py
```

浏览器打开 <http://127.0.0.1:5000>。首次启动会自动建表并写入 6 条演示书目。

### 5. 使用与接口速查

| 方法 | 路径 | 请求体 | 说明 |
|---|---|---|---|
| GET | `/` | — | 首页：口语检索框 + 在售列表 |
| GET | `/market` | — | 全部在售，按成色/册次/价格筛选 |
| GET | `/publish` | — | 发布页：一句话 → 字段表预览 → 入库 |
| GET | `/book/<id>` | — | 详情页：字段表 + 卖家原话 + 追问框 |
| POST | `/api/extract` | `{description}` | 只抽取不入库，返回八字段 + `source`（llm/rule）；认不出书名返回 422 |
| POST | `/api/publish` | `{description, seller, contact}` | 抽取 + 校验 + 入库 |
| POST | `/api/search` | `{question}` | 返回 `intent`（keyword/volume/note_max/price_max）与命中书目 |
| POST | `/api/ask` | `{id, question}` | 单本追问，字段没有的值答"卖家未说明" |

快速自测（未配置密钥时走规则模式）：

```bash
curl -X POST http://127.0.0.1:5000/api/search -H "Content-Type: application/json" \
     -d "{\"question\":\"有没有高数上册，笔记少的，20以内\"}"
```

---

## 四、关键提示词记录

完整记录见 [`prompts/prompt_log.md`](prompts/prompt_log.md)，采用"阶段 → 提示词原话 → AI 输出要点 → 我的人工判断与修改"的格式，与报告第 5 章表 5-1、附录 A 一一对应。

抽取提示词定稿（三轮迭代后的版本，工程内位于 `app.py` 的 `EXTRACT_PROMPT`）：

```
你是一名校园二手书信息整理助手。请从卖家描述中抽取字段，输出 JSON。
字段：title（书名，必填）、course（对应课程，不确定填 null）、edition（版次，纯数字）、
publisher、condition（只能取：全新/九成新/八成新/有笔记/有划线）、
note（笔迹程度：无/少量/较多）、price（元，数字）、attachment（如答案册、光盘，无则 null）。
规则：不要推测未出现的信息；价格含"出""卖"等字样时按元处理；
输出只包含 JSON，不要解释。
```

---

## 五、目录结构（代码合计 799 行）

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

---

## 六、与课程设计报告的对应关系

| 报告位置 | 本仓库对应 |
|---|---|
| 4.3 数据库设计 / 表 4-1 | `schema.sql`（12 个业务字段 + `raw` + `created_at`） |
| 4.4 抽取提示词（原文） | `app.py` 的 `EXTRACT_PROMPT`、`prompts/prompt_log.md` |
| 代码 4-1 核心实现 | `app.py` 中 `extract_fields()` 与 `normalize()` |
| 6.2 测试用例 T1–T12 | 四个接口可直接复现；T8（价格 −5）在当前版本已补非负校验 |
| 图 6-1 ~ 图 6-4 | 四个页面的实际运行界面 |

---

## 七、关键设计与已知边界

**关键设计**

1. 提示词当接口文档写：字段名、取值范围、缺省值、示例输出四件套固定；解析失败重试一次，仍失败则字段置空并提示补充，宁可少字段也不猜。
2. 校验优先于生成：`normalize()` 把越界值置空、价格必须为正、缺书名直接返回 422，成色只认枚举。
3. 检索不交给模型执行：模型只输出查询条件，SQL 由代码拼接，避免模型编出不存在的书。
4. 合规：密钥只在服务端环境变量，联系方式脱敏展示，生成内容标注"由 AI 整理，请与卖家核实"。

**已知边界**

- 测试样本 42 条，规模小；未做真机弱网与多用户并发（报告 T10 的弱网无提示问题仍在）。
- 只处理文字描述，封面照片里的版次需人工填。
- 收藏、议价、成交标记只留字段，界面未开放。
- 规则兜底的同义词表覆盖十余种常见教材，冷门书名需配置 API Key 走模型。

> （注：部分内容由豆包 AI 生成）