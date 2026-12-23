/* 页面级交互：按 body[data-page] 分工，不引第三方库 */
const $ = (s, r = document) => r.querySelector(s);
const PAGE = document.body.dataset.page || '';

async function post(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
  try { return await res.json(); } catch (e) { return { ok: false, msg: '返回格式异常' }; }
}

function setMsg(el, text, kind) {
  if (!el) return;
  el.textContent = text || '';
  el.className = 'msg' + (kind ? ' ' + kind : '');
}

const show = (v) => (v === null || v === undefined || v === '' ? '未说明' : v);

function fieldsTable(book) {
  const rows = [
    ['书名', book.title], ['课程', book.course], ['版次', book.edition],
    ['出版社', book.publisher], ['成色', book.condition], ['笔迹', book.note],
    ['附件', book.attachment], ['价格', book.price === null || book.price === undefined ? null : book.price + ' 元'],
  ];
  const body = rows.map(([k, v]) =>
    `<tr><th>${k}</th><td class="${v === null || v === undefined || v === '' ? 'null' : ''}">${show(v)}</td></tr>`
  ).join('');
  return `<table class="fields">${body}</table>`;
}

function bookRow(b) {
  const price = b.price === null || b.price === undefined ? '未标价' : '¥' + b.price;
  return `<a class="book" href="/book/${b.id}">
    <div><div class="t">${b.title}</div>
    <div class="m">${show(b.condition)} · 笔迹${show(b.note)} · ${show(b.edition)}版</div></div>
    <div class="p">${price}</div></a>`;
}

/* ---------- 市场 / 口语检索 ---------- */
if (PAGE === 'market') {
  const input = $('#question'), msg = $('#search-msg'), list = $('#results');
  async function run(q) {
    if (!q) { setMsg(msg, '先写一句想找的书', 'error'); return; }
    setMsg(msg, '解析条件并检索…');
    const data = await post('/api/search', { question: q });
    if (!data.ok) { setMsg(msg, data.msg || '检索失败', 'error'); return; }
    const it = data.intent || {};
    const parts = [
      it.keyword ? '关键词「' + it.keyword + '」' : '',
      it.volume ? it.volume + '册' : '',
      it.note_max ? '笔迹不高于「' + it.note_max + '」' : '',
      it.price_max ? '价格 ≤ ' + it.price_max + ' 元' : '',
    ].filter(Boolean);
    setMsg(msg, `解析成 ${parts.join('、') || '无条件'}，命中 ${data.total} 本（${data.source === 'model' ? '大模型解析' : '规则解析'}）`, 'ok');
    list.innerHTML = data.items.length ? data.items.map(bookRow).join('')
      : '<p class="muted">暂无匹配书目，换个说法，或去发布一本。</p>';
  }
  $('#search').onclick = () => run(input.value.trim());
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') run(input.value.trim()); });
  document.querySelectorAll('.chips button').forEach((b) => {
    b.onclick = () => { input.value = b.textContent; run(input.value); };
  });
}

/* ---------- 发布：先抽取，再确认 ---------- */
if (PAGE === 'publish') {
  const desc = $('#desc'), msg = $('#publish-msg'), out = $('#extracted');
  let last = null;

  $('#extract').onclick = async () => {
    const text = desc.value.trim();
    if (text.length < 4) { setMsg(msg, '先写一句书的情况', 'error'); return; }
    setMsg(msg, '整理中…');
    const data = await post('/api/extract', { description: text });
    if (!data.ok) { setMsg(msg, data.msg || '抽取失败', 'error'); return; }
    last = data.book;
    out.innerHTML = fieldsTable(last) +
      `<p class="muted">字段来源：${data.source === 'model' ? '大模型抽取' : '规则兜底'}（AI 整理，请与卖家核实）</p>`;
    setMsg(msg, '已整理，确认无误后点“确认发布”', 'ok');
  };

  $('#publish').onclick = async () => {
    const text = desc.value.trim();
    if (text.length < 4) { setMsg(msg, '先写一句书的情况', 'error'); return; }
    $('#publish').disabled = true;
    setMsg(msg, '提交中…');
    const data = await post('/api/publish', {
      description: text,
      seller: $('#seller').value.trim(),
      contact: $('#contact').value.trim(),
    });
    $('#publish').disabled = false;
    if (!data.ok) { setMsg(msg, data.msg || '发布失败', 'error'); return; }
    setMsg(msg, '已发布，正在跳转…', 'ok');
    location.href = '/book/' + data.id;
  };

  $('#demo').onclick = () => {
    desc.value = '高数上册 第7版 同济 九成新 笔记不多 20出';
    $('#extract').click();
  };
}

/* ---------- 详情：单本追问 ---------- */
if (PAGE === 'book') {
  const input = $('#ask-input'), box = $('#answers');
  async function ask(question) {
    if (!question) return;
    box.innerHTML += `<div class="q">${question}</div>`;
    input.value = '';
    const data = await post('/api/ask', { id: window.BOOK_ID, question });
    box.innerHTML += `<div class="a">${data.ok ? data.answer : (data.msg || '出错了')}</div>`;
    box.scrollTop = box.scrollHeight;
  }
  $('#ask').onclick = () => ask(input.value.trim());
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') ask(input.value.trim()); });
  document.querySelectorAll('.chips button').forEach((b) => {
    b.onclick = () => ask(b.textContent);
  });
}
