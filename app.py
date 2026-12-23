# -*- coding: utf-8 -*-
"""校园二手书交易助手 · Flask 后端：五个接口，两条链路都只调一次模型；无 API_KEY 时退化为规则。"""

import os
import re
import sqlite3

from flask import Flask, g, jsonify, render_template, request

from llm import MODEL, call_llm, has_model, parse_json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "books.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

UNKNOWN = "未说明"
FIELDS = ["title", "course", "edition", "publisher", "condition", "note", "attachment", "price"]
CONDITIONS = ["全新", "九成新", "八成新", "七成新", "有笔记", "有划线"]
COND_MAP = {**{c: c for c in CONDITIONS}, "挺新": "全新", "九五新": "九成新", "九成": "九成新", "八成": "八成新"}
NOTES = ["无", "少量", "较多"]; NOTE_ORDER = {"无": 0, "少量": 1, "较多": 2}

app = Flask(__name__)
# --------------------------------------------------------------------------
# 提示词（第 4.4 节，完整版见 prompts/prompt_log.md）
# --------------------------------------------------------------------------
EXTRACT_PROMPT = """你是一名校园二手书信息整理助手。请从卖家描述中抽取字段，输出 JSON。
字段：title（书名，必填）、course（对应课程，不确定填 null）、edition（版次，纯数字）、
publisher、condition（只能取：全新/九成新/八成新/有笔记/有划线）、
note（笔迹程度：无/少量/较多）、price（元，数字）、attachment（如答案册、光盘，无则 null）。
规则：不要推测未出现的信息；价格含“出”“卖”等字样时按元处理；
输出只包含 JSON，不要解释。

示例输入：高数上册 第7版 同济 笔记不多 20出
示例输出：{"title":"高等数学（上册）","course":"高等数学","edition":7,
"publisher":"高等教育出版社","condition":"九成新","note":"少量","price":20,"attachment":null}"""

INTENT_PROMPT = """你是校园二手书检索助手。把用户的口语提问解析成查询条件，输出 JSON，不要解释。
字段：keyword（书名或课程关键词，没有填 null）、volume（册次：上/下，没有填 null）、
note_max（笔迹程度上限，取值 无/少量/较多，没有填 null）、price_max（价格上限，数字，没有填 null）。

示例输入：有没有高数上册，笔记少的，20以内
示例输出：{"keyword":"高数","volume":"上","note_max":"少量","price_max":20}"""

ANSWER_PROMPT = """你是校园二手书助手。只能依据给定的书目字段回答，字段里没有的信息一律回答
“卖家未说明，建议联系卖家确认”，不要推测。回答控制在 50 字以内。"""

TITLE_MAP = {
    "高数": "高等数学", "高等数学": "高等数学", "线代": "线性代数", "线性代数": "线性代数",
    "概率论": "概率论与数理统计", "大学物理": "大学物理", "物理实验": "大学物理实验",
    "C语言": "C 程序设计", "C程序设计": "C 程序设计", "C 程序设计": "C 程序设计",
    "数据结构": "数据结构", "数字电子": "数字电子技术基础", "四级": "大学英语四级真题",
    "思修": "思想道德与法治", "马原": "马克思主义基本原理",
}

SEED = [
    ("高等数学（上册）", "高等数学", 7, "高等教育出版社", "九成新", "少量", None, 20, "王同学", "138****1234", "高数上册 第7版 同济的，九成新吧，前四章有几页画了线，笔记不多，20 出。"),
    ("高等数学（下册）", "高等数学", 7, "高等教育出版社", "九成新", "无", "答案册", 25, "王同学", "138****1234", "高数下册第七版，九成新，答案册还在，25 带走。"),
    ("大学物理实验", "大学物理", 3, "高等教育出版社", "七成新", "较多", None, 8, "陈同学", "139****5678", "物理实验第三版，七成新，实验数据都写在里面了，笔记比较多，8 块钱带走。"),
    ("工程数学 线性代数", "线性代数", 6, "高等教育出版社", "八成新", "较多", None, 12, "李同学", "137****4321", "线代第六版，同济的，八成新，课后题写了不少笔记，12 块，宿舍楼下拿。"),
    ("C 程序设计", "程序设计基础", 5, "清华大学出版社", "九成新", "无", None, 18, "孙同学", "136****9999", "谭浩强 C 程序设计第五版，基本没翻过，没有笔记，18 出。"),
    ("概率论与数理统计", "概率论与数理统计", 5, "高等教育出版社", "九成新", "少量", None, 15, "赵同学", "135****2468", "概率论浙大第五版，九成新，只在目录标了重点，15 元。"),
]

# --------------------------------------------------------------------------
# 数据库
# --------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    """按 schema.sql 建表；空库时写入 6 条种子书目。"""
    with open(SCHEMA_PATH, encoding="utf-8") as fp:
        schema = fp.read()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(schema)
    if conn.execute("SELECT COUNT(*) AS c FROM books").fetchone()["c"] == 0:
        conn.executemany(
            "INSERT INTO books (title, course, edition, publisher, condition, note,"
            " attachment, price, seller, contact, raw) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            SEED,
        )
    conn.commit()
    conn.close()

# --------------------------------------------------------------------------
# 字段抽取：调用 → 解析（失败重试一次）→ 校验
# --------------------------------------------------------------------------
def rule_extract(description):
    """未配置密钥时的兜底：正则抽取，保证页面可演示。"""
    text = description
    price = None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:元|块|出|卖)", text)
    if m:
        price = float(m.group(1))
    if re.search(r"白送|免费|赠送", text):
        price = 0.0
    edition = None
    m = re.search(r"第?\s*(\d+)\s*版", text)
    if m:
        edition = int(m.group(1))
    cond = next((c for c in CONDITIONS if c in text), None)
    if cond is None and re.search(r"九成|九五", text):
        cond = "九成新"
    if cond is None and re.search(r"八成", text):
        cond = "八成新"
    if cond is None and re.search(r"全新|没翻过|没写过", text):
        cond = "全新"
    note = None
    if re.search(r"笔记(不多|很少|少)|少量笔记", text):
        note = "少量"
    elif re.search(r"笔记(较多|很多|多)|写得满|画了线|划线", text):
        note = "较多"
    elif re.search(r"没笔记|无笔记|没写字", text):
        note = "无"
    attach = None
    for key in ("答案册", "答案", "光盘", "课件"):
        if key in text:
            attach = key
            break
    title = None
    for key in sorted(TITLE_MAP, key=len, reverse=True):
        if key in text:
            title = TITLE_MAP[key]
            if title == "高等数学" and re.search(r"上册|上\b", text):
                title += "（上册）"
            elif title == "高等数学" and re.search(r"下册|下\b", text):
                title += "（下册）"
            break
    return {"title": title, "course": title, "edition": edition, "publisher": None,
            "condition": cond, "note": note, "price": price, "attachment": attach}

def normalize(obj):
    """字段校验：缺的填“未说明”，价格必须为正，成色只认枚举。"""
    obj = {k: obj.get(k) for k in FIELDS}
    obj["price"] = float(obj.get("price") or 0)
    if obj["price"] <= 0:
        obj["price"] = None
    obj["condition"] = COND_MAP.get(obj.get("condition"), UNKNOWN)
    for k in FIELDS:
        obj.setdefault(k, UNKNOWN)
    if obj.get("edition") not in (None, UNKNOWN):
        m = re.search(r"\d+", str(obj["edition"]))
        obj["edition"] = int(m.group()) if m else None
    if obj.get("note") not in NOTES:
        obj["note"] = UNKNOWN
    return obj

def extract_fields(description):
    """返回 (字段字典, 来源)。未配置密钥或两次都失败时走规则兜底。"""
    if has_model():
        for attempt in (1, 2):
            try:
                user = description
                if attempt == 2:
                    user = description + "\n（上一次输出无法解析为 JSON，请只输出 JSON）"
                return normalize(parse_json(call_llm(EXTRACT_PROMPT, user))), "model"
            except Exception:
                continue
    return normalize(rule_extract(description)), "rule"

def parse_intent(question):
    """口语提问 → 查询条件（模型不碰数据库，第 4.4 节）。"""
    if has_model():
        try:
            return parse_json(call_llm(INTENT_PROMPT, question)), "model"
        except Exception:
            pass
    intent = {"keyword": None, "volume": None, "note_max": None, "price_max": None}
    for key in ("高数", "高等数学", "线性代数", "线代", "概率论", "物理", "C 语言", "C语言",
                "数据结构", "数字电子", "四级", "思修", "马原"):
        if key in question:
            intent["keyword"] = key
            break
    if re.search(r"上册|上\b", question):
        intent["volume"] = "上"
    elif re.search(r"下册|下\b", question):
        intent["volume"] = "下"
    if re.search(r"笔记(少|不多)", question):
        intent["note_max"] = "少量"
    m = re.search(r"(\d+)\s*(?:元|块|以内|以下)", question)
    if m:
        intent["price_max"] = float(m.group(1))
    return intent, "rule"

# --------------------------------------------------------------------------
# 页面路由
# --------------------------------------------------------------------------
@app.route("/")
def index():
    db = get_db()
    total = db.execute("SELECT COUNT(*) AS c FROM books WHERE status='在售'").fetchone()["c"]
    new7 = db.execute(
        "SELECT COUNT(*) AS c FROM books WHERE status='在售'"
        " AND created_at >= datetime('now','localtime','-7 day')").fetchone()["c"]
    rows = db.execute("SELECT * FROM books WHERE status='在售'"
                      " ORDER BY created_at DESC, id DESC LIMIT 8").fetchall()
    return render_template("index.html", total=total, new7=new7, books=rows,
                           has_model=has_model(), model=MODEL)

@app.route("/market")
def market():
    return render_template("market.html", has_model=has_model())

@app.route("/publish")
def publish_page():
    return render_template("publish.html", has_model=has_model(), model=MODEL)

@app.route("/book/<int:book_id>")
def book_detail(book_id):
    row = get_db().execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if row is None:
        return render_template("book.html", book=None, has_model=has_model()), 404
    return render_template("book.html", book=row, has_model=has_model())

# --------------------------------------------------------------------------
# 接口：抽取、发布、检索、追问
# --------------------------------------------------------------------------
@app.route("/api/extract", methods=["POST"])
def extract():
    desc = ((request.json or {}).get("description") or "").strip()
    if not desc:
        return jsonify({"ok": False, "msg": "描述为空"}), 400
    if len(desc) > 500:
        desc = desc[:500]
    fields, source = extract_fields(desc)
    if not fields.get("title"):
        return jsonify({"ok": False, "msg": "没有识别到书名，请补充"}), 422
    return jsonify({"ok": True, "source": source, "book": fields})

@app.route("/api/publish", methods=["POST"])
def publish():
    payload = request.json or {}
    desc = (payload.get("description") or "").strip()
    if len(desc) < 4:
        return jsonify({"ok": False, "msg": "描述太短，至少写清书名"}), 400
    if len(desc) > 500:
        desc = desc[:500]
    fields, source = extract_fields(desc)
    if not fields.get("title"):
        return jsonify({"ok": False, "msg": "没有识别到书名，请补充后再提交"}), 422

    seller = (payload.get("seller") or "匿名").strip()[:20]
    contact = (payload.get("contact") or "").strip()[:30]
    values = [None if fields[k] in (UNKNOWN, None) else fields[k] for k in FIELDS]
    db = get_db()
    cur = db.execute(
        "INSERT INTO books (title, course, edition, publisher, condition, note, attachment,"
        " price, seller, contact, raw) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        values + [seller, contact, desc],
    )
    db.commit()
    row = db.execute("SELECT * FROM books WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify({"ok": True, "source": source, "id": row["id"],
                    "book": {k: row[k] for k in row.keys()}})

@app.route("/api/search", methods=["POST"])
def search():
    question = ((request.json or {}).get("question") or "").strip()
    if not question:
        return jsonify({"ok": False, "msg": "请输入检索内容"}), 400
    intent, source = parse_intent(question)
    db = get_db()
    sql, args = "SELECT * FROM books WHERE status='在售'", []
    if not intent.get("keyword") and source == "rule":       # 规则模式下认不出书名，不倒全库
        return jsonify({"ok": True, "total": 0, "items": [], "source": "rule", "msg": "没认出书名，换个说法试试"})
    if intent.get("keyword"):
        kw = TITLE_MAP.get(intent["keyword"], intent["keyword"])
        sql += " AND (title LIKE ? OR course LIKE ?)"
        args += [f"%{kw}%"] * 2
    if intent.get("price_max") is not None:
        sql += " AND (price IS NULL OR price <= ?)"
        args.append(intent["price_max"])
    rows = [dict(r) for r in db.execute(sql, args).fetchall()]

    volume = intent.get("volume")
    if volume:
        rows = [r for r in rows if volume in (r["title"] or "")]
    note_max = intent.get("note_max")
    if note_max in NOTE_ORDER:
        rows = [r for r in rows if (r["note"] or "无") in NOTE_ORDER
                and NOTE_ORDER[r["note"] or "无"] <= NOTE_ORDER[note_max]]
    return jsonify({"ok": True, "source": source, "intent": intent,
                    "total": len(rows), "items": rows[:10]})

@app.route("/api/ask", methods=["POST"])
def ask():
    payload = request.json or {}
    book_id, question = payload.get("id"), (payload.get("question") or "").strip()
    if not book_id or not question:
        return jsonify({"ok": False, "msg": "缺少书目或问题"}), 400
    row = get_db().execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if row is None:
        return jsonify({"ok": False, "msg": "书目不存在"}), 404
    book = dict(row)
    context = "；".join(f"{label}：{book[key] or '未说明'}" for label, key in [
        ("书名", "title"), ("课程", "course"), ("版次", "edition"), ("出版社", "publisher"),
        ("成色", "condition"), ("笔迹", "note"), ("附件", "attachment"), ("价格", "price")])
    if has_model():
        try:
            answer = call_llm(ANSWER_PROMPT, f"书目信息：{context}\n用户问题：{question}",
                              temperature=0.1)
            return jsonify({"ok": True, "answer": answer})
        except Exception:
            pass
    if "划" in question:                      # 划线不属于抽取字段，只能看笔迹程度
        if book.get("note") == "无":
            return jsonify({"ok": True, "answer": "卖家写的是没有笔记，也没提到划线。"})
        return jsonify({"ok": True,
                        "answer": f"卖家只写了笔迹{book.get('note') or '未说明'}，没说明有没有划线，"
                                  "建议直接问卖家。"})
    mapping = {"答案": "attachment", "附件": "attachment", "光盘": "attachment",
               "笔记": "note", "版": "edition", "出版": "publisher",
               "价格": "price", "多少钱": "price", "成色": "condition", "课程": "course"}
    for key, field in mapping.items():
        if key in question and book.get(field) not in (None, ""):
            return jsonify({"ok": True, "answer": f"卖家填写的是：{book[field]}"})
    return jsonify({"ok": True, "answer": "卖家未说明，建议联系卖家确认"})

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
