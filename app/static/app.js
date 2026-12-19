/* 高数 AI 学习包 · 前端 SPA（无构建依赖） */
'use strict';

/* ============================================================ 基础工具 */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/* 把标题里的 LaTeX 转成可读纯文本（用于标签/目录，避免块级公式挤坏布局） */
function readableMath(s) {
  return String(s == null ? '' : s).replace(/\$([^$]*)\$/g, (_, m) =>
    m.replace(/\\dfrac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '$1/$2')
      .replace(/\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '$1/$2')
      .replace(/\\dfrac\s*(\S)\s*(\S)/g, '$1/$2')
      .replace(/\\frac\s*(\S)\s*(\S)/g, '$1/$2')
      .replace(/\\infty/g, '∞')
      .replace(/\\cdot/g, '·')
      .replace(/\\[a-zA-Z]+/g, '')
      .replace(/[{}]/g, '')
      .replace(/\s+/g, ' ')).trim();
}

function mdToHtml(src) {
  if (!src) return '';
  const text = String(src).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const lines = text.split('\n');
  const out = [];
  let para = [], list = null, inCode = false, code = [];
  const inline = (s) => esc(s)
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');
  const flushPara = () => {
    if (para.length) { out.push('<p>' + inline(para.join('\n')) + '</p>'); para = []; }
  };
  const closeList = () => {
    if (list) { out.push(list === 'ul' ? '</ul>' : '</ol>'); list = null; }
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^```/.test(line)) {
      if (!inCode) { flushPara(); closeList(); inCode = true; code = []; }
      else { out.push('<pre><code>' + esc(code.join('\n')) + '</code></pre>'); inCode = false; }
      continue;
    }
    if (inCode) { code.push(line); continue; }
    if (/^\s*$/.test(line)) { flushPara(); closeList(); continue; }
    if (line.includes('|') && i + 1 < lines.length &&
        /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
      flushPara(); closeList();
      const cells = (r) => r.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => inline(c.trim()));
      out.push('<table><thead><tr>' + cells(line).map((c) => '<th>' + c + '</th>').join('') + '</tr></thead><tbody>');
      i += 2;
      while (i < lines.length && lines[i].includes('|') && lines[i].trim() !== '') {
        out.push('<tr>' + cells(lines[i]).map((c) => '<td>' + c + '</td>').join('') + '</tr>');
        i++;
      }
      out.push('</tbody></table>');
      i--;
      continue;
    }
    let m = /^(#{1,6})\s+(.*)$/.exec(line);
    if (m) {
      flushPara(); closeList();
      const lv = Math.min(m[1].length + 1, 6);
      out.push(`<h${lv}>` + inline(m[2]) + `</h${lv}>`);
      continue;
    }
    if (/^\s*>/.test(line)) {
      flushPara(); closeList();
      const q = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) { q.push(lines[i].replace(/^\s*>\s?/, '')); i++; }
      i--;
      out.push('<blockquote>' + inline(q.join('\n')) + '</blockquote>');
      continue;
    }
    if (/^\s*([-*+])\s+/.test(line)) {
      flushPara();
      if (list !== 'ul') { closeList(); out.push('<ul>'); list = 'ul'; }
      out.push('<li>' + inline(line.replace(/^\s*([-*+])\s+/, '')) + '</li>');
      continue;
    }
    m = /^\s*(\d+)[.)]\s+(.*)$/.exec(line);
    if (m) {
      flushPara();
      if (list !== 'ol') { closeList(); out.push('<ol>'); list = 'ol'; }
      out.push('<li>' + inline(m[2]) + '</li>');
      continue;
    }
    if (/^\s*(---|\*\*\*|___)\s*$/.test(line)) { flushPara(); closeList(); out.push('<hr>'); continue; }
    closeList();
    para.push(line);
  }
  if (inCode) out.push('<pre><code>' + esc(code.join('\n')) + '</code></pre>');
  flushPara(); closeList();
  return out.join('\n');
}

/* 在 MathJax 排版之前，把 $...$ / $$...$$ 包进带 data-tex 的 span。
   MathJax 渲染后的公式本身没法选中，这样划选时可以把原 TeX 源码还原出来，也能点击单个公式引用。 */
function wrapMathIn(root) {
  if (!root || !document.createTreeWalker) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || node.nodeValue.indexOf('$') === -1) return NodeFilter.FILTER_REJECT;
      const p = node.parentElement;
      if (!p) return NodeFilter.FILTER_REJECT;
      if (p.closest('pre, code, script, style, textarea, mjx-container, .math-src')) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  const nodes = [];
  let n;
  while ((n = walker.nextNode())) nodes.push(n);
  nodes.forEach((node) => {
    const text = node.nodeValue;
    const re = /\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g;
    let last = 0;
    let m;
    let frag = null;
    while ((m = re.exec(text))) {
      const display = m[1] !== undefined;
      const tex = (display ? m[1] : m[2]).trim();
      if (!tex) continue;
      if (!frag) frag = document.createDocumentFragment();
      if (m.index > last) frag.appendChild(document.createTextNode(text.slice(last, m.index)));
      const span = document.createElement('span');
      span.className = 'math-src' + (display ? ' math-display' : '');
      span.dataset.tex = tex;
      span.dataset.display = display ? '1' : '0';
      span.title = '点击可引用这个公式';
      span.textContent = display ? '$$' + tex + '$$' : '$' + tex + '$';
      frag.appendChild(span);
      last = m.index + m[0].length;
    }
    if (frag) {
      if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
      node.parentNode.replaceChild(frag, node);
    }
  });
}

function renderMath(el) {
  if (!el) return;
  try { wrapMathIn(el); } catch (e) { /* 忽略 */ }
  const run = () => {
    if (window.MathJax && window.MathJax.typesetPromise) {
      window.MathJax.typesetPromise([el]).catch(() => {});
    }
  };
  if (window.MathJax && window.MathJax.typesetPromise) run();
  else setTimeout(run, 900);
}

/* 从 DOM 选择范围里提取文字；公式会自动还原成 $...$ / $$...$$ 的 TeX 源码 */
function extractRangeText(range) {
  if (!range) return '';
  let container = range.commonAncestorContainer;
  if (container.nodeType === 3) container = container.parentNode;
  if (container && container.closest) {
    const wrap = container.closest('.math-src');
    if (wrap) container = wrap;
  }
  const parts = [];
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  const BLOCK = { P: 1, DIV: 1, LI: 1, H1: 1, H2: 1, H3: 1, H4: 1, H5: 1, H6: 1, TR: 1, BLOCKQUOTE: 1, BR: 1 };
  let node;
  while ((node = walker.nextNode())) {
    if (!range.intersectsNode(node)) continue;
    if (node.nodeType === 1) {
      if (node.matches && node.matches('.math-src')) {
        const tex = node.dataset.tex || '';
        if (tex) parts.push(node.dataset.display === '1' ? '\n$$' + tex + '$$\n' : '$' + tex + '$');
      } else if (node.tagName && BLOCK[node.tagName]) {
        parts.push('\n');
      }
      continue;
    }
    if (node.parentElement && node.parentElement.closest && node.parentElement.closest('.math-src')) continue;
    let slice = node.nodeValue || '';
    if (node === range.startContainer) slice = slice.slice(range.startOffset);
    if (node === range.endContainer) slice = slice.slice(0, range.endOffset);
    if (slice) parts.push(slice);
  }
  return parts.join('').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
}

function showAiSelectBtn(text, rect) {
  const btn = $('#ai-select-btn');
  if (!btn) return;
  btn.dataset.text = String(text || '').slice(0, 3000);
  btn.style.left = Math.max(8, Math.min(window.innerWidth - 116, (rect && (rect.right || rect.left)) || 0)) + 'px';
  btn.style.top = Math.min(window.innerHeight - 44, (((rect && (rect.bottom || rect.top)) || 0) + 6)) + 'px';
  btn.classList.remove('hidden');
  btn.onclick = (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    state.ai.quote = btn.dataset.text || '';
    btn.classList.add('hidden');
    try { if (window.getSelection) window.getSelection().removeAllRanges(); } catch (e) { /* 忽略 */ }
    toggleAIPanel(true);
    renderAIPanel();
    const inp = $('#ai-input');
    if (inp) inp.focus();
  };
}

function sourcesHtml(sources) {
  if (!sources || !sources.length) return '';
  return '<div class="sources">参考：' + sources.map((s) =>
    '<span class="tag">' + esc(s.source) + ' · ' + esc(s.heading) + '</span>').join(' ') + '</div>';
}

let toastTimer = null;
function toast(msg, kind = '') {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast ' + (kind || '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.className = 'toast hidden'; }, 3800);
}

function confirmModal(message, title = '确认', confirmText = '确定') {
  return new Promise((resolve) => {
    const root = $('#modal-root');
    root.innerHTML = '<div class="modal-mask"><div class="modal"><h3>' + esc(title) +
      '</h3><p>' + esc(message) + '</p><div class="row"><button class="btn" data-m="cancel">取消</button>' +
      '<button class="btn primary" data-m="ok">' + esc(confirmText) + '</button></div></div></div>';
    const done = (v) => { root.innerHTML = ''; resolve(v); };
    $('[data-m="cancel"]', root).onclick = () => done(false);
    $('[data-m="ok"]', root).onclick = () => done(true);
  });
}

function copyText(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => toast('已复制', 'success')).catch(() => prompt('复制下面内容：', text));
  } else {
    prompt('复制下面内容：', text);
  }
}

/* ============================================================ 状态与接口 */
const state = {
  token: localStorage.getItem('gs_token') || '',
  user: null,
  taxonomy: null,
  view: 'dashboard',
  selectedSections: [],
  pendingPoint: null,
  pointIndex: [],
  currentPoint: null,
  bankFilter: null,
  currentLecture: null,
  lectureDetail: null,
  ai: { messages: [], quote: '', image: '', context: '', sending: false, mode: 'teacher', saved: {} },
  quiz: null,
  account: null,
  providers: null,
};

function defaultQuizState() {
  return {
    filter: { sections: [], source: '', scope: 'plan' },
    appliedSections: [],
    pool: [],
    queue: [],
    current: null,
    loading: false,
    loaded: false,
    revealed: false,
    ratings: {},
    draws: 0,
    qUrl: '',
    aUrl: '',
    imageBusy: false,
  };
}
state.quiz = defaultQuizState();

function selectedSectionsKey() {
  return 'gs_plan_sections' + (state.user && state.user.id ? '_' + state.user.id : '');
}

function loadSelectedSections() {
  try {
    const arr = JSON.parse(localStorage.getItem(selectedSectionsKey()) || '[]');
    state.selectedSections = Array.isArray(arr) ? arr.filter((x) => typeof x === 'string') : [];
  } catch (e) {
    state.selectedSections = [];
  }
}

function saveSelectedSections() {
  try {
    localStorage.setItem(selectedSectionsKey(), JSON.stringify(state.selectedSections));
  } catch (e) { /* 忽略本地存储失败 */ }
}

function sameSectionIds(a, b) {
  const x = (a || []).slice().sort().join('|');
  const y = (b || []).slice().sort().join('|');
  return x === y;
}

function userHasAccess() {
  const u = state.user;
  if (!u) return false;
  if (u.is_admin || u.is_active === true) return true;
  if (u.plan === 'test' || u.plan === 'forever' || u.plan === 'admin') return true;
  if (u.is_active === false) return false;
  // 兼容旧会话：没有 is_active 字段时按到期时间判断
  const exp = u.plan_expires_at ? new Date(u.plan_expires_at).getTime() : 0;
  return !!exp && exp > Date.now();
}

function getDeviceId() {
  let id = localStorage.getItem('gs_device');
  if (!id) {
    id = (window.crypto && crypto.randomUUID) ? crypto.randomUUID()
      : 'dev-' + Date.now() + '-' + Math.random().toString(16).slice(2);
    localStorage.setItem('gs_device', id);
  }
  return id;
}

function getDeviceName() {
  const ua = navigator.userAgent || '';
  const b = /Edg\//.test(ua) ? 'Edge' : /Chrome\//.test(ua) ? 'Chrome'
    : /Firefox\//.test(ua) ? 'Firefox' : /Safari\//.test(ua) ? 'Safari' : '浏览器';
  const p = /Windows/.test(ua) ? 'Windows' : /Mac OS/.test(ua) ? 'macOS'
    : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : (navigator.platform || '设备');
  return p + ' · ' + b;
}

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (state.token) headers['Authorization'] = 'Bearer ' + state.token;
  let body = opts.body;
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, Object.assign({}, opts, { headers, body }));
  } catch (e) {
    const err = new Error('无法连接服务器，请确认服务已启动');
    err.network = true;
    throw err;
  }
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok) {
    const d = data.detail;
    const msg = (d && d.message) || (typeof d === 'string' ? d : '') || data.message || ('请求失败（' + res.status + '）');
    const err = new Error(msg);
    err.status = res.status;
    err.code = d && d.code;
    err.detail = d;
    err.data = data;
    if (res.status === 401 && state.token && !path.startsWith('/api/auth/')) {
      setTimeout(() => { logoutLocal(); toast(msg || '登录已失效，请重新登录', 'error'); }, 0);
    }
    if (err.code === 'trial_expired' && state.user) {
      state.user.is_active = false;
      setTimeout(() => { if (state.token && state.user && !userHasAccess()) showPaywallModal(); }, 0);
    }
    throw err;
  }
  return data;
}

/* ============================================================ 登录 / 注册 */
function setSession(token, user) {
  state.token = token;
  state.user = user;
  state.onboardingShown = false;
  state.onboardingSkipped = false;
  state.quiz = defaultQuizState();
  localStorage.setItem('gs_token', token);
  showApp();
}

function logoutLocal() {
  state.token = '';
  state.user = null;
  state.selectedSections = [];
  state.ai.messages = [];
  state.ai.quote = '';
  state.ai.sending = false;
  state.ai.mode = 'teacher';
  state.ai.saved = {};
  localStorage.removeItem('gs_token');
  document.body.classList.remove('ai-open');
  const aiPanel = $('#ai-panel');
  if (aiPanel) aiPanel.classList.add('hidden');
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.add('hidden');
  const aiSel = $('#ai-select-btn');
  if (aiSel) aiSel.classList.add('hidden');
  $('#app-view').classList.add('hidden');
  $('#auth-view').classList.remove('hidden');
  $('#login-form').classList.remove('hidden');
  $('#register-form').classList.add('hidden');
  $('#forgot-form').classList.add('hidden');
  $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'login'));
}

function showApp() {
  $('#auth-view').classList.add('hidden');
  $('#app-view').classList.remove('hidden');
  loadSelectedSections();
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.remove('hidden');
  buildSidebar();
  updateChip();
  showView('dashboard');
  setTimeout(maybeOnboardApiKey, 500);
}

/* 首次进入（没有 API Key）时：只让用户粘贴一个 DeepSeek API Key，自动配好文字+视觉两个模型 */
async function maybeOnboardApiKey() {
  if (!state.token || !userHasAccess() || state.onboardingShown || state.onboardingSkipped) return;
  state.onboardingShown = true;
  try {
    const acc = await api('/api/account');
    if (acc.api_key && acc.api_key.has_key) return;
  } catch (e) { return; }
  openApiKeyOnboarding();
}

function openApiKeyOnboarding() {
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>先花 10 秒配好 API Key</h3>' +
      '<p class="muted small">粘贴你的 DeepSeek API Key 即可。同一个 Key 同时用于文字对话和拍照搜题（模型 deepseek-flash，支持读图）；暂时不想用 AI 也可以先跳过。</p>' +
      '<label>DeepSeek API Key<input id="onboarding-key" type="password" placeholder="sk-…" autocomplete="off"></label>' +
      '<div class="chips">' +
        '<button class="btn primary" id="onboarding-save" type="button">保存并开始</button>' +
        '<a class="btn" href="https://platform.deepseek.com/api_keys" target="_blank" rel="noopener">去获取 Key</a>' +
        '<a class="btn" href="https://platform.deepseek.com/sign_up" target="_blank" rel="noopener">注册 DeepSeek</a>' +
        '<button class="btn ghost" id="onboarding-skip" type="button">先跳过</button>' +
      '</div>' +
      '<div id="onboarding-msg"></div>' +
      '<p class="muted small" style="margin-top:8px">以后想换服务商/模型：左侧「我的 API Key」→「高级设置」。</p>' +
    '</div></div>';
  const msg = (html) => { const el = $('#onboarding-msg'); if (el) el.innerHTML = html; };
  $('#onboarding-skip').onclick = () => {
    state.onboardingSkipped = true;
    root.innerHTML = '';
  };
  $('#onboarding-save').onclick = async () => {
    const key = $('#onboarding-key').value.trim();
    if (!key) { msg('<div class="notice red" style="margin-top:8px">请先粘贴 API Key</div>'); return; }
    const btn = $('#onboarding-save');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>保存中…';
    try {
      await api('/api/account/key', { method: 'PUT', body: { provider: 'deepseek', api_key: key } });
      root.innerHTML = '';
      toast('API Key 已保存，可以开始用了', 'success');
    } catch (e) {
      msg('<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>');
      btn.disabled = false;
      btn.textContent = '保存并开始';
    }
  };
  setTimeout(() => { const inp = $('#onboarding-key'); if (inp) inp.focus(); }, 100);
}

function updateChip() {
  const u = state.user;
  let suffix = '';
  if (u && u.is_admin) suffix = ' · 管理员';
  else if (u && u.plan === 'test') suffix = ' · 测试服';
  else if (u && u.plan === 'forever') suffix = ' · 永久免费';
  else if (u && u.is_active === false) suffix = ' · 试用已结束';
  else if (u && u.plan === 'trial') suffix = ' · 试用中';
  $('#user-chip').textContent = u ? (u.username + suffix) : '';
}

function bindAuth() {
  $$('.auth-tabs .tab').forEach((tab) => {
    tab.onclick = () => {
      const name = tab.dataset.tab;
      $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t === tab));
      $('#login-form').classList.toggle('hidden', name !== 'login');
      $('#register-form').classList.toggle('hidden', name !== 'register');
      $('#forgot-form').classList.add('hidden');
    };
  });

  $('#login-form').onsubmit = async (ev) => {
    ev.preventDefault();
    const username = $('#login-username').value.trim();
    const password = $('#login-password').value;
    if (!username || !password) return;
    const send = async (force) => api('/api/auth/login', {
      method: 'POST',
      body: { username, password, device_id: getDeviceId(), device_name: getDeviceName(), force: !!force },
    });
    try {
      let r;
      try {
        r = await send(false);
      } catch (e) {
        if (e.code === 'device_conflict' && e.detail) {
          const ok = await confirmModal(e.detail.message, '账号已在其他设备登录', '强制登录');
          if (!ok) return;
          r = await send(true);
        } else {
          throw e;
        }
      }
      setSession(r.token, r.user);
      toast('登录成功', 'success');
    } catch (e) {
      toast(e.message || '登录失败', 'error');
    }
  };

  $('#register-form').onsubmit = async (ev) => {
    ev.preventDefault();
    const payload = {
      username: $('#reg-username').value.trim(),
      password: $('#reg-password').value,
      email: $('#reg-email').value.trim() || null,
      recovery_question: $('#reg-question').value.trim() || null,
      recovery_answer: $('#reg-answer').value.trim() || null,
      referral_code: $('#reg-ref').value.trim() || null,
      device_id: getDeviceId(),
      device_name: getDeviceName(),
    };
    try {
      const r = await api('/api/auth/register', { method: 'POST', body: payload });
      setSession(r.token, r.user);
      toast('注册成功，已自动登录', 'success');
    } catch (e) {
      toast(e.message || '注册失败', 'error');
    }
  };

  $('#link-forgot').onclick = (ev) => {
    ev.preventDefault();
    $('#login-form').classList.add('hidden');
    $('#register-form').classList.add('hidden');
    $('#forgot-form').classList.remove('hidden');
    $('#forgot-step2').classList.add('hidden');
  };
  $('#link-back-login').onclick = (ev) => {
    ev.preventDefault();
    $('#forgot-form').classList.add('hidden');
    $('#login-form').classList.remove('hidden');
    $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'login'));
  };
  $('#forgot-load').onclick = async () => {
    const username = $('#forgot-username').value.trim();
    if (!username) return;
    try {
      const r = await api('/api/auth/recovery?username=' + encodeURIComponent(username));
      $('#forgot-question').textContent = '密保问题：' + r.question;
      $('#forgot-step2').classList.remove('hidden');
    } catch (e) {
      toast(e.message || '查询失败', 'error');
    }
  };
  $('#forgot-form').onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api('/api/auth/reset_password', {
        method: 'POST',
        body: {
          username: $('#forgot-username').value.trim(),
          answer: $('#forgot-answer').value.trim(),
          new_password: $('#forgot-newpass').value,
        },
      });
      toast('密码已重置，请用新密码登录', 'success');
      $('#forgot-form').classList.add('hidden');
      $('#login-form').classList.remove('hidden');
      $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'login'));
    } catch (e) {
      toast(e.message || '重置失败', 'error');
    }
  };

  $('#btn-logout').onclick = async () => {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
    logoutLocal();
  };
  $('#menu-toggle').onclick = () => $('#sidebar').classList.toggle('open');
}

/* ============================================================ 导航与视图调度 */
const NAV = [
  { id: 'dashboard', label: '应考首页', icon: '🏠' },
  { id: 'points', label: '课本', icon: '📚' },
  { id: 'bank', label: '题库', icon: '🗂️' },
  { id: 'quiz', label: '抽题模式', icon: '🎲' },
  { id: 'plan', label: '考情复习计划', icon: '🗓️' },
  { id: 'lectures', label: '速成课', icon: '🎬' },
  { id: 'solve', label: '搜题', icon: '🔍' },
  { id: 'key', label: '我的 API Key', icon: '🔑' },
  { id: 'account', label: '账号与设备', icon: '👤' },
  { id: 'billing', label: '收费与邀请', icon: '💳' },
  { id: 'admin', label: '管理后台', icon: '🛠️', admin: true },
];

function buildSidebar() {
  const sb = $('#sidebar');
  if (!sb) return;
  const items = NAV.filter((n) => !n.admin || (state.user && state.user.is_admin));
  sb.innerHTML = items.map((n) =>
    '<button class="nav-item ' + (n.id === state.view ? 'active' : '') + '" data-view="' + n.id + '">' +
    '<span class="nav-icon">' + n.icon + '</span>' + esc(n.label) + '</button>').join('') +
    '<div class="nav-sep"></div><div class="muted small" style="padding:4px 12px">学习模式 · 后续开放</div>';
  $$('.nav-item', sb).forEach((b) => {
    b.onclick = () => { sb.classList.remove('open'); showView(b.dataset.view); };
  });
}

const VIEW_LABELS = {
  dashboard: '应考首页',
  points: '课本',
  bank: '题库',
  quiz: '抽题模式',
  plan: '考情复习计划',
  lectures: '速成课',
  solve: '搜题',
  key: '我的 API Key',
  account: '账号与设备',
  billing: '收费与邀请',
  admin: '管理后台',
};

async function showView(view) {
  if (state.user && !userHasAccess() && !['billing', 'account'].includes(view)) {
    await showView('billing');
    await showPaywallModal();
    return;
  }
  state.view = view;
  setAIContext(VIEW_LABELS[view] || '');
  buildSidebar();
  const main = $('#main');
  main.innerHTML = '<div class="empty"><span class="spinner"></span>加载中…</div>';
  try {
    await VIEWS[view]();
  } catch (e) {
    if (e && (e.code === 'session_expired' || e.code === 'unauthorized')) return;
    main.innerHTML = '<div class="card"><div class="notice red">加载失败：' + esc(e.message || e) + '</div></div>';
  }
}

async function ensureTaxonomy() {
  if (!state.taxonomy) state.taxonomy = await api('/api/taxonomy');
  return state.taxonomy;
}

function bindGotoPoint(root) {
  $$('[data-goto-point]', root).forEach((b) => {
    b.onclick = () => {
      const id = b.dataset.gotoPoint;
      if (!id) return;
      state.pendingPoint = id;
      showView('points');
    };
  });
}

/* ============================================================ 首页 */
async function viewDashboard() {
  const t = await ensureTaxonomy();
  const s = t.stats;
  const u = state.user;
  const planLine = u.plan_expires_at
    ? '<span class="tag green">套餐有效期至 ' + esc(String(u.plan_expires_at).slice(0, 10)) + '</span>'
    : '<span class="tag amber">未开通套餐 · 内测版可免费开通</span>';
  $('#main').innerHTML =
    '<div class="card hero">' +
      '<h2>你好，' + esc(u.username) + ' 👋</h2>' +
      '<p>当前是「应考模式」：课本、资料突击、速成课、搜题一步到位。先选一个入口开始。</p>' +
      '<div class="chips">' +
        '<button class="btn small" data-go="points">打开课本</button>' +
        '<button class="btn small" data-go="plan">资料分析与复习计划</button>' +
        '<button class="btn small" data-go="lectures">看速成课</button>' +
        '<button class="btn small" data-go="solve">搜题</button>' +
      '</div>' +
    '</div>' +
    '<div class="grid cols-2">' +
      '<div class="mode-card"><div class="mode-title">📈 应考模式 <span class="tag primary">当前开发</span></div>' +
        '<p class="muted small">按考点分类复习；上传模拟题/复习PPT/真题让 AI 找突击点；配合速成课和搜题。</p>' +
        '<button class="btn small primary" data-go="points">进入应考模式</button></div>' +
      '<div class="mode-card disabled"><div class="mode-title">📖 学习模式 <span class="tag gray">暂未开放</span></div>' +
        '<p class="muted small">按章节系统学习，具体内容后续版本开放。</p>' +
        '<button class="btn small" disabled>敬请期待</button></div>' +
    '</div>' +
    '<div class="grid cols-4">' +
      '<div class="stat-card"><div class="num">' + s.chapters + '</div><div class="label">章（教材目录）</div></div>' +
      '<div class="stat-card"><div class="num">' + s.sections + '</div><div class="label">节 · 考点</div></div>' +
      '<div class="stat-card"><div class="num">' + s.lectures + '</div><div class="label">速成课讲数</div></div>' +
      '<div class="stat-card"><div class="num">' + s.lecture_topics + '</div><div class="label">速成课要点</div></div>' +
    '</div>' +
    '<div class="card">' +
      '<h3>我的状态</h3>' +
      '<div class="kv"><span>账号</span><span>' + esc(u.username) + (u.is_admin ? '（管理员）' : '') + '</span></div>' +
      '<div class="kv"><span>套餐</span><span>' + planLine + '</span></div>' +
      '<div class="kv"><span>下次下单减免</span><span>' + (u.discount_percent || 0) + '%</span></div>' +
      '<div class="chips" style="margin-top:10px">' +
        '<button class="btn small" data-go="key">配置 / 查看 API Key</button>' +
        '<button class="btn small" data-go="billing">查看套餐与邀请</button>' +
      '</div>' +
    '</div>';
  $$('#main [data-go]').forEach((b) => { b.onclick = () => showView(b.dataset.go); });
}

/* ============================================================ 课本：原书 PDF 逐页阅读 */
let pdfPageObserver = null;

function loadPdfPageImage(pageNo) {
  const el = document.getElementById('pdf-page-' + pageNo);
  if (!el) return;
  const slot = el.querySelector('.pdf-page-slot');
  if (!slot || slot.dataset.loading === '1' || slot.dataset.loaded === '1') return;
  slot.dataset.loading = '1';
  slot.innerHTML = '<div class="pdf-page-loading muted small"><span class="spinner"></span>正在加载原书页…</div>';
  fetch('/api/source-page/textbook/' + pageNo, {
    headers: { Authorization: 'Bearer ' + state.token },
  }).then((res) => {
    if (!res.ok) throw new Error('原书页图加载失败');
    return res.blob();
  }).then((blob) => {
    slot.innerHTML = '<img class="pdf-page-img" draggable="false" alt="PDF 第 ' + pageNo + ' 页" src="' + URL.createObjectURL(blob) + '">';
    slot.dataset.loaded = '1';
  }).catch((e) => {
    slot.innerHTML = '<div class="notice red">' + esc(e.message || '原书页图加载失败') +
      ' <button class="btn small" type="button" data-pdf-retry="' + pageNo + '">重试</button></div>';
    const retry = slot.querySelector('[data-pdf-retry]');
    if (retry) retry.onclick = () => { delete slot.dataset.loading; loadPdfPageImage(pageNo); };
  }).finally(() => {
    delete slot.dataset.loading;
  });
}

async function jumpToPoint(id) {
  const sec = (state.pointIndex || []).find((x) => x.id === id);
  if (!sec) return;
  state.currentPoint = sec;
  $$('#chapter-list .sec-btn').forEach((b) => b.classList.toggle('active', b.dataset.point === id));
  setAIContext('课本 · ' + sec.chapter_title + ' · ' + sec.title);
  const title = $('#point-reader-title');
  const sub = $('#point-reader-sub');
  if (title) title.textContent = sec.title;
  if (sub) sub.textContent = sec.chapter_title + (sec.pdf_page_start ? ' · PDF 第 ' + sec.pdf_page_start + ' 页起' : '');
  const viewer = $('#pdf-viewer');
  const pageEl = sec.pdf_page_start ? document.getElementById('pdf-page-' + sec.pdf_page_start) : null;
  if (viewer && pageEl) viewer.scrollTop = Math.max(0, pageEl.offsetTop - 4);
  const planBtn = $('#btn-add-plan');
  if (planBtn) planBtn.textContent = state.selectedSections.includes(id) ? '移出复习计划' : '加入复习计划';
  await loadPointBank(id, sec);
}

async function viewPoints() {
  const t = await ensureTaxonomy();
  const sections = [];
  t.chapters.forEach((ch) => {
    ch.sections.forEach((s) => {
      sections.push(Object.assign({}, s, { chapter_id: ch.id, chapter_title: ch.title }));
    });
  });
  state.pointIndex = sections;
  const total = Number(t.pdf_page_count || 0);
  let pagesHtml = '';
  if (total > 0) {
    const parts = [];
    for (let p = 1; p <= total; p++) {
      parts.push(
        '<div class="pdf-page" id="pdf-page-' + p + '" data-pdf-page="' + p + '" draggable="true">' +
          '<div class="pdf-page-tools">' +
            '<span class="pdf-page-no">PDF 第 ' + p + ' 页</span>' +
            '<span class="pdf-page-actions">' +
              '<button class="btn small ghost" type="button" data-pdf-ask="' + p + '">🤖 问 AI</button>' +
              '<span class="pdf-page-drag" title="拖到右侧 AI 面板提问">⠿ 拖到 AI</span>' +
            '</span>' +
          '</div>' +
          '<div class="pdf-page-slot" data-pdf-slot="' + p + '"></div>' +
        '</div>'
      );
    }
    pagesHtml = parts.join('');
  } else {
    pagesHtml = '<div class="empty">原书 PDF 页图暂时不可用</div>';
  }
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>课本</h2>' +
      '<div class="sub">教材原书 PDF 逐页阅读 · 左侧目录按小节锚定 PDF 页码 · 每页可拖到右侧 AI 讲解</div></div></div>' +
    '<div class="points-layout">' +
      '<div id="chapter-list">' +
        t.chapters.map((ch, i) =>
          '<details class="chapter" ' + (i === 0 ? 'open' : '') + '>' +
            '<summary><span>' + esc(ch.title) + '</span><span class="tag">' + ch.sections.length + ' 节</span></summary>' +
            '<div class="sec-list">' +
              ch.sections.map((sec) =>
                '<button class="sec-btn" data-point="' + esc(sec.id) + '">' +
                  '<span>' + esc(sec.title) + '</span>' +
                  (sec.pdf_page_start ? '<span class="sec-page">PDF p.' + sec.pdf_page_start + '</span>' : '') +
                '</button>').join('') +
            '</div>' +
          '</details>').join('') +
      '</div>' +
      '<div class="point-reader">' +
        '<div class="card point-reader-head">' +
          '<div><h3 id="point-reader-title">教材原书</h3><div class="muted small" id="point-reader-sub">点击左侧目录跳到对应 PDF 页；下方显示本节题卡</div></div>' +
          '<div class="chips"><button class="btn small" id="btn-add-plan" type="button">加入复习计划</button></div>' +
        '</div>' +
        '<div class="card">' +
          '<div id="pdf-viewer" class="pdf-viewer">' + pagesHtml + '</div>' +
          '<div class="muted small" style="margin-top:8px">每一页都是独立图片：可点每页右上角「问 AI」，或直接把页面拖到右侧 AI 面板。</div>' +
        '</div>' +
        '<div class="card" id="point-bank-card"><div id="point-bank"></div></div>' +
      '</div>' +
    '</div>';
  $$('#chapter-list .sec-btn').forEach((b) => { b.onclick = () => jumpToPoint(b.dataset.point); });
  const viewer = $('#pdf-viewer');
  if (viewer && total > 0) {
    if (pdfPageObserver) pdfPageObserver.disconnect();
    if ('IntersectionObserver' in window) {
      pdfPageObserver = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const page = Number(entry.target.dataset.pdfPage);
          pdfPageObserver.unobserve(entry.target);
          loadPdfPageImage(page);
        });
      }, { root: viewer, rootMargin: '700px 0px', threshold: 0.01 });
      $$('.pdf-page', viewer).forEach((el) => pdfPageObserver.observe(el));
    } else {
      $$('.pdf-page', viewer).forEach((el) => loadPdfPageImage(Number(el.dataset.pdfPage)));
    }
    $$('.pdf-page', viewer).forEach((el) => {
      const page = Number(el.dataset.pdfPage);
      el.addEventListener('dragstart', (ev) => {
        if (!ev.dataTransfer) return;
        ev.dataTransfer.effectAllowed = 'copy';
        ev.dataTransfer.setData('application/x-pdfpage', String(page));
        ev.dataTransfer.setData('text/plain', '原书 PDF 第 ' + page + ' 页');
        const panel = $('#ai-panel');
        if (panel && panel.classList.contains('hidden')) toggleAIPanel(true);
      });
      const ask = el.querySelector('[data-pdf-ask]');
      if (ask) ask.onclick = () => attachPdfPageToAI(page);
    });
  }
  $('#btn-add-plan').onclick = () => {
    const sec = state.currentPoint;
    if (!sec) return;
    toggleSection(sec.id);
    const btn = $('#btn-add-plan');
    if (btn) btn.textContent = state.selectedSections.includes(sec.id) ? '移出复习计划' : '加入复习计划';
    toast(state.selectedSections.includes(sec.id) ? '已加入复习计划' : '已移出复习计划');
  };
  const initial = state.pendingPoint || (state.currentPoint && state.currentPoint.id) ||
    (sections[0] && sections[0].id);
  state.pendingPoint = null;
  if (initial) await jumpToPoint(initial);
}

async function loadPointScan(sectionId, kind, slotId) {
  const slot = document.getElementById(slotId);
  if (!slot || slot.dataset.loaded === '1' || slot.dataset.loading === '1') return;
  slot.dataset.loading = '1';
  slot.innerHTML = '<div class="muted"><span class="spinner"></span>正在加载原书扫描页…</div>';
  try {
    const url = await fetchAuthBlobUrl('/api/points/' + encodeURIComponent(sectionId) + '/scan?kind=' + kind);
    slot.innerHTML = '<img class="point-scan-img" src="' + url + '" alt="原书扫描页" loading="lazy">';
    slot.dataset.loaded = '1';
  } catch (e) {
    slot.innerHTML = '<div class="notice red">原书扫描页加载失败：' + esc(e.message) + '</div>';
  } finally {
    delete slot.dataset.loading;
  }
}

function bindPointScanTabs(sectionId) {
  $$('#point-detail .point-scan-tabs').forEach((tabs) => {
    const kind = tabs.dataset.pointTabs === 'knowledge' ? 'textbook' : 'exercise';
    const scanId = kind === 'textbook' ? 'point-knowledge-scan' : 'point-exercise-scan';
    const textId = kind === 'textbook' ? 'point-knowledge-text' : 'point-exercise-text';
    const buttons = $$('button[data-point-mode]', tabs);
    const show = (mode) => {
      buttons.forEach((b) => b.classList.toggle('primary', b.dataset.pointMode === mode));
      const scan = document.getElementById(scanId);
      const text = document.getElementById(textId);
      if (scan) scan.style.display = mode === 'scan' ? '' : 'none';
      if (text) text.style.display = mode === 'text' ? '' : 'none';
      if (mode === 'scan') loadPointScan(sectionId, kind, scanId);
    };
    buttons.forEach((b) => { b.onclick = () => show(b.dataset.pointMode); });
    const active = buttons.find((b) => b.classList.contains('primary'));
    if (active && active.dataset.pointMode === 'scan') loadPointScan(sectionId, kind, scanId);
  });
}

async function loadPoint(id) {
  $$('#chapter-list .sec-btn').forEach((b) => b.classList.toggle('active', b.dataset.point === id));
  const d = await api('/api/points/' + encodeURIComponent(id));
  state.currentPoint = d;
  setAIContext('课本 · ' + d.chapter_title + ' · ' + d.title);
  const dp = $('#point-detail');
  const topics = d.lecture_topics || [];
  const ex = d.exercise;
  const scanPages = d.scan_pages || {};
  const tbPages = scanPages.textbook || [];
  const exPages = scanPages.exercise || [];
  dp.innerHTML =
    '<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">' +
      '<div><h3>' + esc(d.title) + '</h3><div class="muted small">' + esc(d.chapter_title) + '</div></div>' +
      '<div class="chips">' +
        '<button class="btn small primary" id="btn-ai-point">AI 讲解</button>' +
        '<button class="btn small" id="btn-add-plan">' + (state.selectedSections.includes(d.id) ? '移出复习计划' : '加入复习计划') + '</button>' +
      '</div>' +
    '</div>' +
    '<div id="point-ai-result"></div>' +
    (topics.length ? '<div class="chips" style="margin:10px 0">' + topics.slice(0, 16).map((tp) =>
      '<span class="tag" title="' + esc(tp.lecture_title) + '">' + esc(tp.time) + ' ' + esc(readableMath(tp.title)) + '</span>').join('') + '</div>' : '') +
    '<h4 style="margin-top:14px">知识点整理</h4>' +
    (tbPages.length
      ? '<div class="chips point-scan-tabs" data-point-tabs="knowledge">' +
          '<button class="btn small primary" data-point-mode="scan" type="button">原书扫描页（' + tbPages.length + ' 页，推荐）</button>' +
          '<button class="btn small" data-point-mode="text" type="button">文字检索稿（OCR 不完整）</button>' +
        '</div>' +
        '<div class="notice" style="margin:8px 0">阅读以原书扫描页为准；文字检索稿仅供搜索/检索，可能缺符号。AI 讲解仍基于文字检索稿，公式请以扫描页为准。</div>'
      : '') +
    (tbPages.length ? '<div id="point-knowledge-scan" class="point-scan"></div>' : '') +
    '<div id="point-knowledge-text" class="knowledge md"' + (tbPages.length ? ' style="display:none"' : '') + '>' +
      (d.knowledge_truncated ? '<div class="notice">内容较长，仅显示前一部分；完整原文见仓库 AI炼化 里的教材 Markdown。</div>' : '') +
      mdToHtml(d.knowledge) +
    '</div>' +
    '<h4 style="margin-top:18px">常考题型' + (ex ? ' · ' + esc(ex.title) : '') + '</h4>' +
    (ex
      ? (exPages.length
          ? '<div class="chips point-scan-tabs" data-point-tabs="exercise">' +
              '<button class="btn small primary" data-point-mode="scan" type="button">原书扫描页（' + exPages.length + ' 页，推荐）</button>' +
              '<button class="btn small" data-point-mode="text" type="button">文字检索稿（OCR 不完整）</button>' +
            '</div>' +
            '<div class="notice" style="margin:8px 0">常考题型以原书习题解答扫描页为准；文字检索稿仅供检索。</div>'
          : '') +
        (exPages.length ? '<div id="point-exercise-scan" class="point-scan"></div>' : '') +
        '<div id="point-exercise-text"' + (exPages.length ? ' style="display:none"' : '') + '>' +
          '<div class="muted small">共 ' + ex.total + ' 题' + (ex.truncated ? '（展示前 12 题）' : '') + '</div>' +
          ex.problems.map((p) =>
            '<details class="problem"><summary>第 ' + esc(p.label) + ' 题</summary><div class="md">' + mdToHtml(p.md) + '</div></details>').join('') +
        '</div>'
      : '<div class="empty">这一节没有对应的习题解析</div>') +
    '<div id="point-bank"></div>';
  renderMath(dp);
  bindPointScanTabs(id);
  loadPointBank(id, d);

  $('#btn-ai-point').onclick = async () => {
    const box = $('#point-ai-result');
    box.innerHTML = '<div class="result-box"><span class="spinner"></span>AI 正在讲解…</div>';
    try {
      const r = await api('/api/ai/ask', {
        method: 'POST',
        body: { question: '请讲解考点「' + d.chapter_title + ' · ' + d.title + '」：核心知识点、常考题型、做题思路和易错点。' },
      });
      box.innerHTML = '<div class="result-box"><div class="md">' + mdToHtml(r.answer) + '</div>' + sourcesHtml(r.sources) + '</div>';
      renderMath(box);
      bindGotoPoint(box);
    } catch (e) {
      box.innerHTML = '<div class="result-box error">' + esc(e.message) + '</div>';
    }
  };
  $('#btn-add-plan').onclick = () => {
    toggleSection(d.id);
    loadPoint(id);
    toast(state.selectedSections.includes(d.id) ? '已加入复习计划' : '已移出复习计划');
  };
}

function toggleSection(id) {
  const i = state.selectedSections.indexOf(id);
  if (i >= 0) state.selectedSections.splice(i, 1);
  else state.selectedSections.push(id);
  saveSelectedSections();
}

async function loadPointBank(sectionId, d) {
  const box = $('#point-bank');
  if (!box) return;
  try {
    const r = await api('/api/bank/cards?section_id=' + encodeURIComponent(sectionId) + '&limit=8');
    box.innerHTML = '<div class="point-bank-head"><h4>本节题卡（' + r.total + '）</h4>' +
      '<button class="btn small" type="button" id="btn-point-bank-all">查看全部 →</button></div>' +
      (r.items.length ? r.items.map(qcardHtml).join('') : '<div class="empty">本节暂无题卡</div>');
    renderMath(box);
    bindQCardActions(box);
    const all = $('#btn-point-bank-all');
    if (all) all.onclick = () => {
      state.bankFilter = { chapter: d.chapter_id, section: d.id };
      showView('bank');
    };
  } catch (e) { /* 题卡加载失败不影响考点主体 */ }
}

/* ============================================================ 题库 / 题卡 */
function qcardHtml(card) {
  const srcCls = card.source === '教材例题' ? 'primary' : 'amber';
  const meta = (card.chapter_title || '') + (card.section_title ? ' · ' + card.section_title : '');
  const incomplete = !!card.incomplete;
  let body = '';
  if (incomplete) {
    body = '<div class="qcard-crop" data-qcrop="' + esc(card.id) + '">' +
        '<div class="muted small qcard-crop-ph"><span class="spinner"></span>正在加载题目截图…</div>' +
      '</div>' +
      '<div class="chips" style="margin-top:6px">' +
        '<button class="btn small ghost" type="button" data-qpage="' + esc(card.id) + '">查看完整原书页</button>' +
      '</div>' +
      '<details class="qcard-sol"><summary>查看文字线索（不完整，仅用于搜索）</summary><div class="md">' +
        mdToHtml((card.stem || '') + (card.solution ? '\n\n' + card.solution : '')) + '</div></details>';
  } else {
    body = '<div class="md qcard-stem">' + mdToHtml(card.stem || '') + '</div>' +
      (card.solution ? '<details class="qcard-sol"><summary>查看解答 / 原书讲解</summary><div class="md">' + mdToHtml(card.solution) + '</div></details>' : '') +
      (card.combined ? '<div class="muted small qcard-note">本题在原书里题目与讲解写在一起，已按原样展示。</div>' : '');
    if (card.pdf_page) {
      body += '<div class="chips" style="margin-top:6px"><button class="btn small ghost" type="button" data-qpage="' + esc(card.id) + '">查看原书页图</button></div>' +
        '<div class="qpage-slot" data-qpage-slot="' + esc(card.id) + '"></div>';
    }
  }
  const aiBtn = '<button class="btn small primary" type="button" data-qai="' + esc(card.id) + '"' +
    (incomplete ? ' title="把题目截图发给 AI 老师讲解"' : '') + '>AI 讲解</button>';
  let pageText = '';
  if (card.book_page) pageText = ' · 原书第 ' + esc(card.book_page) + ' 页';
  if (card.pdf_page) pageText += '（PDF 第 ' + esc(card.pdf_page) + ' 页）';
  const locLine = '<div class="qcard-loc muted small" title="md 大小标题坐标">📍 ' +
    esc(card.coord || meta) + '<span class="qcard-pages">' + pageText + '</span></div>';
  return '<article class="qcard" data-qcard="' + esc(card.id) + '">' +
    '<div class="qcard-head">' +
      '<span class="tag ' + srcCls + '">' + esc(card.source) + '</span>' +
      '<span class="qcard-no">' + esc(card.number) + '</span>' +
      '<span class="muted small">' + esc(meta) + '</span>' +
      '<span class="qcard-actions">' +
        '<span class="qcard-drag" draggable="true" data-qdrag="' + esc(card.id) + '" title="拖到右侧 AI 对话框提问">⠿ 拖到 AI</span>' +
        aiBtn +
      '</span>' +
    '</div>' + locLine + body + '</article>';
}

function bindQCardActions(root) {
  if (!root) return;
  $$('[data-qai]', root).forEach((b) => {
    b.onclick = async () => {
      try {
        const card = await api('/api/bank/cards/' + encodeURIComponent(b.dataset.qai));
        askAIAboutCard(card);
      } catch (e) { toast(e.message, 'error'); }
    };
  });
  $$('[data-qpage]', root).forEach((b) => {
    b.onclick = () => toggleQCardPage(b.dataset.qpage, root);
  });
  $$('[data-qdrag]', root).forEach((d) => {
    d.addEventListener('dragstart', (ev) => {
      ev.dataTransfer.effectAllowed = 'copy';
      ev.dataTransfer.setData('application/x-qcard', d.dataset.qdrag);
      const cardEl = d.closest('.qcard');
      let txt = '';
      if (cardEl) {
        const stem = cardEl.querySelector('.qcard-stem');
        txt = (stem ? stem.innerText : '') || cardEl.innerText || '';
      }
      ev.dataTransfer.setData('text/plain', txt.slice(0, 2000));
      const panel = $('#ai-panel');
      if (panel && panel.classList.contains('hidden')) toggleAIPanel(true);
    });
  });
  $$('[data-qcrop]', root).forEach((el) => observeQCrop(el));
}

let qCropObserver = null;

function observeQCrop(el) {
  if (!el || el.dataset.qcropObserved === '1') return;
  el.dataset.qcropObserved = '1';
  if (!('IntersectionObserver' in window)) {
    loadQCrop(el);
    return;
  }
  if (!qCropObserver) {
    qCropObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          qCropObserver.unobserve(entry.target);
          loadQCrop(entry.target);
        }
      });
    }, { rootMargin: '200px' });
  }
  qCropObserver.observe(el);
}

async function loadQCrop(el) {
  if (!el || el.dataset.loading === '1' || el.dataset.loaded === '1') return;
  el.dataset.loading = '1';
  const id = el.dataset.qcrop;
  try {
    const res = await fetch('/api/bank/crop?card_id=' + encodeURIComponent(id), {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (!res.ok) throw new Error('no-crop');
    const pagesHdr = res.headers.get('X-Crop-Pages') || '';
    const bookHdr = res.headers.get('X-Crop-Book-Pages') || '';
    const blob = await res.blob();
    el.innerHTML = '<img class="qpage-img qcrop-img" src="' + URL.createObjectURL(blob) + '" alt="题目截图">';
    el.dataset.loaded = '1';
    if (pagesHdr) {
      const cardEl = el.closest('.qcard');
      const pspan = cardEl ? cardEl.querySelector('.qcard-pages') : null;
      if (pspan) {
        const fmt = (s) => {
          const arr = String(s).split(',').map((x) => x.trim()).filter(Boolean);
          if (!arr.length) return '';
          return arr.length === 1 ? arr[0] : arr[0] + '–' + arr[arr.length - 1];
        };
        const pdfText = fmt(pagesHdr);
        const bookText = bookHdr ? fmt(bookHdr) : '';
        pspan.textContent = (bookText ? ' · 原书第 ' + bookText + ' 页' : '') + '（PDF 第 ' + pdfText + ' 页）';
      }
    }
  } catch (e) {
    el.innerHTML = '<div class="notice" style="margin:0">题目截图生成中或暂不可用；可点下方「查看完整原书页」。</div>';
    el.dataset.loaded = '1';
  }
}

async function toggleQCardPage(cardId, root) {
  const slot = root.querySelector('[data-qpage-slot="' + cardId + '"]');
  if (!slot) return;
  if (slot.dataset.loaded === '1') {
    slot.innerHTML = '';
    slot.dataset.loaded = '0';
    return;
  }
  slot.innerHTML = '<div class="muted small"><span class="spinner"></span>加载原书页图…</div>';
  try {
    const res = await fetch('/api/bank/page?card_id=' + encodeURIComponent(cardId), {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (!res.ok) throw new Error('原书页图加载失败');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    slot.innerHTML = '<img class="qpage-img" src="' + url + '" alt="原书页图" loading="lazy">';
    slot.dataset.loaded = '1';
  } catch (e) {
    slot.innerHTML = '<div class="notice red">' + esc(e.message) + '</div>';
  }
}

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('读取图片失败'));
    reader.readAsDataURL(blob);
  });
}

async function askAIAboutCard(card) {
  if (card.incomplete) {
    await askAIAboutCardImage(card);
    return;
  }
  if (state.ai.mode !== 'teacher') setAIMode('teacher');
  const quote = ((card.stem || '') + (card.solution ? '\n\n解答参考：' + card.solution : '')).slice(0, 2800);
  state.ai.quote = quote;
  state.ai.image = '';
  setAIContext('题库 · ' + (card.section_title || card.chapter_title || '') + ' · ' + card.number);
  toggleAIPanel(true);
  renderAIPanel();
  const inp = $('#ai-input');
  if (inp) inp.value = '请讲解这道题：考点、做题思路、关键步骤和易错点。';
  aiSend();
}

async function askAIAboutCardImage(card) {
  try {
    const res = await fetch('/api/bank/crop?card_id=' + encodeURIComponent(card.id), {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (!res.ok) {
      toast('题目截图暂时生成失败，请稍后再试，或点「查看完整原书页」', 'error');
      return;
    }
    const dataUrl = await blobToDataUrl(await res.blob());
    if (state.ai.mode !== 'teacher') setAIMode('teacher');
    state.ai.quote = '';
    state.ai.image = dataUrl;
    setAIContext('题库 · ' + (card.section_title || card.chapter_title || '') + ' · ' + card.number);
    toggleAIPanel(true);
    renderAIPanel();
    const inp = $('#ai-input');
    if (inp) inp.value = '请识别这张题卡截图里的题目，并讲解：考点、做题思路、关键步骤和易错点。';
    aiSend();
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function viewBank() {
  const t = await ensureTaxonomy();
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>题库</h2>' +
      '<div class="sub">教材例题 + 课后习题，按章节/小节归类；每道题一张题卡，带原书讲解，可让 AI 老师讲解</div></div></div>' +
    '<div class="card">' +
      '<div class="toolbar">' +
        '<input id="bank-q" placeholder="搜索题目/知识点，例如：洛必达法则 求极限">' +
        '<select id="bank-chapter"></select>' +
        '<select id="bank-section"><option value="">全部小节</option></select>' +
        '<select id="bank-source"><option value="">全部来源</option><option value="教材例题">教材例题</option><option value="课后习题">课后习题</option></select>' +
        '<button class="btn primary" id="btn-bank-search" type="button">搜索</button>' +
      '</div>' +
      '<div class="muted small" id="bank-count" style="margin-top:8px"></div>' +
      '<div id="bank-list" class="qcard-list"></div>' +
      '<div style="text-align:center;margin-top:12px"><button class="btn" id="btn-bank-more" type="button" style="display:none">加载更多</button></div>' +
    '</div>';
  const chapterSel = $('#bank-chapter');
  const sectionSel = $('#bank-section');
  chapterSel.innerHTML = '<option value="">全部章节</option>' + t.chapters.map((c) =>
    '<option value="' + esc(c.id) + '">' + esc(c.title) + '</option>').join('');
  const fillSections = () => {
    const ch = t.chapters.find((c) => c.id === chapterSel.value);
    sectionSel.innerHTML = '<option value="">全部小节</option>' + (ch
      ? ch.sections.map((s) => '<option value="' + esc(s.id) + '">' + esc(s.title) + '</option>').join('')
      : '');
  };
  let offset = 0;
  const load = async (reset) => {
    if (reset) { offset = 0; $('#bank-list').innerHTML = ''; }
    const params = new URLSearchParams();
    const q = $('#bank-q').value.trim();
    if (q) params.set('q', q);
    if (chapterSel.value) params.set('chapter_id', chapterSel.value);
    if (sectionSel.value) params.set('section_id', sectionSel.value);
    if ($('#bank-source').value) params.set('source', $('#bank-source').value);
    params.set('limit', '20');
    params.set('offset', String(offset));
    try {
      const r = await api('/api/bank/cards?' + params.toString());
      $('#bank-count').textContent = '共 ' + r.total + ' 张题卡' + (q ? '（按相关度排序）' : '');
      const box = $('#bank-list');
      if (r.items.length) {
        box.insertAdjacentHTML('beforeend', r.items.map(qcardHtml).join(''));
      } else if (reset) {
        box.innerHTML = '<div class="empty">没有符合条件的题卡</div>';
      }
      renderMath(box);
      bindQCardActions(box);
      offset += r.items.length;
      $('#btn-bank-more').style.display = offset < r.total ? '' : 'none';
    } catch (e) { toast(e.message, 'error'); }
  };
  if (state.bankFilter) {
    chapterSel.value = state.bankFilter.chapter || '';
    fillSections();
    sectionSel.value = state.bankFilter.section || '';
    state.bankFilter = null;
  } else {
    fillSections();
  }
  chapterSel.onchange = () => { fillSections(); load(true); };
  sectionSel.onchange = () => load(true);
  $('#bank-source').onchange = () => load(true);
  $('#btn-bank-search').onclick = () => load(true);
  $('#bank-q').onkeydown = (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); load(true); } };
  $('#btn-bank-more').onclick = () => load(false);
  load(true);
}

/* ============================================================ 抽题模式（随机出题 + 复习质量检测） */
function shuffleArray(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function releaseQuizImages() {
  const q = state.quiz;
  ['qUrl', 'aUrl'].forEach((k) => {
    if (q[k]) {
      try { URL.revokeObjectURL(q[k]); } catch (e) { /* ignore */ }
      q[k] = '';
    }
  });
}

async function fetchAuthBlobUrl(url) {
  const res = await fetch(url, { headers: { Authorization: 'Bearer ' + state.token } });
  if (!res.ok) throw new Error('图片加载失败');
  return URL.createObjectURL(await res.blob());
}

function quizSummaryHtml() {
  const q = state.quiz;
  const vals = Object.values(q.ratings || {});
  const known = vals.filter((v) => v === 'known').length;
  const fuzzy = vals.filter((v) => v === 'fuzzy').length;
  const unknown = vals.filter((v) => v === 'unknown').length;
  return '<span class="tag">题池 ' + q.pool.length + ' 张</span>' +
    '<span class="muted small">本轮已抽 ' + q.draws + ' 张</span>' +
    '<span class="tag primary">会了 ' + known + '</span>' +
    '<span class="tag amber">有点模糊 ' + fuzzy + '</span>' +
    '<span class="tag red">不会 ' + unknown + '</span>' +
    (vals.length ? '<button class="btn small ghost" type="button" id="btn-quiz-clear-ratings">清空标记</button>' : '');
}

async function loadQuizPool() {
  const q = state.quiz;
  q.loading = true;
  q.loaded = false;
  q.current = null;
  q.queue = [];
  q.pool = [];
  q.revealed = false;
  q.draws = 0;
  q.ratings = {};
  releaseQuizImages();
  renderQuizStage();
  const params = new URLSearchParams();
  const sections = Array.isArray(q.filter.sections) ? q.filter.sections : [];
  sections.forEach((sid) => params.append('section_ids', sid));
  if (q.filter.source) params.set('source', q.filter.source);
  try {
    const r = await api('/api/bank/pool?' + params.toString());
    q.pool = r.items || [];
    q.queue = shuffleArray(q.pool);
    q.appliedSections = sections.slice();
    q.loaded = true;
    q.loading = false;
    if (!q.pool.length) { renderQuizStage(); return; }
    await drawQuizCard();
  } catch (e) {
    q.loading = false;
    q.loaded = true;
    toast(e.message, 'error');
    renderQuizStage();
  }
}

async function drawQuizCard() {
  const q = state.quiz;
  if (q.loading) return;
  if (!q.loaded) { await loadQuizPool(); return; }
  if (!q.pool.length) { renderQuizStage(); return; }
  if (!q.queue.length) {
    q.queue = shuffleArray(q.pool);
    if (q.current && q.current.card && q.queue.length > 1 && q.queue[q.queue.length - 1].id === q.current.card.id) {
      const cur = q.queue.pop();
      q.queue.unshift(cur);
    }
    toast('本轮题池已抽完，已重新洗牌', 'success');
  }
  const meta = q.queue.pop();
  q.loading = true;
  q.current = null;
  q.revealed = false;
  releaseQuizImages();
  renderQuizStage();
  try {
    const r = await api('/api/bank/quiz/' + encodeURIComponent(meta.id));
    let qUrl = '';
    let aUrl = '';
    if (r.mode === 'image_split') qUrl = await fetchAuthBlobUrl(r.question_image);
    else if (r.mode === 'image_full') aUrl = await fetchAuthBlobUrl(r.answer_image);
    q.current = r;
    q.qUrl = qUrl;
    q.aUrl = aUrl;
    q.draws += 1;
    q.loading = false;
    renderQuizStage();
  } catch (e) {
    q.loading = false;
    toast(e.message, 'error');
    renderQuizStage();
  }
}

async function revealQuizAnswer() {
  const q = state.quiz;
  if (!q.current || q.imageBusy) return;
  if (q.revealed) {
    q.revealed = false;
    renderQuizStage();
    return;
  }
  if (q.current.mode === 'image_split' && !q.aUrl) {
    q.imageBusy = true;
    renderQuizStage();
    try {
      q.aUrl = await fetchAuthBlobUrl(q.current.answer_image);
    } catch (e) {
      q.imageBusy = false;
      toast(e.message, 'error');
      renderQuizStage();
      return;
    }
    q.imageBusy = false;
  }
  q.revealed = true;
  renderQuizStage();
}

function renderQuizStage() {
  const q = state.quiz;
  const stage = $('#quiz-stage');
  const sum = $('#quiz-summary');
  if (sum) sum.innerHTML = quizSummaryHtml();
  const sumClear = $('#btn-quiz-clear-ratings');
  if (sumClear) sumClear.onclick = () => { q.ratings = {}; renderQuizStage(); };
  if (!stage) return;
  if (q.loading) {
    stage.innerHTML = '<div class="card"><div class="muted"><span class="spinner"></span>正在抽题…</div></div>';
    return;
  }
  if (!q.loaded) {
    stage.innerHTML = '<div class="card"><div class="empty">加载题池中…</div></div>';
    return;
  }
  if (!q.pool.length) {
    stage.innerHTML = '<div class="card"><div class="empty">当前筛选条件下没有题卡</div></div>';
    return;
  }
  if (!q.current) {
    stage.innerHTML = '<div class="card"><div class="empty">点击「抽一题」开始</div></div>';
    return;
  }
  const r = q.current;
  const card = r.card || {};
  const meta = '<div class="quiz-meta">' +
    '<span class="tag ' + (card.source === '教材例题' ? 'primary' : 'amber') + '">' + esc(card.source || '') + '</span>' +
    '<strong>' + esc(card.coord || '') + '</strong>' +
    '<span class="muted small">' + esc(card.number || '') + '</span>' +
    (card.book_page || card.pdf_page ? '<span class="muted small">' + (card.book_page ? '原书第 ' + esc(card.book_page) + ' 页' : '') + (card.pdf_page ? '（PDF 第 ' + esc(card.pdf_page) + ' 页）' : '') + '</span>' : '') +
    '</div>';
  let body = '';
  if (r.mode === 'text') {
    const stem = card.stem || '';
    const sol = card.solution || '';
    body = '<div class="quiz-question md">' + mdToHtml(stem || sol) + '</div>';
    if (r.can_hide && sol) {
      body += '<div class="quiz-answer" id="quiz-answer"' + (q.revealed ? '' : ' style="display:none"') + '>' +
        '<h4>解析 / 原书讲解</h4><div class="md">' + mdToHtml(sol) + '</div></div>' +
        '<div class="chips quiz-reveal-row"><button class="btn primary" id="btn-quiz-reveal" type="button">' + (q.revealed ? '隐藏解析' : '显示解析') + '</button></div>';
    } else if (card.combined) {
      body += '<div class="muted small quiz-note">本题在原书里题目与讲解写在一段，无法自动拆开；上面是完整题卡内容。</div>';
    }
  } else if (r.mode === 'image_split') {
    body = '<div class="quiz-question">' + (q.qUrl ? '<img class="quiz-img" src="' + q.qUrl + '" alt="题目">' : '<div class="muted"><span class="spinner"></span>加载题目…</div>') + '</div>' +
      '<div class="chips quiz-reveal-row"><button class="btn primary" id="btn-quiz-reveal" type="button"' + (q.imageBusy ? ' disabled' : '') + '>' + (q.imageBusy ? '加载解析…' : (q.revealed ? '隐藏解析' : '显示解析')) + '</button></div>';
    if (q.revealed) {
      body += '<div class="quiz-answer"><h4>解析 / 原书讲解</h4>' +
        (q.aUrl ? '<img class="quiz-img" src="' + q.aUrl + '" alt="解析">' : '<div class="muted"><span class="spinner"></span>加载解析…</div>') + '</div>';
    }
  } else if (r.mode === 'image_full') {
    body = '<div class="muted small quiz-note">这张题卡未自动拆分出「题目」和「解析」，下面显示完整题卡（包含原书解析）。</div>' +
      '<div class="quiz-question">' + (q.aUrl ? '<img class="quiz-img" src="' + q.aUrl + '" alt="题卡">' : '<div class="muted"><span class="spinner"></span>加载题目…</div>') + '</div>';
  } else {
    body = '<div class="notice red">题目截图暂时不可用，可到「题库」里查看完整原书页。</div>';
  }
  const rating = q.ratings[card.id] || '';
  const rateBtn = (key, label) => '<button class="btn small' + (rating === key ? ' quiz-on' : '') + '" type="button" data-quiz-rate="' + key + '">' + label + '</button>';
  stage.innerHTML = '<div class="card quiz-card" data-quiz-card="' + esc(card.id) + '">' +
    meta + body +
    '<div class="quiz-bottom">' +
      '<div class="chips quiz-rating"><span class="muted small">这道题你：</span>' +
        rateBtn('known', '会了') + rateBtn('fuzzy', '有点模糊') + rateBtn('unknown', '不会') +
      '</div>' +
      '<div class="chips quiz-actions">' +
        '<button class="btn small" id="btn-quiz-ai" type="button">🤖 AI 讲解</button>' +
        '<button class="btn primary" id="btn-quiz-next" type="button">下一题 →</button>' +
      '</div>' +
    '</div>' +
    '<div class="quiz-progress muted small">剩余本轮未抽 ' + q.queue.length + ' 张 · 已抽 ' + q.draws + ' 张</div>' +
    '</div>';
  renderMath(stage);
  if ($('#btn-quiz-reveal')) $('#btn-quiz-reveal').onclick = revealQuizAnswer;
  if ($('#btn-quiz-next')) $('#btn-quiz-next').onclick = () => drawQuizCard();
  if ($('#btn-quiz-ai')) {
    $('#btn-quiz-ai').onclick = async () => {
      try {
        const c = await api('/api/bank/cards/' + encodeURIComponent(card.id));
        askAIAboutCard(c);
      } catch (e) { toast(e.message, 'error'); }
    };
  }
  $$('[data-quiz-rate]', stage).forEach((b) => {
    b.onclick = () => {
      q.ratings[card.id] = b.dataset.quizRate;
      renderQuizStage();
    };
  });
}

async function viewQuiz() {
  const t = await ensureTaxonomy();
  const q = state.quiz;
  const validIds = new Set(t.chapters.flatMap((ch) => ch.sections.map((s) => s.id)));
  if (!Array.isArray(q.filter.sections)) q.filter.sections = [];
  if (!q.filter.scope) q.filter.scope = 'plan';
  // 默认范围跟随「考情复习计划」的已选考点；手动改动后 scope 变 custom，不再被计划覆盖。
  if (q.filter.scope === 'plan') q.filter.sections = state.selectedSections.slice();
  q.filter.sections = (q.filter.sections || []).filter((sid) => validIds.has(sid));
  const selected = new Set(q.filter.sections);
  const chapterHtml = t.chapters.map((ch) => {
    const on = ch.sections.filter((s) => selected.has(s.id)).length;
    return '<details class="chapter"><summary><span>' + esc(ch.title) + '</span><span class="tag" data-qcount="' +
      esc(ch.id) + '">' + on + '/' + ch.sections.length + '</span></summary>' +
      '<div class="sec-list">' +
        '<label class="small" style="display:flex;gap:8px;align-items:center;margin:0 0 4px">' +
          '<input type="checkbox" data-qchap="' + esc(ch.id) + '" style="width:auto"> 全选本章' +
        '</label>' +
        ch.sections.map((s) =>
          '<label class="small" style="display:flex;gap:8px;align-items:center;margin:0 0 4px">' +
            '<input type="checkbox" data-qsid="' + esc(s.id) + '" ' + (selected.has(s.id) ? 'checked' : '') +
            ' style="width:auto">' + esc(s.title) +
          '</label>').join('') +
      '</div></details>';
  }).join('');
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>抽题模式</h2>' +
      '<div class="sub">可按多个章节、多个小节合并范围，或沿用考情复习计划里勾选的考试范围；题卡打散随机抽取，先看题目再显示解析</div></div></div>' +
    '<div class="card">' +
      '<div class="toolbar">' +
        '<select id="quiz-source"><option value="">全部来源</option><option value="教材例题">教材例题</option><option value="课后习题">课后习题</option></select>' +
        '<button class="btn primary" id="btn-quiz-reshuffle" type="button">重新洗牌 / 开始</button>' +
        '<button class="btn" id="btn-quiz-draw" type="button">抽一题</button>' +
      '</div>' +
      '<details class="quiz-scope" id="quiz-scope-details">' +
        '<summary>抽题范围：<strong id="quiz-scope-label"></strong> <span class="muted small">（点这里多选章节 / 小节，跨章合并）</span></summary>' +
        '<div class="quiz-scope-body">' +
          '<div class="chips">' +
            '<button class="btn small" id="btn-quiz-use-plan" type="button"></button>' +
            '<button class="btn small" id="btn-quiz-scope-all" type="button">清空 = 全部题卡</button>' +
            '<button class="btn small primary" id="btn-quiz-scope-apply" type="button">应用范围</button>' +
          '</div>' +
          '<div id="quiz-scope-list" class="quiz-scope-list">' + chapterHtml + '</div>' +
        '</div>' +
      '</details>' +
      '<div id="quiz-summary" class="quiz-summary"></div>' +
    '</div>' +
    '<div id="quiz-stage"></div>';
  const scopeDetails = $('#quiz-scope-details');
  const sourceSel = $('#quiz-source');
  sourceSel.value = q.filter.source || '';
  const readScope = () => $$('#quiz-scope-list input[data-qsid]:checked').map((x) => x.dataset.qsid);
  const updateScopeUi = () => {
    const ids = readScope();
    q.filter.sections = ids;
    const modeName = q.filter.scope === 'plan' ? '考情计划范围'
      : q.filter.scope === 'custom' ? '自定义范围' : '全部题卡';
    $('#quiz-scope-label').textContent = ids.length
      ? '已选 ' + ids.length + ' 个考点（' + modeName + '）'
      : '全部题卡';
    $$('#quiz-scope-list details.chapter').forEach((det) => {
      const all = $$('input[data-qsid]', det);
      const on = all.filter((x) => x.checked).length;
      const chap = det.querySelector('input[data-qchap]');
      if (chap) {
        chap.checked = all.length > 0 && on === all.length;
        chap.indeterminate = on > 0 && on < all.length;
      }
      const cnt = det.querySelector('[data-qcount]');
      if (cnt) cnt.textContent = on + '/' + all.length;
    });
    const planBtn = $('#btn-quiz-use-plan');
    if (planBtn) {
      planBtn.textContent = '按考情计划勾选（' + state.selectedSections.length + '）';
      planBtn.disabled = state.selectedSections.length === 0;
      planBtn.title = state.selectedSections.length
        ? '使用「考情复习计划」里勾选的考点作为抽题范围'
        : '请先到「考情复习计划」勾选考点';
    }
  };
  $$('#quiz-scope-list input[data-qchap]').forEach((cb) => {
    cb.onchange = () => {
      const det = cb.closest('details');
      $$('input[data-qsid]', det).forEach((x) => { x.checked = cb.checked; });
      q.filter.scope = 'custom';
      updateScopeUi();
    };
  });
  $$('#quiz-scope-list input[data-qsid]').forEach((cb) => {
    cb.onchange = () => { q.filter.scope = 'custom'; updateScopeUi(); };
  });
  $('#btn-quiz-use-plan').onclick = () => {
    if (!state.selectedSections.length) {
      toast('考情复习计划里还没有勾选考点，请先到「考情复习计划」勾选考试范围', 'error');
      return;
    }
    const wanted = new Set(state.selectedSections);
    $$('#quiz-scope-list input[data-qsid]').forEach((cb) => { cb.checked = wanted.has(cb.dataset.qsid); });
    q.filter.scope = 'plan';
    updateScopeUi();
    scopeDetails.open = false;
    loadQuizPool();
  };
  $('#btn-quiz-scope-all').onclick = () => {
    $$('#quiz-scope-list input[data-qsid]').forEach((cb) => { cb.checked = false; });
    q.filter.scope = 'all';
    updateScopeUi();
    scopeDetails.open = false;
    loadQuizPool();
  };
  $('#btn-quiz-scope-apply').onclick = () => {
    q.filter.scope = 'custom';
    updateScopeUi();
    scopeDetails.open = false;
    loadQuizPool();
  };
  sourceSel.onchange = () => { q.filter.source = sourceSel.value; loadQuizPool(); };
  $('#btn-quiz-reshuffle').onclick = () => { updateScopeUi(); loadQuizPool(); };
  $('#btn-quiz-draw').onclick = () => {
    updateScopeUi();
    if (!sameSectionIds(q.filter.sections, q.appliedSections || [])) { loadQuizPool(); return; }
    drawQuizCard();
  };
  updateScopeUi();
  if (!q.loaded || !sameSectionIds(q.filter.sections, q.appliedSections || [])) {
    loadQuizPool();
  } else {
    renderQuizStage();
  }
}

/* ============================================================ 考情复习计划（合并资料上传分析） */
function showPlanResult(html) {
  const card = $('#plan-result-card');
  const box = $('#plan-result');
  if (!box) return;
  box.innerHTML = html;
  if (card) card.style.display = '';
  renderMath(box);
  if (card && card.scrollIntoView) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function viewPlan() {
  const t = await ensureTaxonomy();
  const selected = new Set(state.selectedSections);
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>考情复习计划</h2>' +
      '<div class="sub">上传参考资料自动分析考点，或自己选定考点，再按考情生成定向复习计划</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card">' +
        '<h3>① 上传参考资料（可选）</h3>' +
        '<p class="muted small">模拟题 / 期末复习 PPT / 历年真题 → AI 找考点。支持 .md .txt .pdf .docx .pptx .doc .ppt 和图片 .png .jpg .jpeg .webp .bmp；旧版 .doc/.ppt 会自动用本机 Word/WPS 转换；扫描版 PDF 和图片会自动 OCR（最多前 30 页）。可一次选多个文件，每个 ≤ 20 MB。</p>' +
        '<form id="mat-form" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">' +
          '<input type="file" id="mat-file" multiple accept=".md,.markdown,.txt,.pdf,.docx,.pptx,.doc,.ppt,.png,.jpg,.jpeg,.webp,.bmp" style="max-width:300px">' +
          '<button type="submit" class="btn primary small" id="mat-upload">开始分析</button>' +
        '</form>' +
        '<div class="muted small mat-drop-tip">📥 也可以直接把文件从桌面拖到本页任意位置，松开即开始分析</div>' +
        '<div class="muted small" id="mat-hint" style="margin-top:6px"></div>' +
        '<div id="mat-result"></div>' +
      '</div>' +
      '<div class="card">' +
        '<h3>② 选定考点 / 填写考情（可选）</h3>' +
        '<p class="muted small">勾选考点或写考情描述；都不填则使用全部考点生成计划。抽题模式会默认沿用这里勾选的考试范围，也可在抽题页手动多选调整。</p>' +
        '<div id="plan-sections" style="max-height:260px;overflow-y:auto;border:1px solid var(--line);border-radius:10px;padding:8px">' +
          t.chapters.map((ch) =>
            '<details class="chapter"><summary><span>' + esc(ch.title) + '</span><span class="tag">' +
              ch.sections.filter((s) => selected.has(s.id)).length + '/' + ch.sections.length + '</span></summary>' +
              '<div class="sec-list">' +
                ch.sections.map((s) =>
                  '<label class="small" style="display:flex;gap:8px;align-items:center;margin:0 0 4px"><input type="checkbox" data-sid="' +
                  esc(s.id) + '" ' + (selected.has(s.id) ? 'checked' : '') + ' style="width:auto">' + esc(s.title) + '</label>').join('') +
              '</div></details>').join('') +
        '</div>' +
        '<label style="margin-top:10px">考情 / 学校重点（可选）<textarea id="plan-focus" placeholder="例如：我们学校期末只考第一章到第三章，极限计算和导数应用是大题；导数证明较弱…"></textarea></label>' +
        '<button class="btn primary" id="btn-generate-plan">生成复习计划</button>' +
      '</div>' +
    '</div>' +
    '<div class="card" id="plan-result-card" style="display:none"><h3>复习计划</h3><div id="plan-result"></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>我的计划</h3><div id="plan-list"><div class="empty"><span class="spinner"></span>加载中…</div></div></div>' +
      '<div class="card"><h3>历史资料分析</h3><div id="mat-list"><div class="empty"><span class="spinner"></span>加载中…</div></div></div>' +
    '</div>' +
    '<div id="plan-drop-overlay" class="plan-drop-overlay hidden">' +
      '<div class="plan-drop-box"><div class="plan-drop-icon">📥</div><div><strong>松开鼠标，上传并开始分析</strong>' +
      '<div class="muted small">支持一次拖多个文件；扫描版 PDF 会自动 OCR</div></div></div>' +
    '</div>';

  const refreshPlanCounts = () => {
    $$('#plan-sections details.chapter').forEach((det) => {
      const all = det.querySelectorAll('input[data-sid]').length;
      const on = det.querySelectorAll('input[data-sid]:checked').length;
      const tag = det.querySelector('summary .tag');
      if (tag) tag.textContent = on + '/' + all;
    });
  };
  $$('#plan-sections input[data-sid]').forEach((cb) => {
    cb.onchange = () => {
      state.selectedSections = $$('#main input[data-sid]:checked').map((x) => x.dataset.sid);
      saveSelectedSections();
      refreshPlanCounts();
    };
  });

  $('#mat-form').onsubmit = async (ev) => {
    ev.preventDefault();
    const files = Array.from($('#mat-file').files || []);
    if (!files.length) { toast('请选择文件', 'error'); return; }
    const btn = $('#mat-upload');
    btn.disabled = true;
    const box = $('#mat-result');
    box.innerHTML = '';
    $('#mat-hint').textContent = '';
    const foundIds = new Set();
    const failed = [];
    let okCount = 0;
    try {
      for (const [i, f] of files.entries()) {
        btn.innerHTML = '<span class="spinner"></span>分析 ' + (i + 1) + '/' + files.length + '…';
        $('#mat-hint').textContent = '正在分析第 ' + (i + 1) + '/' + files.length + ' 个：' + f.name;
        const fd = new FormData();
        fd.append('file', f);
        try {
          const r = await api('/api/materials', { method: 'POST', body: fd });
          okCount += 1;
          box.insertAdjacentHTML('beforeend', materialHtml(r));
          // 把识别到的考点自动勾选到右侧，便于直接生成复习计划
          const eps = (r.result && r.result.analysis && r.result.analysis.exam_points) || [];
          eps.map((e) => e.section_id).filter(Boolean).forEach((id) => foundIds.add(id));
        } catch (e) {
          failed.push({ name: f.name, message: e.message });
          box.insertAdjacentHTML('beforeend',
            '<div class="result-box error">' + esc(f.name) + '：' + esc(e.message) + '</div>');
        }
      }
      renderMath(box);
      bindMaterialActions(box);
      loadMaterialList();
      foundIds.forEach((id) => {
        const cb = $('#main input[data-sid="' + id + '"]');
        if (cb) cb.checked = true;
      });
      if (foundIds.size) {
        state.selectedSections = $$('#main input[data-sid]:checked').map((x) => x.dataset.sid);
        saveSelectedSections();
        refreshPlanCounts();
      }
      let hint = '已分析 ' + okCount + ' 个文件';
      if (failed.length) hint += '，失败 ' + failed.length + ' 个：' + failed.map((x) => x.name).join('、');
      if (foundIds.size) hint += '；识别到的考点已自动勾选到右侧。';
      $('#mat-hint').textContent = hint;
      if (!failed.length) {
        const inp = $('#mat-file');
        if (inp) inp.value = '';
      }
      toast(failed.length ? '部分文件分析失败' : '分析完成', failed.length ? 'error' : 'success');
    } finally {
      btn.disabled = false;
      btn.textContent = '开始分析';
    }
  };

  $('#btn-generate-plan').onclick = async () => {
    const ids = $$('#main input[data-sid]:checked').map((x) => x.dataset.sid);
    state.selectedSections = ids;
    saveSelectedSections();
    const btn = $('#btn-generate-plan');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>生成中…';
    try {
      const r = await api('/api/plans', {
        method: 'POST',
        body: { focus: $('#plan-focus').value || '', section_ids: ids },
      });
      showPlanResult('<div class="result-box">' +
        (r.ai_used ? '' : '<div class="notice">' + esc(r.error || '未调用 AI') + '</div>') +
        '<div class="md">' + mdToHtml(r.content) + '</div></div>');
      loadPlanList();
    } catch (e) {
      showPlanResult('<div class="result-box error">' + esc(e.message) + '</div>');
    } finally {
      btn.disabled = false;
      btn.textContent = '生成复习计划';
    }
  };
  loadPlanList();
  loadMaterialList();
}

async function loadPlanList() {
  const el = $('#plan-list');
  if (!el) return;
  try {
    const r = await api('/api/plans');
    el.innerHTML = r.items.length
      ? r.items.map((p) =>
        '<div class="lecture-card" data-plan="' + p.id + '">' +
          '<div><div class="lec-title">' + esc(p.title) + '</div>' +
          '<div class="muted small">' + (p.ai_used ? 'AI 生成' : '离线模板') +
          ' · ' + esc(String(p.created_at || '').slice(0, 10)) + '</div></div>' +
          '<div class="chips"><button class="btn small" data-plan-view="' + p.id + '">查看</button>' +
          '<button class="btn small danger" data-plan-del="' + p.id + '">删除</button></div>' +
        '</div>').join('')
      : '<div class="empty">还没有复习计划</div>';
    $$('#plan-list [data-plan-view]', el).forEach((b) => {
      b.onclick = async () => {
        try {
          const p = await api('/api/plans/' + b.dataset.planView);
          showPlanResult('<div class="result-box"><div class="md">' + mdToHtml(p.content) + '</div></div>');
        } catch (e) { toast(e.message, 'error'); }
      };
    });
    $$('#plan-list [data-plan-del]', el).forEach((b) => {
      b.onclick = async () => {
        try {
          await api('/api/plans/' + b.dataset.planDel, { method: 'DELETE' });
          loadPlanList();
          toast('已删除', 'success');
        } catch (e) { toast(e.message, 'error'); }
      };
    });
  } catch (e) {
    el.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

/* ============================================================ 资料分析结果渲染（与考情复习计划合并） */
function materialHtml(item) {
  const res = item.result || {};
  const a = res.analysis || {};
  const eps = (a.exam_points || []).map((ep) =>
    '<li><strong>' + esc(ep.title) + '</strong>' +
    (ep.chapter_title ? ' <span class="muted small">' + esc(ep.chapter_title) + '</span>' : '') +
    ' <span class="tag amber">重要度 ' + esc(ep.importance) + '/5</span>' +
    (ep.why ? '<div class="muted small">' + esc(ep.why) + '</div>' : '') +
    (ep.section_id ? '<button class="btn small" data-goto-point="' + esc(ep.section_id) + '">查看考点</button>' : '') +
    '</li>').join('');
  const cram = (a.cram_plan || []).map((c) =>
    '<div class="card" style="padding:12px 14px;margin-bottom:8px">' +
      '<strong>' + esc(c.priority) + '. ' + esc(c.title) + '</strong> <span class="tag">约 ' + esc(c.minutes) + ' 分钟</span>' +
      (c.section_ids && c.section_ids.length ? ' <button class="btn small" data-goto-point="' + esc(c.section_ids[0]) + '">去复习</button>' : '') +
      '<ul class="small" style="margin:6px 0 0;padding-left:20px">' +
        (c.actions || []).map((x) => '<li>' + esc(x) + '</li>').join('') +
      '</ul>' +
    '</div>').join('');
  return '<div class="result-box">' +
    '<div class="muted small">' + esc(item.filename || '') + ' · 提取 ' + esc(item.text_len || '?') + ' 字</div>' +
    (res.ai_used ? '' : '<div class="notice">' + esc(res.error || '未调用 AI') + '</div>') +
    '<p><strong>总结：</strong>' + esc(a.summary || '') + '</p>' +
    '<h4>识别到的考点</h4>' +
    (eps ? '<ul>' + eps + '</ul>' : '<div class="empty">未识别出考点</div>') +
    '<h4>突击清单</h4>' +
    (cram || '<div class="empty">无</div>') +
    ((a.tips || []).length ? '<h4>提醒</h4><ul class="small">' + a.tips.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '') +
    sourcesHtml(res.sources) +
    '</div>';
}

function bindMaterialActions(root) {
  bindGotoPoint(root);
}

async function loadMaterialList() {
  const el = $('#mat-list');
  if (!el) return;
  try {
    const r = await api('/api/materials');
    el.innerHTML = r.items.length
      ? r.items.map((it) =>
        '<div class="lecture-card" data-mat="' + it.id + '">' +
          '<div><div class="lec-title">' + esc(it.filename) + '</div>' +
          '<div class="muted small">' + esc(String(it.created_at || '').slice(0, 16).replace('T', ' ')) +
          ' · ' + esc(it.text_len) + ' 字</div></div>' +
          '<div class="chips"><button class="btn small danger" data-mat-del="' + it.id + '">删除</button></div>' +
        '</div>').join('')
      : '<div class="empty">还没有分析记录</div>';
    $$('#mat-list [data-mat]', el).forEach((card) => {
      card.onclick = async () => {
        try {
          const it = await api('/api/materials/' + card.dataset.mat);
          const box = $('#mat-result');
          box.innerHTML = materialHtml(it);
          renderMath(box);
          bindMaterialActions(box);
        } catch (e) { toast(e.message, 'error'); }
      };
    });
    $$('#mat-list [data-mat-del]', el).forEach((b) => {
      b.onclick = async (ev) => {
        ev.stopPropagation();
        try {
          await api('/api/materials/' + b.dataset.matDel, { method: 'DELETE' });
          loadMaterialList();
          toast('已删除', 'success');
        } catch (e) { toast(e.message, 'error'); }
      };
    });
  } catch (e) {
    el.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

/* ============================================================ 速成课 */
async function viewLectures() {
  if (state.currentLecture && state.lectureDetail) { renderLectureDetail(); return; }
  const r = await api('/api/lectures');
  const lecs = r.lectures;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>速成课</h2>' +
      '<div class="sub">12 讲书面化全稿 · 按讲 / 知识点查看，可让 AI 讲解本讲' +
      (state.user && state.user.is_admin ? '；管理员可生成视频分镜脚本（创作者自用）' : '') + '</div></div></div>' +
    '<div id="lec-list">' +
      lecs.map((l) =>
        '<div class="lecture-card" data-lec="' + esc(l.id) + '">' +
          '<div><div class="lec-title">' + esc(l.title) + '</div>' +
          '<div class="muted small">' + (l.chapter_ids.length ? '对应 ' + esc(l.chapter_ids.map(chapterTitle).join('、')) : '非考点讲') +
          ' · ' + l.section_count + ' 个知识点</div></div>' +
          '<span class="tag primary">查看 →</span>' +
        '</div>').join('') +
    '</div>';
  $$('#lec-list .lecture-card').forEach((c) => {
    c.onclick = async () => {
      try {
        state.currentLecture = c.dataset.lec;
        state.lectureDetail = await api('/api/lectures/' + c.dataset.lec);
        renderLectureDetail();
      } catch (e) { toast(e.message, 'error'); }
    };
  });
}

function chapterTitle(cid) {
  if (state.taxonomy && state.taxonomy.chapters) {
    const ch = state.taxonomy.chapters.find((c) => c.id === cid);
    if (ch) return ch.title;
  }
  return cid;
}

/* 按小节标题自动打「讲义标签」，帮助学生一眼分辨题型/方法/易错 */
const HANDOUT_TAGS = [
  { re: /易错|注意|错误|陷阱|误区|不能|不要|容易忘/, cls: 'red', label: '易错提醒' },
  { re: /小结|总结|梳理|速查|回顾|串讲|框架/, cls: 'green', label: '小结' },
  { re: /题型|例题|总览|概览|例[：:（(]|^例/, cls: 'amber', label: '题型 / 例题' },
  { re: /定义|概念|定理|性质|准则|判定/, cls: 'blue', label: '概念 / 定理' },
  { re: /方法|公式|步骤|构造|求法|技巧|计算|变换/, cls: 'purple', label: '方法 / 公式' },
];
function handoutTag(title) {
  const t = String(title || '');
  for (const tag of HANDOUT_TAGS) {
    if (tag.re.test(t)) return tag;
  }
  return { cls: 'gray', label: '讲解' };
}

function renderLectureDetail() {
  const d = state.lectureDetail;
  setAIContext('讲义 · ' + d.title);
  const secs = d.sections || [];
  const totalChars = d.char_count || (d.content || '').length;
  const minutes = Math.max(1, Math.round(totalChars / 500));
  const chLabel = d.chapter_ids && d.chapter_ids.length
    ? '对应 ' + d.chapter_ids.map(chapterTitle).join('、') : '非考点讲';
  const tocHtml = secs.map((s, i) => {
    const tag = handoutTag(s.title);
    return '<button class="htoc-item" data-toc="' + i + '">' +
      '<span class="htoc-no">' + String(i + 1).padStart(2, '0') + '</span>' +
      '<span class="htoc-main"><span class="htoc-title">' + esc(readableMath(s.title)) + '</span>' +
      '<span class="htoc-meta"><span class="sec-tag ' + tag.cls + '">' + tag.label + '</span></span></span></button>';
  }).join('');
  const bodyHtml = secs.length
    ? secs.map((s, i) => {
      const tag = handoutTag(s.title);
      return '<article class="handout-section" id="hsec-' + i + '">' +
        '<div class="hsec-head"><span class="hsec-no">' + String(i + 1).padStart(2, '0') + '</span>' +
        '<span class="sec-tag ' + tag.cls + '">' + tag.label + '</span>' +
        '<button class="btn small ghost" type="button" data-topic-cards="' + i + '" style="margin-left:auto">相关题卡</button></div>' +
        '<h3>' + esc(readableMath(s.title)) + '</h3>' +
        '<div class="topic-qcards" id="tq-' + i + '"></div>' +
        '<div class="md">' + mdToHtml(s.content || '') + '</div>' +
      '</article>';
    }).join('')
    : '<article class="handout-section"><div class="md">' + mdToHtml(d.content || '') + '</div></article>';

  $('#main').innerHTML =
    '<div class="page-head"><div><h2>' + esc(d.title) + '</h2>' +
      '<div class="sub">' + esc(chLabel) + ' · ' + secs.length + ' 个知识点 · 约 ' + minutes + ' 分钟读完</div></div>' +
      '<button class="btn" id="btn-lec-back">← 返回列表</button></div>' +
    '<div class="card" style="padding:12px 16px">' +
      '<div class="chips">' +
        '<button class="btn small primary" id="btn-lec-explain">AI 讲解本讲</button>' +
        (state.user && state.user.is_admin
          ? '<button class="btn small" id="btn-lec-video">生成视频分镜脚本（创作者）</button>'
          : '') +
      '</div>' +
      '<div id="lec-ai-result"></div>' +
    '</div>' +
    '<div class="handout-layout">' +
      '<aside class="handout-toc card"><h3>本讲目录</h3>' +
        (tocHtml ? '<div class="htoc">' + tocHtml + '</div>' : '<div class="empty">本讲没有知识点目录</div>') +
      '</aside>' +
      '<div class="handout-body" id="handout-body">' + bodyHtml + '</div>' +
    '</div>';

  renderMath($('#handout-body'));
  $$('[data-topic-cards]', $('#handout-body')).forEach((btn) => {
    btn.onclick = async () => {
      const idx = btn.dataset.topicCards;
      const slot = $('#tq-' + idx);
      if (!slot) return;
      if (slot.dataset.loaded === '1') {
        slot.innerHTML = '';
        slot.dataset.loaded = '0';
        return;
      }
      slot.innerHTML = '<div class="muted small"><span class="spinner"></span>查找相关题卡…</div>';
      try {
        const r = await api('/api/bank/topic?lecture_id=' + encodeURIComponent(d.id) + '&topic_index=' + idx);
        slot.innerHTML = r.cards.length
          ? '<div class="muted small" style="margin:6px 0">相关题卡</div>' + r.cards.map(qcardHtml).join('')
          : '<div class="muted small">这个知识点暂时没有匹配到题卡</div>';
        slot.dataset.loaded = r.cards.length ? '1' : '0';
        renderMath(slot);
        bindQCardActions(slot);
      } catch (e) {
        slot.innerHTML = '<div class="notice red">' + esc(e.message) + '</div>';
      }
    };
  });
  $$('.htoc-item').forEach((btn) => {
    btn.onclick = () => {
      const el = $('#hsec-' + btn.dataset.toc);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };
  });
  if (secs.length && 'IntersectionObserver' in window) {
    const obs = new IntersectionObserver((entries) => {
      entries.forEach((en) => {
        if (en.isIntersecting) {
          $$('.htoc-item').forEach((b) => b.classList.toggle('active', b.dataset.toc === en.target.id.replace('hsec-', '')));
        }
      });
    }, { rootMargin: '-80px 0px -65% 0px', threshold: 0 });
    secs.forEach((_, i) => { const el = $('#hsec-' + i); if (el) obs.observe(el); });
  }

  $('#btn-lec-back').onclick = () => {
    state.currentLecture = null;
    state.lectureDetail = null;
    showView('lectures');
  };
  const run = async (mode) => {
    const box = $('#lec-ai-result');
    box.innerHTML = '<div class="result-box"><span class="spinner"></span>AI 处理中…</div>';
    try {
      const r = await api('/api/lectures/' + d.id + '/script', { method: 'POST', body: { mode, focus: '' } });
      box.innerHTML = '<div class="result-box">' +
        (r.ai_used ? '' : '<div class="notice">' + esc(r.error || '未调用 AI') + '</div>') +
        '<div class="md">' + mdToHtml(r.content) + '</div></div>';
      renderMath(box);
    } catch (e) {
      box.innerHTML = '<div class="result-box error">' + esc(e.message) + '</div>';
    }
  };
  $('#btn-lec-explain').onclick = () => run('explain');
  const lecVideoBtn = $('#btn-lec-video');
  if (lecVideoBtn) lecVideoBtn.onclick = () => run('video');
}

/* ============================================================ 搜题 */
async function viewSolve() {
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>搜题</h2>' +
      '<div class="sub">文字或拍照 → 判断考点 → 生成做题思路</div></div></div>' +
    '<div class="card">' +
      '<div class="chips" id="solve-tabs" style="margin-bottom:12px">' +
        '<button class="chip active" data-stab="text">文字搜题</button>' +
        '<button class="chip" data-stab="image">拍照搜题</button>' +
      '</div>' +
      '<div id="solve-text-panel">' +
        '<textarea id="solve-text" placeholder="把题目粘进来，例：求 $\\lim_{x\\to 0}\\frac{\\sin x}{x}$"></textarea>' +
        '<button class="btn primary" id="btn-solve-text" style="margin-top:10px">开始分析</button>' +
      '</div>' +
      '<div id="solve-image-panel" class="hidden">' +
        '<p class="muted small">拍照/截图上传，需先在「我的 API Key」填写支持识图的视觉模型（如 qwen-vl-plus、gpt-4o-mini）。</p>' +
        '<input type="file" id="solve-image" accept="image/*">' +
        '<button class="btn primary" id="btn-solve-image" style="margin-top:10px">识别并分析</button>' +
      '</div>' +
      '<div id="solve-result"></div>' +
    '</div>';
  $$('#solve-tabs .chip').forEach((c) => {
    c.onclick = () => {
      $$('#solve-tabs .chip').forEach((x) => x.classList.toggle('active', x === c));
      $('#solve-text-panel').classList.toggle('hidden', c.dataset.stab !== 'text');
      $('#solve-image-panel').classList.toggle('hidden', c.dataset.stab !== 'image');
    };
  });
  $('#btn-solve-text').onclick = async () => {
    const text = $('#solve-text').value.trim();
    if (text.length < 2) { toast('题目内容太短', 'error'); return; }
    const btn = $('#btn-solve-text');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>分析中…';
    try {
      const r = await api('/api/solve/text', { method: 'POST', body: { text } });
      const box = $('#solve-result');
      box.innerHTML = solveResultHtml(r);
      renderMath(box);
      bindGotoPoint(box);
    } catch (e) {
      $('#solve-result').innerHTML = '<div class="result-box error">' + esc(e.message) + '</div>';
    } finally {
      btn.disabled = false;
      btn.textContent = '开始分析';
    }
  };
  $('#btn-solve-image').onclick = async () => {
    const f = $('#solve-image').files[0];
    if (!f) { toast('请选择图片', 'error'); return; }
    const fd = new FormData();
    fd.append('file', f);
    const btn = $('#btn-solve-image');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>识别中…';
    try {
      const r = await api('/api/solve/image', { method: 'POST', body: fd });
      const box = $('#solve-result');
      box.innerHTML = solveResultHtml(r);
      renderMath(box);
      bindGotoPoint(box);
    } catch (e) {
      $('#solve-result').innerHTML = '<div class="result-box error">' + esc(e.message) + '</div>';
    } finally {
      btn.disabled = false;
      btn.textContent = '识别并分析';
    }
  };
}

function solveResultHtml(r) {
  const eps = (r.exam_points || []).map((e) =>
    e.section_id
      ? '<button class="chip" data-goto-point="' + esc(e.section_id) + '">' + esc(e.title) + '</button>'
      : '<span class="tag">' + esc(e.title) + '</span>').join('');
  return '<div class="result-box">' +
    (r.error ? '<div class="notice red">' + esc(r.error) + '</div>' : '') +
    (r.recognized_text ? '<p class="muted small">题目：</p><div class="md">' + mdToHtml(r.recognized_text) + '</div>' : '') +
    '<h4>考点</h4><div class="chips">' + (eps || '<span class="muted">未识别</span>') + '</div>' +
    '<h4>做题思路</h4>' +
    ((r.approach || []).length
      ? '<ol>' + r.approach.map((s) => '<li>' + esc(s) + '</li>').join('') + '</ol>'
      : '<div class="empty">暂无</div>') +
    (r.answer ? '<h4>解答</h4><div class="md">' + mdToHtml(r.answer) + '</div>' : '') +
    ((r.key_points || []).length
      ? '<h4>易错 / 关键点</h4><ul>' + r.key_points.map((k) => '<li>' + esc(k) + '</li>').join('') + '</ul>'
      : '') +
    sourcesHtml(r.sources) +
    '</div>';
}

/* ============================================================ 全局 AI 助手面板（AI 老师 + AI 客服，随处可调用 + 划选引用） */
const AI_SUGGEST = {
  teacher: ['这段话没看懂，帮我讲清楚', '这个考点的常考题型有哪些？', '给我出一道同类型例题并讲解', '这一步为什么可以这样做？'],
  support: ['怎么配置 API Key？', '在哪里上传复习资料？', '怎么生成复习计划？', '拍照搜题用不了怎么办？'],
};
const AI_EMPTY = {
  teacher: '我是你的高数 AI 老师。<br>选中讲义或考点里的任意一段文字，点「引用问 AI」，就能针对它提问；<br>也可以直接在下面输入问题、上传/拖入图片，或把左边的题卡拖过来。我会结合当前页面、教材、习题和速成课回答。',
  support: '我是高数 AI 学习包的 AI 客服。<br>软件怎么用、功能在哪里、API Key 怎么配，都可以问我；<br>有不满或建议，点右上角「反馈 / 申诉」，我会整理成文档提交给开发者。',
};

function updateAIModeUI() {
  const mode = state.ai.mode === 'support' ? 'support' : 'teacher';
  $$('[data-aimode]').forEach((b) => b.classList.toggle('active', b.dataset.aimode === mode));
  const sug = $('#ai-suggest');
  if (sug) {
    sug.innerHTML = AI_SUGGEST[mode].map((q) =>
      '<button class="chip" type="button" data-ai-q="' + esc(q) + '">' + esc(q) + '</button>').join('');
    $$('#ai-suggest .chip').forEach((c) => {
      c.onclick = () => { $('#ai-input').value = c.dataset.aiQ; aiSend(); };
    });
  }
  const fb = $('#ai-feedback-btn');
  if (fb) fb.classList.toggle('hidden', mode !== 'support');
  const tools = document.querySelector('.ai-input-tools');
  if (tools) tools.classList.toggle('hidden', mode !== 'teacher');
  const inp = $('#ai-input');
  if (inp) {
    inp.placeholder = mode === 'support'
      ? '问软件怎么用、某个功能在哪里…（Ctrl+Enter 发送）'
      : '选中正文后点「引用问 AI」，或直接输入问题…（Ctrl+Enter 发送）';
  }
}

function setAIMode(mode) {
  if (mode !== 'support' && mode !== 'teacher') mode = 'teacher';
  if (!state.ai.saved) state.ai.saved = {};
  if (mode !== state.ai.mode) {
    state.ai.saved[state.ai.mode] = state.ai.messages;
    state.ai.messages = state.ai.saved[mode] || [];
    state.ai.mode = mode;
    state.ai.quote = '';
    state.ai.image = '';
  }
  updateAIModeUI();
  renderAIPanel();
}

function toggleAIPanel(open) {
  const panel = $('#ai-panel');
  if (!panel) return;
  if (open === undefined) open = panel.classList.contains('hidden');
  state.ai.open = open;
  panel.classList.toggle('hidden', !open);
  const fab = $('#ai-fab');
  if (fab) fab.classList.toggle('hidden', open || !state.token);
  document.body.classList.toggle('ai-open', open);
  if (open) {
    renderAIPanel();
    setTimeout(() => { const inp = $('#ai-input'); if (inp) inp.focus(); }, 60);
  }
}

function setAIContext(label) {
  state.ai.context = label || '';
  const el = $('#ai-context');
  if (el) {
    el.textContent = state.ai.context ? '当前：' + state.ai.context : '';
    el.title = state.ai.context || '';
  }
}

function renderAIPanel() {
  const chat = $('#ai-chat');
  if (!chat) return;
  const msgs = state.ai.messages;
  chat.innerHTML = msgs.length
    ? msgs.map((m) => m.role === 'user'
      ? '<div class="bubble user">' +
          (m.image ? '<img class="ai-msg-img" src="' + esc(m.image) + '" alt="上传的图片">' : '') +
          (m.quote ? '<div class="quote">「' + esc(m.quote.slice(0, 300)) + (m.quote.length > 300 ? '…' : '') + '」</div>' : '') +
          esc(m.content) + '</div>'
      : '<div class="bubble assistant"><div class="md">' + mdToHtml(m.content) + '</div>' + sourcesHtml(m.sources) + '</div>').join('')
    : '<div class="empty" style="margin:auto;text-align:center;padding:20px 6px;line-height:1.9">' +
        (AI_EMPTY[state.ai.mode] || AI_EMPTY.teacher) + '</div>';
  chat.scrollTop = chat.scrollHeight;
  renderMath(chat);
  const qbox = $('#ai-quote');
  if (qbox) {
    if (state.ai.quote) {
      qbox.classList.remove('hidden');
      qbox.innerHTML = '<div class="quote-head"><span>已引用选中的内容</span>' +
        '<button class="btn small ghost" id="ai-quote-clear" type="button">清除</button></div>' +
        '<div class="quote-text">' + esc(state.ai.quote) + '</div>';
      const clear = $('#ai-quote-clear');
      if (clear) clear.onclick = () => { state.ai.quote = ''; renderAIPanel(); };
    } else {
      qbox.classList.add('hidden');
      qbox.innerHTML = '';
    }
  }
  renderAIImagePreview();
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('读取图片失败'));
    reader.readAsDataURL(file);
  });
}

function attachAIImageDataUrl(dataUrl) {
  if (!dataUrl) return;
  if (state.ai.mode !== 'teacher') setAIMode('teacher');
  state.ai.image = dataUrl;
  toggleAIPanel(true);
  renderAIPanel();
  const inp = $('#ai-input');
  if (inp && !inp.value.trim()) inp.value = '请识别截图里的题目并讲解。';
  if (inp) inp.focus();
}

let quickShotBusy = false;

async function startQuickShot() {
  if (!state.token) return;
  if (quickShotBusy) return;
  const md = navigator.mediaDevices;
  if (!md || !md.getDisplayMedia) {
    toast('这个浏览器/地址不支持网页内直接截屏；请用系统截图（Win+Shift+S）或微信截图后按 Ctrl+V 粘贴到输入框。', 'error');
    return;
  }
  quickShotBusy = true;
  let stream = null;
  try {
    stream = await md.getDisplayMedia({ video: true, audio: false });
    const video = document.createElement('video');
    video.muted = true;
    video.srcObject = stream;
    await new Promise((resolve, reject) => {
      video.onloadedmetadata = () => resolve();
      video.onerror = () => reject(new Error('无法读取屏幕画面'));
    });
    await video.play();
    if (video.requestVideoFrameCallback) {
      await new Promise((resolve) => {
        let done = false;
        const finish = () => { if (!done) { done = true; resolve(); } };
        video.requestVideoFrameCallback(finish);
        setTimeout(finish, 500);
      });
    } else {
      await new Promise((r) => setTimeout(r, 250));
    }
    const w = video.videoWidth || 1280;
    const h = video.videoHeight || 720;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    canvas.getContext('2d').drawImage(video, 0, 0, w, h);
    openShotModal(canvas.toDataURL('image/png'));
  } catch (e) {
    const msg = e && e.name === 'NotAllowedError' ? '已取消截图或没有授予屏幕共享权限' : ((e && e.message) || '截图失败');
    toast('截图失败：' + msg + '。也可以先用系统截图，再 Ctrl+V 粘贴到这里。', 'error');
  } finally {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    quickShotBusy = false;
  }
}

function openShotModal(dataUrl) {
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide shot-modal">' +
      '<h3>截图：拖选要问 AI 的区域</h3>' +
      '<p class="muted small">在图片上按住鼠标拖出题目区域，再点「使用选中区域」；也可以直接用整张截图。</p>' +
      '<div class="shot-wrap"><canvas id="shot-canvas"></canvas></div>' +
      '<div class="chips" style="margin-top:10px">' +
        '<button class="btn primary" id="shot-use" type="button">使用选中区域</button>' +
        '<button class="btn" id="shot-full" type="button">使用整张截图</button>' +
        '<button class="btn ghost" id="shot-cancel" type="button">取消</button>' +
      '</div>' +
      '<div id="shot-msg" class="muted small"></div>' +
    '</div></div>';
  const canvas = $('#shot-canvas');
  const ctx = canvas.getContext('2d');
  const img = new Image();
  let sel = null;
  let dragStart = null;
  let scale = 1;

  const close = () => { root.innerHTML = ''; };

  const draw = () => {
    if (!img.complete || !img.naturalWidth) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    if (sel) {
      ctx.fillStyle = 'rgba(15, 23, 42, .18)';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.clearRect(sel.x, sel.y, sel.w, sel.h);
      ctx.drawImage(img, sel.x / canvas.width * img.width, sel.y / canvas.height * img.height,
        sel.w / canvas.width * img.width, sel.h / canvas.height * img.height, sel.x, sel.y, sel.w, sel.h);
      ctx.strokeStyle = '#3b5bfd';
      ctx.lineWidth = 2;
      ctx.strokeRect(sel.x, sel.y, sel.w, sel.h);
    }
  };

  const point = (ev) => {
    const r = canvas.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(canvas.width, (ev.clientX - r.left) * (canvas.width / r.width))),
      y: Math.max(0, Math.min(canvas.height, (ev.clientY - r.top) * (canvas.height / r.height))),
    };
  };

  const normSel = (a, b) => ({
    x: Math.min(a.x, b.x), y: Math.min(a.y, b.y),
    w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y),
  });

  canvas.addEventListener('pointerdown', (ev) => {
    ev.preventDefault();
    if (canvas.setPointerCapture) canvas.setPointerCapture(ev.pointerId);
    dragStart = point(ev);
    sel = { ...dragStart, w: 0, h: 0 };
    draw();
  });
  canvas.addEventListener('pointermove', (ev) => {
    if (!dragStart) return;
    sel = normSel(dragStart, point(ev));
    draw();
  });
  const endDrag = () => { dragStart = null; };
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);

  img.onload = () => {
    const maxW = Math.min(1400, window.innerWidth * 0.84);
    const maxH = Math.min(760, window.innerHeight * 0.62);
    scale = Math.min(1, maxW / img.width, maxH / img.height);
    canvas.width = Math.max(1, Math.round(img.width * scale));
    canvas.height = Math.max(1, Math.round(img.height * scale));
    draw();
  };
  img.src = dataUrl;

  $('#shot-cancel').onclick = close;
  $('#shot-full').onclick = () => {
    close();
    attachAIImageDataUrl(dataUrl);
  };
  $('#shot-use').onclick = () => {
    if (!sel || sel.w < 5 || sel.h < 5) {
      $('#shot-msg').textContent = '请先在图片上按住鼠标拖出要截取的区域；或者点「使用整张截图」。';
      return;
    }
    const sx = img.width / canvas.width;
    const sy = img.height / canvas.height;
    const out = document.createElement('canvas');
    out.width = Math.max(1, Math.round(sel.w * sx));
    out.height = Math.max(1, Math.round(sel.h * sy));
    out.getContext('2d').drawImage(img, Math.round(sel.x * sx), Math.round(sel.y * sy),
      out.width, out.height, 0, 0, out.width, out.height);
    const cropped = out.toDataURL('image/png');
    close();
    attachAIImageDataUrl(cropped);
  };
}

async function attachAIImageFile(file, promptText) {
  if (!file) return;
  if (!file.type || !file.type.startsWith('image/')) {
    toast('只能上传图片（PNG/JPG/WebP 等）', 'error');
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    toast('图片太大了，请压缩到 5MB 以内', 'error');
    return;
  }
  try {
    state.ai.image = await readFileAsDataUrl(file);
    if (state.ai.mode !== 'teacher') setAIMode('teacher');
    toggleAIPanel(true);
    renderAIPanel();
    const inp = $('#ai-input');
    if (inp && !inp.value.trim()) inp.value = promptText || '请识别图片里的题目并讲解。';
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function attachPdfPageToAI(page) {
  const pageNo = Number(page);
  if (!pageNo) return;
  try {
    const res = await fetch('/api/source-page/textbook/' + pageNo, {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (!res.ok) throw new Error('原书页图加载失败');
    const blob = await res.blob();
    const file = new File([blob], 'textbook-page-' + pageNo + '.png', { type: 'image/png' });
    await attachAIImageFile(file, '请讲解这一页教材内容。');
  } catch (e) {
    toast(e.message, 'error');
  }
}

function renderAIImagePreview() {
  const box = $('#ai-image-preview');
  if (!box) return;
  if (state.ai.image) {
    box.classList.remove('hidden');
    box.innerHTML =
      '<div class="ai-image-thumb"><img src="' + state.ai.image + '" alt="待发送的图片">' +
      '<button class="btn small ghost" id="ai-image-clear" type="button">移除</button></div>' +
      '<div class="muted small">已附加图片，发送时会一起给 AI 老师</div>';
    const clear = $('#ai-image-clear');
    if (clear) clear.onclick = () => { state.ai.image = ''; renderAIPanel(); };
  } else {
    box.classList.add('hidden');
    box.innerHTML = '';
  }
}

function handleTextSelection() {
  const btn = $('#ai-select-btn');
  if (!btn) return;
  const sel = window.getSelection ? window.getSelection() : null;
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) { btn.classList.add('hidden'); return; }
  const range = sel.getRangeAt(0);
  const node = sel.anchorNode;
  const el = node ? (node.nodeType === 1 ? node : node.parentElement) : null;
  if (!el || (el.closest && el.closest('#ai-panel'))) { btn.classList.add('hidden'); return; }
  if (!el.closest || !el.closest('.md, .handout-section, .result-box, .knowledge')) {
    btn.classList.add('hidden');
    return;
  }
  const text = extractRangeText(range);
  if (text.length < 2) { btn.classList.add('hidden'); return; }
  showAiSelectBtn(text, range.getBoundingClientRect());
}

function initAIPanel() {
  if (!$('#ai-panel')) return;
  $('#ai-fab').onclick = () => toggleAIPanel(true);
  $('#ai-close').onclick = () => toggleAIPanel(false);
  $('#ai-new').onclick = () => {
    state.ai.messages = [];
    if (state.ai.saved) state.ai.saved[state.ai.mode] = [];
    state.ai.quote = '';
    state.ai.image = '';
    $('#ai-input').value = '';
    renderAIPanel();
  };
  $$('[data-aimode]').forEach((b) => { b.onclick = () => setAIMode(b.dataset.aimode); });
  $('#ai-feedback-btn').onclick = () => {
    const msgs = state.ai.messages.filter((m) => m.role === 'user' && String(m.content || '').indexOf('（思考中') === -1);
    const prefill = msgs.length ? String(msgs[msgs.length - 1].content || '') : '';
    openFeedbackComposer(prefill);
  };
  $('#ai-send').onclick = aiSend;
  const aiImageBtn = $('#ai-image-btn');
  const aiImageInput = $('#ai-image-input');
  if (aiImageBtn && aiImageInput) {
    aiImageBtn.onclick = () => aiImageInput.click();
    aiImageInput.onchange = () => {
      const f = aiImageInput.files && aiImageInput.files[0];
      if (f) attachAIImageFile(f);
      aiImageInput.value = '';
    };
  }
  const aiShotBtn = $('#ai-shot-btn');
  if (aiShotBtn) aiShotBtn.onclick = () => startQuickShot();
  document.addEventListener('keydown', (ev) => {
    if (!state.token) return;
    // Alt+A 为主快捷键；Alt+Shift+A 作为备用（Alt+A 常被微信截图占用）
    if (!ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (ev.code !== 'KeyA' && String(ev.key || '').toLowerCase() !== 'a') return;
    ev.preventDefault();
    if (!ev.repeat) startQuickShot();
  });
  const aiInput = $('#ai-input');
  if (aiInput) {
    aiInput.addEventListener('paste', (ev) => {
      const items = ev.clipboardData && ev.clipboardData.items ? Array.from(ev.clipboardData.items) : [];
      const imgItem = items.find((it) => it.type && it.type.startsWith('image/'));
      if (imgItem) {
        ev.preventDefault();
        const f = imgItem.getAsFile();
        if (f) attachAIImageFile(f);
      }
    });
    aiInput.onkeydown = (ev) => {
      if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); aiSend(); }
    };
  }
  const panelEl = $('#ai-panel');
  if (panelEl) {
    panelEl.addEventListener('dragover', (ev) => {
      const types = ev.dataTransfer && ev.dataTransfer.types ? Array.from(ev.dataTransfer.types) : [];
      if (types.includes('Files') || types.includes('application/x-qcard') || types.includes('application/x-pdfpage') || types.includes('text/plain')) {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
        panelEl.classList.add('ai-dragover');
      }
    });
    panelEl.addEventListener('dragleave', (ev) => {
      if (!ev.relatedTarget || !panelEl.contains(ev.relatedTarget)) panelEl.classList.remove('ai-dragover');
    });
    panelEl.addEventListener('drop', async (ev) => {
      ev.preventDefault();
      panelEl.classList.remove('ai-dragover');
      const dt = ev.dataTransfer;
      if (!dt) return;
      const pdfPage = dt.getData('application/x-pdfpage');
      if (pdfPage) {
        await attachPdfPageToAI(pdfPage);
        return;
      }
      const files = dt.files ? Array.from(dt.files) : [];
      const imgFile = files.find((f) => f.type && f.type.startsWith('image/'));
      if (imgFile) {
        await attachAIImageFile(imgFile);
        return;
      }
      const cardId = dt.getData('application/x-qcard');
      if (cardId) {
        try {
          const card = await api('/api/bank/cards/' + encodeURIComponent(cardId));
          askAIAboutCard(card);
        } catch (e) { toast(e.message, 'error'); }
        return;
      }
      const draggedText = (dt.getData('text/plain') || '').trim();
      if (draggedText) {
        if (state.ai.mode !== 'teacher') setAIMode('teacher');
        state.ai.quote = draggedText.slice(0, 3000);
        toggleAIPanel(true);
        renderAIPanel();
        const qinp = $('#ai-input');
        if (qinp && !qinp.value.trim()) qinp.value = '请讲解这段内容：考点、思路和易错点。';
        if (qinp) qinp.focus();
      }
    });
  }
  document.addEventListener('mouseup', () => setTimeout(handleTextSelection, 10));
  document.addEventListener('touchend', () => setTimeout(handleTextSelection, 300));
  document.addEventListener('scroll', () => {
    const btn = $('#ai-select-btn');
    if (btn) btn.classList.add('hidden');
  }, true);
  document.addEventListener('mousedown', (ev) => {
    const btn = $('#ai-select-btn');
    if (btn && ev.target !== btn && !btn.contains(ev.target)) btn.classList.add('hidden');
  });
  // 直接点击某个公式 → 弹出「引用问 AI」
  document.addEventListener('click', (ev) => {
    const target = ev.target && ev.target.closest ? ev.target.closest('.math-src') : null;
    if (!target) return;
    const sel = window.getSelection ? window.getSelection() : null;
    if (sel && !sel.isCollapsed) return;
    const tex = target.dataset.tex || '';
    if (!tex) return;
    showAiSelectBtn(target.dataset.display === '1' ? '$$' + tex + '$$' : '$' + tex + '$', target.getBoundingClientRect());
  });
  updateAIModeUI();
  renderAIPanel();
}

async function aiSend() {
  const input = $('#ai-input');
  if (!input) return;
  let q = input.value.trim();
  const quote = state.ai.quote || '';
  const image = state.ai.image || '';
  if (!q && quote) q = '请讲解这段内容：它属于什么考点，关键思路和易错点是什么？';
  if (!q && image) q = '请识别图片里的题目并讲解。';
  if (!q) return;
  if (state.ai.sending) return;
  const history = state.ai.messages.slice(-8).map((m) => ({ role: m.role, content: m.content }));
  state.ai.messages.push({ role: 'user', content: q, quote, image });
  state.ai.messages.push({ role: 'assistant', content: '（思考中…）' });
  state.ai.quote = '';
  state.ai.image = '';
  input.value = '';
  state.ai.sending = true;
  renderAIPanel();
  try {
    const r = await api('/api/ai/ask', {
      method: 'POST',
      body: {
        question: q,
        selected_text: quote,
        page_context: state.ai.context || '',
        history,
        mode: state.ai.mode || 'teacher',
        image: image || '',
      },
    });
    const last = state.ai.messages[state.ai.messages.length - 1];
    last.content = r.answer;
    last.sources = r.sources;
  } catch (e) {
    const last = state.ai.messages[state.ai.messages.length - 1];
    last.content = '出错了：' + e.message;
  } finally {
    state.ai.sending = false;
    renderAIPanel();
  }
}

/* 反馈 / 申诉弹窗：AI 客服把用户零碎的话整理成文档，提交给开发者（管理员） */
function openFeedbackComposer(prefill) {
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>反馈 / 申诉</h3>' +
      '<p class="muted small">写清你遇到的问题或不满，AI 客服会帮你整理成一份结构化文档，提交给开发者（管理员）。</p>' +
      '<label>你的问题 / 不满<textarea id="fb-raw" placeholder="例如：上传复习资料一直失败，提示文件里没有提取到文字；或者：收费方式我不太满意…">' + esc(prefill || '') + '</textarea></label>' +
      '<div class="chips">' +
        '<button class="btn primary" id="fb-organize" type="button">让 AI 客服整理</button>' +
        '<button class="btn" id="fb-mine" type="button">我的提交记录</button>' +
      '</div>' +
      '<div id="fb-preview-wrap" class="hidden" style="margin-top:10px">' +
        '<label>整理结果（可直接修改）<textarea id="fb-preview" style="min-height:190px"></textarea></label>' +
        '<button class="btn primary" id="fb-submit" type="button">提交给开发者</button>' +
      '</div>' +
      '<div id="fb-msg"></div>' +
      '<div id="fb-mine-list"></div>' +
      '<div class="row"><button class="btn" id="fb-close" type="button">关闭</button></div>' +
    '</div></div>';
  let meta = { title: '', category: '', severity: '', ai_used: false };
  const msg = (html) => { const el = $('#fb-msg'); if (el) el.innerHTML = html; };
  $('#fb-close').onclick = () => { root.innerHTML = ''; };
  $('#fb-organize').onclick = async () => {
    const text = $('#fb-raw').value.trim();
    if (text.length < 2) { msg('<div class="notice red" style="margin-top:8px">先写点内容再整理</div>'); return; }
    const btn = $('#fb-organize');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>整理中…';
    try {
      const r = await api('/api/support/organize', { method: 'POST', body: { text } });
      meta = { title: r.title || '', category: r.category || '', severity: r.severity || '', ai_used: !!r.ai_used };
      $('#fb-preview').value = r.markdown || '';
      $('#fb-preview-wrap').classList.remove('hidden');
      msg(r.ai_used ? '' : '<div class="notice" style="margin-top:8px">' + esc(r.error || '未调用 AI，已按模板整理') + '</div>');
    } catch (e) {
      msg('<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>');
    } finally {
      btn.disabled = false;
      btn.textContent = '让 AI 客服整理';
    }
  };
  $('#fb-submit').onclick = async () => {
    const raw = $('#fb-raw').value.trim();
    const md = $('#fb-preview').value.trim();
    if (!md) return;
    const btn = $('#fb-submit');
    btn.disabled = true;
    try {
      const r = await api('/api/support/tickets', {
        method: 'POST',
        body: { raw_text: raw, title: meta.title, category: meta.category, severity: meta.severity, markdown: md, ai_used: meta.ai_used },
      });
      msg('<div class="notice green" style="margin-top:8px">已提交给开发者：#' + r.ticket.id + '「' + esc(r.ticket.title) + '」。开发者会在「管理后台 → 反馈 / 申诉」看到这份文档。</div>');
      $('#fb-preview-wrap').classList.add('hidden');
      toast('已提交给开发者', 'success');
    } catch (e) {
      msg('<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>');
    } finally {
      btn.disabled = false;
    }
  };
  $('#fb-mine').onclick = async () => {
    const box = $('#fb-mine-list');
    try {
      const r = await api('/api/support/tickets');
      const items = r.items || [];
      box.innerHTML = items.length
        ? '<div class="muted small" style="margin-top:10px">我的提交记录</div>' + items.map((t) =>
            '<div class="kv"><span>#' + t.id + ' ' + esc(t.title) + '</span>' +
            '<span class="tag ' + (t.status === 'resolved' ? 'green' : t.status === 'rejected' ? 'gray' : 'amber') + '">' +
            esc(t.status_label || t.status) + '</span></div>').join('')
        : '<div class="muted small" style="margin-top:10px">还没有提交记录</div>';
    } catch (e) {
      box.innerHTML = '<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>';
    }
  };
}

/* ============================================================ 我的 API Key */
async function viewKey() {
  const [acc, prov] = await Promise.all([api('/api/account'), api('/api/account/providers')]);
  state.account = acc;
  state.providers = prov.providers;
  const presets = {};
  prov.providers.forEach((p) => { presets[p.id] = p; });
  const info = acc.api_key;
  const provider = info ? info.provider : 'dsh';
  const pr = presets[provider] || presets.dsh || {};
  const qp = presets.deepseek || presets.dsh || {};
  let localSetup = null;
  try { localSetup = await api('/api/account/local-setup'); } catch (e) { localSetup = null; }

  $('#main').innerHTML =
    '<div class="page-head"><div><h2>我的 API Key</h2>' +
      '<div class="sub">用自己的 API Key 调用 AI（加密存储，绝不回传给前端；所有 AI 功能走你的 Key）</div></div></div>' +
    (info
      ? '<div class="notice green">已配置：' + esc(info.provider) + ' · ' + esc(info.model) + ' · 密钥 ' + esc(info.key_masked) + (info.vision_model ? ' · 视觉模型 ' + esc(info.vision_model) : ' · 未配视觉模型') + '</div>'
      : '<div class="notice">还没有配置 API Key。配置后才能使用 AI 讲解、资料分析、搜题等功能；未配置时部分功能会用离线检索兜底。</div>') +
    (localSetup && localSetup.found && !info
      ? '<div class="notice green">检测到本机「一键配置助手」保存的 API Key（' + esc(localSetup.provider) + ' · ' + esc(localSetup.model) + '）。' +
        ' <button class="btn small primary" id="btn-import-local">一键导入</button></div>'
      : '') +
    '<div class="card">' +
      '<h3>快速配置（推荐）</h3>' +
      '<p class="muted small">直接粘贴 DeepSeek API Key（sk-…）。同一个 Key 同时用于文字对话和拍照搜题（模型 deepseek-flash，支持读图）。</p>' +
      '<label>DeepSeek API Key<input id="quick-key" type="password" autocomplete="off" placeholder="' + (info ? '已配置；留空保持原 Key 不变' : '粘贴你的 DeepSeek API Key') + '"></label>' +
      '<div class="chips">' +
        '<button class="btn primary" id="btn-quick-save" type="button">验证并保存</button>' +
        '<a class="btn" id="quick-signup" target="_blank" rel="noopener" href="' + esc(qp.signup_url || 'https://platform.deepseek.com/sign_up') + '">注册 DeepSeek</a>' +
        '<a class="btn" id="quick-recharge" target="_blank" rel="noopener" href="' + esc(qp.recharge_url || 'https://platform.deepseek.com/top_up') + '">去充值</a>' +
      '</div>' +
      '<div id="quick-msg"></div>' +
    '</div>' +
    '<details class="card"><summary style="cursor:pointer;font-weight:600">高级设置（其他服务商 / 自定义地址和模型）</summary>' +
      '<div style="margin-top:10px">' +
      '<label>服务商<select id="key-provider">' +
        prov.providers.map((p) => '<option value="' + esc(p.id) + '" ' + (p.id === provider ? 'selected' : '') + '>' + esc(p.label) + '</option>').join('') +
      '</select></label>' +
      '<div class="grid cols-2">' +
        '<label>API 地址（OpenAI 兼容）<input id="key-base" value="' + esc(info ? info.base_url : (pr.base_url || '')) + '" placeholder="https://api.deepseek.com/v1"></label>' +
        '<label>文本模型<input id="key-model" value="' + esc(info ? info.model : (pr.model || '')) + '" placeholder="deepseek-chat"></label>' +
      '</div>' +
      '<div class="grid cols-2">' +
        '<label>视觉模型（拍照搜题用，可选）<input id="key-vision" value="' + esc(info ? info.vision_model : (pr.vision_model || '')) + '" placeholder="支持识图的模型名"></label>' +
        '<label>API Key<input id="key-api" type="password" autocomplete="off" placeholder="' + (info ? '留空则保持原 Key 不变' : '粘贴你的 API Key') + '"></label>' +
      '</div>' +
      '<div class="chips">' +
        '<button class="btn" id="btn-key-validate">验证可用性</button>' +
        '<button class="btn primary" id="btn-key-save">保存</button>' +
        '<button class="btn danger" id="btn-key-delete" ' + (info ? '' : 'disabled') + '>删除 Key</button>' +
      '</div>' +
      '<div id="key-msg"></div>' +
      '</div>' +
    '</details>' +
    '<div class="card">' +
      '<h3>新手一键助手（默认 DSH）</h3>' +
      '<p class="muted small">完全不懂 AI、没有 API Key？按 3 步走：① 点「去注册」注册服务商账号 → ② 点「去充值」充值或领取额度 → ③ 复制 API Key 粘贴到上面并保存。</p>' +
      '<div class="chips">' +
        '<a class="btn small primary" id="link-signup" target="_blank" rel="noopener">去注册</a>' +
        '<a class="btn small" id="link-recharge" target="_blank" rel="noopener">去充值</a>' +
      '</div>' +
      '<p class="muted small" style="margin-top:8px">也可以先运行仓库里的「一键配置API.cmd」（前置工具）：它会打开注册/充值页、校验并保存 Key 到本机，登录后再点上面的「一键导入」。</p>' +
      '<div id="provider-note" class="muted small"></div>' +
    '</div>';

  const fillLinks = (p) => {
    const su = p.signup_url || '', rc = p.recharge_url || '';
    const $s = $('#link-signup'), $r = $('#link-recharge');
    $s.href = su || '#'; $r.href = rc || '#';
    $s.classList.toggle('hidden', !su); $r.classList.toggle('hidden', !rc);
    $('#provider-note').textContent = p.note || '';
  };
  fillLinks(pr);
  $('#key-provider').onchange = () => {
    const p = presets[$('#key-provider').value] || presets.custom || {};
    $('#key-base').value = p.base_url || '';
    $('#key-model').value = p.model || '';
    $('#key-vision').value = p.vision_model || '';
    fillLinks(p);
  };
  const collect = () => ({
    provider: $('#key-provider').value,
    base_url: $('#key-base').value.trim(),
    model: $('#key-model').value.trim(),
    vision_model: $('#key-vision').value.trim(),
    api_key: $('#key-api').value.trim(),
  });
  const showMsg = (ok, message) => {
    $('#key-msg').innerHTML = '<div class="notice ' + (ok ? 'green' : 'red') + '" style="margin-top:10px">' + esc(message) + '</div>';
  };
  const quickBtn = $('#btn-quick-save');
  if (quickBtn) {
    quickBtn.onclick = async () => {
      const key = $('#quick-key').value.trim();
      const canKeep = info && (info.provider === 'deepseek' || info.provider === 'dsh');
      if (!key && !canKeep) {
        $('#quick-msg').innerHTML = '<div class="notice red" style="margin-top:8px">请先粘贴 API Key</div>';
        return;
      }
      quickBtn.disabled = true;
      quickBtn.innerHTML = '<span class="spinner"></span>保存中…';
      try {
        await api('/api/account/key', { method: 'PUT', body: { provider: 'deepseek', api_key: key } });
        let text = '已保存（DeepSeek · deepseek-flash，文字+拍照搜题）';
        try {
          const v = await api('/api/account/key/validate', { method: 'POST', body: { provider: 'deepseek' } });
          text = v.ok ? '已保存并验证通过：' + text : '已保存，但验证未通过：' + v.message;
        } catch (e) { text = '已保存；验证请求失败：' + e.message; }
        toast(text, text.indexOf('未通过') >= 0 ? 'error' : 'success');
        state.account = await api('/api/account');
        viewKey();
      } catch (e) {
        $('#quick-msg').innerHTML = '<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>';
        quickBtn.disabled = false;
        quickBtn.textContent = '验证并保存';
      }
    };
  }
  $('#btn-key-validate').onclick = async () => {
    try { const r = await api('/api/account/key/validate', { method: 'POST', body: collect() }); showMsg(r.ok, r.message); } catch (e) { showMsg(false, e.message); }
  };
  $('#btn-key-save').onclick = async () => {
    try {
      const r = await api('/api/account/key', { method: 'PUT', body: collect() });
      showMsg(true, r.message);
      toast('已保存', 'success');
      state.account = await api('/api/account');
      viewKey();
    } catch (e) { showMsg(false, e.message); }
  };
  $('#btn-key-delete').onclick = async () => {
    if (!(await confirmModal('确定删除已保存的 API Key？删除后 AI 功能将不可用或使用离线兜底。', '删除 API Key', '删除'))) return;
    try { await api('/api/account/key', { method: 'DELETE' }); toast('已删除', 'success'); viewKey(); } catch (e) { toast(e.message, 'error'); }
  };
  const importBtn = $('#btn-import-local');
  if (importBtn) {
    importBtn.onclick = async () => {
      try {
        const r = await api('/api/account/key/import-local', { method: 'POST' });
        toast(r.message || '已导入', 'success');
        viewKey();
      } catch (e) { toast(e.message, 'error'); }
    };
  }
}

/* ============================================================ 账号与设备 */
async function viewAccount() {
  const acc = await api('/api/account');
  state.account = acc;
  const u = acc.user;
  const dev = acc.active_device || {};
  const planLine = u.plan_expires_at ? '有效期至 ' + String(u.plan_expires_at).slice(0, 10) : '未开通套餐';
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>账号与设备</h2><div class="sub">单设备登录 · 密码与设备安全</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>账号信息</h3>' +
        '<div class="kv"><span>用户名</span><span>' + esc(u.username) + '</span></div>' +
        '<div class="kv"><span>邮箱</span><span>' + esc(u.email || '未填写') + '</span></div>' +
        '<div class="kv"><span>套餐</span><span>' + esc(planLine) + '</span></div>' +
        '<div class="kv"><span>下次下单减免</span><span>' + (u.discount_percent || 0) + '%</span></div>' +
        '<div class="kv"><span>当前设备</span><span>' + esc(dev.device_name || '未知') + '</span></div>' +
      '</div>' +
      '<div class="card"><h3>修改密码</h3>' +
        '<form id="pwd-form">' +
          '<label>原密码<input type="password" id="pwd-old" required autocomplete="current-password"></label>' +
          '<label>新密码（至少 6 位）<input type="password" id="pwd-new" required autocomplete="new-password"></label>' +
          '<button type="submit" class="btn primary">修改密码</button>' +
        '</form>' +
        '<p class="muted small" style="margin-top:8px">修改密码后，其他设备上的登录会被注销（当前设备保留）。忘记密码时，在登录页用注册时填的密保问题重置。</p>' +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>单设备登录说明</h3>' +
      '<p class="muted small">同一账号同时只能在一台设备登录。在另一台设备登录时，系统会提示并强制下线原设备。这样能防止账号被多人共用；请勿把账号密码或 API Key 转发给他人。</p>' +
      '<button class="btn danger" id="btn-account-logout">退出登录</button>' +
    '</div>';
  $('#pwd-form').onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api('/api/auth/change_password', { method: 'POST', body: { old_password: $('#pwd-old').value, new_password: $('#pwd-new').value } });
      toast('密码已修改', 'success');
      $('#pwd-old').value = '';
      $('#pwd-new').value = '';
    } catch (e) { toast(e.message, 'error'); }
  };
  $('#btn-account-logout').onclick = async () => {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
    logoutLocal();
  };
}

/* ============================================================ 试用到期 / 付款界面 */
function hidePaywallModal() {
  const root = $('#modal-root');
  if (root && root.querySelector('.paywall-mask')) root.innerHTML = '';
}

async function showPaywallModal() {
  if (!state.token || !state.user || userHasAccess()) return;
  if (document.querySelector('.paywall-mask')) return;
  let pl;
  try {
    pl = await api('/api/billing/plans');
  } catch (e) {
    toast(e.message, 'error');
    return;
  }
  if (pl.user && pl.user.is_active) {
    state.user = Object.assign({}, state.user, pl.user);
    updateChip();
    return;
  }
  const plans = pl.plans || [];
  const disc = pl.user.discount_percent || 0;
  const g = pl.growth || {};
  const planCards = plans.map((p) => {
    const price = p.price_cents / 100;
    const final = Math.round(p.price_cents * (100 - disc) / 100) / 100;
    return '<div class="plan-card">' +
      '<div class="lec-title">' + esc(p.name) + '</div>' +
      '<div class="price">¥' + final + ' <small>' + p.days + ' 天</small></div>' +
      (disc > 0 && final < price ? '<div class="old">原价 ¥' + price + '（已减 ' + disc + '%）</div>' : '') +
      '<div class="muted small">' + esc(p.desc || '') + '</div>' +
      '<button class="btn primary small" type="button" data-paywall-buy="' + esc(p.id) + '">下单开通</button>' +
      '</div>';
  }).join('');
  const root = $('#modal-root');
  root.innerHTML =
    '<div class="modal-mask paywall-mask"><div class="modal wide paywall-modal">' +
      '<h3>试用期已结束</h3>' +
      '<p>现在可以开通套餐继续使用；或者完成下面任一任务，永久免费使用：</p>' +
      '<div class="notice" style="margin:8px 0">' +
        '① 提交反馈，累计 <strong>' + (g.feedback_accepted || 0) + ' / ' + (g.feedback_required || 3) + '</strong> 条被管理员采纳；<br>' +
        '② 把问卷/产品介绍链接发给同学，已有 <strong>' + (g.share_visits || 0) + ' / ' + (g.share_required || 3) + '</strong> 位独立访客打开。' +
      '</div>' +
      '<h4 style="margin:14px 0 6px">开通套餐</h4>' +
      (planCards ? '<div class="grid cols-2">' + planCards + '</div>' : '<div class="empty">暂无可用套餐</div>') +
      '<div class="notice" style="margin:8px 0">当前在线支付尚未接入：下单后把订单号发给管理员，确认收款后自动开通。付款方式确定后会替换为在线支付。</div>' +
      '<div id="paywall-result"></div>' +
      '<div class="chips" style="margin-top:12px">' +
        '<button class="btn primary" id="btn-paywall-tasks" type="button">去提交反馈 / 查看分享链接</button>' +
        '<button class="btn danger" id="btn-paywall-logout" type="button">退出登录</button>' +
      '</div>' +
    '</div></div>';
  $$('[data-paywall-buy]', root).forEach((b) => {
    b.onclick = async () => {
      b.disabled = true;
      try {
        const r = await api('/api/billing/order', { method: 'POST', body: { plan_id: b.dataset.paywallBuy } });
        const box = $('#paywall-result');
        if (r.order.status === 'paid') {
          const me = await api('/api/auth/me');
          state.user = me.user;
          updateChip();
          hidePaywallModal();
          if (userHasAccess()) showView('dashboard');
          toast(r.message, 'success');
        } else {
          box.innerHTML = '<div class="notice" style="margin-top:8px">订单 #' + r.order.id + ' 已创建。' + esc(r.payment_note || '请联系管理员确认付款') + '</div>';
          toast('订单已创建', 'success');
        }
      } catch (e) {
        $('#paywall-result').innerHTML = '<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>';
      } finally {
        b.disabled = false;
      }
    };
  });
  $('#btn-paywall-tasks').onclick = async () => {
    hidePaywallModal();
    await showView('billing');
  };
  $('#btn-paywall-logout').onclick = async () => {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
    logoutLocal();
  };
}

/* ============================================================ 收费与邀请 */
async function viewBilling() {
  const [pl, orders, ref, fb] = await Promise.all([
    api('/api/billing/plans'), api('/api/billing/orders'), api('/api/billing/referral'), api('/api/feedback'),
  ]);
  const u = pl.user;
  const g = pl.growth || {};
  const disc = u.discount_percent || 0;
  if (state.user) {
    state.user = Object.assign({}, state.user, {
      is_active: u.is_active,
      plan: u.plan,
      plan_expires_at: u.plan_expires_at,
      discount_percent: u.discount_percent,
      referral_code: u.referral_code,
    });
    updateChip();
  }
  const inviteLink = location.origin + '/?ref=' + encodeURIComponent(u.referral_code || '');
  const shareRaw = g.share_link || ('/s/' + (u.referral_code || ''));
  const shareLink = /^https?:\/\//.test(shareRaw) ? shareRaw : (location.origin + shareRaw);
  const needFb = g.feedback_required || 3;
  const needShare = g.share_required || 3;
  let planLabel = '试用已结束';
  if (u.is_admin) planLabel = '管理员（不受试用限制）';
  else if (g.is_forever) planLabel = '永久免费';
  else if (g.is_test) planLabel = '测试服（完整功能）';
  else if (u.is_active) planLabel = (u.plan === 'trial' ? '试用中' : '套餐有效') +
    (u.plan_expires_at ? ' · 至 ' + String(u.plan_expires_at).slice(0, 10) : '');
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>收费与邀请</h2>' +
      '<div class="sub">测试服 → 普通用户 3 天试用 → 完成反馈/分享任务永久免费，或开通套餐</div></div></div>' +
    '<div class="card">' +
      '<h3>我的状态</h3>' +
      '<div class="kv"><span>身份 / 套餐</span><span><span class="tag ' + (u.is_active ? 'green' : 'amber') + '">' + esc(planLabel) + '</span></span></div>' +
      '<div class="kv"><span>下次下单减免</span><span>' + disc + '%</span></div>' +
      '<div class="kv"><span>我的邀请码</span><span class="code-box">' + esc(u.referral_code || '') + '</span></div>' +
      '<div class="kv"><span>邀请链接</span><span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="code-box" style="font-size:12px">' + esc(inviteLink) + '</span><button class="btn small" id="btn-copy-invite">复制</button></span></div>' +
      '<p class="muted small">好友用邀请链接注册：他获得 ' + (pl.discount.referee_welcome_percent || 0) + '% 欢迎减免；他首次开通后，你获得 ' + (pl.discount.referral_reward_percent || 0) + '% 降价。提建议被采纳获得 ' + (pl.discount.suggestion_reward_percent || 0) + '%。减免上限 ' + (pl.discount.max_percent || 0) + '%。</p>' +
      '<div class="chips"><button class="btn small danger" id="btn-logout-billing">退出登录</button></div>' +
    '</div>' +
    '<div class="card"><h3>试用 / 永久免费任务</h3>' +
      (u.is_admin ? '<div class="notice">管理员账号不受试用限制。</div>'
        : g.is_test ? '<div class="notice">当前是测试服账号，管理员转为普通用户后开始 ' + (g.trial_days || 3) + ' 天试用。</div>'
        : g.is_forever ? '<div class="notice green">已解锁永久免费，继续使用即可。</div>'
        : '<div class="notice">试用结束后，完成下列任一任务即可永久免费；也可以开通套餐。</div>') +
      '<div class="kv"><span>路线 A：被管理员采纳的反馈</span><span>' + (g.feedback_accepted || 0) + ' / ' + needFb + '</span></div>' +
      '<div class="kv"><span>路线 B：分享链接被独立访客打开</span><span>' + (g.share_visits || 0) + ' / ' + needShare + '</span></div>' +
      (g.share_url_configured
        ? '<div class="kv"><span>我的分享链接</span><span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="code-box" style="font-size:12px">' + esc(shareLink) + '</span><button class="btn small" id="btn-copy-share">复制</button></span></div>'
        : '<div class="notice">管理员还没配置问卷/产品介绍链接；配置后才能开始分享任务。</div>') +
      (!g.public_base_url ? '<p class="muted small">分享链接默认用当前访问地址；如果同学打不开，请在管理后台设置公网地址。</p>' : '') +
      '<div class="chips"><button class="btn small" id="btn-growth-refresh">刷新解锁状态</button></div>' +
    '</div>' +
    '<div class="card"><h3>套餐</h3><div class="grid cols-3">' +
      pl.plans.map((p) => {
        const price = p.price_cents / 100;
        const final = Math.round(p.price_cents * (100 - disc) / 100) / 100;
        return '<div class="plan-card">' +
          '<div class="lec-title">' + esc(p.name) + '</div>' +
          '<div class="price">¥' + final + ' <small>' + p.days + ' 天</small></div>' +
          (disc > 0 && final < price ? '<div class="old">原价 ¥' + price + '（已减 ' + disc + '%）</div>' : '') +
          '<div class="muted small">' + esc(p.desc || '') + '</div>' +
          '<button class="btn primary small" data-buy="' + esc(p.id) + '">' + (final <= 0 ? '免费开通' : '下单开通') + '</button>' +
        '</div>';
      }).join('') +
    '</div>' +
    '<div id="order-result"></div>' +
    '</div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>兑换码</h3>' +
        '<div style="display:flex;gap:8px"><input id="redeem-code" placeholder="输入兑换码"><button class="btn primary" id="btn-redeem">兑换</button></div>' +
        '<div id="redeem-result"></div>' +
        '<h3 style="margin-top:16px">我的订单</h3>' +
        (orders.orders.length
          ? '<table class="data"><thead><tr><th>#</th><th>套餐</th><th>金额</th><th>状态</th><th>时间</th></tr></thead><tbody>' +
            orders.orders.map((o) => '<tr><td>' + o.id + '</td><td>' + esc(o.plan_name) + '</td><td>¥' + (o.final_cents / 100) + '</td><td>' +
              (o.status === 'paid' ? '<span class="tag green">已开通</span>' : '<span class="tag amber">待支付</span>') +
              '</td><td>' + esc(String(o.created_at || '').slice(0, 16).replace('T', ' ')) + '</td></tr>').join('') +
            '</tbody></table>'
          : '<div class="empty">还没有订单</div>') +
      '</div>' +
      '<div class="card"><h3>提交反馈（被采纳计入永久免费）</h3>' +
        '<textarea id="fb-content" placeholder="告诉我们哪里不好用、想要什么功能…被采纳既获减免，也计入永久免费任务"></textarea>' +
        '<button class="btn primary" id="btn-fb" style="margin-top:8px">提交反馈</button>' +
        '<div id="fb-list" style="margin-top:12px">' +
          (fb.items.length
            ? fb.items.map((f) => '<div class="kv"><span>' + esc(f.content) + '</span><span class="tag ' +
              (f.status === 'accepted' ? 'green' : f.status === 'rejected' ? 'gray' : 'amber') + '">' +
              (f.status === 'accepted' ? '已采纳 +' + (f.reward_percent || 0) + '%' : f.status === 'rejected' ? '未采纳' : '待处理') + '</span></div>').join('')
            : '<div class="empty">暂无建议</div>') +
        '</div>' +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>我邀请的人</h3>' +
      (ref.invited.length
        ? '<table class="data"><thead><tr><th>用户名</th><th>状态</th><th>注册时间</th></tr></thead><tbody>' +
          ref.invited.map((x) => '<tr><td>' + esc(x.username) + '</td><td>' +
            (x.status === 'rewarded' ? '<span class="tag green">已奖励</span>' : '<span class="tag amber">待首次开通</span>') +
            '</td><td>' + esc(String(x.created_at || '').slice(0, 10)) + '</td></tr>').join('') +
          '</tbody></table>'
        : '<div class="empty">还没有人通过你的邀请码注册</div>') +
    '</div>';

  $('#btn-copy-invite').onclick = () => copyText(inviteLink);
  const btnCopyShare = $('#btn-copy-share');
  if (btnCopyShare) btnCopyShare.onclick = () => copyText(shareLink);
  $('#btn-growth-refresh').onclick = async () => {
    try {
      const me = await api('/api/auth/me');
      state.user = me.user;
      updateChip();
      if (userHasAccess()) {
        hidePaywallModal();
        toast('已解锁，可以继续使用', 'success');
        await showView('dashboard');
      } else {
        toast('还没有达到解锁条件', 'error');
        await viewBilling();
      }
    } catch (e) { toast(e.message, 'error'); }
  };
  $('#btn-logout-billing').onclick = async () => {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
    logoutLocal();
  };
  $$('#main [data-buy]').forEach((b) => {
    b.onclick = async () => {
      b.disabled = true;
      try {
        const r = await api('/api/billing/order', { method: 'POST', body: { plan_id: b.dataset.buy } });
        const box = $('#order-result');
        if (r.order.status === 'paid') {
          box.innerHTML = '<div class="notice green">' + esc(r.message) + '（订单 #' + r.order.id + '）</div>';
          toast(r.message, 'success');
          state.user = await api('/api/auth/me').then((x) => x.user);
          updateChip();
          setTimeout(() => { if (state.view === 'billing') viewBilling(); }, 900);
        } else {
          box.innerHTML = '<div class="notice">' + esc(r.payment_note || '订单已创建') + ' 订单号：#' + r.order.id + '</div>';
          toast('订单已创建', 'success');
          setTimeout(() => { if (state.view === 'billing') viewBilling(); }, 900);
        }
      } catch (e) { toast(e.message, 'error'); } finally { b.disabled = false; }
    };
  });
  $('#btn-redeem').onclick = async () => {
    const code = $('#redeem-code').value.trim();
    if (!code) return;
    try {
      const r = await api('/api/billing/redeem', { method: 'POST', body: { code } });
      $('#redeem-result').innerHTML = '<div class="notice green" style="margin-top:8px">' + esc(r.message) + '</div>';
      toast(r.message, 'success');
      state.user = await api('/api/auth/me').then((x) => x.user);
      updateChip();
      setTimeout(() => { if (state.view === 'billing') viewBilling(); }, 900);
    } catch (e) { $('#redeem-result').innerHTML = '<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>'; }
  };
  $('#btn-fb').onclick = async () => {
    const content = $('#fb-content').value.trim();
    if (!content) return;
    try {
      const r = await api('/api/feedback', { method: 'POST', body: { content } });
      toast(r.message, 'success');
      $('#fb-content').value = '';
      setTimeout(() => { if (state.view === 'billing') viewBilling(); }, 600);
    } catch (e) { toast(e.message, 'error'); }
  };
}

/* ============================================================ 管理后台 */
async function viewAdmin() {
  const [ov, orders, fb, codes, sup, gro] = await Promise.all([
    api('/api/admin/overview'), api('/api/admin/orders?status=pending'),
    api('/api/admin/feedback?status=pending'), api('/api/admin/codes'),
    api('/api/admin/support/tickets'), api('/api/admin/growth'),
  ]);
  const growthCfg = gro.growth || {};
  const growthCounts = gro.counts || {};
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>管理后台</h2><div class="sub">确认收款、审核建议、发放兑换码与授权</div></div></div>' +
    '<div class="grid cols-4">' +
      '<div class="stat-card"><div class="num">' + ov.users + '</div><div class="label">用户</div></div>' +
      '<div class="stat-card"><div class="num">' + ov.pending_orders + '</div><div class="label">待确认订单</div></div>' +
      '<div class="stat-card"><div class="num">' + ov.pending_feedback + '</div><div class="label">待审建议</div></div>' +
      '<div class="stat-card"><div class="num">' + ov.materials + '</div><div class="label">资料分析</div></div>' +
    '</div>' +
    '<div class="card"><h3>试用 / 测试服 / 分享设置</h3>' +
      '<p class="muted small">当前测试服 ' + (growthCounts.test_users || 0) + ' 人 · 试用中 ' + (growthCounts.trial_users || 0) +
        ' 人 · 永久免费 ' + (growthCounts.forever_users || 0) + ' 人。新账号默认当测试服；切换后新账号走 3 天试用。</p>' +
      '<div class="grid cols-2">' +
        '<label>新注册账号<select id="growth-new-plan">' +
          '<option value="test"' + (growthCfg.new_user_plan !== 'trial' ? ' selected' : '') + '>测试服（完整功能）</option>' +
          '<option value="trial"' + (growthCfg.new_user_plan === 'trial' ? ' selected' : '') + '>普通用户（3 天试用）</option>' +
        '</select></label>' +
        '<label>试用天数<input type="number" id="growth-trial-days" min="1" max="30" value="' + (growthCfg.trial_days || 3) + '"></label>' +
        '<label>反馈任务数量<input type="number" id="growth-fb-required" min="1" max="20" value="' + (growthCfg.feedback_required || 3) + '"></label>' +
        '<label>分享任务数量<input type="number" id="growth-share-required" min="1" max="20" value="' + (growthCfg.share_required || 3) + '"></label>' +
      '</div>' +
      '<label>分享后跳转的固定链接（问卷/产品介绍）<input id="growth-share-url" placeholder="https://…" value="' + esc(growthCfg.share_url || '') + '"></label>' +
      '<label>公网地址（可选，用于生成分享链接）<input id="growth-public-base" placeholder="例如 https://你的域名 或 http://公网IP:8000" value="' + esc(growthCfg.public_base_url || '') + '"></label>' +
      '<div class="chips" style="margin-top:8px">' +
        '<button class="btn primary" id="btn-growth-save" type="button">保存设置</button>' +
        '<button class="btn" id="btn-convert-test" type="button"' + ((growthCounts.test_users || 0) ? '' : ' disabled') + '>把测试服全部转为普通用户</button>' +
      '</div><div id="growth-msg"></div>' +
    '</div>' +
    '<div class="card"><h3>待确认订单</h3>' +
      (orders.orders.length
        ? '<table class="data"><thead><tr><th>#</th><th>用户</th><th>套餐</th><th>金额</th><th>时间</th><th></th></tr></thead><tbody>' +
          orders.orders.map((o) => '<tr><td>' + o.id + '</td><td>' + esc(o.username) + '</td><td>' + esc(o.plan_name) +
            '</td><td>¥' + (o.final_cents / 100) + '</td><td>' + esc(String(o.created_at || '').slice(0, 16).replace('T', ' ')) +
            '</td><td><button class="btn small btn-success" data-paid="' + o.id + '">确认已支付</button></td></tr>').join('') +
          '</tbody></table>'
        : '<div class="empty">没有待确认订单</div>') +
    '</div>' +
    '<div class="card"><h3>待审建议</h3>' +
      (fb.items.length
        ? fb.items.map((f) => '<div class="kv"><span><strong>' + esc(f.username) + '</strong>：' + esc(f.content) +
          '</span><span class="chips"><button class="btn small btn-success" data-fb-ok="' + f.id + '">采纳</button>' +
          '<button class="btn small danger" data-fb-no="' + f.id + '">拒绝</button></span></div>').join('')
        : '<div class="empty">没有待审建议</div>') +
    '</div>' +
    '<div class="card"><h3>反馈 / 申诉工单（AI 客服整理）</h3>' +
      '<p class="muted small">AI 客服把用户零碎的话整理成文档提交到这里；每份文档也保存在服务器 data/support/ 目录。</p>' +
      (sup.items.length
        ? '<div class="chips" style="margin-bottom:8px"><button class="btn small" id="btn-export-tickets" type="button">导出全部为 Markdown</button></div>' +
          sup.items.map((t) => '<div class="card" style="padding:12px 14px;margin-bottom:10px">' +
            '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">' +
              '<strong>#' + t.id + ' ' + esc(t.title) + '</strong>' +
              '<span class="chips">' +
                '<span class="tag ' + (t.status === 'resolved' ? 'green' : t.status === 'rejected' ? 'gray' : 'amber') + '">' + esc(t.status_label || t.status) + '</span>' +
                '<button class="btn small" data-ticket-status="processing" data-ticket-id="' + t.id + '">处理中</button>' +
                '<button class="btn small btn-success" data-ticket-status="resolved" data-ticket-id="' + t.id + '">已解决</button>' +
                '<button class="btn small danger" data-ticket-status="rejected" data-ticket-id="' + t.id + '">拒绝</button>' +
              '</span>' +
            '</div>' +
            '<div class="muted small">' + esc(t.username || '') + ' · ' + esc(t.category) + ' · 严重程度 ' + esc(t.severity) + ' · ' + esc(String(t.created_at || '').slice(0, 16).replace('T', ' ')) + '</div>' +
            '<details style="margin-top:6px"><summary class="small">查看整理后的文档</summary>' +
              '<div class="md">' + mdToHtml(t.organized_md || '') + '</div>' +
              '<div class="muted small" style="margin-top:6px">用户原话：' + esc(t.raw_text || '') + '</div>' +
            '</details>' +
          '</div>').join('')
        : '<div class="empty">暂无反馈 / 申诉</div>') +
    '</div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>生成兑换码</h3>' +
        '<div class="grid cols-2">' +
          '<label>类型<select id="code-kind"><option value="days">天数（开通时长）</option><option value="discount">减免百分比</option></select></label>' +
          '<label>数值<input type="number" id="code-value" value="7" min="1"></label>' +
          '<label>可用次数<input type="number" id="code-uses" value="1" min="1"></label>' +
          '<label>备注<input id="code-note" placeholder="例如：内测奖励"></label>' +
        '</div>' +
        '<button class="btn primary" id="btn-code-create">生成</button>' +
        '<div id="code-created"></div>' +
        '<h3 style="margin-top:16px">已有兑换码</h3>' +
        (codes.codes.length
          ? '<table class="data"><thead><tr><th>码</th><th>类型</th><th>数值</th><th>已用/上限</th></tr></thead><tbody>' +
            codes.codes.slice(0, 20).map((c) => '<tr><td class="mono">' + esc(c.code) + '</td><td>' + (c.kind === 'days' ? '天数' : '减免%') +
              '</td><td>' + c.value + '</td><td>' + c.used_count + '/' + c.max_uses + '</td></tr>').join('') +
            '</tbody></table>'
          : '<div class="empty">暂无兑换码</div>') +
      '</div>' +
      '<div class="card"><h3>给用户发授权</h3>' +
        '<p class="muted small">输入用户 ID（可在下方用户列表查看），发天数或减免。</p>' +
        '<div class="grid cols-2">' +
          '<label>用户 ID<input type="number" id="grant-uid" min="1"></label>' +
          '<label>天数<input type="number" id="grant-days" min="0" value="0"></label>' +
          '<label>减免百分比<input type="number" id="grant-disc" min="0" value="0"></label>' +
        '</div>' +
        '<button class="btn primary" id="btn-grant">发放</button>' +
        '<div id="grant-msg"></div>' +
        '<h3 style="margin-top:16px">用户列表</h3><div id="admin-users"><div class="empty"><span class="spinner"></span>加载中…</div></div>' +
      '</div>' +
    '</div>';

  $$('#main [data-paid]').forEach((b) => {
    b.onclick = async () => {
      try { const r = await api('/api/admin/orders/' + b.dataset.paid + '/paid', { method: 'POST' }); toast(r.message, 'success'); viewAdmin(); } catch (e) { toast(e.message, 'error'); }
    };
  });
  $('#btn-growth-save').onclick = async () => {
    try {
      const r = await api('/api/admin/growth', {
        method: 'PUT',
        body: {
          new_user_plan: $('#growth-new-plan').value,
          trial_days: Number($('#growth-trial-days').value),
          feedback_required: Number($('#growth-fb-required').value),
          share_required: Number($('#growth-share-required').value),
          share_url: $('#growth-share-url').value.trim(),
          public_base_url: $('#growth-public-base').value.trim(),
        },
      });
      toast('设置已保存', 'success');
      viewAdmin();
    } catch (e) { toast(e.message, 'error'); }
  };
  $('#btn-convert-test').onclick = async () => {
    if (!(await confirmModal('把当前所有测试服账号转为普通用户，并从现在开始 3 天试用？', '转换测试服', '全部转换'))) return;
    try {
      const r = await api('/api/admin/test-users/convert', { method: 'POST' });
      toast(r.message || '已转换', 'success');
      viewAdmin();
    } catch (e) { toast(e.message, 'error'); }
  };
  const decide = async (id, accept) => {
    try { const r = await api('/api/admin/feedback/' + id + '/decision', { method: 'POST', body: { accept } }); toast(r.message, 'success'); viewAdmin(); } catch (e) { toast(e.message, 'error'); }
  };
  $$('#main [data-fb-ok]').forEach((b) => { b.onclick = () => decide(b.dataset.fbOk, true); });
  $$('#main [data-fb-no]').forEach((b) => { b.onclick = () => decide(b.dataset.fbNo, false); });
  $$('#main [data-ticket-status]').forEach((b) => {
    b.onclick = async () => {
      try {
        const r = await api('/api/admin/support/tickets/' + b.dataset.ticketId + '/status', {
          method: 'POST',
          body: { status: b.dataset.ticketStatus },
        });
        toast(r.message || '已更新', 'success');
        viewAdmin();
      } catch (e) { toast(e.message, 'error'); }
    };
  });
  const exportTickets = $('#btn-export-tickets');
  if (exportTickets) {
    exportTickets.onclick = () => {
      const md = sup.items.map((t) =>
        '---\n\n# ' + t.id + ' · ' + t.title + '\n\n' +
        '- 提交人：' + (t.username || '') + '\n- 分类：' + t.category + '\n- 严重程度：' + t.severity + '\n' +
        '- 状态：' + (t.status_label || t.status) + '\n- 时间：' + (t.created_at || '') + '\n\n' +
        (t.organized_md || '') + '\n\n## 用户原话\n\n' + (t.raw_text || '') + '\n').join('\n');
      const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = '反馈申诉_' + new Date().toISOString().slice(0, 10) + '.md';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    };
  }
  $('#btn-code-create').onclick = async () => {
    try {
      const r = await api('/api/admin/codes', { method: 'POST', body: { kind: $('#code-kind').value, value: Number($('#code-value').value), max_uses: Number($('#code-uses').value), note: $('#code-note').value, expires_days: 90 } });
      $('#code-created').innerHTML = '<div class="notice green" style="margin-top:8px">兑换码：<span class="mono">' + esc(r.code.code) + '</span> <button class="btn small" id="btn-copy-code">复制</button></div>';
      $('#btn-copy-code').onclick = () => copyText(r.code.code);
    } catch (e) { toast(e.message, 'error'); }
  };
  $('#btn-grant').onclick = async () => {
    try {
      const r = await api('/api/admin/users/' + $('#grant-uid').value + '/grant', { method: 'POST', body: { days: Number($('#grant-days').value), discount_percent: Number($('#grant-disc').value) } });
      $('#grant-msg').innerHTML = '<div class="notice green" style="margin-top:8px">' + esc(r.message) + '</div>';
      toast('已发放', 'success');
    } catch (e) { $('#grant-msg').innerHTML = '<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>'; }
  };
  api('/api/admin/users').then((r) => {
    const el = $('#admin-users');
    if (!el) return;
    const planName = (u) => u.is_admin ? '管理员' : u.plan === 'test' ? '测试服' : u.plan === 'trial' ? '试用' :
      u.plan === 'forever' ? '永久免费' : (u.is_active ? '套餐' : '已到期');
    el.innerHTML = '<table class="data"><thead><tr><th>ID</th><th>用户名</th><th>身份</th><th>到期</th><th>减免</th><th></th></tr></thead><tbody>' +
      r.users.map((u) => '<tr><td>' + u.id + '</td><td>' + esc(u.username) + '</td><td>' + esc(planName(u)) +
        '</td><td>' + esc(String(u.plan_expires_at || '—').slice(0, 10)) +
        '</td><td>' + (u.discount_percent || 0) + '%</td><td>' +
        (u.plan === 'test' ? '<button class="btn small" data-to-normal="' + u.id + '">转普通用户</button>' : '') +
        '</td></tr>').join('') +
      '</tbody></table>';
    $$('#admin-users [data-to-normal]', el).forEach((b) => {
      b.onclick = async () => {
        try {
          const r = await api('/api/admin/users/' + b.dataset.toNormal + '/to-normal', { method: 'POST' });
          toast(r.message || '已转为普通用户', 'success');
          viewAdmin();
        } catch (e) { toast(e.message, 'error'); }
      };
    });
  }).catch(() => {});
}

/* ============================================================ 文件拖入考情复习计划 */
function bindPlanFileDrop() {
  const setOverlay = (show) => {
    const overlay = $('#plan-drop-overlay');
    if (overlay) overlay.classList.toggle('hidden', !show);
  };
  const inAIPanel = (target) => !!(target && target.closest && target.closest('#ai-panel'));
  const hasFiles = (ev) => {
    const types = ev.dataTransfer && ev.dataTransfer.types ? Array.from(ev.dataTransfer.types) : [];
    return types.includes('Files');
  };
  document.addEventListener('dragover', (ev) => {
    if (!$('#plan-drop-overlay')) return;
    if (inAIPanel(ev.target)) { setOverlay(false); return; }
    if (!hasFiles(ev)) return;
    const btn = $('#mat-upload');
    if (btn && btn.disabled) return;
    ev.preventDefault();
    if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
    setOverlay(true);
  });
  document.addEventListener('dragleave', (ev) => {
    if (!ev.relatedTarget) setOverlay(false);
  });
  document.addEventListener('drop', (ev) => {
    if (!$('#plan-drop-overlay')) return;
    if (inAIPanel(ev.target)) return;
    if (!hasFiles(ev)) return;
    ev.preventDefault();
    setOverlay(false);
    const btn = $('#mat-upload');
    if (btn && btn.disabled) { toast('正在分析，请等当前上传完成再拖入', 'error'); return; }
    const input = $('#mat-file');
    const form = $('#mat-form');
    if (!input || !form) { toast('当前页面不在考情复习计划，无法接收文件', 'error'); return; }
    const files = ev.dataTransfer && ev.dataTransfer.files ? Array.from(ev.dataTransfer.files) : [];
    if (!files.length) return;
    try {
      const dt = new DataTransfer();
      files.forEach((f) => dt.items.add(f));
      input.files = dt.files;
    } catch (e) {
      toast('浏览器不支持拖入文件，请点「选择文件」', 'error');
      return;
    }
    toast('已接收 ' + files.length + ' 个文件，开始分析…', 'success');
    if (form.requestSubmit) form.requestSubmit();
    else form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
  });
  document.addEventListener('dragend', () => setOverlay(false));
}

/* ============================================================ 启动 */
const VIEWS = {
  dashboard: viewDashboard,
  points: viewPoints,
  bank: viewBank,
  quiz: viewQuiz,
  plan: viewPlan,
  lectures: viewLectures,
  solve: viewSolve,
  key: viewKey,
  account: viewAccount,
  billing: viewBilling,
  admin: viewAdmin,
};

async function init() {
  bindAuth();
  initAIPanel();
  bindPlanFileDrop();
  const params = new URLSearchParams(location.search);
  const ref = params.get('ref');
  if (ref) {
    localStorage.setItem('gs_ref', ref);
    const el = $('#reg-ref');
    if (el) el.value = ref;
  } else {
    const saved = localStorage.getItem('gs_ref');
    if (saved && $('#reg-ref')) $('#reg-ref').value = saved;
  }
  if (state.token) {
    try {
      const r = await api('/api/auth/me');
      state.user = r.user;
      showApp();
      return;
    } catch (e) {
      logoutLocal();
      return;
    }
  }
  logoutLocal();
}

document.addEventListener('DOMContentLoaded', init);
