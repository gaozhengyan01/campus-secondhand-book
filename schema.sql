-- books 表（第 4.3 节）：12 个业务字段 + 描述原文 + 发布时间
CREATE TABLE IF NOT EXISTS books (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  title       TEXT    NOT NULL,           -- 书名，必填
  course      TEXT,                       -- 课程名
  edition     INTEGER,                    -- 版次，纯数字
  publisher   TEXT,                       -- 出版社
  condition   TEXT,                       -- 成色：全新/九成新/八成新/有笔记/有划线
  note        TEXT,                       -- 笔迹程度：无/少量/较多
  attachment  TEXT,                       -- 附件：答案册、光盘
  price       REAL,                       -- 价格（元），必须为正
  seller      TEXT,                       -- 卖家昵称
  contact     TEXT,                       -- 联系方式（脱敏展示）
  status      TEXT    NOT NULL DEFAULT '在售',   -- 在售/已售/下架
  raw         TEXT,                       -- 卖家描述原文，详情页展示“卖家原话”
  created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_books_status ON books (status);
