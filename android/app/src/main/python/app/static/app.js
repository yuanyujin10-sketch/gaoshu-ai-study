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

/* ============================================================ 多选下拉 */
function msOptionHtml(opt) {
  return '<label class="ms-option"><input type="checkbox" data-ms-value="' + esc(opt.value) + '">' +
    '<span>' + esc(opt.label) + '</span></label>';
}

function msHtml(id, placeholder, options = []) {
  return '<div class="ms" id="' + esc(id) + '" data-placeholder="' + esc(placeholder) + '">' +
    '<button type="button" class="ms-btn"><span class="ms-label">' + esc(placeholder) + '</span><span class="ms-caret">▾</span></button>' +
    '<div class="ms-menu">' +
      '<div class="ms-head"><button class="ms-clear" type="button">全部（不筛选）</button></div>' +
      options.map(msOptionHtml).join('') +
    '</div></div>';
}

function msValues(root) {
  return $$('.ms-option input[type=checkbox]:checked', root).map((x) => x.dataset.msValue || x.value);
}

function msSetValues(root, values) {
  const wanted = new Set((values || []).map(String));
  $$('.ms-option input[type=checkbox]', root).forEach((x) => {
    x.checked = wanted.has(x.dataset.msValue || x.value);
  });
  msUpdateLabel(root);
}

function msSetOptions(root, options, selected) {
  const menu = $('.ms-menu', root);
  if (!menu) return;
  $$('.ms-option', menu).forEach((x) => x.remove());
  menu.insertAdjacentHTML('beforeend', (options || []).map(msOptionHtml).join(''));
  msSetValues(root, selected || []);
}

function msUpdateLabel(root) {
  const vals = msValues(root);
  const picks = vals.map((v) => {
    const input = $('.ms-option input[data-ms-value="' + (window.CSS && CSS.escape ? CSS.escape(v) : v) + '"]', root);
    const label = input ? input.closest('.ms-option').querySelector('span') : null;
    return label ? label.textContent : v;
  });
  const placeholder = root.dataset.placeholder || '全部';
  const labelEl = $('.ms-label', root);
  if (labelEl) {
    labelEl.textContent = !vals.length ? placeholder : (vals.length === 1 ? picks[0] : '已选 ' + vals.length + ' 项');
  }
  const btn = $('.ms-btn', root);
  if (btn) btn.title = vals.length ? picks.join('、') : placeholder;
  root.classList.toggle('has-value', vals.length > 0);
}

function initMs(root, onChange) {
  if (!root || root.dataset.msInit === '1') return;
  root.dataset.msInit = '1';
  const btn = $('.ms-btn', root);
  const menu = $('.ms-menu', root);
  btn.onclick = (ev) => {
    ev.stopPropagation();
    const open = menu.classList.contains('open');
    $$('.ms-menu.open').forEach((m) => m.classList.remove('open'));
    $$('.ms.open').forEach((m) => m.classList.remove('open'));
    if (!open) {
      menu.classList.add('open');
      root.classList.add('open');
    }
  };
  menu.addEventListener('click', (ev) => ev.stopPropagation());
  root.addEventListener('change', (ev) => {
    if (ev.target.matches('.ms-option input[type=checkbox]')) {
      msUpdateLabel(root);
      if (onChange) onChange();
    }
  });
  const clear = $('.ms-clear', root);
  if (clear) clear.onclick = (ev) => {
    ev.stopPropagation();
    msSetValues(root, []);
    menu.classList.remove('open');
    root.classList.remove('open');
    if (onChange) onChange();
  };
  msUpdateLabel(root);
}

document.addEventListener('click', () => {
  $$('.ms-menu.open').forEach((m) => m.classList.remove('open'));
  $$('.ms.open').forEach((m) => m.classList.remove('open'));
});

const SOURCE_FILTER_OPTIONS = [
  { value: '教材例题', label: '教材例题' },
  { value: '课后习题', label: '课后习题' },
  { value: '自定义', label: '自定义题集' },
];

async function loadCustomSetParts() {
  const parts = [];
  try {
    const [src, folders] = await Promise.all([
      api('/api/custom-bank/sources'),
      api('/api/mistakes/folders'),
    ]);
    for (const s of src.items || []) {
      parts.push({
        value: 'c:' + s.id,
        label: '我的题集 · ' + String(s.filename || '') + '（' + Number(s.card_count || 0) + '）',
      });
    }
    for (const f of folders.items || []) {
      parts.push({
        value: 'm:' + f.id,
        label: '错题本 · ' + String(f.path || f.name || '') + '（' + Number(f.item_count || 0) + '）',
      });
    }
  } catch (e) { /* ignore */ }
  parts.push({ value: 'm:0', label: '错题本 · 未分类' });
  return parts;
}

function customScopeHtml(id) {
  return '<div id="' + esc(id) + '-wrap" class="custom-scope hidden">' +
    '<span class="muted small">自定义题集范围</span>' +
    msHtml(id, '全部自定义题集', []) +
    '<button class="btn small" id="' + esc(id) + '-all" type="button">全选</button>' +
  '</div>';
}

function customScopeParamsFromValues(sources, parts) {
  const params = new URLSearchParams();
  if (!(sources || []).includes('自定义')) return params;
  const customSources = (parts || []).filter((v) => String(v).startsWith('c:')).map((v) => String(v).slice(2));
  const mistakeFolders = (parts || []).filter((v) => String(v).startsWith('m:')).map((v) => String(v).slice(2));
  if (customSources.length) params.set('custom_source_ids', customSources.join(','));
  if (mistakeFolders.length) params.set('mistake_folder_ids', mistakeFolders.join(','));
  return params;
}

function customScopeParams(sourceMs, partMs) {
  return customScopeParamsFromValues(msValues(sourceMs), msValues(partMs));
}

function initCustomScope(sourceMs, partMs, parts, onChange, selected) {
  const wrap = partMs ? $('#' + partMs.id + '-wrap') : null;
  const allBtn = partMs ? $('#' + partMs.id + '-all') : null;
  if (partMs) {
    msSetOptions(partMs, parts || [], selected || []);
    initMs(partMs, () => onChange());
  }
  if (allBtn) {
    allBtn.onclick = () => {
      if (!partMs) return;
      msSetValues(partMs, (parts || []).map((p) => p.value));
      onChange();
    };
  }
  return () => {
    const on = msValues(sourceMs).includes('自定义');
    if (wrap) wrap.classList.toggle('hidden', !on);
  };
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
      if (!node.nodeValue || (node.nodeValue.indexOf('$') === -1 && node.nodeValue.indexOf('\\') === -1)) return NodeFilter.FILTER_REJECT;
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
    const re = /\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g;
    let last = 0;
    let m;
    let frag = null;
    while ((m = re.exec(text))) {
      let display, tex;
      if (m[1] !== undefined) { display = true; tex = m[1]; }
      else if (m[2] !== undefined) { display = false; tex = m[2]; }
      else if (m[3] !== undefined) { display = true; tex = m[3]; }
      else { display = false; tex = m[4]; }
      tex = tex.trim();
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

/* ============================================================ 全局语音输入（任何文本输入框 / 文本域 / 可编辑区） */
let voiceTarget = null;
let voiceListening = false;
let voiceBusy = false;
let voiceRecorder = null;
let voiceStream = null;
let voiceChunks = [];
const webviewNativeVoice = !!(window.chrome && window.chrome.webview);
const androidNativeVoice = !!(window.GaoshuNative && typeof window.GaoshuNative.postMessage === 'function');
const nativeVoice = webviewNativeVoice || androidNativeVoice;

function postNativeVoice(type) {
  if (webviewNativeVoice) {
    window.chrome.webview.postMessage({ type });
    return;
  }
  if (androidNativeVoice) {
    window.GaoshuNative.postMessage(JSON.stringify({ type }));
  }
}

function isVoiceTarget(el) {
  if (!el || !el.matches) return false;
  if (el.matches('textarea')) return true;
  if (el.matches('input[type=text], input[type=search], input[type=email], input[type=url], input[type=tel]')) return true;
  return !!el.isContentEditable;
}

function insertVoiceText(text) {
  if (!voiceTarget || !text) return;
  const el = voiceTarget;
  try {
    if (el.isContentEditable) {
      el.focus();
      if (!document.execCommand('insertText', false, text)) {
        const sel = window.getSelection();
        if (sel && sel.rangeCount) {
          const range = sel.getRangeAt(0);
          range.deleteContents();
          range.insertNode(document.createTextNode(text));
          range.collapse(false);
        }
      }
      el.dispatchEvent(new Event('input', { bubbles: true }));
      return;
    }
    const start = typeof el.selectionStart === 'number' ? el.selectionStart : el.value.length;
    const end = typeof el.selectionEnd === 'number' ? el.selectionEnd : start;
    const value = el.value || '';
    el.value = value.slice(0, start) + text + value.slice(end);
    el.selectionStart = el.selectionEnd = start + text.length;
    el.focus();
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  } catch (e) { /* 忽略单个输入框插入失败 */ }
}

function setVoiceButton(text, listening) {
  const btn = $('#voice-btn');
  if (!btn) return;
  btn.textContent = text;
  btn.classList.toggle('listening', !!listening);
}

async function blobToWav16k(blob) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) throw new Error('浏览器不支持音频处理');
  const ctx = new Ctx();
  let decoded;
  try {
    decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
  } finally {
    try { await ctx.close(); } catch (e) { /* 忽略 */ }
  }
  const rate = 16000;
  const frames = Math.max(1, Math.ceil(decoded.duration * rate));
  const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  let data;
  if (Offline) {
    const off = new Offline(1, frames, rate);
    const src = off.createBufferSource();
    src.buffer = decoded;
    src.connect(off.destination);
    src.start();
    const rendered = await off.startRendering();
    data = rendered.getChannelData(0);
  } else {
    data = decoded.getChannelData(0);
  }
  const buffer = new ArrayBuffer(44 + data.length * 2);
  const view = new DataView(buffer);
  const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + data.length * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, data.length * 2, true);
  for (let i = 0; i < data.length; i++) {
    const v = Math.max(-1, Math.min(1, data[i]));
    view.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

function startWebSpeechFallback() {
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Speech) {
    voiceBusy = false;
    setVoiceButton('🎤 语音输入', false);
    toast('本机没有可用的语音识别：请确认服务器已安装本地语音模型', 'error');
    return;
  }
  try {
    const rec = new Speech();
    rec.lang = 'zh-CN';
    rec.interimResults = false;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    window.__voiceRecognition = rec;
    rec.onstart = () => {
      voiceListening = true;
      voiceBusy = true;
      setVoiceButton('🔴 正在听…', true);
    };
    rec.onresult = (ev) => {
      const text = Array.from(ev.results || []).map((r) => (r[0] && r[0].transcript) || '').join('').trim();
      if (text) {
        insertVoiceText(text);
        toast('语音已填入', 'success');
      }
    };
    rec.onerror = (ev) => {
      if (ev && (ev.error === 'not-allowed' || ev.error === 'service-not-allowed')) {
        toast('没有麦克风权限：请在浏览器/系统中允许本页面使用麦克风', 'error');
      } else if (ev && ev.error === 'no-speech') {
        toast('没有听到声音，请再说一次', 'error');
      } else {
        toast('语音识别失败：请下载本地语音模型，或检查麦克风/网络', 'error');
      }
    };
    rec.onend = () => {
      voiceListening = false;
      voiceBusy = false;
      setVoiceButton('🎤 语音输入', false);
    };
    rec.start();
  } catch (e) {
    voiceBusy = false;
    toast('语音输入启动失败：' + (e.message || e), 'error');
  }
}

async function startVoiceRecording() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    startWebSpeechFallback();
    return;
  }
  voiceBusy = true;
  setVoiceButton('正在准备麦克风…', true);
  try {
    voiceStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    voiceChunks = [];
    voiceRecorder = new MediaRecorder(voiceStream);
    voiceRecorder.ondataavailable = (e) => { if (e.data && e.data.size) voiceChunks.push(e.data); };
    voiceRecorder.onstop = async () => {
      const stream = voiceStream;
      voiceStream = null;
      voiceRecorder = null;
      try { stream && stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* 忽略 */ }
      setVoiceButton('识别中…', true);
      try {
        const blob = new Blob(voiceChunks, { type: (voiceChunks[0] && voiceChunks[0].type) || 'audio/webm' });
        if (!blob.size) { setVoiceButton('🎤 语音输入', false); voiceBusy = false; toast('没有录到声音', 'error'); return; }
        const wav = await blobToWav16k(blob);
        const fd = new FormData();
        fd.append('audio', wav, 'voice.wav');
        const r = await api('/api/voice/transcribe', { method: 'POST', body: fd });
        const text = (r.text || '').trim();
        if (text) {
          insertVoiceText(text);
          toast('语音已填入', 'success');
          voiceBusy = false;
          setVoiceButton('🎤 语音输入', false);
        } else {
          voiceBusy = false;
          setVoiceButton('🎤 语音输入', false);
          toast('没有识别出文字，请靠近麦克风再说一次', 'error');
        }
      } catch (e) {
        voiceBusy = false;
        if (e && (e.code === 'voice_unavailable' || e.network)) {
          startWebSpeechFallback();
        } else {
          setVoiceButton('🎤 语音输入', false);
          toast('语音识别失败：' + (e.message || e), 'error');
        }
      }
    };
    voiceRecorder.start();
    setVoiceButton('🔴 录音中，点此结束', true);
  } catch (e) {
    voiceBusy = false;
    setVoiceButton('🎤 语音输入', false);
    if (e && (e.name === 'NotAllowedError' || e.name === 'SecurityError')) {
      toast('没有麦克风权限：请在浏览器/系统中允许本页面使用麦克风', 'error');
    } else if (e && e.name === 'NotFoundError') {
      toast('没有找到麦克风设备', 'error');
    } else {
      toast('无法启动录音：' + (e.message || e), 'error');
    }
  }
}

function initVoiceInput() {
  const btn = $('#voice-btn');
  if (!btn) return;
  document.addEventListener('focusin', (ev) => {
    if (isVoiceTarget(ev.target)) voiceTarget = ev.target;
  });
  const handleNativeVoiceEvent = (ev) => {
    let data = ev && ev.data;
    if (typeof data === 'string') {
      try { data = JSON.parse(data); } catch (e) { return; }
    }
    if (!data || !data.type) return;
    if (data.type === 'voice-state') {
      if (data.state === 'listening') {
        voiceListening = true;
        voiceBusy = true;
        setVoiceButton('🔴 正在听…', true);
      } else {
        voiceListening = false;
        voiceBusy = false;
        setVoiceButton('🎤 语音输入', false);
      }
    } else if (data.type === 'voice-result') {
      voiceListening = false;
      voiceBusy = false;
      setVoiceButton('🎤 语音输入', false);
      const text = (data.text || '').trim();
      if (text) {
        insertVoiceText(text);
        toast('语音已填入', 'success');
      } else {
        toast('没有识别出文字，请靠近麦克风再说一次', 'error');
      }
    } else if (data.type === 'voice-error') {
      voiceListening = false;
      voiceBusy = false;
      setVoiceButton('🎤 语音输入', false);
      toast('语音识别失败：' + (data.message || '请检查麦克风'), 'error');
    }
  };
  if (webviewNativeVoice && !window.__nativeVoiceBound) {
    window.__nativeVoiceBound = true;
    window.chrome.webview.addEventListener('message', handleNativeVoiceEvent);
  }
  if (androidNativeVoice) {
    window.__gaoshuNativeDispatch = (raw) => {
      try { handleNativeVoiceEvent({ data: raw }); } catch (e) { /* 忽略单个事件失败 */ }
    };
  }
  btn.onclick = () => {
    if (nativeVoice) {
      if (voiceListening || voiceBusy) {
        try { postNativeVoice('voice-stop'); } catch (e) { /* 忽略 */ }
        voiceListening = false;
        voiceBusy = false;
        setVoiceButton('🎤 语音输入', false);
        return;
      }
      if (!voiceTarget) { toast('先点一下要填写的输入框，再点语音输入', 'error'); return; }
      voiceBusy = true;
      setVoiceButton('正在准备麦克风…', true);
      try { postNativeVoice('voice-start'); }
      catch (e) { voiceBusy = false; setVoiceButton('🎤 语音输入', false); toast('语音启动失败，请检查麦克风权限', 'error'); }
      return;
    }
    if (voiceRecorder && voiceRecorder.state === 'recording') {
      try { voiceRecorder.stop(); } catch (e) { /* 忽略 */ }
      return;
    }
    if (voiceListening) {
      try { window.__voiceRecognition && window.__voiceRecognition.stop(); } catch (e) { /* 忽略 */ }
      return;
    }
    if (voiceBusy) return;
    if (!voiceTarget) { toast('先点一下要填写的输入框，再点语音输入', 'error'); return; }
    startVoiceRecording();
  };
}

/* ============================================================ 状态与接口 */
const state = {
  token: localStorage.getItem('gs_token') || '',
  user: null,
  taxonomy: null,
  view: 'dashboard',
  selectedSections: [],
  planFocus: '',
  materialFiles: [],
  customFiles: [],
  pendingPoint: null,
  pendingLecture: null,
  pointIndex: [],
  currentPoint: null,
  bankFilter: null,
  currentLecture: null,
  lectureDetail: null,
  ai: { messages: [], quote: '', image: '', context: '', sending: false, mode: 'teacher', saved: {}, sessionId: '' },
  cs: { messages: [], sending: false, sessionId: '' },
  quiz: null,
  account: null,
  providers: null,
  platformMode: false,
  platformRegTimer: null,
};

function defaultQuizState() {
  return {
    filter: { sections: [], sources: [], customParts: [], tags: [], scope: 'plan' },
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

const EMBED = new URLSearchParams(location.search).get('embed') === '1';
const APP_VERSION = '0.13.2';

function newAISessionId() {
  try {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  } catch (e) { /* fall through */ }
  return 's-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
}

function ensureSession(holder) {
  if (!holder.sessionId) holder.sessionId = newAISessionId();
  return holder.sessionId;
}

function logActivity(kind, action, detail, page) {
  if (!state.token) return;
  api('/api/activity/event', {
    method: 'POST',
    body: { kind: kind || 'action', action: action || '', detail: String(detail || '').slice(0, 1000), page: page || state.view || '' },
  }).catch(() => {});
}

async function loadAIHistories() {
  try {
    const [t, s] = await Promise.all([
      api('/api/activity/ai/latest?mode=teacher'),
      api('/api/activity/ai/latest?mode=support'),
    ]);
    state.ai.messages = (t.messages || []).map((m) => ({ role: m.role, content: m.content }));
    state.ai.sessionId = t.session_id || '';
    state.cs.messages = (s.messages || []).map((m) => ({ role: m.role, content: m.content }));
    state.cs.sessionId = s.session_id || '';
    if (!state.ai.sessionId) state.ai.sessionId = newAISessionId();
    if (!state.cs.sessionId) state.cs.sessionId = newAISessionId();
    renderAIPanel();
    renderCSPanel();
  } catch (e) { /* 历史加载失败不影响聊天 */ }
}

async function openAIHistory(mode) {
  const root = $('#modal-root');
  if (!root) return;
  mode = mode === 'support' ? 'support' : 'teacher';
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>' + (mode === 'support' ? 'AI 客服历史' : 'AI 老师历史') + '</h3>' +
      '<p class="muted small">历史对话保存在服务器；点一条会加载到对应面板。</p>' +
      '<div id="ai-history-list"><div class="empty"><span class="spinner"></span>加载中…</div></div>' +
      '<div class="row"><button class="btn" id="ai-history-close" type="button">关闭</button></div>' +
    '</div></div>';
  const list = $('#ai-history-list');
  $('#ai-history-close').onclick = () => { root.innerHTML = ''; };
  try {
    const r = await api('/api/activity/ai/sessions?mode=' + mode + '&limit=30');
    const items = r.items || [];
    list.innerHTML = items.length
      ? items.map((s) => '<button class="btn" type="button" data-ai-session="' + esc(s.session_id) + '" ' +
          'style="display:block;width:100%;text-align:left;margin-bottom:8px;white-space:normal">' +
          '<strong>' + esc(String(s.last_at || '').slice(0, 16).replace('T', ' ')) + '</strong>' +
          ' <span class="muted small">· ' + esc(s.message_count) + ' 条</span>' +
          '<div class="muted small">' + esc(s.preview || '（无预览）') + '</div></button>').join('')
      : '<div class="empty">还没有保存的对话</div>';
    $$('#ai-history-list [data-ai-session]').forEach((b) => {
      b.onclick = async () => {
        try {
          const h = await api('/api/activity/ai/history?mode=' + mode + '&session_id=' + encodeURIComponent(b.dataset.aiSession));
          const msgs = (h.items || []).map((m) => ({ role: m.role, content: m.content }));
          if (mode === 'support') { state.cs.messages = msgs; state.cs.sessionId = b.dataset.aiSession; }
          else { state.ai.messages = msgs; state.ai.sessionId = b.dataset.aiSession; }
          root.innerHTML = '';
          if (mode === 'support') { toggleCSPanel(true); renderCSPanel(); }
          else { toggleAIPanel(true); renderAIPanel(); }
        } catch (e) { toast(e.message, 'error'); }
      };
    });
  } catch (e) {
    list.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

function selectedSectionsKey() {
  // v2：右侧勾选语义改为“用户确认会考”，旧的自动勾选缓存不再继承
  return 'gs_plan_sections_v2' + (state.user && state.user.id ? '_' + state.user.id : '');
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

function planFocusKey() {
  return 'gs_plan_focus_v1' + (state.user && state.user.id ? '_' + state.user.id : '');
}

function loadPlanFocus() {
  try {
    state.planFocus = localStorage.getItem(planFocusKey()) || '';
  } catch (e) { state.planFocus = ''; }
}

function savePlanFocus(value) {
  state.planFocus = String(value || '');
  try { localStorage.setItem(planFocusKey(), state.planFocus); } catch (e) { /* 忽略 */ }
}

function sameSectionIds(a, b) {
  const x = (a || []).slice().sort().join('|');
  const y = (b || []).slice().sort().join('|');
  return x === y;
}

function userHasAccess() {
  return !!state.user;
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
    if (err.code === 'access_gate' && state.token) {
      setTimeout(() => { maybeShowAccessGate(); }, 0);
    }
    throw err;
  }
  return data;
}

/* ============================================================ 登录 / 注册 */
function setSession(token, user) {
  clearAuthForms();
  state.token = token;
  state.user = user;
  state.onboardingShown = false;
  state.onboardingSkipped = false;
  state.quiz = defaultQuizState();
  state.cs = { messages: [], sending: false, sessionId: '' };
  state.ai.messages = [];
  state.ai.sessionId = '';
  // 平台模式下，本地会话票据只放在内存；服务端 token 在 Windows DPAPI 中。
  if (state.platformMode) localStorage.removeItem('gs_token');
  else localStorage.setItem('gs_token', token);
  showApp();
}

function logoutLocal() {
  clearAuthForms();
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
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.add('hidden');
  const csPanel = $('#cs-panel');
  if (csPanel) csPanel.classList.add('hidden');
  document.body.classList.remove('cs-open');
  if (state.cs) { state.cs.messages = []; state.cs.sessionId = ''; }
  if (state.ai) { state.ai.messages = []; state.ai.sessionId = ''; }
  const aiSel = $('#ai-select-btn');
  if (aiSel) aiSel.classList.add('hidden');
  stopPlatformRegistrationPolling();
  $('#app-view').classList.add('hidden');
  if (state.platformMode) {
    showPlatformAuth('', false);
    return;
  }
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
  loadPlanFocus();
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.add('hidden');
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.remove('hidden');
  buildSidebar();
  updateChip();
  $('#main').innerHTML = '<div class="card"><div class="empty"><span class="spinner"></span>正在检查使用权限…</div></div>';
  setTimeout(startupFlow, 500);
}

async function startupFlow() {
  if (!state.token) return;
  // Android uses the persistent key hint in the app shell; it does not show
  // the desktop-style API-key onboarding modal after registration.
  await continueAfterOnboarding();
}

async function continueAfterOnboarding() {
  if (!state.token) return;
  if (await maybeShowAccessGate()) return;
  showNormalApp();
}

function openEmbeddedView() {
  const params = new URLSearchParams(location.search);
  const view = params.get('view') || 'dashboard';
  const sid = params.get('section_id') || '';
  const sections = (params.get('sections') || '').split(',').filter(Boolean);
  if (sid && !sections.includes(sid)) sections.unshift(sid);
  const lectureId = params.get('lecture_id') || '';
  if (view === 'bank') {
    state.bankFilter = { chapters: [], sections };
    showView('bank');
  } else if (view === 'quiz') {
    state.quiz.filter.sections = sections;
    state.quiz.filter.scope = sections.length ? 'custom' : 'all';
    showView('quiz');
  } else if (view === 'points') {
    state.pendingPoint = sid;
    showView('points');
  } else if (view === 'lectures') {
    state.pendingLecture = lectureId;
    state.currentLecture = null;
    state.lectureDetail = null;
    showView('lectures');
  } else if (view === 'mock') {
    state.selectedSections = sections;
    showView('mock');
  } else if (view === 'analysis') {
    showView('analysis');
  } else if (view === 'plan') {
    showView('plan');
  } else {
    showView('dashboard');
  }
}

function showNormalApp() {
  document.body.classList.toggle('embed-mode', EMBED);
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.remove('hidden');
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.remove('hidden');
  if (EMBED) { openEmbeddedView(); loadAIHistories(); return; }
  showView('dashboard');
  loadAIHistories();
  refreshKeyHint();
  setTimeout(checkClientMessages, 1200);
}

async function refreshKeyHint() {
  const hint = $('#key-hint');
  if (!hint) return;
  if (!state.token) {
    hint.classList.add('hidden');
    return;
  }
  const go = $('#key-hint-go');
  if (go) go.onclick = () => showView('key');
  try {
    const acc = await api('/api/account');
    const hasKey = !!(acc && acc.api_key && acc.api_key.has_key);
    hint.classList.toggle('hidden', hasKey);
  } catch (e) {
    hint.classList.add('hidden');
  }
}

function newerVersion(a, b) {
  const pa = String(a || '').split(/[^0-9]+/).filter(Boolean).map(Number);
  const pb = String(b || '').split(/[^0-9]+/).filter(Boolean).map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const x = pa[i] || 0;
    const y = pb[i] || 0;
    if (x !== y) return x > y;
  }
  return false;
}

async function checkClientMessages() {
  if (!state.token || !state.user) return;
  let r;
  try { r = await api('/api/client/update'); } catch (e) { return; }
  if (!r || !r.ok) return;
  const a = r.announcement || {};
  const u = r.update || {};
  const annVisible = !!(a.active && a.id && localStorage.getItem('gs_announcement_seen') !== String(a.id));
  const updateVisible = !!(u.version && newerVersion(u.version, APP_VERSION) && localStorage.getItem('gs_update_seen') !== String(u.version));
  if (!annVisible && !updateVisible) return;
  const root = $('#modal-root');
  if (!root || root.querySelector('.notice-modal')) return;
  const safeUrl = /^https?:\/\//.test(u.download_url || '') ? u.download_url : '';
  let html = '<div class="modal-mask"><div class="modal wide notice-modal">';
  if (annVisible) {
    html += '<h3>' + esc(a.title || '公告') + '</h3>' +
      '<p class="notice-body">' + esc(a.body || '').replace(/\n/g, '<br>') + '</p>';
  }
  if (updateVisible) {
    html += '<div class="notice" style="margin:10px 0"><strong>发现新版本 ' + esc(u.version) + '</strong>' +
      (u.notes ? '<br>' + esc(u.notes).replace(/\n/g, '<br>') : '') + '</div>';
  }
  html += '<div class="chips">';
  if (updateVisible && safeUrl) {
    html += '<a class="btn primary" href="' + esc(safeUrl) + '" target="_blank" rel="noopener">下载新版本</a>';
  }
  html += '<button class="btn" type="button" id="notice-close">知道了</button></div>' +
    '<p class="muted small" style="margin-top:8px">下载并运行安装器即可更新，用户数据仍保存在本机。</p></div></div>';
  root.innerHTML = html;
  $('#notice-close').onclick = () => {
    if (annVisible) localStorage.setItem('gs_announcement_seen', String(a.id));
    if (updateVisible) localStorage.setItem('gs_update_seen', String(u.version));
    root.innerHTML = '';
  };
}

/* 首次进入（没有 API Key）时：只让用户粘贴一个 DeepSeek API Key，自动配好文字+视觉两个模型 */
async function maybeOnboardApiKey() {
  if (EMBED) return false;
  if (!state.token || !userHasAccess() || state.onboardingShown || state.onboardingSkipped) return false;
  state.onboardingShown = true;
  try {
    const acc = await api('/api/account');
    if (acc.api_key && acc.api_key.has_key) return false;
  } catch (e) { return false; }
  openApiKeyOnboarding();
  return true;
}

function openApiKeyOnboarding() {
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>先花 10 秒配好 API Key</h3>' +
      '<p class="muted small">粘贴你的 DeepSeek API Key 即可。同一个 Key 同时用于文字对话和拍照搜题（模型 deepseek-flash，支持读图）；暂时不想用 AI 也可以先跳过。</p>' +
      '<div class="notice" style="margin:10px 0;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><span>没有 Key、不知道怎么注册？</span><button class="btn primary small" id="onboarding-guide" type="button">查看注册/获取图解</button></div>' +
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
  $('#onboarding-guide').onclick = () => openDeepSeekKeyGuide(true);
  $('#onboarding-skip').onclick = () => {
    state.onboardingSkipped = true;
    root.innerHTML = '';
    continueAfterOnboarding();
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
      toast('API Key 已保存', 'success');
      continueAfterOnboarding();
    } catch (e) {
      msg('<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>');
      btn.disabled = false;
      btn.textContent = '保存并开始';
    }
  };
  setTimeout(() => { const inp = $('#onboarding-key'); if (inp) inp.focus(); }, 100);
}

function openDeepSeekKeyGuide(fromOnboarding) {
  const root = $('#modal-root');
  if (!root) return;
  const step = (n, title, img, text) =>
    '<div class="guide-step">' +
      '<h4>' + n + '. ' + title + '</h4>' +
      '<img src="/static/guide/' + img + '" alt="' + esc(title) + '" loading="lazy">' +
      '<p>' + text + '</p>' +
    '</div>';
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide guide-modal">' +
      '<h3>怎么注册 / 获取 DeepSeek API Key</h3>' +
      '<p class="muted small">按下面 4 步操作即可。截图不含任何真实手机号、邮箱或密钥；登录后的 API Keys 页面为界面示意图，不是你的账号。</p>' +
      '<div class="guide-privacy">请只在 DeepSeek 官方开放平台操作，不要把 API Key 发给别人，也不要把完整 Key 截图发出去。</div>' +
      '<div class="guide-links">' +
        '<a class="btn primary small" href="https://platform.deepseek.com/sign_up" target="_blank" rel="noopener">打开 DeepSeek 注册</a>' +
        '<a class="btn small" href="https://platform.deepseek.com/api_keys" target="_blank" rel="noopener">打开 API Keys 页面</a>' +
      '</div>' +
      step(1, '打开官方平台，注册 / 登录', 'step1-deepseek-signup.png', '进入 <strong>platform.deepseek.com</strong>，按页面提示用手机号注册或登录。') +
      step(2, '进入 API keys，点“创建 API key”', 'step2-api-keys.png', '登录后点击左侧「API keys」，再点右上角「创建 API key」。') +
      step(3, '给 Key 起个名字，确认创建', 'step3-create-key.png', '名称可以随便填，例如“高数学习”，然后点「创建」。') +
      step(4, '立即复制 Key，回软件粘贴', 'step4-copy-key.png', '创建成功后马上点「复制」。Key 通常只完整显示这一次；回到软件，把 Key 粘贴到输入框并保存。') +
      '<div class="guide-privacy">真实页面上会出现和你账号相关的信息；请只在自己的 DeepSeek 账号里操作。软件不会登录 DeepSeek，也不会替你注册账号。</div>' +
      '<div class="chips">' +
        '<button class="btn primary" type="button" id="guide-return">' + (fromOnboarding ? '返回填写 Key' : '关闭') + '</button>' +
      '</div>' +
    '</div></div>';
  $('#guide-return').onclick = () => {
    if (fromOnboarding) openApiKeyOnboarding();
    else root.innerHTML = '';
  };
}

async function maybeShowAccessGate() {
  if (!state.token) return false;
  let g;
  try { g = await api('/api/access/status'); } catch (e) {
    if (state.platformMode) {
      logoutLocal();
      showPlatformAuth(e.message || '账号服务暂时不可用，请稍后重试', true);
      return true;
    }
    return false;
  }
  if (g.gate_required && !g.gate_done) {
    showAccessGate(g);
    return true;
  }
  return false;
}

function gateShareUrl(g) {
  const raw = g.share_link || '';
  try { return new URL(raw, location.origin).href; } catch (e) { return raw; }
}

function showAccessGate(g) {
  const root = $('#modal-root');
  if (!root) return;
  const link = gateShareUrl(g);
  const localOnly = (() => {
    try {
      const host = new URL(link).hostname;
      return host === '127.0.0.1' || host === 'localhost' || host === '::1';
    } catch (e) { return false; }
  })();
  const shareDone = !!g.share_done;
  const surveyDone = !!g.survey_done;
  const required = Number(g.share_required || 3);
  const questions = g.survey_questions || [];
  const surveyHtml = surveyDone
    ? '<div class="notice green">✅ 问卷已完成</div>'
    : questions.map((q) => q.type === 'choice'
      ? '<div class="gate-q"><label>' + esc(q.label) + '</label><select data-survey="' + esc(q.id) + '"><option value="">请选择</option>' +
        (q.options || []).map((o) => '<option value="' + esc(o) + '">' + esc(o) + '</option>').join('') + '</select></div>'
      : '<div class="gate-q"><label>' + esc(q.label) + '</label><input data-survey="' + esc(q.id) + '" placeholder="' + esc(q.placeholder || '') + '"></div>'
    ).join('') + '<div class="chips"><button class="btn small primary" id="gate-survey-submit" type="button">提交问卷</button></div>';
  root.innerHTML =
    '<div class="modal-mask gate-mask"><div class="modal wide gate-modal">' +
      '<h3>' + (shareDone ? '还差一份使用前问卷' : '先完成两个使用前步骤') + '</h3>' +
      '<p class="muted small">' + (shareDone
        ? '注册分享门槛已经完成，不需要再次转发。只需填写一份很简单的问卷，提交后即可进入软件。有使用问题，可以点右下角「💬 AI 客服」。'
        : '这个软件目前免费开放。注册和 API Key 都可以先配好，但进入软件前需要：① 把专属链接转发给 ' +
          required + ' 位同学并让他们打开；② 填写一份很简单的问卷。完成后即可使用。有使用问题，可以点右下角「💬 AI 客服」。') + '</p>' +
      (shareDone ? '<div class="notice green">注册分享门槛已完成。</div>' : '') +
      '<div class="gate-grid">' +
        '<div class="gate-card' + (shareDone ? ' hidden' : '') + '">' +
          '<h4>① 转发专属链接</h4>' +
          '<p class="muted small">每有一位新朋友打开你的链接，计 1 人。' +
            (g.share_url_configured ? '链接会打开管理员设置的小红书/视频/介绍页。' : '链接会打开软件介绍页。') + '</p>' +
          '<div class="gate-progress"><strong>' + Number(g.share_visits || 0) + ' / ' + required + '</strong> 位已打开' +
            (shareDone ? ' <span class="tag green">已完成</span>' : '') + '</div>' +
          (localOnly ? '<div class="notice">当前是本地预览地址（127.0.0.1），只能在自己电脑打开，发给别人会打不开。管理员需要在「管理后台 → 分享设置 → 公网地址」配置公网域名；也可以先看 <a href="/share-form-preview" target="_blank" rel="noopener">公开问卷格式预览</a>。</div>' : '') +
          '<input id="gate-share-link" readonly value="' + esc(link) + '">' +
          '<div class="chips">' +
            '<button class="btn small primary" id="gate-copy-link" type="button">复制分享链接</button>' +
            '<button class="btn small" id="gate-copy-text" type="button">复制转发文案</button>' +
            '<button class="btn small ghost" id="gate-refresh" type="button">刷新进度</button>' +
          '</div>' +
          '<div id="gate-share-msg" class="muted small"></div>' +
        '</div>' +
        '<div class="gate-card">' +
          '<h4>② 填写简单问卷</h4>' +
          surveyHtml +
        '</div>' +
      '</div>' +
      '<div class="row">' +
        '<button class="btn" id="gate-logout" type="button">退出登录</button>' +
        '<button class="btn" id="gate-key" type="button">配置 API Key</button>' +
        '<button class="btn primary" id="gate-enter" type="button"' + (shareDone && surveyDone ? '' : ' disabled') + '>完成并进入</button>' +
      '</div>' +
      '<div id="gate-msg" class="muted small"></div>' +
    '</div></div>';

  const gateMsg = (text) => { const el = $('#gate-msg'); if (el) el.textContent = text || ''; };
  const refresh = async () => {
    try {
      const ng = await api('/api/access/status');
      showAccessGate(ng);
      return ng;
    } catch (e) { gateMsg(e.message || '刷新失败'); return null; }
  };
  const copyLink = () => copyText(link);
  const copyInvite = () => copyText('我在用「高数 AI 学习包」备考高数，题库、速成课、复习计划和模拟卷都能用；点这个链接看看：' + link);
  $('#gate-copy-link').onclick = copyLink;
  $('#gate-copy-text').onclick = copyInvite;
  $('#gate-refresh').onclick = async () => {
    const ng = await refresh();
    if (ng && ng.gate_done) toast('分享和问卷都完成了，可以进入软件', 'success');
  };
  $('#gate-logout').onclick = () => { root.innerHTML = ''; logoutLocal(); };
  $('#gate-key').onclick = () => openApiKeyOnboarding();
  const surveyBtn = $('#gate-survey-submit');
  if (surveyBtn) {
    surveyBtn.onclick = async () => {
      const answers = {};
      for (const q of questions) {
        const el = $('[data-survey="' + q.id + '"]', root);
        answers[q.id] = el ? el.value.trim() : '';
      }
      const missing = questions.find((q) => q.required && !answers[q.id]);
      if (missing) { gateMsg('请先回答：' + missing.label); return; }
      surveyBtn.disabled = true;
      try {
        const ng = await api('/api/access/survey', { method: 'POST', body: { answers } });
        toast('问卷已提交', 'success');
        showAccessGate(ng);
      } catch (e) { gateMsg(e.message || '提交失败'); surveyBtn.disabled = false; }
    };
  }
  $('#gate-enter').onclick = async () => {
    if (!(shareDone && surveyDone)) { gateMsg('还差分享或问卷，请先完成。'); return; }
    try {
      const ng = await api('/api/access/status');
      if (!ng.gate_done) { showAccessGate(ng); toast('还差一点，继续完成上面的步骤', 'error'); return; }
      root.innerHTML = '';
      showNormalApp();
    } catch (e) { gateMsg(e.message || '进入失败'); }
  };
}

function updateChip() {
  const u = state.user;
  let suffix = '';
  if (u && u.is_admin) suffix = ' · 管理员';
  else if (u) suffix = ' · 免费';
  $('#user-chip').textContent = u ? (u.username + suffix) : '';
}

function stopPlatformRegistrationPolling() {
  if (state.platformRegTimer) {
    clearTimeout(state.platformRegTimer);
    state.platformRegTimer = null;
  }
}

function clearAuthForms() {
  [
    'login-username', 'login-password',
    'reg-username', 'reg-password', 'reg-email', 'reg-question', 'reg-answer', 'reg-ref',
    'forgot-username', 'forgot-answer', 'forgot-newpass',
    'platform-share-link', 'platform-share-progress', 'platform-share-msg',
  ].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (id === 'platform-share-progress' || id === 'platform-share-msg') el.textContent = '';
    else el.value = '';
  });
  const question = document.getElementById('forgot-question');
  if (question) question.textContent = '';
  const step2 = document.getElementById('forgot-step2');
  if (step2) step2.classList.add('hidden');
}

function showPlatformAuth(message, unavailable) {
  const auth = $('#auth-view');
  const tabs = document.querySelector('.auth-tabs');
  const banner = $('#platform-auth-banner');
  const panel = $('#platform-reg-panel');
  const login = $('#login-form');
  const reg = $('#register-form');
  const forgot = $('#forgot-form');
  stopPlatformRegistrationPolling();
  clearAuthForms();
  if (!auth) return;
  $('#app-view').classList.add('hidden');
  auth.classList.remove('hidden');
  if (panel) panel.classList.add('hidden');
  if (reg) reg.classList.add('hidden');
  if (forgot) forgot.classList.add('hidden');
  const forgotLink = $('#link-forgot');
  if (forgotLink) forgotLink.classList.remove('hidden');
  if (tabs) tabs.classList.remove('hidden');
  if (tabs) $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'login'));
  if (login) login.classList.remove('hidden');
  if (unavailable) {
    if (banner) {
      banner.classList.remove('hidden');
      banner.className = 'notice red';
      banner.innerHTML = '<strong>账号服务暂时不可用</strong><br>' + esc(message || '请稍后重试') +
        '<div class="chips" style="margin-top:8px"><button class="btn small primary" id="platform-retry" type="button">重试</button></div>';
      const retry = $('#platform-retry');
      if (retry) retry.onclick = () => platformHandshake();
    }
    return;
  }
  if (banner) {
    if (message) {
      banner.classList.remove('hidden');
      banner.className = 'notice';
      banner.textContent = message;
    } else {
      banner.classList.add('hidden');
      banner.textContent = '';
    }
  }
}

async function platformHandshake() {
  state.platformMode = true;
  try {
    const s = await api('/api/platform/session');
    if (!s.server_available) {
      logoutLocal();
      showPlatformAuth(s.message || '账号服务暂时不可用，请稍后重试', true);
      return false;
    }
    if (s.authenticated && s.token && s.user) {
      setSession(s.token, s.user);
      return true;
    }
    logoutLocal();
    showPlatformAuth(s.message || '', false);
  } catch (e) {
    logoutLocal();
    showPlatformAuth('账号服务暂时不可用，请稍后重试', true);
  }
  return false;
}

function platformShowRegisterForm() {
  stopPlatformRegistrationPolling();
  const panel = $('#platform-reg-panel');
  const reg = $('#register-form');
  const login = $('#login-form');
  const forgot = $('#forgot-form');
  if (panel) panel.classList.add('hidden');
  if (login) login.classList.add('hidden');
  if (forgot) forgot.classList.add('hidden');
  if (reg) reg.classList.remove('hidden');
  const ref = $('#reg-ref');
  if (ref && ref.closest('label')) ref.closest('label').classList.add('hidden');
  const submit = $('#register-form button[type=submit], #register-form #platform-register-submit');
  if (submit) {
    submit.type = 'button';
    submit.id = 'platform-register-submit';
  }
  $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'register'));
}

function recoveryValidationError() {
  const email = ($('#reg-email').value || '').trim();
  const question = ($('#reg-question').value || '').trim();
  const answer = ($('#reg-answer').value || '').trim();
  if (!!question !== !!answer) return '密保问题和密保答案需要同时填写';
  if (question && answer.length < 2) return '密保答案至少 2 个字符';
  if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return 'QQ 邮箱格式不正确';
  if (!(question && answer) && !email) return '密保问题和 QQ 邮箱至少填写一项，用于找回密码';
  return '';
}

async function platformRegisterSubmit(ev) {
  try {
    if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
    const invalid = recoveryValidationError();
    if (invalid) { toast(invalid, 'error'); return; }
    const payload = {
      username: $('#reg-username').value.trim(),
      password: $('#reg-password').value,
      email: $('#reg-email').value.trim() || null,
      recovery_question: $('#reg-question').value.trim() || null,
      recovery_answer: $('#reg-answer').value.trim() || null,
      device_id: getDeviceId(),
      device_name: getDeviceName(),
    };
    const r = await api('/api/platform/register', { method: 'POST', body: payload });
    stopPlatformRegistrationPolling();
    $('#platform-reg-panel').classList.add('hidden');
    setSession(r.token, r.user);
    toast('注册成功，已自动登录', 'success');
  } catch (e) {
    toast(e.message || '注册失败', 'error');
  }
}

function platformRenderRegistration(r) {
  const link = r.share_link || '';
  const linkEl = $('#platform-share-link');
  if (linkEl) linkEl.value = link;
  const visits = Number(r.share_visits || 0);
  const required = Number(r.share_required || 3);
  const progress = $('#platform-share-progress');
  if (progress) {
    progress.innerHTML = '<strong>' + visits + ' / ' + required + '</strong> 位独立访客已打开' +
      (r.share_done ? ' <span class="tag green">已达到</span>' : '') +
      (r.expires_at ? '<br><span class="muted small">凭证有效期至 ' + esc(String(r.expires_at).slice(0, 19).replace('T', ' ')) + '</span>' : '');
  }
  if (r.share_done) {
    platformShowRegisterForm();
  }
}

async function platformStartRegistration() {
  stopPlatformRegistrationPolling();
  clearAuthForms();
  state.platformMode = true;
  const panel = $('#platform-reg-panel');
  const reg = $('#register-form');
  if (panel) panel.classList.remove('hidden');
  if (reg) reg.classList.add('hidden');
  const msg = $('#platform-share-msg');
  if (msg) msg.textContent = '正在生成专属分享链接…';
  try {
    const r = await api('/api/platform/registration/start', { method: 'POST', body: {} });
    platformRenderRegistration(r);
    if (!r.share_done) {
      if (msg) msg.textContent = '需要 3 位不同访客在浏览器里真实打开链接；打开后会自动更新进度。';
      state.platformRegTimer = setTimeout(platformPollRegistration, 3000);
    }
  } catch (e) {
    if (msg) msg.textContent = e.message || '无法生成注册分享链接';
  }
}

async function platformPollRegistration() {
  if (!state.platformMode) return;
  if (!$('#platform-reg-panel') || $('#platform-reg-panel').classList.contains('hidden')) return;
  try {
    const r = await api('/api/platform/registration/status');
    platformRenderRegistration(r);
    if (r.share_done) return;
  } catch (e) {
    const msg = $('#platform-share-msg');
    if (e.status === 410) {
      if (msg) msg.textContent = '注册分享凭证已过期，点「重新开始」生成新链接。';
      return;
    }
    if (msg) msg.textContent = e.message || '查询进度失败';
  }
  if (state.platformMode && $('#platform-reg-panel') && !$('#platform-reg-panel').classList.contains('hidden')) {
    state.platformRegTimer = setTimeout(platformPollRegistration, 3000);
  }
}

function bindAuth() {
  $$('.auth-tabs .tab').forEach((tab) => {
    tab.onclick = () => {
      const name = tab.dataset.tab;
      $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t === tab));
      $('#forgot-form').classList.add('hidden');
      if (state.platformMode && name === 'register') {
        stopPlatformRegistrationPolling();
        $('#login-form').classList.add('hidden');
        $('#register-form').classList.add('hidden');
        // Android 本地版不再用“先分享才能注册”；账号会在联网时同步到官网。
        if (window.GaoshuNative) {
          $('#platform-reg-panel').classList.add('hidden');
          platformShowRegisterForm();
          return;
        }
        $('#platform-reg-panel').classList.remove('hidden');
        platformStartRegistration();
        return;
      }
      stopPlatformRegistrationPolling();
      $('#platform-reg-panel').classList.add('hidden');
      $('#login-form').classList.toggle('hidden', name !== 'login');
      $('#register-form').classList.toggle('hidden', name !== 'register');
    };
  });

  $('#login-form').onsubmit = async (ev) => {
    ev.preventDefault();
    const username = $('#login-username').value.trim();
    const password = $('#login-password').value;
    if (!username || !password) return;
    const loginPath = state.platformMode ? '/api/platform/login' : '/api/auth/login';
    const send = async (force) => api(loginPath, {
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
    if (state.platformMode) return platformRegisterSubmit(ev);
    const invalid = recoveryValidationError();
    if (invalid) { toast(invalid, 'error'); return; }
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
      const registerPath = state.platformMode ? '/api/platform/register' : '/api/auth/register';
      const r = await api(registerPath, { method: 'POST', body: payload });
      stopPlatformRegistrationPolling();
      $('#platform-reg-panel').classList.add('hidden');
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
      clearAuthForms();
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
  $('#platform-copy-link').onclick = () => {
    const el = $('#platform-share-link');
    if (el && el.value) copyText(el.value);
  };
  $('#platform-share-refresh').onclick = async () => {
    const msg = $('#platform-share-msg');
    try {
      const r = await api('/api/platform/registration/status');
      platformRenderRegistration(r);
      if (msg && !r.share_done) msg.textContent = '进度已刷新。';
    } catch (e) { if (msg) msg.textContent = e.message || '刷新失败'; }
  };
  $('#platform-share-restart').onclick = () => {
    stopPlatformRegistrationPolling();
    platformStartRegistration();
  };
  // 使用事件委托：即使在 WebView/不同 Chromium 版本下也能可靠触发表单提交。
  document.addEventListener('click', (ev) => {
    const target = ev.target && ev.target.closest ? ev.target.closest('#platform-register-submit') : null;
    if (!target || !state.platformMode) return;
    ev.preventDefault();
    platformRegisterSubmit();
  });
}

/* ============================================================ 导航与视图调度 */
const NAV = [
  { id: 'dashboard', label: '应考首页', icon: '🏠' },
  { id: 'analysis', label: '考情分析', icon: '📊' },
  { id: 'plan', label: '智能生成复习计划', icon: '🗓️' },
  { id: 'report', label: '学习报告', icon: '📈' },
  { id: 'lectures', label: '速成课', icon: '🎬' },
  { id: 'quiz', label: '抽题模式', icon: '🎲' },
  { id: 'mock', label: '模拟卷生成', icon: '📝' },
  { id: 'bank', label: '题库', icon: '🗂️' },
  { id: 'scan', label: '拍照扫描', icon: '📷' },
  { id: 'custom', label: '自定义题集', icon: '📒' },
  { id: 'points', label: '课本', icon: '📚' },
];
const SETTINGS_NAV = [
  { id: 'key', label: '我的 API Key', icon: '🔑' },
  { id: 'pack', label: '教材包', icon: '📦' },
  { id: 'account', label: '账号与设备', icon: '👤' },
  // 邀请与反馈、管理后台不在 Windows 本地学生端展示；账号/邀请/管理由主机侧独立工具负责。
];

function buildSidebar() {
  const sb = $('#sidebar');
  if (!sb) return;
  const itemHtml = (n) =>
    '<button class="nav-item ' + (n.id === state.view ? 'active' : '') + '" data-view="' + n.id + '">' +
    '<span class="nav-icon">' + n.icon + '</span>' + esc(n.label) + '</button>';
  const main = NAV.map(itemHtml).join('');
  const settings = SETTINGS_NAV
    .filter((n) => !n.admin || (state.user && state.user.is_admin))
    .filter((n) => !(state.platformMode && n.id === 'billing'))
    .map(itemHtml).join('');
  const qq = '<div class="sidebar-qq" aria-label="QQ群">' +
    '<a href="/static/intro/qq-group.png?v=2" target="_blank" rel="noopener">' +
    '<img src="/static/intro/qq-group.png?v=2" alt="QQ群二维码"></a>' +
    '<div class="sidebar-qq-text"><strong>加入QQ群</strong><span>617896063</span><small>扫码进群</small></div>' +
    '</div>';
  const recommend = '<div style="margin:12px 14px;padding:12px;border-radius:12px;background:linear-gradient(135deg,#eef2ff,#f5f3ff);font-size:12px;line-height:1.65;color:#4b5563">' +
    '<strong style="display:block;color:#243b8f;margin-bottom:3px">推荐给同学</strong>' +
    '觉得好用的话，欢迎把高数 AI 学习包推荐给身边正在备考高数的朋友。' +
    '</div>';
  const donate = '<div style="margin:0 14px 24px;padding:14px;border-radius:14px;background:#fff;border:1px solid #e5e7eb;text-align:center">' +
    '<strong style="display:block;color:#243b8f;margin-bottom:4px">支持作者</strong>' +
    '<img src="/static/donate-wechat.jpg" alt="微信打赏二维码" style="width:180px;max-width:100%;border-radius:8px;margin:6px auto;display:block">' +
    '<p style="font-size:11px;line-height:1.65;color:#6b7280;text-align:left;margin:8px 0 0">做这个软件熬了三个通宵，也烧了不少 Token。如果它用着舒服、对你有帮助，欢迎扫码打赏支持后续维护；如果收支平衡，还会继续做更多系列作品。</p>' +
    '</div>';
  sb.innerHTML = main +
    '<div class="nav-settings"><div class="nav-section-title">⚙ 设置</div>' + settings + '</div>' + recommend + qq + donate;
  $$('.nav-item', sb).forEach((b) => {
    b.onclick = () => { sb.classList.remove('open'); showView(b.dataset.view); };
  });
}

const VIEW_LABELS = {
  dashboard: '应考首页',
  points: '课本',
  bank: '题库',
  scan: '拍照扫描',
  custom: '自定义题集',
  mistakes: '错题本',
  quiz: '抽题模式',
  analysis: '考情分析',
  plan: '智能生成复习计划',
  report: '学习报告',
  lectures: '速成课',
  mock: '模拟卷生成',
  key: '我的 API Key',
  pack: '教材包',
  account: '账号与设备',
  billing: '邀请与反馈',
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
  logActivity('page', view, VIEW_LABELS[view] || view, view);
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
      if (hasReportModal()) {
        goLearningModule(id, 'point');
        return;
      }
      closeReportModal();
      state.pendingPoint = id;
      showView('points');
    };
  });
}

/* ============================================================ 首页：使用前自检 */
const PREFLIGHT_STATUS = {
  ok: { icon: '✅', label: '通过' },
  warn: { icon: '⚠️', label: '建议检查' },
  fail: { icon: '❌', label: '未通过' },
  skip: { icon: '⏳', label: '未检测' },
};

async function viewDashboard() {
  const u = state.user;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>应考首页</h2>' +
      '<div class="sub">你好，' + esc(u.username) + '。开始使用前，一次检查账号、AI 服务、学习资料和本机组件是否就绪。</div></div></div>' +
    '<div class="card preflight-top">' +
      '<div class="preflight-top-main">' +
        '<div><h3>使用前自检</h3><div class="muted small" id="preflight-summary">正在检查…</div></div>' +
        '<div class="chips">' +
          '<button class="btn primary" id="btn-preflight-deep" type="button">一键检测全部（含 AI 实测）</button>' +
          '<button class="btn small" id="btn-preflight-quick" type="button">仅重新检查配置</button>' +
        '</div>' +
      '</div>' +
      '<div class="muted small preflight-note">快速检查只看配置和本地文件，不消耗额度；「一键检测全部」会真实调用一次文本模型、视觉模型和本地 OCR（消耗很少额度，通常几秒钟）。</div>' +
    '</div>' +
    '<div id="preflight-items"><div class="empty"><span class="spinner"></span>检查中…</div></div>' +
    '<div class="card"><h3>检查通过后，从这里开始</h3><div class="chips">' +
      '<button class="btn small" data-go="analysis">考情分析</button>' +
      '<button class="btn small" data-go="plan">智能生成复习计划</button>' +
      '<button class="btn small" data-go="report">学习报告</button>' +
      '<button class="btn small" data-go="mock">生成模拟卷</button>' +
      '<button class="btn small" data-go="points">打开课本</button>' +
      '<button class="btn small" data-go="bank">题库</button>' +
      '<button class="btn small" data-go="lectures">速成课</button>' +
    '</div></div>';

  let running = false;
  const deepBtn = $('#btn-preflight-deep');
  const quickBtn = $('#btn-preflight-quick');

  const renderPreflight = (data) => {
    const s = data.summary || {};
    const fail = s.fail || 0;
    const warn = s.warn || 0;
    const skip = s.skip || 0;
    const ok = s.ok || 0;
    let summary = '';
    if (fail) summary = '有 ' + fail + ' 项未通过，把下面的问题处理完就能正常使用';
    else if (warn) summary = '基本就绪，有 ' + warn + ' 项建议检查';
    else if (skip) summary = '配置检查通过，还有 ' + skip + ' 项实测没跑，点「一键检测全部」';
    else summary = '全部就绪（' + ok + ' 项通过）';
    if (data.checked_at) summary += ' · 检测时间 ' + String(data.checked_at).slice(0, 19).replace('T', ' ');
    const sumEl = $('#preflight-summary');
    if (sumEl) sumEl.textContent = summary;

    const order = [];
    const groups = {};
    (data.items || []).forEach((it) => {
      if (!groups[it.group]) { groups[it.group] = []; order.push(it.group); }
      groups[it.group].push(it);
    });
    const itemsEl = $('#preflight-items');
    if (!itemsEl) return;
    itemsEl.innerHTML = order.map((group) =>
      '<div class="card pf-group"><h3>' + esc(group) + '</h3>' +
        groups[group].map((it) => {
          const meta = PREFLIGHT_STATUS[it.status] || { icon: '•', label: it.status };
          return '<div class="pf-item ' + esc(it.status) + '">' +
            '<div class="pf-icon">' + meta.icon + '</div>' +
            '<div class="pf-main"><div class="pf-label">' + esc(it.label) +
              ' <span class="pf-badge">' + esc(meta.label) + '</span></div>' +
              '<div class="pf-detail">' + esc(it.detail || '') + '</div></div>' +
            (it.action ? '<button class="btn small" type="button" data-preflight-view="' + esc(it.action.view) + '">' +
              esc(it.action.label || '去处理') + '</button>' : '') +
          '</div>';
        }).join('') +
      '</div>').join('');
    $$('#preflight-items [data-preflight-view]').forEach((b) => {
      b.onclick = () => showView(b.dataset.preflightView);
    });
  };

  const runPreflight = async (deep) => {
    if (running) return;
    running = true;
    deepBtn.disabled = true;
    quickBtn.disabled = true;
    const oldText = deepBtn.textContent;
    if (deep) deepBtn.innerHTML = '<span class="spinner"></span>正在实测 AI / 视觉 / OCR…';
    const sumEl = $('#preflight-summary');
    if (sumEl) sumEl.textContent = deep ? '正在实际调用文本模型、视觉模型和本地 OCR…' : '正在检查配置和本地文件…';
    try {
      const data = await api('/api/preflight', { method: 'POST', body: { deep } });
      renderPreflight(data);
    } catch (e) {
      const itemsEl = $('#preflight-items');
      if (itemsEl) itemsEl.innerHTML = '<div class="card"><div class="notice red">检测失败：' + esc(e.message || e) + '</div></div>';
      if (sumEl) sumEl.textContent = '检测失败';
    } finally {
      running = false;
      deepBtn.disabled = false;
      quickBtn.disabled = false;
      deepBtn.textContent = oldText;
    }
  };

  deepBtn.onclick = () => runPreflight(true);
  quickBtn.onclick = () => runPreflight(false);
  $$('#main [data-go]').forEach((b) => { b.onclick = () => showView(b.dataset.go); });
  runPreflight(false);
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
  if (planBtn) planBtn.textContent = state.selectedSections.includes(id) ? '移出考情分析' : '加入考情分析';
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
          '<div class="chips"><button class="btn small" id="btn-add-plan" type="button">加入考情分析</button></div>' +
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
    if (btn) btn.textContent = state.selectedSections.includes(sec.id) ? '移出考情分析' : '加入考情分析';
    toast(state.selectedSections.includes(sec.id) ? '已加入考情分析' : '已移出考情分析');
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
        '<button class="btn small" id="btn-add-plan">' + (state.selectedSections.includes(d.id) ? '移出考情分析' : '加入考情分析') + '</button>' +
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
    toast(state.selectedSections.includes(d.id) ? '已加入考情分析' : '已移出考情分析');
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
      state.bankFilter = { chapters: [d.chapter_id], sections: [d.id] };
      showView('bank');
    };
  } catch (e) { /* 题卡加载失败不影响考点主体 */ }
}

/* ============================================================ 题库 / 题卡 */
function qcardHtml(card) {
  const srcCls = card.source === '教材例题' ? 'primary' : (card.source === '自定义' ? 'green' : 'amber');
  const meta = (card.chapter_title || '') + (card.section_title ? ' · ' + card.section_title : '');
  const incomplete = !!card.incomplete;
  const tagChips = (card.tags || []).map((t) =>
    '<span class="tag gray qcard-tag">' + esc(t.name || t.id || '') + '</span>').join('');
  let body = '';
  if (incomplete) {
    body = '<div class="qcard-crop" data-qcrop="' + esc(card.id) + '">' +
        '<div class="muted small qcard-crop-ph"><span class="spinner"></span>正在加载题目截图…</div>' +
      '</div>' +
      '<div class="chips" style="margin-top:6px">' +
        (!card.custom ? '<button class="btn small ghost" type="button" data-qpage="' + esc(card.id) + '">查看完整原书页</button>' :
          '<span class="muted small">' + (card.mistake ? '错题本快照' : 'AI 识别切出的自定义题卡') + '</span>' +
          (card.has_original ? '<button class="btn small ghost" type="button" data-qsource="' + esc(card.id) + '">查看原文件位置</button>' : '')) +
      '</div>' +
      (card.custom
        ? '<details class="qcard-sol"><summary>查看 ' + (card.mistake ? '错题本文字' : 'AI 识别题干') + '</summary><div class="md">' + mdToHtml(card.stem || '') + '</div></details>' +
          (card.solution ? '<details class="qcard-sol"><summary>查看 ' + (card.mistake ? '错题本答案' : 'AI 解答') + '</summary><div class="md">' + mdToHtml(card.solution) + '</div></details>' : '')
        : '<details class="qcard-sol"><summary>查看文字线索（不完整，仅用于搜索）</summary><div class="md">' +
          mdToHtml((card.stem || '') + (card.solution ? '\n\n' + card.solution : '')) + '</div></details>');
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
  if (!card.custom) {
    if (card.book_page) pageText = ' · 原书第 ' + esc(card.book_page) + ' 页';
    if (card.pdf_page) pageText += '（PDF 第 ' + esc(card.pdf_page) + ' 页）';
  }
  const locLine = '<div class="qcard-loc muted small" title="md 大小标题坐标">📍 ' +
    esc(card.coord || meta) + '<span class="qcard-pages">' + pageText + '</span></div>';
  const tagsLine = tagChips ? '<div class="qcard-tags">' + tagChips + '</div>' : '';
  return '<article class="qcard" data-qcard="' + esc(card.id) + '">' +
    '<div class="qcard-head">' +
      '<span class="tag ' + srcCls + '">' + esc(card.source === '自定义' ? '自定义题集' : card.source) + '</span>' +
      '<span class="qcard-no">' + esc(card.number) + '</span>' +
      '<span class="muted small">' + esc(meta) + '</span>' +
      '<span class="qcard-actions">' +
        '<span class="qcard-drag" draggable="true" data-qdrag="' + esc(card.id) + '" title="拖到右侧 AI 对话框提问">⠿ 拖到 AI</span>' +
        (card.mistake ? '<span class="muted small">错题本快照</span>' :
          '<button class="btn small ghost" type="button" data-mistake-add="' + esc(card.id) + '" data-mistake-kind="' + (card.custom ? 'custom' : 'bank') + '">＋错题本</button>') +
        aiBtn +
      '</span>' +
    '</div>' + locLine + tagsLine + body + '</article>';
}

function openSourceLocator(card) {
  const root = $('#modal-root');
  if (!root) return;
  const total = Math.max(1, Number(card.source_pages || 0) || 1);
  let page = Math.max(1, Math.min(total, Number(card.pdf_page || card.page_no || 1)));
  const cardPage = Number(card.pdf_page || card.page_no || 1);
  let url = '';
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide source-modal">' +
      '<h3>原文件位置</h3>' +
      '<p class="muted small">' + esc(card.source_name || '自定义题集') + ' · 高亮框是当前题卡在原始页面中的位置</p>' +
      '<div class="source-toolbar">' +
        '<button class="btn small" id="source-prev" type="button">← 上一页</button>' +
        '<span class="tag" id="source-page-label"></span>' +
        '<button class="btn small" id="source-next" type="button">下一页 →</button>' +
        '<span class="muted small" id="source-msg"></span>' +
      '</div>' +
      '<div class="source-view" id="source-view">' +
        '<div class="source-page" id="source-page">' +
          '<img id="source-img" alt="原文件页图">' +
          '<div class="source-hl hidden" id="source-hl"></div>' +
        '</div>' +
      '</div>' +
      '<div class="row" style="margin-top:12px"><button class="btn" id="source-close" type="button">关闭</button></div>' +
    '</div></div>';
  const img = $('#source-img');
  const view = $('#source-view');
  const hl = $('#source-hl');
  const label = $('#source-page-label');
  const msg = $('#source-msg');
  const close = () => {
    if (url) URL.revokeObjectURL(url);
    root.innerHTML = '';
  };
  const paint = () => {
    label.textContent = '第 ' + page + ' / ' + total + ' 页';
    const prev = $('#source-prev'); const next = $('#source-next');
    if (prev) prev.disabled = page <= 1;
    if (next) next.disabled = page >= total;
  };
  const load = async (next) => {
    page = Math.max(1, Math.min(total, next));
    paint();
    msg.textContent = '正在加载原文件页…';
    if (url) URL.revokeObjectURL(url);
    url = '';
    try {
      url = await fetchAuthBlobUrl('/api/custom-bank/sources/' + Number(card.source_id) + '/page/' + page);
      img.onload = () => {
        msg.textContent = '';
        if (page === cardPage && card.page_y0 != null && card.page_y1 != null) {
          const y0 = Math.max(0, Math.min(1, Number(card.page_y0)));
          const y1 = Math.max(y0, Math.min(1, Number(card.page_y1)));
          hl.style.top = (y0 * 100) + '%';
          hl.style.height = Math.max(1.5, (y1 - y0) * 100) + '%';
          hl.classList.remove('hidden');
          requestAnimationFrame(() => {
            view.scrollTop = Math.max(0, hl.offsetTop - view.clientHeight / 3);
          });
        } else {
          hl.classList.add('hidden');
        }
      };
      img.onerror = () => { msg.textContent = '这一页图片加载失败'; };
      img.src = url;
    } catch (e) {
      msg.textContent = e.message || '原文件页不可用';
      hl.classList.add('hidden');
    }
  };
  $('#source-prev').onclick = () => load(page - 1);
  $('#source-next').onclick = () => load(page + 1);
  $('#source-close').onclick = close;
  load(page);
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
  $$('[data-qsource]', root).forEach((b) => {
    b.onclick = async () => {
      try {
        const card = await api('/api/bank/cards/' + encodeURIComponent(b.dataset.qsource));
        openSourceLocator(card);
      } catch (e) { toast(e.message, 'error'); }
    };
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

async function renderCustomManager(root) {
  if (!root) return;
  root.innerHTML =
    '<div class="card">' +
      '<div class="scan-mode-head">' +
        '<div><h3>我的题集</h3>' +
          '<p class="muted small">上传题目 PDF 或图片，系统自动按题号识别并截成题卡；扫描件会本地 OCR。切好的题卡会进入题库和自定义题集，可在题库来源中按具体题集筛选。</p></div>' +
        '<button class="btn small" id="custom-goto-scan" type="button">去拍照扫描</button>' +
      '</div>' +
      '<div class="toolbar">' +
        '<input type="file" id="custom-file" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp" multiple>' +
        '<button class="btn primary" id="btn-custom-upload" type="button">' + esc(customUploadLabel()) + '</button>' +
        '<span class="muted small" id="custom-hint"></span>' +
      '</div>' +
      '<div id="custom-queue" class="mat-queue"></div>' +
      '<div class="muted small mat-drop-tip">📥 也可以直接把文件从桌面拖到本页任意位置，松开即开始切题；可一次拖多个，也可分多次拖入累积</div>' +
      '<div id="custom-sources" class="custom-sources"></div>' +
    '</div>' +
    '<div id="bank-drop-overlay" class="plan-drop-overlay hidden">' +
      '<div class="plan-drop-box"><div class="plan-drop-icon">📥</div><div><strong>松开鼠标，上传并开始切题</strong>' +
      '<div class="muted small">支持一次拖多个 PDF / 图片；扫描件会自动 OCR</div></div></div>' +
    '</div>';
  const customInput = $('#custom-file');
  const customHint = $('#custom-hint');
  const customBtn = $('#btn-custom-upload');
  const loadCustomSources = async () => {
    const box = $('#custom-sources');
    if (!box) return;
    try {
      const r = await api('/api/custom-bank/sources');
      const items = r.items || [];
      if (!items.length) {
        box.innerHTML = '<div class="muted small" style="margin-top:8px">还没有上传自己的题集。</div>';
        return;
      }
      box.innerHTML = items.map((s) =>
        '<div class="custom-source-row"><div><strong>' + esc(s.filename) + '</strong>' +
        '<span class="muted small"> · ' + (s.status === 'done' ? (Number(s.card_count || 0) + ' 张题卡') : (s.status === 'error' ? ('处理失败：' + esc(s.error || '')) : '处理中…')) +
        '</span></div><button class="btn small ghost" type="button" data-custom-del="' + esc(s.id) + '">删除</button></div>').join('');
      $$('#custom-sources [data-custom-del]', box).forEach((b) => {
        b.onclick = async () => {
          if (!confirm('删除这个自定义题集来源及其所有题卡？')) return;
          try {
            await api('/api/custom-bank/sources/' + b.dataset.customDel, { method: 'DELETE' });
            await loadCustomSources();
          } catch (e) { toast(e.message, 'error'); }
        };
      });
    } catch (e) {
      box.innerHTML = '<div class="muted small">更新失败</div>';
    }
  };
  $('#custom-goto-scan').onclick = () => showView('scan');
  customInput.onchange = () => {
    addCustomFiles(customInput.files);
    customInput.value = '';
  };
  customBtn.onclick = async () => {
    const files = (state.customFiles || []).slice();
    if (!files.length) { toast('请先选择或拖入 PDF / 图片文件', 'error'); return; }
    customBtn.disabled = true;
    let ok = 0;
    const errors = [];
    const failed = [];
    for (let i = 0; i < files.length; i++) {
      const fd = new FormData();
      fd.append('file', files[i]);
      if (customHint) customHint.textContent = '正在识别 ' + (i + 1) + '/' + files.length + '：' + files[i].name + '（扫描件会稍慢）…';
      try {
        const r = await api('/api/custom-bank/upload', { method: 'POST', body: fd });
        ok += 1;
        if (customHint) customHint.textContent = files[i].name + ' 切出 ' + r.cards + ' 张题卡';
      } catch (e) {
        failed.push(files[i]);
        errors.push(files[i].name + '：' + e.message);
      }
    }
    customBtn.disabled = false;
    state.customFiles = failed;
    renderCustomQueue();
    if (customHint) customHint.textContent = ok ? ('已完成 ' + ok + ' 个文件' + (errors.length ? '；失败 ' + errors.length + ' 个，失败项已留在待上传列表' : '')) : '处理失败';
    if (errors.length) toast(errors.join('\n'), 'error');
    await loadCustomSources();
  };
  renderCustomQueue();
  loadCustomSources();
}

async function viewBank() {
  const t = await ensureTaxonomy();
  let tagCatalog = [];
  try { tagCatalog = (await api('/api/bank/tags')).items || []; } catch (e) { tagCatalog = []; }
  const customParts = await loadCustomSetParts();
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>题库</h2>' +
      '<div class="sub">教材例题 + 课后习题 + 自定义题集；每道题一张题卡，自动打知识点标签，可按标签筛选，可让 AI 老师讲解</div></div></div>' +
    '<div class="card">' +
      '<div class="scan-mode-head">' +
        '<div><h3>自定义题集</h3>' +
          '<p class="muted small">上传/扫描题集和错题本已合并到“自定义题集”；可在下方来源筛选中按具体题集或错题本文件夹筛选。</p></div>' +
        '<button class="btn small" id="btn-open-custom-set" type="button">打开自定义题集</button>' +
      '</div>' +
    '</div>' +
    '<div class="card">' +
      '<div class="toolbar">' +
        '<input id="bank-q" placeholder="搜索题目/知识点，例如：洛必达法则 求极限">' +
        msHtml('bank-source-ms', '全部来源', SOURCE_FILTER_OPTIONS) +
        msHtml('bank-chapter-ms', '全部章节', []) +
        msHtml('bank-section-ms', '全部小节', []) +
        msHtml('bank-tag-ms', '全部知识点', tagCatalog.map((x) => ({ value: x.id, label: x.name }))) +
        '<button class="btn primary" id="btn-bank-search" type="button">搜索</button>' +
      '</div>' +
      customScopeHtml('bank-custom-ms') +
      '<div class="muted small" id="bank-count" style="margin-top:8px"></div>' +
      '<div id="bank-list" class="qcard-list"></div>' +
      '<div style="text-align:center;margin-top:12px"><button class="btn" id="btn-bank-more" type="button" style="display:none">加载更多</button></div>' +
    '</div>';
  const sourceMs = $('#bank-source-ms');
  const partMs = $('#bank-custom-ms');
  const chapterMs = $('#bank-chapter-ms');
  const sectionMs = $('#bank-section-ms');
  const tagMs = $('#bank-tag-ms');
  const allSectionOpts = t.chapters.flatMap((c) =>
    c.sections.map((s) => ({ value: s.id, label: s.title, chapter: c.id })));
  const rebuildSections = (preferred) => {
    const chs = new Set(msValues(chapterMs));
    const available = allSectionOpts.filter((s) => !chs.size || chs.has(s.chapter));
    const wanted = preferred || msValues(sectionMs);
    const keep = wanted.filter((v) => available.some((s) => s.value === v));
    msSetOptions(sectionMs, available.map((s) => ({ value: s.value, label: s.label })), keep);
  };
  let preChapters = [];
  let preSections = [];
  if (state.bankFilter) {
    preChapters = state.bankFilter.chapters || (state.bankFilter.chapter ? [state.bankFilter.chapter] : []);
    preSections = state.bankFilter.sections || (state.bankFilter.section ? [state.bankFilter.section] : []);
    state.bankFilter = null;
  }
  msSetOptions(chapterMs, t.chapters.map((c) => ({ value: c.id, label: c.title })), preChapters);
  rebuildSections(preSections);
  const syncCustomScope = initCustomScope(sourceMs, partMs, customParts, () => load(true));
  initMs(sourceMs, () => { syncCustomScope(); load(true); });
  syncCustomScope();
  initMs(chapterMs, () => { rebuildSections(); load(true); });
  initMs(sectionMs, () => load(true));
  initMs(tagMs, () => load(true));
  let offset = 0;
  const load = async (reset) => {
    if (reset) { offset = 0; $('#bank-list').innerHTML = ''; }
    const params = new URLSearchParams();
    const q = $('#bank-q').value.trim();
    if (q) params.set('q', q);
    const chapters = msValues(chapterMs);
    const sections = msValues(sectionMs);
    const sources = msValues(sourceMs);
    const tags = msValues(tagMs);
    if (chapters.length) params.set('chapter_id', chapters.join(','));
    if (sections.length) params.set('section_id', sections.join(','));
    if (sources.length) params.set('source', sources.join(','));
    customScopeParams(sourceMs, partMs).forEach((value, key) => params.set(key, value));
    if (tags.length) params.set('tag', tags.join(','));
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
  $('#btn-bank-search').onclick = () => load(true);
  $('#bank-q').onkeydown = (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); load(true); } };
  $('#btn-bank-more').onclick = () => load(false);
  const openCustomSet = $('#btn-open-custom-set');
  if (openCustomSet) openCustomSet.onclick = () => showView('custom');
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
  const sources = Array.isArray(q.filter.sources) ? q.filter.sources : (q.filter.source ? [q.filter.source] : []);
  const tags = Array.isArray(q.filter.tags) ? q.filter.tags : (q.filter.tag ? [q.filter.tag] : []);
  if (sources.length) params.set('source', sources.join(','));
  customScopeParamsFromValues(sources, Array.isArray(q.filter.customParts) ? q.filter.customParts : [])
    .forEach((value, key) => params.set(key, value));
  if (tags.length) params.set('tag', tags.join(','));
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
    (card.tags || []).map((t) => '<span class="tag gray">' + esc(t.name || '') + '</span>').join('') +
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
  let quizTags = [];
  try { quizTags = (await api('/api/bank/tags')).items || []; } catch (e) { quizTags = []; }
  const customParts = await loadCustomSetParts();
  const q = state.quiz;
  const validIds = new Set(t.chapters.flatMap((ch) => ch.sections.map((s) => s.id)));
  if (!Array.isArray(q.filter.sections)) q.filter.sections = [];
  if (!Array.isArray(q.filter.customParts)) q.filter.customParts = [];
  if (!q.filter.scope) q.filter.scope = 'plan';
  // 默认范围跟随「考情分析」的已选考点；手动改动后 scope 变 custom，不再被计划覆盖。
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
      '<div class="sub">可按多个章节、多个小节合并范围，或沿用考情分析里勾选的考试范围；题卡打散随机抽取，先看题目再显示解析</div></div></div>' +
    '<div class="card">' +
      '<div class="toolbar">' +
        msHtml('quiz-source-ms', '全部来源', SOURCE_FILTER_OPTIONS) +
        msHtml('quiz-tag-ms', '全部知识点', quizTags.map((x) => ({ value: x.id, label: x.name }))) +
        '<button class="btn primary" id="btn-quiz-reshuffle" type="button">重新洗牌 / 开始</button>' +
        '<button class="btn" id="btn-quiz-draw" type="button">抽一题</button>' +
      '</div>' +
      customScopeHtml('quiz-custom-ms') +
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
  const sourceMs = $('#quiz-source-ms');
  const customMs = $('#quiz-custom-ms');
  const tagMs = $('#quiz-tag-ms');
  msSetOptions(sourceMs, SOURCE_FILTER_OPTIONS, Array.isArray(q.filter.sources) ? q.filter.sources : (q.filter.source ? [q.filter.source] : []));
  msSetOptions(tagMs, quizTags.map((x) => ({ value: x.id, label: x.name })), Array.isArray(q.filter.tags) ? q.filter.tags : (q.filter.tag ? [q.filter.tag] : []));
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
        ? '使用「考情分析」里勾选的考点作为抽题范围'
        : '请先到「考情分析」勾选考点';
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
      toast('考情分析里还没有勾选考点，请先到「考情分析」勾选考试范围', 'error');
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
  const syncQuizCustom = initCustomScope(
    sourceMs,
    customMs,
    customParts,
    () => { q.filter.customParts = msValues(customMs); loadQuizPool(); },
    q.filter.customParts
  );
  initMs(sourceMs, () => {
    syncQuizCustom();
    q.filter.sources = msValues(sourceMs);
    loadQuizPool();
  });
  syncQuizCustom();
  initMs(tagMs, () => { q.filter.tags = msValues(tagMs); loadQuizPool(); });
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

/* ============================================================ 模拟卷生成 */
async function downloadAuthFile(url, filename) {
  try {
    const res = await fetch(url, { headers: { Authorization: 'Bearer ' + state.token } });
    if (!res.ok) throw new Error('文件下载失败');
    const blob = await res.blob();
    if (window.GaoshuNative && window.GaoshuNative.openFileBase64) {
      const bytes = new Uint8Array(await blob.arrayBuffer());
      let binary = '';
      const chunk = 0x8000;
      for (let i = 0; i < bytes.length; i += chunk) {
        binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
      }
      window.GaoshuNative.openFileBase64(
        btoa(binary),
        String(filename || 'download.pdf'),
        blob.type || 'application/octet-stream'
      );
      toast('文件已交给系统打开', 'success');
      return;
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = String(filename || 'download.pdf').replace(/[\\/:*?"<>|]/g, '_');
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  } catch (e) {
    toast(e.message || '文件下载失败', 'error');
  }
}

function mockTypeInputs() {
  return [['choice', '选择题'], ['fill', '填空题'], ['judge', '判断题'], ['big', '大题']].map(([key, label]) =>
    '<label>' + label + '数量<input type="number" id="mock-type-' + key + '" min="0" max="80" value="0"></label>').join('');
}

async function viewMock() {
  const t = await ensureTaxonomy();
  const customParts = await loadCustomSetParts();
  const selected = new Set(state.selectedSections);
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>模拟卷生成</h2>' +
      '<div class="sub">按考点、考试时长、题型从题库原题拼装出一套卷子；有 AI 复习计划时按 P0/P1 等级权重出题，没有时按速成课考点覆盖出题</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card">' +
        '<h3>① 考点范围（可选）</h3>' +
        '<p class="muted small">不勾选 = 不限定考点（按全部或右侧资料报告范围）；勾选 = 只从这些考点出题。各章可单独全选/全不选。</p>' +
        '<div class="plan-scope-toolbar">' +
          '<button class="btn small" id="mock-all" type="button">全选</button>' +
          '<button class="btn small" id="mock-none" type="button">全不选</button>' +
          '<button class="btn small" id="mock-from-plan" type="button">用考情分析范围</button>' +
          '<span class="muted small" id="mock-selected-count"></span>' +
        '</div>' +
        '<div id="mock-sections" class="mock-sections">' +
          t.chapters.map((ch) =>
            '<details class="chapter"><summary><span>' + esc(ch.title) + '</span><span class="tag">' + ch.sections.length + ' 节</span></summary>' +
              '<div class="sec-list">' +
                '<div class="chapter-tools">' +
                  '<button class="btn small ghost" type="button" data-mock-chapter-all="' + esc(ch.id) + '">全选本章</button>' +
                  '<button class="btn small ghost" type="button" data-mock-chapter-none="' + esc(ch.id) + '">全不选本章</button>' +
                '</div>' +
                ch.sections.map((s) =>
                  '<label class="small" style="display:flex;gap:8px;align-items:center;margin:0 0 4px"><input type="checkbox" data-msid="' +
                  esc(s.id) + '" ' + (selected.has(s.id) ? 'checked' : '') + ' style="width:auto">' + esc(s.title) + '</label>').join('') +
              '</div></details>').join('') +
        '</div>' +
      '</div>' +
      '<div class="card">' +
        '<h3>② 考试参数</h3>' +
        '<div class="grid cols-2">' +
          '<label>考试时长（分钟）<input type="number" id="mock-minutes" min="10" max="300" value="120"></label>' +
          '<label>原题来源<select id="mock-source">' +
            '<option value="课后习题" selected>课后习题（推荐）</option>' +
            '<option value="教材例题">教材例题</option>' +
            '<option value="自定义">自定义题集</option>' +
            '<option value="">全部</option>' +
          '</select></label>' +
        '</div>' +
        customScopeHtml('mock-custom-ms') +
        '<p class="muted small">自定义题集只使用已归入考点且带解析的题卡；没有解析或未归类的题卡会跳过。</p>' +
        '<label style="margin-top:8px"><input type="checkbox" id="mock-use-materials" checked style="width:auto"> 纳入最近资料分析报告识别的考点</label>' +
        '<div class="mock-type-grid">' + mockTypeInputs() + '</div>' +
        '<p class="muted small">题型数量填 0 表示不指定（自动按考试时长配题量）。题库里选择题/填空题/判断题原题较少，若数量不足会自动用大题补足，并在结果里提示。</p>' +
        '<button class="btn primary" id="btn-mock-generate" type="button">生成模拟卷</button>' +
        '<div class="muted small" id="mock-hint" style="margin-top:6px"></div>' +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>我的模拟卷</h3><div id="mock-list"><div class="empty"><span class="spinner"></span>加载中…</div></div></div>';

  const countLabel = () => {
    const n = $$('#mock-sections input[data-msid]:checked').length;
    const el = $('#mock-selected-count');
    if (el) el.textContent = n ? '已限定 ' + n + ' 个考点' : '未限定考点';
    $$('#mock-sections details.chapter').forEach((det) => {
      const all = $$('input[data-msid]', det);
      const on = all.filter((x) => x.checked).length;
      const tag = det.querySelector('summary .tag');
      if (tag) tag.textContent = on + '/' + all.length;
    });
  };
  const mockPartMs = $('#mock-custom-ms');
  const mockScopeWrap = $('#mock-custom-ms-wrap');
  const mockAllBtn = $('#mock-custom-ms-all');
  msSetOptions(mockPartMs, customParts, []);
  initMs(mockPartMs, () => {});
  if (mockAllBtn) mockAllBtn.onclick = () => {
    msSetValues(mockPartMs, customParts.map((p) => p.value));
  };
  const syncMockScope = () => {
    const on = $('#mock-source').value === '自定义';
    if (mockScopeWrap) mockScopeWrap.classList.toggle('hidden', !on);
  };
  $('#mock-source').onchange = syncMockScope;
  syncMockScope();
  countLabel();
  $$('#mock-sections input[data-msid]').forEach((cb) => { cb.onchange = countLabel; });
  $('#mock-all').onclick = () => {
    $$('#mock-sections input[data-msid]').forEach((cb) => { cb.checked = true; });
    countLabel();
  };
  $('#mock-none').onclick = () => {
    $$('#mock-sections input[data-msid]').forEach((cb) => { cb.checked = false; });
    countLabel();
  };
  $('#mock-from-plan').onclick = () => {
    if (!state.selectedSections.length) {
      toast('考情分析里没有勾选考点；请先去右侧确认会考考点', 'error');
      return;
    }
    const wanted = new Set(state.selectedSections);
    $$('#mock-sections input[data-msid]').forEach((cb) => { cb.checked = wanted.has(cb.dataset.msid); });
    countLabel();
    toast('已带入考情分析的 ' + wanted.size + ' 个考点', 'success');
  };
  $$('#mock-sections [data-mock-chapter-all]').forEach((btn) => {
    btn.onclick = () => {
      const det = btn.closest('details');
      $$('input[data-msid]', det).forEach((cb) => { cb.checked = true; });
      countLabel();
    };
  });
  $$('#mock-sections [data-mock-chapter-none]').forEach((btn) => {
    btn.onclick = () => {
      const det = btn.closest('details');
      $$('input[data-msid]', det).forEach((cb) => { cb.checked = false; });
      countLabel();
    };
  });

  $('#btn-mock-generate').onclick = async () => {
    const btn = $('#btn-mock-generate');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>正在抽题、生成 PDF…';
    $('#mock-hint').textContent = '';
    try {
      const sectionIds = $$('#mock-sections input[data-msid]:checked').map((x) => x.dataset.msid);
      const typeCounts = {};
      let totalTyped = 0;
      [['choice', 'choice'], ['fill', 'fill'], ['judge', 'judge'], ['big', 'big']].forEach(([key, id]) => {
        const n = Math.max(0, Number($('#mock-type-' + id).value || 0));
        typeCounts[key] = n;
        totalTyped += n;
      });
      const minutes = Number($('#mock-minutes').value || 120);
      const parts = msValues(mockPartMs);
      const body = {
        minutes,
        section_ids: sectionIds,
        include_materials: $('#mock-use-materials').checked,
        source: $('#mock-source').value,
        custom_source_ids: parts.filter((v) => v.startsWith('c:')).map((v) => Number(v.slice(2))),
        mistake_folder_ids: parts.filter((v) => v.startsWith('m:')).map((v) => Number(v.slice(2))),
        type_counts: typeCounts,
        title: '',
      };
      const r = await api('/api/mock-exams', { method: 'POST', body });
      $('#mock-hint').textContent = '已生成 ' + r.question_count + ' 道题，预计约 ' + r.estimated_minutes + ' 分钟；PDF 已保存。';
      openMockExamModal(r);
      loadMockList();
    } catch (e) {
      $('#mock-hint').textContent = e.message || '生成失败';
      toast(e.message || '生成失败', 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = '生成模拟卷';
    }
  };
  loadMockList();
}

async function loadMockList() {
  const el = $('#mock-list');
  if (!el) return;
  try {
    const r = await api('/api/mock-exams');
    el.innerHTML = r.items.length
      ? r.items.map((e) =>
        '<div class="lecture-card" data-mock="' + e.id + '">' +
          '<div><div class="lec-title">' + esc(e.title) + '</div>' +
          '<div class="muted small">' + e.question_count + ' 题 · 目标 ' + e.target_minutes + ' 分钟 · 预计 ' + e.estimated_minutes +
          ' 分钟 · ' + esc(String(e.created_at || '').slice(0, 16).replace('T', ' ')) + '</div></div>' +
          '<div class="chips"><button class="btn small" data-mock-view="' + e.id + '">查看</button></div>' +
        '</div>').join('')
      : '<div class="empty">还没有生成过模拟卷</div>';
    $$('#mock-list [data-mock-view]', el).forEach((b) => {
      b.onclick = async () => {
        try {
          const exam = await api('/api/mock-exams/' + b.dataset.mockView);
          openMockExamModal(exam);
        } catch (e) { toast(e.message, 'error'); }
      };
    });
  } catch (e) {
    el.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

function openMockExamModal(exam) {
  const root = $('#modal-root');
  if (!root) return;
  const requiredRoot = root;
  const questions = exam.questions || [];
  const warnings = exam.warnings || (exam.config && exam.config.warnings) || [];
  const priority = exam.priority || (exam.config && exam.config.priority) || null;
  const coverage = exam.coverage || (exam.config && exam.config.coverage) || null;
  let priorityNote = '';
  let coverageNote = '';
  if (coverage) {
    const parts = [];
    if (coverage.chapters_total) parts.push('章节 ' + coverage.chapters_covered + '/' + coverage.chapters_total);
    if (coverage.high_priority_total) {
      parts.push('P0/P1 高等级考点 ' + coverage.high_priority_covered + '/' + coverage.high_priority_total);
    }
    if (parts.length) coverageNote = '覆盖：' + parts.join(' · ');
  }
  const sw = (priority && priority.score_weights) || {};
  const scoreModel = sw.P0 ? ('P0=' + sw.P0 + ' / P1=' + sw.P1 + ' / P2=' + sw.P2 + (sw.P3 ? ' / P3=' + sw.P3 : '')) : '';
  if (priority && priority.source === 'plan') {
    const lv = priority.levels || {};
    const levelText = Object.keys(lv).map((k) => k + ' ' + lv[k] + ' 个').join(' / ');
    priorityNote = '抽题依据：最近 AI 复习计划' + (priority.plan_id ? ' #' + priority.plan_id : '') +
      (levelText ? '（' + levelText + '）' : '') +
      (scoreModel ? '；每题按覆盖的知识点卡等级加权（' + scoreModel + '，同等级只计一次）' : '') +
      '；综合分越高被抽中的概率越大（加权随机抽查），并尽量覆盖不同章节。';
  } else if (priority && priority.source === 'lecture') {
    priorityNote = '抽题依据：没有 AI 复习计划，使用速成课考点覆盖权重（' + (priority.sections || 0) + ' 个考点）' +
      (scoreModel ? '；每题按覆盖的知识点卡等级加权（' + scoreModel + '，同等级只计一次）' : '') +
      '；综合分越高被抽中的概率越大（加权随机抽查），并尽量覆盖不同章节。';
  } else if (priority) {
    priorityNote = '抽题依据：' + (priority.label || '全部考点');
  }
  const qrows = questions.map((q) => {
    const levels = Array.isArray(q.priority_levels) ? q.priority_levels : (q.priority_level ? [q.priority_level] : []);
    const lcounts = q.priority_level_counts || {};
    const levelLabel = ['P0', 'P1', 'P2', 'P3'].filter((lv) => lcounts[lv]).map((lv) =>
      lv + (lcounts[lv] > 1 ? '×' + lcounts[lv] : '')).join('+') || levels.join('+');
    const ptag = levelLabel
      ? ' <span class="tag amber">' + esc(levelLabel) + (q.priority_score ? ' · ' + esc(q.priority_score) + '分' : '') + '</span>'
      : '';
    const tagNames = (q.knowledge_tags || []).map((t) => t.name).filter(Boolean);
    const tagLine = tagNames.length
      ? '<div class="mock-q-tags">' + tagNames.map((name) => '<span class="tag gray">' + esc(name) + '</span>').join('') + '</div>'
      : '';
    return '<div class="mock-q-row"><span style="min-width:0"><div><strong>第 ' + esc(q.index) + ' 题</strong> <span class="tag">' + esc(q.type_label || '题目') + '</span>' +
      ptag +
      ' <span class="muted small">' + esc(q.section_title || '') + '</span></div>' + tagLine + '</span>' +
      '<span class="report-links">' + sectionReportLinks(q.section_id) +
      '<button class="btn small" type="button" data-mock-ask="' + esc(q.card_id) + '">问 AI</button></span></div>';
  }).join('');
  const body =
    '<div class="result-box">' +
      '<p><strong>' + esc(exam.title || '模拟卷') + '</strong></p>' +
      '<p class="muted small">共 ' + esc(exam.question_count || questions.length) + ' 题 · 目标 ' + esc(exam.target_minutes || '') +
      ' 分钟 · 预计 ' + esc(exam.estimated_minutes || '') + ' 分钟。PDF 含参考答案与解析。</p>' +
      (priorityNote ? '<div class="notice" style="margin:6px 0">' + esc(priorityNote) + '</div>' : '') +
      (coverageNote ? '<div class="muted small" style="margin:4px 0">' + esc(coverageNote) + '</div>' : '') +
      (warnings.length ? '<div class="notice amber">' + warnings.map((x) => esc(x)).join('；') + '</div>' : '') +
      '<div class="chips"><button class="btn primary" type="button" id="mock-download">下载 PDF（含参考答案）</button></div>' +
      '<h4>题目列表（点每题右侧「问 AI」让 AI 老师看原题讲解）</h4>' +
      (qrows || '<div class="empty">没有题目</div>') +
      '<div class="muted small" style="margin-top:8px">已保存到「我的模拟卷」，可随时回来重新下载。</div>' +
    '</div>';
  requiredRoot.innerHTML =
    '<div class="modal-mask report-modal-mask"><div class="modal wide report-modal">' +
      '<div class="report-modal-head"><div><h3>' + esc(exam.title || '模拟卷') + '</h3>' +
        '<div class="muted small">模拟卷已生成</div></div>' +
        '<button class="btn small ghost" type="button" id="mock-close-top">关闭</button></div>' +
      '<div class="report-modal-body">' + body + '</div>' +
      '<div class="row"><button class="btn" type="button" id="mock-close-bottom">关闭</button></div>' +
    '</div></div>';
  renderMath(requiredRoot);
  bindReportLinks(requiredRoot);
  const download = $('#mock-download');
  if (download) download.onclick = () => downloadAuthFile(exam.pdf_url, (exam.title || '模拟卷') + '.pdf');
  $$('[data-mock-ask]', requiredRoot).forEach((b) => {
    b.onclick = async () => {
      try {
        const card = await api('/api/bank/cards/' + encodeURIComponent(b.dataset.mockAsk));
        closeReportModal();
        askAIAboutCard(card);
      } catch (e) { toast(e.message, 'error'); }
    };
  });
  const close = () => closeReportModal();
  const top = $('#mock-close-top');
  const bottom = $('#mock-close-bottom');
  if (top) top.onclick = close;
  if (bottom) bottom.onclick = close;
  const mask = requiredRoot.querySelector('.report-modal-mask');
  if (mask) mask.addEventListener('click', (ev) => { if (ev.target === mask) close(); });
}

/* ============================================================ 自定义题库待上传队列 */
const CUSTOM_BANK_EXTS = ['.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp'];

function customUploadLabel() {
  const n = (state.customFiles || []).length;
  return n ? '上传并智能切题（' + n + '）' : '上传并智能切题';
}

function addCustomFiles(files) {
  const incoming = Array.from(files || []);
  if (!incoming.length) return [];
  const accepted = [];
  const rejected = [];
  for (const f of incoming) {
    const name = String(f.name || '').toLowerCase();
    if (!CUSTOM_BANK_EXTS.some((ext) => name.endsWith(ext))) {
      rejected.push(f.name);
      continue;
    }
    accepted.push(f);
  }
  const existing = state.customFiles || [];
  const seen = new Set(existing.map((f) => [f.name, f.size, f.lastModified].join(':')));
  for (const f of accepted) {
    const key = [f.name, f.size, f.lastModified].join(':');
    if (!seen.has(key)) {
      existing.push(f);
      seen.add(key);
    }
  }
  state.customFiles = existing;
  renderCustomQueue();
  if (rejected.length) toast('这些文件不是支持的类型：' + rejected.join('、'), 'error');
  return accepted;
}

function renderCustomQueue() {
  const box = $('#custom-queue');
  if (!box) return;
  const files = state.customFiles || [];
  if (!files.length) {
    box.innerHTML = '<div class="muted small">还没有待上传文件；可多次点「选择文件」累积，也可以直接拖进来。</div>';
  } else {
    box.innerHTML =
      '<div class="mat-queue-head"><strong>待上传（' + files.length + ' 个）</strong>' +
      '<button class="btn small ghost" type="button" id="custom-queue-clear">清空</button></div>' +
      files.map((f, i) =>
        '<div class="mat-queue-item"><span class="mat-queue-name">' + esc(f.name) +
        ' <span class="muted small">' + Math.max(1, Math.round(f.size / 1024)) + ' KB</span></span>' +
        '<button class="btn small ghost" type="button" data-custom-remove="' + i + '">移除</button></div>').join('');
    const clear = $('#custom-queue-clear');
    if (clear) clear.onclick = () => { state.customFiles = []; renderCustomQueue(); };
    $$('[data-custom-remove]', box).forEach((b) => {
      b.onclick = () => {
        state.customFiles.splice(Number(b.dataset.customRemove), 1);
        renderCustomQueue();
      };
    });
  }
  const btn = $('#btn-custom-upload');
  if (btn && !btn.disabled) btn.textContent = customUploadLabel();
}

/* ============================================================ 考情分析（合并资料上传分析） */
function materialUploadLabel() {
  const n = (state.materialFiles || []).length;
  return n ? '开始分析（' + n + '）' : '开始分析';
}

function addMaterialFiles(files) {
  const incoming = Array.from(files || []);
  if (!incoming.length) return;
  const existing = state.materialFiles || [];
  const seen = new Set(existing.map((f) => [f.name, f.size, f.lastModified].join(':')));
  for (const f of incoming) {
    const key = [f.name, f.size, f.lastModified].join(':');
    if (!seen.has(key)) {
      existing.push(f);
      seen.add(key);
    }
  }
  state.materialFiles = existing;
  renderMaterialQueue();
}

function renderMaterialQueue() {
  const box = $('#mat-queue');
  if (!box) return;
  const files = state.materialFiles || [];
  if (!files.length) {
    box.innerHTML = '<div class="muted small">还没有待分析文件；可多次点「选择文件」累加，再点「开始分析」。</div>';
  } else {
    box.innerHTML =
      '<div class="mat-queue-head"><strong>待分析（' + files.length + ' 个）</strong>' +
      '<button class="btn small ghost" type="button" id="mat-queue-clear">清空</button></div>' +
      files.map((f, i) =>
        '<div class="mat-queue-item"><span class="mat-queue-name">' + esc(f.name) +
        ' <span class="muted small">' + Math.max(1, Math.round(f.size / 1024)) + ' KB</span></span>' +
        '<button class="btn small ghost" type="button" data-mat-remove="' + i + '">移除</button></div>').join('');
    const clear = $('#mat-queue-clear');
    if (clear) clear.onclick = () => { state.materialFiles = []; renderMaterialQueue(); };
    $$('[data-mat-remove]', box).forEach((b) => {
      b.onclick = () => {
        state.materialFiles.splice(Number(b.dataset.matRemove), 1);
        renderMaterialQueue();
      };
    });
  }
  const btn = $('#mat-upload');
  if (btn && !btn.disabled) btn.textContent = materialUploadLabel();
}

async function viewAnalysis() {
  const t = await ensureTaxonomy();
  const selected = new Set(state.selectedSections);
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>考情分析</h2>' +
      '<div class="sub">上传参考资料自动分析考点，确认会考考点并填写考情；报告分析留在本模块，生成复习计划在下一模块</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card">' +
        '<h3>① 上传参考资料（可选）</h3>' +
        '<p class="muted small">模拟题 / 期末复习 PPT / 历年真题 → AI 找考点。支持 .md .txt .pdf .docx .pptx .doc .ppt 和图片 .png .jpg .jpeg .webp .bmp；旧版 .doc/.ppt 会自动用本机 Word/WPS 转换；扫描版 PDF 和图片会自动 OCR（最多前 30 页）。<strong>选择文件可以分多次点，系统会累加；也可以一次选多个</strong>；每个 ≤ 20 MB。</p>' +
        '<form id="mat-form" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">' +
          '<input type="file" id="mat-file" multiple accept=".md,.markdown,.txt,.pdf,.docx,.pptx,.doc,.ppt,.png,.jpg,.jpeg,.webp,.bmp" style="max-width:300px">' +
          '<button type="submit" class="btn primary small" id="mat-upload">开始分析</button>' +
        '</form>' +
        '<div id="mat-queue" class="mat-queue"></div>' +
        '<div class="muted small mat-drop-tip">📥 也可以直接把文件从桌面拖到本页任意位置，松开即开始分析</div>' +
        '<div class="muted small" id="mat-hint" style="margin-top:6px"></div>' +
      '</div>' +
      '<div class="card">' +
        '<h3>② 确认会考考点 / 填写考情（可选）</h3>' +
        '<p class="muted small">不勾选 = 这一块你没有指定（不是“都不考”）；勾选 = 你确认会考 / 重点。上传资料报告不会自动勾选，只作为左侧证据；生成计划时会统一考虑左右两边。</p>' +
        '<div class="plan-scope-toolbar">' +
          '<button class="btn small" id="btn-plan-all" type="button">全选</button>' +
          '<button class="btn small" id="btn-plan-none" type="button">全不选</button>' +
          '<span class="muted small" id="plan-selected-count"></span>' +
        '</div>' +
        '<div id="plan-sections" style="max-height:260px;overflow-y:auto;border:1px solid var(--line);border-radius:10px;padding:8px">' +
          t.chapters.map((ch) =>
            '<details class="chapter"><summary><span>' + esc(ch.title) + '</span><span class="tag">' +
              ch.sections.filter((s) => selected.has(s.id)).length + '/' + ch.sections.length + '</span></summary>' +
              '<div class="sec-list">' +
                '<div class="chapter-tools">' +
                  '<button class="btn small ghost" type="button" data-chapter-all="' + esc(ch.id) + '">全选本章</button>' +
                  '<button class="btn small ghost" type="button" data-chapter-none="' + esc(ch.id) + '">全不选本章</button>' +
                '</div>' +
                ch.sections.map((s) =>
                  '<label class="small" style="display:flex;gap:8px;align-items:center;margin:0 0 4px"><input type="checkbox" data-sid="' +
                  esc(s.id) + '" ' + (selected.has(s.id) ? 'checked' : '') + ' style="width:auto">' + esc(s.title) + '</label>').join('') +
              '</div></details>').join('') +
        '</div>' +
        '<label style="margin-top:10px">考情 / 学校重点（可选）<textarea id="plan-focus" placeholder="例如：我们学校期末只考第一章到第三章，极限计算和导数应用是大题；导数证明较弱…">' + esc(state.planFocus || '') + '</textarea></label>' +
      '</div>' +
    '</div>' +
    '<div class="card plan-action-card">' +
      '<div><strong>下一步：智能生成复习计划</strong><div class="muted small">已确认会考的考点和考情会自动带到下一模块；资料分析报告继续保留在本模块的历史记录中。</div></div>' +
      '<button class="btn primary" id="btn-go-plan" type="button">去智能生成复习计划 →</button>' +
    '</div>' +
    '<div class="card"><h3>历史资料分析</h3><div id="mat-list"><div class="empty"><span class="spinner"></span>加载中…</div></div></div>' +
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
    const n = $$('#plan-sections input[data-sid]:checked').length;
    const label = $('#plan-selected-count');
    if (label) label.textContent = n ? '已勾选 ' + n + ' 个（确认会考）' : '未勾选（未指定考点范围）';
  };
  const syncPlanSelection = () => {
    state.selectedSections = $$('#main input[data-sid]:checked').map((x) => x.dataset.sid);
    saveSelectedSections();
    refreshPlanCounts();
  };
  $$('#plan-sections input[data-sid]').forEach((cb) => {
    cb.onchange = syncPlanSelection;
  });
  $('#btn-plan-all').onclick = () => {
    $$('#plan-sections input[data-sid]').forEach((cb) => { cb.checked = true; });
    syncPlanSelection();
  };
  $('#btn-plan-none').onclick = () => {
    $$('#plan-sections input[data-sid]').forEach((cb) => { cb.checked = false; });
    syncPlanSelection();
  };
  $$('#plan-sections [data-chapter-all]').forEach((btn) => {
    btn.onclick = () => {
      const det = btn.closest('details');
      $$('input[data-sid]', det).forEach((cb) => { cb.checked = true; });
      syncPlanSelection();
    };
  });
  $$('#plan-sections [data-chapter-none]').forEach((btn) => {
    btn.onclick = () => {
      const det = btn.closest('details');
      $$('input[data-sid]', det).forEach((cb) => { cb.checked = false; });
      syncPlanSelection();
    };
  });
  refreshPlanCounts();

  const matInput = $('#mat-file');
  matInput.onchange = () => {
    addMaterialFiles(matInput.files);
    matInput.value = '';
  };
  renderMaterialQueue();

  $('#mat-form').onsubmit = async (ev) => {
    ev.preventDefault();
    const files = (state.materialFiles || []).slice();
    if (!files.length) { toast('请先选择文件（可多次点选择文件累加）', 'error'); return; }
    const btn = $('#mat-upload');
    btn.disabled = true;
    matInput.disabled = true;
    $('#mat-hint').textContent = '';
    const reports = [];
    const failedFiles = [];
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
          reports.push(r);
        } catch (e) {
          failedFiles.push(f);
          failed.push({ name: f.name, message: e.message });
        }
      }
      state.materialFiles = failedFiles;
      renderMaterialQueue();
      loadMaterialList();
      let hint = '已分析 ' + okCount + ' 个文件';
      if (failed.length) hint += '，失败 ' + failed.length + ' 个：' + failed.map((x) => x.name).join('、');
      hint += '；报告已保存，点开查看。';
      $('#mat-hint').textContent = hint;
      toast(failed.length ? '部分文件分析失败' : '分析完成', failed.length ? 'error' : 'success');
      logActivity('action', 'upload_material', files.map((f) => f.name).join('、'), 'analysis');
      openMaterialReportModal(reports, { failures: failed, title: files.length > 1 ? '本次资料分析报告（' + okCount + ' 个文件）' : '资料分析报告' });
    } finally {
      btn.disabled = false;
      matInput.disabled = false;
      btn.textContent = materialUploadLabel();
    }
  };

  const focusEl = $('#plan-focus');
  if (focusEl) focusEl.oninput = () => savePlanFocus(focusEl.value);
  const goPlan = $('#btn-go-plan');
  if (goPlan) goPlan.onclick = () => {
    savePlanFocus(focusEl ? focusEl.value : state.planFocus);
    saveSelectedSections();
    showView('plan');
  };
  loadMaterialList();
}

async function viewPlan() {
  await ensureTaxonomy();
  const selectedCount = state.selectedSections.length;
  const focus = state.planFocus || '';
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>智能生成复习计划</h2>' +
      '<div class="sub">把「考情分析」里的已确认考点、考情描述和历史资料分析统一交给 AI，生成可执行的复习计划</div></div></div>' +
    '<div class="card plan-action-card">' +
      '<div>' +
        '<strong>本次生成范围</strong>' +
        '<div class="muted small" style="margin-top:6px">已确认会考考点：<strong>' + selectedCount + ' 个</strong>' +
          (focus ? '；考情：' + esc(focus.length > 160 ? focus.slice(0, 160) + '…' : focus) : '；考情：未填写') + '</div>' +
        '<div class="muted small">未勾选考点不会被当成“都不考”；需要修改范围和考情请回「考情分析」。</div>' +
      '</div>' +
      '<div class="chips">' +
        '<button class="btn small" id="btn-plan-back" type="button">← 回考情分析修改</button>' +
      '</div>' +
    '</div>' +
    '<div class="card plan-action-card">' +
      '<div><strong>统一生成复习计划</strong><div class="muted small">已确认的考点 + 考情 + 历史资料分析一起交给 AI；生成后会出现在「我的计划」。</div></div>' +
      '<label class="plan-use-materials"><input type="checkbox" id="plan-use-materials" checked style="width:auto"> 把考情分析里的历史资料报告纳入本次计划</label>' +
      '<button class="btn primary" id="btn-generate-plan" type="button">生成复习计划</button>' +
    '</div>' +
    '<div class="card"><h3>我的计划</h3><div id="plan-list"><div class="empty"><span class="spinner"></span>加载中…</div></div></div>';
  const back = $('#btn-plan-back');
  if (back) back.onclick = () => showView('analysis');
  $('#btn-generate-plan').onclick = async () => {
    const ids = state.selectedSections.slice();
    const btn = $('#btn-generate-plan');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>生成中…';
    try {
      const useMaterials = $('#plan-use-materials') ? $('#plan-use-materials').checked : true;
      const r = await api('/api/plans', {
        method: 'POST',
        body: {
          focus: state.planFocus || '',
          section_ids: ids,
          include_materials: useMaterials,
        },
      });
      openPlanReportModal(r);
      loadPlanList();
    } catch (e) {
      openPlanReportModal({ title: '复习计划生成失败', content: '', ai_used: false, error: e.message });
    } finally {
      btn.disabled = false;
      btn.textContent = '生成复习计划';
    }
  };
  loadPlanList();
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
          openPlanReportModal(p);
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

async function viewLearningReport() {
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>学习报告</h2>' +
      '<div class="sub">根据打开页面、学习动作和 AI 对话记录生成学习报告 / 笔记；报告可导出 Markdown</div></div></div>' +
    '<div class="card">' +
      '<h3>生成学习报告 / 笔记</h3>' +
      '<p class="muted small">活动日志和 AI 对话都保存在服务器；生成时会一起交给 AI（没有配置 API Key 时使用离线模板）。</p>' +
      '<div class="toolbar">' +
        '<select id="report-days"><option value="7">最近 7 天</option><option value="30">最近 30 天</option><option value="90">最近 90 天</option><option value="365">最近一年</option></select>' +
        '<button class="btn primary" id="btn-gen-report" type="button">生成学习报告</button>' +
        '<button class="btn" id="btn-export-report" type="button" disabled>导出 Markdown</button>' +
      '</div>' +
      '<div class="muted small" id="report-ai-note" style="margin-top:8px"></div>' +
      '<div id="report-output" class="result-box" style="margin-top:10px;min-height:120px"><div class="empty">点「生成学习报告」开始</div></div>' +
    '</div>' +
    '<div class="card">' +
      '<h3>最近学习日志</h3>' +
      '<div class="chips" style="margin-bottom:8px">' +
        '<button class="btn small" id="btn-report-ai-teacher" type="button">AI 老师历史</button>' +
        '<button class="btn small" id="btn-report-ai-support" type="button">AI 客服历史</button>' +
      '</div>' +
      '<div id="activity-list"><div class="empty"><span class="spinner"></span>加载中…</div></div>' +
    '</div>';
  let currentMarkdown = '';
  const out = $('#report-output');
  const note = $('#report-ai-note');
  const exportBtn = $('#btn-export-report');
  $('#btn-gen-report').onclick = async () => {
    const btn = $('#btn-gen-report');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>生成中…';
    try {
      const r = await api('/api/activity/report', { method: 'POST', body: { days: Number($('#report-days').value) } });
      currentMarkdown = r.markdown || '';
      out.innerHTML = mdToHtml(currentMarkdown) || '<div class="empty">暂无内容</div>';
      renderMath(out);
      exportBtn.disabled = !currentMarkdown;
      note.textContent = (r.ai_used ? 'AI 已结合日志与对话生成' : '使用离线模板生成（配置 API Key 后可让 AI 写得更细）') +
        ' · 活动 ' + (r.events || 0) + ' 条 · AI 消息 ' + (r.ai_messages || 0) + ' 条';
      logActivity('report', 'view_learning_report', '最近 ' + (r.days || 7) + ' 天', 'report');
    } catch (e) {
      out.innerHTML = '<div class="notice red">' + esc(e.message) + '</div>';
    } finally {
      btn.disabled = false;
      btn.textContent = '生成学习报告';
    }
  };
  exportBtn.onclick = () => {
    if (!currentMarkdown) return;
    const blob = new Blob([currentMarkdown], { type: 'text/markdown;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '学习报告-' + new Date().toISOString().slice(0, 10) + '.md';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    toast('已导出 Markdown', 'success');
  };
  $('#btn-report-ai-teacher').onclick = () => openAIHistory('teacher');
  $('#btn-report-ai-support').onclick = () => openAIHistory('support');
  try {
    const r = await api('/api/activity/events?limit=100&days=30');
    const items = r.items || [];
    const list = $('#activity-list');
    list.innerHTML = items.length
      ? items.map((e) => '<div class="kv"><span><span class="tag gray">' + esc(e.kind) + '</span> ' +
          esc(e.action) + (e.detail ? ' · ' + esc(e.detail) : '') + '</span>' +
          '<span class="muted small">' + esc(String(e.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
      : '<div class="empty">暂无学习日志</div>';
  } catch (e) {
    $('#activity-list').innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

/* ============================================================ 资料分析结果渲染（与考情分析合并） */
function materialHtml(item) {
  const res = item.result || {};
  const a = res.analysis || {};
  const eps = (a.exam_points || []).map((ep) =>
    '<li><strong>' + esc(ep.title) + '</strong>' +
    (ep.chapter_title ? ' <span class="muted small">' + esc(ep.chapter_title) + '</span>' : '') +
    ' <span class="tag amber">重要度 ' + esc(ep.importance) + '/5</span>' +
    (ep.why ? '<div class="muted small">' + esc(ep.why) + '</div>' : '') +
    (ep.section_id ? '<div style="margin-top:4px">' + sectionReportLinks(ep.section_id) + '</div>' : '') +
    '</li>').join('');
  const cram = (a.cram_plan || []).map((c) =>
    '<div class="card" style="padding:12px 14px;margin-bottom:8px">' +
      '<strong>' + esc(c.priority) + '. ' + esc(c.title) + '</strong> <span class="tag">约 ' + esc(c.minutes) + ' 分钟</span>' +
      (c.section_ids && c.section_ids.length ? sectionReportLinks(c.section_ids[0]) : '') +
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
  bindReportLinks(root);
}

function closeReportModal() {
  const root = $('#modal-root');
  if (root && root.querySelector('.report-modal-mask')) root.innerHTML = '';
  const child = $('#child-modal-root');
  if (child) child.innerHTML = '';
}

function sectionInfo(sid) {
  if (!sid || !state.taxonomy) return null;
  for (const ch of state.taxonomy.chapters || []) {
    for (const s of ch.sections || []) {
      if (s.id === sid) return Object.assign({ chapter_id: ch.id, chapter_title: ch.title }, s);
    }
  }
  return null;
}

function lectureForChapter(chapterId) {
  const lecs = (state.taxonomy && state.taxonomy.lectures) || [];
  return lecs.find((l) => (l.chapter_ids || []).includes(chapterId)) || null;
}

function sectionReportLinks(sid) {
  if (!sid) return '';
  const info = sectionInfo(sid);
  if (!info) return '';
  const lec = lectureForChapter(info.chapter_id);
  return '<span class="report-links">' +
    '<button class="btn small" type="button" data-learn="point" data-sid="' + esc(sid) + '">课本</button>' +
    '<button class="btn small" type="button" data-learn="bank" data-sid="' + esc(sid) + '">题库</button>' +
    '<button class="btn small" type="button" data-learn="quiz" data-sid="' + esc(sid) + '">抽题</button>' +
    (lec ? '<button class="btn small" type="button" data-learn="lecture" data-sid="' + esc(sid) + '">速成课</button>' : '') +
  '</span>';
}

function hasReportModal() {
  const root = $('#modal-root');
  return !!(root && root.querySelector('.report-modal-mask'));
}

function childModuleUrl(target, sections, lectureId) {
  const p = new URLSearchParams();
  p.set('embed', '1');
  p.set('view', target === 'lecture' ? 'lectures' : target === 'point' ? 'points' : target);
  if (target === 'lectures' || target === 'lecture') {
    if (lectureId) p.set('lecture_id', lectureId);
    if ((sections || [])[0]) p.set('section_id', sections[0]);
  } else if ((sections || []).length === 1) {
    p.set('section_id', sections[0]);
  } else if ((sections || []).length > 1) {
    p.set('sections', sections.join(','));
  }
  return '/?' + p.toString();
}

function openChildModule(target, sections, lectureId, title) {
  const root = $('#child-modal-root');
  if (!root) return;
  const labelMap = { point: '课本', bank: '题库', quiz: '抽题训练', lecture: '速成课', lectures: '速成课', mock: '模拟卷' };
  const label = labelMap[target] || '模块';
  const layer = document.createElement('div');
  layer.className = 'child-modal-mask';
  layer.innerHTML =
    '<div class="child-modal">' +
      '<div class="child-modal-head"><div><strong>' + esc(title || label) + '</strong>' +
        '<span class="muted small"> · 子窗口，关闭后回到原报告/计划</span></div>' +
        '<button class="btn small" type="button" data-child-back>← 返回报告</button></div>' +
      '<iframe class="child-frame" src="' + esc(childModuleUrl(target, sections, lectureId)) + '" title="' + esc(label) + '"></iframe>' +
    '</div>';
  layer.querySelector('[data-child-back]').onclick = () => layer.remove();
  root.appendChild(layer);
  logActivity('learn', 'open_' + target, title || label, state.view);
}

function openPlanAction(ids, target, lectureId) {
  const labelMap = { quiz: '抽题训练', bank: '题库练习', mock: '模拟卷生成', lectures: '速成课', lecture: '速成课', analysis: '考情分析' };
  openChildModule(target, ids, lectureId || '', '本计划 · ' + (labelMap[target] || target));
}

function goLearningModule(sid, target) {
  const info = sectionInfo(sid);
  if (!info) { toast('找不到这个考点', 'error'); return; }
  if (hasReportModal()) {
    if (target === 'lecture') {
      const lec = lectureForChapter(info.chapter_id);
      if (!lec) { toast('这一章暂时没有对应速成课', 'error'); return; }
      openChildModule('lectures', [sid], lec.id, '速成课 · ' + info.title);
      return;
    }
    openChildModule(target, [sid], '', (target === 'point' ? '课本' : target === 'bank' ? '题库' : '抽题训练') + ' · ' + info.title);
    return;
  }
  closeReportModal();
  if (target === 'point') {
    state.pendingPoint = sid;
    showView('points');
  } else if (target === 'bank') {
    state.bankFilter = { chapters: [info.chapter_id], sections: [sid] };
    showView('bank');
  } else if (target === 'quiz') {
    state.quiz.filter.sections = [sid];
    state.quiz.filter.scope = 'custom';
    showView('quiz');
  } else if (target === 'lecture') {
    const lec = lectureForChapter(info.chapter_id);
    if (!lec) { toast('这一章暂时没有对应速成课', 'error'); return; }
    state.pendingLecture = lec.id;
    state.currentLecture = null;
    state.lectureDetail = null;
    showView('lectures');
  }
}

function bindReportLinks(root) {
  $$('[data-learn]', root || document).forEach((b) => {
    b.onclick = (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      goLearningModule(b.dataset.sid, b.dataset.learn);
    };
  });
}

function openMaterialReportModal(items, opts = {}) {
  const root = $('#modal-root');
  if (!root) return;
  const reports = Array.isArray(items) ? items : [];
  const failures = opts.failures || [];
  const title = opts.title || (reports.length > 1 ? '资料分析报告（' + reports.length + ' 个文件）' : '资料分析报告');
  const failuresHtml = failures.map((f) =>
    '<div class="result-box error">' + esc(f.name) + '：' + esc(f.message) + '</div>').join('');
  const body = (reports.map((it) => materialHtml(it)).join('') || '<div class="empty">没有可展示的报告</div>') + failuresHtml;
  root.innerHTML =
    '<div class="modal-mask report-modal-mask"><div class="modal wide report-modal">' +
      '<div class="report-modal-head"><div><h3>' + esc(title) + '</h3>' +
        '<div class="muted small">已自动保存到「历史资料分析」，之后可以随时点开回看。</div></div>' +
        '<button class="btn small ghost" type="button" id="report-close-top">关闭</button></div>' +
      '<div class="report-modal-body" id="report-modal-body">' + body + '</div>' +
      '<div class="row"><button class="btn" type="button" id="report-close-bottom">关闭</button></div>' +
    '</div></div>';
  const box = $('#report-modal-body');
  if (box) {
    renderMath(box);
    bindMaterialActions(box);
  }
  logActivity('report', 'view_material_report', title, state.view);
  const close = () => closeReportModal();
  const top = $('#report-close-top');
  const bottom = $('#report-close-bottom');
  if (top) top.onclick = close;
  if (bottom) bottom.onclick = close;
  const mask = root.querySelector('.report-modal-mask');
  if (mask) mask.addEventListener('click', (ev) => { if (ev.target === mask) close(); });
}

function openPlanReportModal(plan) {
  const root = $('#modal-root');
  if (!root) return;
  let ids = plan.section_ids || [];
  if (typeof ids === 'string') {
    try { ids = JSON.parse(ids); } catch (e) { ids = []; }
  }
  if (!Array.isArray(ids)) ids = [];
  const rows = ids.map((sid) => {
    const info = sectionInfo(sid);
    if (!info) return '';
    return '<div class="report-link-row"><span><strong>' + esc(info.title) + '</strong>' +
      ' <span class="muted small">' + esc(info.chapter_title || '') + '</span></span>' +
      sectionReportLinks(sid) + '</div>';
  }).join('');
  const firstInfo = ids.map((sid) => sectionInfo(sid)).find(Boolean);
  const firstLec = firstInfo ? lectureForChapter(firstInfo.chapter_id) : null;
  const actions =
    '<div class="card" style="padding:12px 14px;margin-bottom:10px">' +
      '<strong>执行本计划</strong>' +
      '<div class="chips" style="margin-top:8px">' +
        '<button class="btn small primary" type="button" data-plan-act="quiz">开始抽题训练</button>' +
        '<button class="btn small" type="button" data-plan-act="bank">题库练习</button>' +
        (firstLec ? '<button class="btn small" type="button" data-plan-act="lectures" data-plan-lecture="' + esc(firstLec.id) + '">看速成课</button>' : '') +
        '<button class="btn small" type="button" data-plan-act="mock">生成模拟卷</button>' +
        '<button class="btn small ghost" type="button" data-plan-act="analysis">回考情分析</button>' +
      '</div>' +
      '<div class="muted small" style="margin-top:6px">按钮会在新的一层窗口中打开；点「返回报告」回到这份计划。</div>' +
    '</div>';
  let matCount = plan.material_ids || [];
  if (typeof matCount === 'string') {
    try { matCount = JSON.parse(matCount); } catch (e) { matCount = []; }
  }
  if (!Array.isArray(matCount)) matCount = [];
  const body =
    '<div class="result-box">' +
      (plan.ai_used ? '' : '<div class="notice">' + esc(plan.error || '未调用 AI，已生成离线复习清单') + '</div>') +
      '<div class="md">' + mdToHtml(plan.content || '') + '</div>' +
    '</div>' +
    '<div class="report-section-links"><h4>本计划涉及考点</h4>' +
      (rows || '<div class="muted small">这个计划没有可跳转的考点（旧计划或未指定考点）。</div>') +
    '</div>' +
    actions +
    (matCount.length ? '<div class="muted small" style="margin-top:8px">已纳入左侧 ' + matCount.length + ' 份资料分析报告。</div>' : '');
  root.innerHTML =
    '<div class="modal-mask report-modal-mask"><div class="modal wide report-modal">' +
      '<div class="report-modal-head"><div><h3>' + esc(plan.title || '复习计划') + '</h3>' +
        '<div class="muted small">已自动保存到「我的计划」，考点可直接跳转到课本/题库/抽题/速成课。</div></div>' +
        '<button class="btn small ghost" type="button" id="report-close-top">关闭</button></div>' +
      '<div class="report-modal-body" id="report-modal-body">' + body + '</div>' +
      '<div class="row"><button class="btn" type="button" id="report-close-bottom">关闭</button></div>' +
    '</div></div>';
  const box = $('#report-modal-body');
  if (box) {
    renderMath(box);
    bindReportLinks(box);
    $$('[data-plan-act]', box).forEach((b) => {
      b.onclick = () => {
        const target = b.dataset.planAct;
        if (target === 'lectures') openPlanAction(ids, 'lectures', b.dataset.planLecture || '');
        else openPlanAction(ids, target);
      };
    });
  }
  const close = () => closeReportModal();
  logActivity('report', 'view_plan_report', plan.title || '复习计划', state.view);
  const top = $('#report-close-top');
  const bottom = $('#report-close-bottom');
  if (top) top.onclick = close;
  if (bottom) bottom.onclick = close;
  const mask = root.querySelector('.report-modal-mask');
  if (mask) mask.addEventListener('click', (ev) => { if (ev.target === mask) close(); });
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
          '<div class="chips"><button class="btn small" data-mat-view="' + it.id + '">查看报告</button>' +
          '<button class="btn small danger" data-mat-del="' + it.id + '">删除</button></div>' +
        '</div>').join('')
      : '<div class="empty">还没有分析记录</div>';
    $$('#mat-list [data-mat]', el).forEach((card) => {
      card.onclick = async () => {
        try {
          const it = await api('/api/materials/' + card.dataset.mat);
          openMaterialReportModal([it]);
        } catch (e) { toast(e.message, 'error'); }
      };
    });
    $$('#mat-list [data-mat-view]', el).forEach((b) => {
      b.onclick = async (ev) => {
        ev.stopPropagation();
        try {
          const it = await api('/api/materials/' + b.dataset.matView);
          openMaterialReportModal([it]);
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
  if (state.pendingLecture) {
    const lid = state.pendingLecture;
    state.pendingLecture = null;
    try {
      state.currentLecture = lid;
      state.lectureDetail = await api('/api/lectures/' + lid);
      renderLectureDetail();
      return;
    } catch (e) { toast(e.message, 'error'); }
  }
  if (state.currentLecture && state.lectureDetail) { renderLectureDetail(); return; }
  const r = await api('/api/lectures');
  const lecs = r.lectures;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>速成课</h2>' +
      '<div class="sub">' + lecs.length + ' 讲书面化全稿 · 按讲 / 知识点查看，可让 AI 讲解本讲' +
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
const CS_EMPTY = '我是高数 AI 学习包的 AI 客服。<br>软件怎么用、功能在哪里、API Key 怎么配、分享和问卷怎么完成，都可以问我；<br>有不满或建议，点右上角「反馈 / 申诉」，我会把问题整理成文档提交给开发者。';
const CS_SUGGEST = ['这个软件怎么用？', 'API Key 怎么配置？', '分享任务怎么完成？', '我要反馈一个问题'];

function renderCSPanel() {
  const chat = $('#cs-chat');
  if (!chat) return;
  const msgs = state.cs.messages;
  chat.innerHTML = msgs.length
    ? msgs.map((m) => m.role === 'user'
      ? '<div class="bubble user">' + esc(m.content) + '</div>'
      : '<div class="bubble assistant"><div class="md">' + mdToHtml(m.content) + '</div></div>').join('')
    : '<div class="empty" style="margin:auto;text-align:center;padding:20px 6px;line-height:1.9">' + CS_EMPTY + '</div>';
  chat.scrollTop = chat.scrollHeight;
  renderMath(chat);
  const sug = $('#cs-suggest');
  if (sug) {
    sug.innerHTML = CS_SUGGEST.map((q) => '<button class="chip" type="button" data-cs-q="' + esc(q) + '">' + esc(q) + '</button>').join('');
    $$('#cs-suggest [data-cs-q]').forEach((b) => {
      b.onclick = () => { $('#cs-input').value = b.dataset.csQ; csSend(); };
    });
  }
}

async function csSend() {
  const input = $('#cs-input');
  if (!input) return;
  const q = input.value.trim();
  if (!q || state.cs.sending) return;
  const history = state.cs.messages.slice(-8).map((m) => ({ role: m.role, content: m.content }));
  state.cs.messages.push({ role: 'user', content: q });
  state.cs.messages.push({ role: 'assistant', content: '（正在整理…）' });
  input.value = '';
  state.cs.sending = true;
  renderCSPanel();
  try {
    const r = await api('/api/ai/ask', {
      method: 'POST',
      body: {
        question: q,
        selected_text: '',
        page_context: '当前页面：' + (state.view || ''),
        history,
        mode: 'support',
        session_id: ensureSession(state.cs),
        image: '',
      },
    });
    state.cs.messages[state.cs.messages.length - 1].content = r.answer || '';
  } catch (e) {
    state.cs.messages[state.cs.messages.length - 1].content = '出错了：' + e.message;
  } finally {
    state.cs.sending = false;
    renderCSPanel();
  }
}

let panelZ = 80;

function bringPanelFront(panel) {
  panelZ = Math.min(94, Math.max(80, panelZ + 1));
  panel.style.zIndex = String(panelZ);
}

function initPanelWindow(panel) {
  if (!panel) return;
  const head = panel.querySelector('.ai-panel-head');
  const handles = panel.querySelectorAll('.panel-resize');
  const maxBtn = panel.querySelector('.panel-max-btn');
  if (!head) return;
  let maximized = false;
  let beforeMax = null;
  let desiredLeft = null;
  let desiredTop = null;
  let desiredWidth = null;
  let desiredHeight = null;
  let pinch = null;
  let pinchActive = false;
  let dragCancel = null;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const floatPanel = (captureSize = false) => {
    const r = panel.getBoundingClientRect();
    const wasFloating = panel.classList.contains('floating');
    panel.classList.add('floating');
    panel.style.left = r.left + 'px';
    panel.style.top = r.top + 'px';
    panel.style.width = r.width + 'px';
    panel.style.height = r.height + 'px';
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
    if (!wasFloating || captureSize || desiredWidth == null || desiredHeight == null) {
      desiredLeft = r.left;
      desiredTop = r.top;
      desiredWidth = r.width;
      desiredHeight = r.height;
    }
    return r;
  };
  const setMaxButton = () => {
    if (!maxBtn) return;
    maxBtn.textContent = maximized ? '⤡' : '⤢';
    maxBtn.title = maximized ? '还原窗口' : '最大化窗口';
  };
  const cancelMax = () => {
    if (!maximized) return;
    const r = panel.getBoundingClientRect();
    desiredLeft = r.left;
    desiredTop = r.top;
    desiredWidth = r.width;
    desiredHeight = r.height;
    maximized = false;
    beforeMax = null;
    setMaxButton();
  };
  const resetPanel = () => {
    panel.classList.remove('floating');
    ['left', 'right', 'top', 'bottom', 'width', 'height', 'zIndex'].forEach((k) => panel.style.removeProperty(k));
    desiredLeft = null;
    desiredTop = null;
    desiredWidth = null;
    desiredHeight = null;
    maximized = false;
    beforeMax = null;
    setMaxButton();
  };
  const keepInView = () => {
    if (panel.classList.contains('hidden')) return;
    if (!panel.classList.contains('floating')) return;
    const r = panel.getBoundingClientRect();
    const wantedWidth = desiredWidth != null ? desiredWidth : (parseFloat(panel.style.width) || r.width);
    const wantedHeight = desiredHeight != null ? desiredHeight : (parseFloat(panel.style.height) || r.height);
    const viewportHeight = Math.min(window.innerHeight, window.visualViewport ? window.visualViewport.height : window.innerHeight);
    const width = Math.min(wantedWidth, window.innerWidth - 8);
    const height = Math.min(wantedHeight, viewportHeight - 8);
    const wantedLeft = desiredLeft != null ? desiredLeft : (parseFloat(panel.style.left) || r.left);
    const wantedTop = desiredTop != null ? desiredTop : (parseFloat(panel.style.top) || r.top);
    const left = clamp(wantedLeft, 4, Math.max(4, window.innerWidth - width - 4));
    const top = clamp(wantedTop, 4, Math.max(4, viewportHeight - height - 4));
    panel.style.left = left + 'px';
    panel.style.top = top + 'px';
    panel.style.width = width + 'px';
    panel.style.height = height + 'px';
  };
  window.addEventListener('resize', keepInView);
  window.addEventListener('orientationchange', keepInView);
  if (window.visualViewport) window.visualViewport.addEventListener('resize', keepInView);
  panel.addEventListener('focusout', () => setTimeout(keepInView, 300));
  panel.addEventListener('pointerdown', () => bringPanelFront(panel), true);

  head.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0) return;
    if (ev.target.closest('button, a, input, textarea, select, .panel-resize')) return;
    if (dragCancel) return;
    cancelMax();
    const r = floatPanel();
    const sx = ev.clientX;
    const sy = ev.clientY;
    const left0 = r.left;
    const top0 = r.top;
    ev.preventDefault();
    head.setPointerCapture(ev.pointerId);
    const move = (e) => {
      if (pinchActive) return;
      const left = Math.max(0, Math.min(window.innerWidth - 96, left0 + e.clientX - sx));
      const top = Math.max(0, Math.min(window.innerHeight - 48, top0 + e.clientY - sy));
      desiredLeft = left;
      desiredTop = top;
      panel.style.left = left + 'px';
      panel.style.top = top + 'px';
    };
    const endDrag = (e) => {
      try { head.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
      head.removeEventListener('pointermove', move);
      head.removeEventListener('pointerup', endDrag);
      head.removeEventListener('pointercancel', endDrag);
      dragCancel = null;
      keepInView();
    };
    dragCancel = () => {
      try { head.releasePointerCapture(ev.pointerId); } catch (err) { /* 忽略 */ }
      head.removeEventListener('pointermove', move);
      head.removeEventListener('pointerup', endDrag);
      head.removeEventListener('pointercancel', endDrag);
      dragCancel = null;
      keepInView();
    };
    head.addEventListener('pointermove', move);
    head.addEventListener('pointerup', endDrag);
    head.addEventListener('pointercancel', endDrag);
  });

  handles.forEach((handle) => {
    handle.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      cancelMax();
      const r = floatPanel();
      const sx = ev.clientX;
      const sy = ev.clientY;
      const left0 = r.left;
      const top0 = r.top;
      const w0 = r.width;
      const h0 = r.height;
      const dir = handle.dataset.resize === 'br' ? 'br' : 'bl';
      ev.preventDefault();
      ev.stopPropagation();
      handle.setPointerCapture(ev.pointerId);
      const move = (e) => {
        const minW = Math.min(320, Math.max(220, window.innerWidth * 0.55));
        const minH = Math.min(280, Math.max(160, window.innerHeight * 0.30));
        const maxH = window.innerHeight - top0 - 8;
        let width;
        let left;
        if (dir === 'br') {
          width = clamp(w0 + e.clientX - sx, minW, window.innerWidth - left0 - 8);
          left = left0;
        } else {
          width = clamp(w0 - (e.clientX - sx), minW, Math.min(window.innerWidth - 8, w0 + left0));
          left = left0 + (w0 - width);
        }
        const height = clamp(h0 + (e.clientY - sy), minH, maxH);
        desiredLeft = Math.max(0, left);
        desiredTop = top0;
        desiredWidth = width;
        desiredHeight = height;
        panel.style.left = desiredLeft + 'px';
        panel.style.top = top0 + 'px';
        panel.style.width = width + 'px';
        panel.style.height = height + 'px';
      };
      const up = (e) => {
        try { handle.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
        handle.removeEventListener('pointermove', move);
        handle.removeEventListener('pointerup', up);
        handle.removeEventListener('pointercancel', up);
        keepInView();
      };
      handle.addEventListener('pointermove', move);
      handle.addEventListener('pointerup', up);
      handle.addEventListener('pointercancel', up);
    });
  });

  const endPinch = (e) => {
    if (!pinch) return;
    if (e && e.touches && e.touches.length >= 2) return;
    pinch = null;
    pinchActive = false;
    keepInView();
  };
  panel.addEventListener('touchstart', (e) => {
    if (!e.touches || e.touches.length !== 2) return;
    const t0 = e.touches[0];
    const t1 = e.touches[1];
    const distance = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
    if (!distance) return;
    e.preventDefault();
    if (dragCancel) dragCancel();
    cancelMax();
    const r = floatPanel(true);
    pinch = {
      distance,
      width: r.width,
      height: r.height,
      centerX: r.left + r.width / 2,
      centerY: r.top + r.height / 2,
    };
    pinchActive = true;
  }, { passive: false });
  panel.addEventListener('touchmove', (e) => {
    if (!pinch || !e.touches || e.touches.length < 2) return;
    e.preventDefault();
    const t0 = e.touches[0];
    const t1 = e.touches[1];
    const distance = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
    if (!distance) return;
    const scale = distance / pinch.distance;
    const minW = Math.min(320, Math.max(220, window.innerWidth * 0.55));
    const minH = Math.min(280, Math.max(160, window.innerHeight * 0.30));
    const width = clamp(pinch.width * scale, minW, window.innerWidth - 8);
    const height = clamp(pinch.height * scale, minH, window.innerHeight - 8);
    const left = clamp(pinch.centerX - width / 2, 4, Math.max(4, window.innerWidth - width - 4));
    const top = clamp(pinch.centerY - height / 2, 4, Math.max(4, window.innerHeight - height - 4));
    desiredLeft = left;
    desiredTop = top;
    desiredWidth = width;
    desiredHeight = height;
    panel.style.width = width + 'px';
    panel.style.height = height + 'px';
    panel.style.left = left + 'px';
    panel.style.top = top + 'px';
  }, { passive: false });
  panel.addEventListener('touchend', endPinch, { passive: false });
  panel.addEventListener('touchcancel', endPinch, { passive: false });

  if (maxBtn) {
    maxBtn.addEventListener('click', (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (maximized) {
        if (beforeMax && beforeMax.floating) {
          panel.classList.add('floating');
          panel.style.left = beforeMax.left;
          panel.style.top = beforeMax.top;
          panel.style.width = beforeMax.width;
          panel.style.height = beforeMax.height;
          panel.style.right = 'auto';
          panel.style.bottom = 'auto';
          desiredLeft = beforeMax.desiredLeft;
          desiredTop = beforeMax.desiredTop;
          desiredWidth = beforeMax.desiredWidth;
          desiredHeight = beforeMax.desiredHeight;
        } else {
          panel.classList.remove('floating');
          ['left', 'right', 'top', 'bottom', 'width', 'height'].forEach((k) => panel.style.removeProperty(k));
          desiredLeft = null;
          desiredTop = null;
          desiredWidth = null;
          desiredHeight = null;
        }
        maximized = false;
        beforeMax = null;
        setMaxButton();
        keepInView();
        return;
      }
      beforeMax = {
        floating: panel.classList.contains('floating'),
        left: panel.style.left,
        top: panel.style.top,
        width: panel.style.width,
        height: panel.style.height,
        desiredLeft,
        desiredTop,
        desiredWidth,
        desiredHeight,
      };
      panel.classList.add('floating');
      panel.style.left = '8px';
      panel.style.top = '8px';
      panel.style.width = (window.innerWidth - 16) + 'px';
      panel.style.height = (window.innerHeight - 16) + 'px';
      panel.style.right = 'auto';
      panel.style.bottom = 'auto';
      desiredLeft = 8;
      desiredTop = 8;
      desiredWidth = window.innerWidth - 16;
      desiredHeight = window.innerHeight - 16;
      maximized = true;
      setMaxButton();
      bringPanelFront(panel);
    });
  }

  head.addEventListener('dblclick', (ev) => {
    if (ev.target.closest('button, a, input, textarea, select')) return;
    resetPanel();
    toast('已恢复右侧停靠', 'success');
  });
}
function toggleCSPanel(open) {
  const panel = $('#cs-panel');
  if (!panel) return;
  if (open === undefined) open = panel.classList.contains('hidden');
  if (open) {
    // 两个面板可以同时打开；各自独立停靠或拖动
    renderCSPanel();
  }
  panel.classList.toggle('hidden', !open);
  document.body.classList.toggle('cs-open', open);
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.toggle('hidden', open || !state.token);
  if (open && !window.matchMedia('(max-width: 920px)').matches) {
    setTimeout(() => { const inp = $('#cs-input'); if (inp) inp.focus(); }, 60);
  }
}

function initCSPanel() {
  if (!$('#cs-panel')) return;
  initPanelWindow($('#cs-panel'));
  $('#cs-fab').onclick = () => toggleCSPanel(true);
  $('#cs-close').onclick = () => toggleCSPanel(false);
  const csHistoryBtn = $('#cs-history-btn');
  if (csHistoryBtn) csHistoryBtn.onclick = () => openAIHistory('support');
  $('#cs-new').onclick = () => { state.cs.messages = []; state.cs.sessionId = newAISessionId(); renderCSPanel(); };
  $('#cs-send').onclick = csSend;
  const input = $('#cs-input');
  if (input) input.onkeydown = (ev) => {
    if (ev.key !== 'Enter' || ev.shiftKey) return;
    if (ev.isComposing || ev.keyCode === 229) return;
    ev.preventDefault();
    csSend();
  };
  $('#cs-feedback-btn').onclick = () => {
    const msgs = state.cs.messages.filter((m) => m.role === 'user' && String(m.content || '').indexOf('（正在整理') === -1);
    openFeedbackComposer(msgs.length ? String(msgs[msgs.length - 1].content || '') : '');
  };
  renderCSPanel();
}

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
      ? '问软件怎么用、某个功能在哪里…（Enter 发送，Shift+Enter 换行）'
      : '选中正文后点「引用问 AI」，或直接输入问题…（Enter 发送，Shift+Enter 换行）';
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
    // 手机/小屏不自动弹键盘，给拖动和调整窗口留出空间。
    if (!window.matchMedia('(max-width: 920px)').matches) {
      setTimeout(() => { const inp = $('#ai-input'); if (inp) inp.focus(); }, 60);
    }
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
  initPanelWindow($('#ai-panel'));
  $('#ai-fab').onclick = () => toggleAIPanel(true);
  $('#ai-close').onclick = () => toggleAIPanel(false);
  const aiHistoryBtn = $('#ai-history-btn');
  if (aiHistoryBtn) aiHistoryBtn.onclick = () => openAIHistory('teacher');
  $('#ai-new').onclick = () => {
    state.ai.messages = [];
    state.ai.sessionId = newAISessionId();
    if (state.ai.saved) state.ai.saved[state.ai.mode] = [];
    state.ai.quote = '';
    state.ai.image = '';
    $('#ai-input').value = '';
    renderAIPanel();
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
      if (ev.key !== 'Enter' || ev.shiftKey) return;
      if (ev.isComposing || ev.keyCode === 229) return;
      ev.preventDefault();
      aiSend();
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
        mode: 'teacher',
        session_id: ensureSession(state.ai),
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
      const sentTip = r.platform_sent === false
        ? '已保存在本机，但平台发送失败；请检查网络后重试，或直接进 QQ 群反馈。'
        : '已提交给开发者：#' + r.ticket.id + '「' + esc(r.ticket.title) + '」。开发者会在「管理后台 → 反馈 / 申诉」看到这份文档。';
      msg('<div class="notice ' + (r.platform_sent === false ? 'red' : 'green') + '" style="margin-top:8px">' + sentTip + '</div>');
      $('#fb-preview-wrap').classList.add('hidden');
      toast(r.platform_sent === false ? '已保存，平台发送失败' : '已提交给开发者', r.platform_sent === false ? 'error' : 'success');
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
  refreshKeyHint();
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
        '<button class="btn" id="quick-guide" type="button">查看注册图解</button>' +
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
  const quickGuide = $('#quick-guide');
  if (quickGuide) quickGuide.onclick = () => openDeepSeekKeyGuide(false);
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
  const planLine = u.is_admin ? '管理员' : '免费使用';
  const passwordCard = state.platformMode
    ? '<div class="card"><h3>账号密码</h3><p class="muted small">账号、密码和授权由主机账号服务管理，本机不保存密码。当前本地版请使用注册时的账号登录。</p></div>'
    : '<div class="card"><h3>修改密码</h3>' +
        '<form id="pwd-form">' +
          '<label>原密码<input type="password" id="pwd-old" required autocomplete="current-password"></label>' +
          '<label>新密码（至少 6 位）<input type="password" id="pwd-new" required autocomplete="new-password"></label>' +
          '<button type="submit" class="btn primary">修改密码</button>' +
        '</form>' +
        '<p class="muted small" style="margin-top:8px">修改密码后，其他设备上的登录会被注销（当前设备保留）。忘记密码时，在登录页用注册时填的密保问题重置。</p>' +
      '</div>';
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>账号与设备</h2><div class="sub">单设备登录 · 密码与设备安全</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>账号信息</h3>' +
        '<div class="kv"><span>用户名</span><span>' + esc(u.username) + '</span></div>' +
        '<div class="kv"><span>邮箱</span><span>' + esc(u.email || '未填写') + '</span></div>' +
        '<div class="kv"><span>套餐</span><span>' + esc(planLine) + '</span></div>' +
        (state.platformMode ? '' : '<div class="kv"><span>下次下单减免</span><span>' + (u.discount_percent || 0) + '%</span></div>') +
        '<div class="kv"><span>当前设备</span><span>' + esc(dev.device_name || '未知') + '</span></div>' +
      '</div>' +
      passwordCard +
    '</div>' +
    '<div class="card"><h3>单设备登录说明</h3>' +
      '<p class="muted small">同一账号同时只能在一台设备登录。在另一台设备登录时，系统会提示并强制下线原设备。这样能防止账号被多人共用；请勿把账号密码或 API Key 转发给他人。</p>' +
      '<button class="btn danger" id="btn-account-logout">退出登录</button>' +
    '</div>';
  const pwdForm = $('#pwd-form');
  if (pwdForm) pwdForm.onsubmit = async (ev) => {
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

/* ============================================================ 邀请与反馈 */
async function viewBilling() {
  if (state.platformMode) {
    $('#main').innerHTML = '<div class="page-head"><div><h2>邀请与反馈</h2><div class="sub">账号、注册分享和邀请关系由主机账号服务管理</div></div></div>' +
      '<div class="card"><div class="empty">本地版不维护独立的邀请码或邀请关系；注册前的分享要求和问卷请在登录/注册流程中完成。反馈可通过右下角「AI 客服」提交。</div></div>';
    return;
  }
  const [pl, ref] = await Promise.all([
    api('/api/billing/plans'), api('/api/billing/referral'),
  ]);
  const u = pl.user;
  const g = pl.growth || {};
  if (state.user) {
    state.user = Object.assign({}, state.user, {
      is_active: u.is_active,
      plan: u.plan,
      plan_expires_at: u.plan_expires_at,
      referral_code: u.referral_code,
    });
    updateChip();
  }
  const inviteLink = location.origin + '/?ref=' + encodeURIComponent(u.referral_code || '');
  const shareRaw = g.share_link || ('/s/' + (u.referral_code || ''));
  const shareLink = /^https?:\/\//.test(shareRaw) ? shareRaw : (location.origin + shareRaw);
  const needShare = g.share_required || 3;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>邀请与反馈</h2>' +
      '<div class="sub">软件本身免费；AI 功能由你配置自己的 API Key，token 费用由服务商按实际用量收取</div></div></div>' +
    '<div class="card"><h3>邀请同学</h3>' +
      '<div class="kv"><span>我的邀请码</span><span class="code-box">' + esc(u.referral_code || '') + '</span></div>' +
      '<div class="kv"><span>邀请链接</span><span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="code-box" style="font-size:12px">' + esc(inviteLink) + '</span><button class="btn small" id="btn-copy-invite">复制</button></span></div>' +
      '<p class="muted small">把邀请链接发给同学，对方注册后就会出现在下方「我邀请的人」里。</p>' +
      '<div class="chips"><button class="btn small danger" id="btn-logout-billing">退出登录</button></div>' +
    '</div>' +
    '<div class="card"><h3>分享进度</h3>' +
      '<div class="kv"><span>分享链接被独立访客打开</span><span>' + (g.share_visits || 0) + ' / ' + needShare + '</span></div>' +
      (g.share_url_configured
        ? '<div class="kv"><span>我的分享链接</span><span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="code-box" style="font-size:12px">' + esc(shareLink) + '</span><button class="btn small" id="btn-copy-share">复制</button></span></div>'
        : '<div class="notice">管理员还没配置问卷/介绍链接；配置后才能使用分享链接。</div>') +
      (!g.public_base_url ? '<p class="muted small">分享链接默认用当前访问地址；如果同学打不开，请在管理后台设置公网地址。</p>' : '') +
      '<div class="chips"><button class="btn small" id="btn-growth-refresh">刷新状态</button></div>' +
    '</div>' +
    '<div class="card"><h3>反馈建议</h3>' +
      '<p class="muted small">软件用法、配置、报错或建议，请点右下角「AI 客服」→「反馈 / 申诉」提交。免 API Key 也能使用离线帮助。</p>' +
    '</div>' +
    '<div class="card"><h3>我邀请的人</h3>' +
      (ref.invited.length
        ? '<table class="data"><thead><tr><th>用户名</th><th>注册时间</th></tr></thead><tbody>' +
          ref.invited.map((x) => '<tr><td>' + esc(x.username) + '</td><td>' + esc(String(x.created_at || '').slice(0, 10)) + '</td></tr>').join('') +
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
      toast('状态已刷新', 'success');
      if (state.view === 'billing') viewBilling();
    } catch (e) { toast(e.message, 'error'); }
  };
  $('#btn-logout-billing').onclick = async () => {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
    logoutLocal();
  };
}

/* ============================================================ 管理后台 */
function insertMarkdownAtCursor(textarea, kind) {
  if (!textarea) return;
  const start = textarea.selectionStart || 0;
  const end = textarea.selectionEnd || 0;
  const selected = textarea.value.slice(start, end);
  const specs = {
    h2: { before: '\n## ', after: '\n', placeholder: '小标题' },
    bold: { before: '**', after: '**', placeholder: '加粗文字' },
    list: { before: '\n- ', after: '\n', placeholder: '列表项' },
    link: { before: '[', after: '](https://)', placeholder: '链接文字' },
    image: { before: '![', after: '](https://)', placeholder: '图片说明' },
  };
  const spec = specs[kind];
  if (!spec) return;
  const text = selected || spec.placeholder;
  textarea.value = textarea.value.slice(0, start) + spec.before + text + spec.after + textarea.value.slice(end);
  const cursor = start + spec.before.length + text.length;
  textarea.focus();
  textarea.selectionStart = textarea.selectionEnd = cursor;
  textarea.dispatchEvent(new Event('input', { bubbles: true }));
}

async function viewAdmin() {
  const [ov, orders, fb, codes, sup, gro, surveys, act, ailog, intro] = await Promise.all([
    api('/api/admin/overview'), api('/api/admin/orders?status=pending'),
    api('/api/admin/feedback?status=pending'), api('/api/admin/codes'),
    api('/api/admin/support/tickets'), api('/api/admin/growth'), api('/api/admin/surveys'),
    api('/api/admin/activity?limit=100&days=30'), api('/api/admin/ai-history?limit=100'),
    api('/api/admin/intro'),
  ]);
  const growthCfg = gro.growth || {};
  const growthCounts = gro.counts || {};
  const surveyLabels = { source: '来源', purpose: '用途', usage_mode: '使用方式', improve: '希望功能' };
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
        '<label>使用前转发人数（3–5）<input type="number" id="growth-share-required" min="3" max="5" value="' + (growthCfg.share_required || 3) + '"></label>' +
      '</div>' +
      '<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="growth-gate-enabled" style="width:auto"' + (growthCfg.access_gate_enabled !== false ? ' checked' : '') + '> 开启「使用前必须转发 + 填问卷」门槛</label>' +
      '<label>分享后跳转的固定链接（小红书/视频/问卷/产品介绍）<input id="growth-share-url" placeholder="https://…" value="' + esc(growthCfg.share_url || '') + '"></label>' +
      '<label>公网地址（可选，用于生成分享链接）<input id="growth-public-base" placeholder="例如 https://你的域名 或 http://公网IP:8000" value="' + esc(growthCfg.public_base_url || '') + '"></label>' +
      '<div class="chips" style="margin-top:8px">' +
        '<button class="btn primary" id="btn-growth-save" type="button">保存设置</button>' +
        '<button class="btn" id="btn-convert-test" type="button"' + ((growthCounts.test_users || 0) ? '' : ' disabled') + '>把测试服全部转为普通用户</button>' +
      '</div><div id="growth-msg"></div>' +
    '</div>' +
    '<div class="card">' +
      '<h3>介绍文章（分享落地页）</h3>' +
      '<p class="muted small">用户打开 <code>/s/邀请码</code> 后会跳到这篇文章。修改后点保存，手机和电脑都会看到新内容。</p>' +
      '<div class="grid cols-2">' +
        '<label>文章标题<input id="intro-title" value="' + esc(intro.title || '') + '"></label>' +
        '<label>副标题<input id="intro-subtitle" value="' + esc(intro.subtitle || '') + '"></label>' +
        '<label>封面图 URL（可选）<input id="intro-cover" placeholder="https://…" value="' + esc(intro.cover || '') + '"></label>' +
        '<label>分享描述（用于微信/浏览器摘要）<input id="intro-share-desc" value="' + esc(intro.share_desc || '') + '"></label>' +
      '</div>' +
      '<label style="margin-top:10px">正文（Markdown）' +
        '<div class="chips" style="margin:6px 0">' +
          '<button class="btn small" type="button" data-md-insert="h2">小标题</button>' +
          '<button class="btn small" type="button" data-md-insert="bold">加粗</button>' +
          '<button class="btn small" type="button" data-md-insert="list">列表</button>' +
          '<button class="btn small" type="button" data-md-insert="link">链接</button>' +
          '<button class="btn small" type="button" data-md-insert="image">图片</button>' +
        '</div>' +
        '<textarea id="intro-body" style="min-height:330px;font-family:ui-monospace,Consolas,monospace">' + esc(intro.body || '') + '</textarea>' +
      '</label>' +
      '<div class="grid cols-2">' +
        '<label>在线使用按钮文字<input id="intro-cta-text" value="' + esc(intro.cta_text || '') + '"></label>' +
        '<label>在线使用按钮链接<input id="intro-cta-url" value="' + esc(intro.cta_url || '/') + '"></label>' +
        '<label>下载按钮文字<input id="intro-download-text" value="' + esc(intro.download_text || '') + '"></label>' +
        '<label>下载按钮链接<input id="intro-download-url" value="' + esc(intro.download_url || '/download/windows') + '"></label>' +
      '</div>' +
      '<label style="margin-top:8px">联系方式（QQ 群 / 微信等，换行显示）<textarea id="intro-contact" style="min-height:64px">' + esc(intro.contact || '') + '</textarea></label>' +
      '<div class="chips" style="margin-top:8px">' +
        '<button class="btn primary" id="btn-intro-save" type="button">保存介绍文章</button>' +
        '<a class="btn" href="/intro" target="_blank" rel="noopener">打开预览</a>' +
      '</div>' +
      '<div class="muted small" style="margin-top:8px">支持 Markdown：<code>## 小标题</code>、<code>- 列表</code>、<code>**加粗**</code>、<code>[文字](链接)</code>、<code>![图片](链接)</code>。原始 HTML 会被转义。</div>' +
    '</div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>用户学习日志（最近 30 天）</h3>' +
        '<p class="muted small">记录打开的页面、学习动作、资料/计划/子窗口操作；最新在前。</p>' +
        (act.items.length
          ? act.items.slice(0, 60).map((e) => '<div class="kv"><span><strong>' + esc(e.username) + '</strong> · ' +
              '<span class="tag gray">' + esc(e.kind) + '</span> ' + esc(e.action) +
              (e.detail ? ' · ' + esc(String(e.detail).slice(0, 160)) : '') +
              '</span><span class="muted small">' + esc(String(e.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
          : '<div class="empty">暂无学习日志</div>') +
      '</div>' +
      '<div class="card"><h3>AI 对话日志（最近 100 条）</h3>' +
        '<p class="muted small">AI 老师 / AI 客服的用户问题和回答都会保存；更完整的按用户报告见「学习报告」页面。</p>' +
        (ailog.items.length
          ? ailog.items.slice(0, 60).map((m) => '<div class="kv"><span><strong>' + esc(m.username) + '</strong> ' +
              '<span class="tag ' + (m.mode === 'support' ? 'green' : 'amber') + '">' + (m.mode === 'support' ? '客服' : '老师') + '</span> ' +
              (m.role === 'user' ? '问' : '答') + '：' + esc(String(m.content || '').slice(0, 220)) +
              '</span><span class="muted small">' + esc(String(m.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
          : '<div class="empty">暂无 AI 对话日志</div>') +
      '</div>' +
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
    '<div class="card"><h3>使用前问卷</h3>' +
      (surveys.items.length
        ? surveys.items.map((s) => '<div class="kv"><span><strong>' + esc(s.username) + '</strong> · ' +
            Object.entries(s.answers || {}).filter(([, v]) => v).map(([k, v]) => esc(surveyLabels[k] || k) + '：' + esc(v)).join(' · ') +
            '</span><span class="muted small">' + esc(String(s.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
        : '<div class="empty">还没有问卷回复</div>') +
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
          access_gate_enabled: $('#growth-gate-enabled').checked,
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
  $$('#main [data-md-insert]').forEach((b) => {
    b.onclick = () => insertMarkdownAtCursor($('#intro-body'), b.dataset.mdInsert);
  });
  $('#btn-intro-save').onclick = async () => {
    const btn = $('#btn-intro-save');
    btn.disabled = true;
    try {
      await api('/api/admin/intro', {
        method: 'PUT',
        body: {
          title: $('#intro-title').value.trim(),
          subtitle: $('#intro-subtitle').value.trim(),
          cover: $('#intro-cover').value.trim(),
          body: $('#intro-body').value,
          cta_text: $('#intro-cta-text').value.trim(),
          cta_url: $('#intro-cta-url').value.trim(),
          download_text: $('#intro-download-text').value.trim(),
          download_url: $('#intro-download-url').value.trim(),
          contact: $('#intro-contact').value.trim(),
          share_desc: $('#intro-share-desc').value.trim(),
        },
      });
      toast('介绍文章已保存，/intro 已更新', 'success');
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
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

/* ============================================================ 文件拖入考情分析 */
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
    if (!input || !form) { toast('当前页面不在考情分析，无法接收文件', 'error'); return; }
    const files = ev.dataTransfer && ev.dataTransfer.files ? Array.from(ev.dataTransfer.files) : [];
    if (!files.length) return;
    addMaterialFiles(files);
    toast('已接收 ' + files.length + ' 个文件，开始分析…', 'success');
    if (form.requestSubmit) form.requestSubmit();
    else form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
  });
  document.addEventListener('dragend', () => setOverlay(false));
}

/* ============================================================ 文件拖入自定义题库 */
function bindBankFileDrop() {
  const setOverlay = (show) => {
    const overlay = $('#bank-drop-overlay');
    if (overlay) overlay.classList.toggle('hidden', !show);
  };
  const inAIPanel = (target) => !!(target && target.closest && target.closest('#ai-panel'));
  const hasFiles = (ev) => {
    const types = ev.dataTransfer && ev.dataTransfer.types ? Array.from(ev.dataTransfer.types) : [];
    return types.includes('Files');
  };
  document.addEventListener('dragover', (ev) => {
    if (!$('#bank-drop-overlay')) return;
    if (inAIPanel(ev.target)) { setOverlay(false); return; }
    if (!hasFiles(ev)) return;
    const btn = $('#btn-custom-upload');
    if (btn && btn.disabled) return;
    ev.preventDefault();
    if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
    setOverlay(true);
  });
  document.addEventListener('dragleave', (ev) => {
    if (!ev.relatedTarget) setOverlay(false);
  });
  document.addEventListener('drop', (ev) => {
    if (!$('#bank-drop-overlay')) return;
    if (inAIPanel(ev.target)) return;
    if (!hasFiles(ev)) return;
    ev.preventDefault();
    setOverlay(false);
    const btn = $('#btn-custom-upload');
    if (btn && btn.disabled) { toast('正在切题，请等当前上传完成再拖入', 'error'); return; }
    const files = ev.dataTransfer && ev.dataTransfer.files ? Array.from(ev.dataTransfer.files) : [];
    if (!files.length) return;
    const accepted = addCustomFiles(files);
    if (!accepted.length) return;
    toast('已接收 ' + files.length + ' 个文件，开始智能切题…', 'success');
    if (btn) btn.click();
  });
  document.addEventListener('dragend', () => setOverlay(false));
}

async function viewPack() {
  const main = $('#main');
  main.innerHTML = '<div class="empty"><span class="spinner"></span>正在检查教材包…</div>';
  let st;
  try {
    st = await api('/api/pack/status');
  } catch (e) {
    main.innerHTML = '<div class="page-head"><div><h2>教材包</h2><div class="sub">只更新教材内容，不重新下载软件本体。</div></div></div>' +
      '<div class="card"><div class="notice red">检查教材包失败：' + esc(e.message || e) + '</div>' +
      '<button class="btn" id="btn-pack-refresh" type="button">重试</button></div>';
    const retry = $('#btn-pack-refresh');
    if (retry) retry.onclick = () => viewPack();
    return;
  }
  const mb = (n) => (Number(n || 0) / 1048576).toFixed(1) + ' MB';
  const version = st.remote_version || '未知';
  const changed = Number(st.changed_files || 0);
  const changedText = changed ? ('需要下载 ' + changed + ' 个变化文件，约 ' + mb(st.download_bytes)) : '当前内容已是最新';
  main.innerHTML =
    '<div class="page-head"><div><h2>教材包</h2>' +
      '<div class="sub">教材包更新只下载变化的题库、知识点、课图和讲义，不需要重新下载完整软件。</div></div></div>' +
    '<div class="card">' +
      '<h3>当前教材包</h3>' +
      '<div class="grid cols-2">' +
        '<div><strong>版本</strong><div class="muted small">远端 ' + esc(version) + (st.installed_version ? '，上次更新 ' + esc(st.installed_version) : '') + '</div></div>' +
        '<div><strong>状态</strong><div class="muted small">' + esc(changedText) + '</div></div>' +
      '</div>' +
      (st.active_pack ? '<p class="muted small">当前使用外部 pack：' + esc(st.active_pack) + '</p>' : '<p class="muted small">当前使用内置内容；更新内容会写入本机数据目录，不会改软件本体。</p>') +
      '<div class="chips" style="margin-top:12px">' +
        '<button class="btn primary" id="btn-pack-update" type="button" ' + (changed ? '' : 'disabled') + '>更新教材包</button>' +
        '<button class="btn" id="btn-pack-refresh" type="button">重新检查</button>' +
      '</div>' +
      '<div id="pack-msg" style="margin-top:10px"></div>' +
    '</div>' +
    '<div class="card"><h3>说明</h3><p class="muted small">题库、知识点、页图、速成讲义等放进了独立的教材包。' +
      '以后这些内容变化只更新变化文件；AI 老师、界面、Python 引擎等软件本体变化仍然需要完整安装包。' +
      '更新完成后重新打开软件即可生效。</p></div>';
  $('#btn-pack-refresh').onclick = () => viewPack();
  $('#btn-pack-update').onclick = async () => {
    const btn = $('#btn-pack-update');
    const msg = $('#pack-msg');
    if (btn) { btn.disabled = true; btn.textContent = '正在更新…'; }
    if (msg) msg.innerHTML = '<div class="notice">正在下载并校验变化的教材文件，请不要关闭软件…</div>';
    try {
      const r = await api('/api/pack/update', { method: 'POST' });
      if (r && r.ok) {
        if (msg) msg.innerHTML = '<div class="notice green">' + esc(r.message || '教材包更新完成') +
          (r.updated ? '（' + esc(String(r.updated)) + ' 个文件，' + esc(mb(r.bytes)) + '）' : '') + '</div>';
        if (r.updated) setTimeout(() => { location.reload(); }, 1500);
        else viewPack();
      } else {
        if (msg) msg.innerHTML = '<div class="notice red">' + esc((r && (r.message || r.error)) || '更新失败') + '</div>';
        if (btn) { btn.disabled = false; btn.textContent = '更新教材包'; }
      }
    } catch (e) {
      if (msg) msg.innerHTML = '<div class="notice red">更新失败：' + esc(e.message || e) + '</div>';
      if (btn) { btn.disabled = false; btn.textContent = '更新教材包'; }
    }
  };
}

/* ============================================================ 拍照扫描 */
let scanRuntime = null;
let scanPageBlobUrl = '';
let scanOriginalBlobUrl = '';
let scanBusy = false;
let scanRequestSeq = 0;

function base64ToBlob(base64, mime) {
  const binary = atob(base64 || '');
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new Blob([bytes], { type: mime || 'image/jpeg' });
}

function revokeScanPage() {
  if (scanPageBlobUrl) {
    try { URL.revokeObjectURL(scanPageBlobUrl); } catch (e) { /* ignore */ }
    scanPageBlobUrl = '';
  }
}

function revokeScanOriginal() {
  if (scanOriginalBlobUrl) {
    try { URL.revokeObjectURL(scanOriginalBlobUrl); } catch (e) { /* ignore */ }
    scanOriginalBlobUrl = '';
  }
}

function revokeScanImages() {
  revokeScanPage();
  revokeScanOriginal();
}

function scanQuadPoints(quad) {
  return (quad || []).map((p) => {
    const x = Math.max(0, Math.min(1, Number(p.x || 0)));
    const y = Math.max(0, Math.min(1, Number(p.y || 0)));
    return x.toFixed(4) + ',' + y.toFixed(4);
  }).join(' ');
}

function scanDefaultCorners() {
  return [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }];
}

function scanCornerCopy(corners) {
  const src = (Array.isArray(corners) && corners.length === 4) ? corners : scanDefaultCorners();
  return src.map((p) => ({ x: Number(p.x || 0), y: Number(p.y || 0) }));
}

function scanAutoBoxesFromCandidates(candidates) {
  return (candidates || []).map((c, idx) => {
    const box = c.box || { x0: 0, y0: 0, x1: 1, y1: 1 };
    const quad = Array.isArray(c.quad) && c.quad.length === 4 ? c.quad : [
      { x: box.x0, y: box.y0 }, { x: box.x1, y: box.y0 },
      { x: box.x1, y: box.y1 }, { x: box.x0, y: box.y1 },
    ];
    const item = {
      ...box,
      quad,
      text: c.text || '',
      title: c.title || ('题目 ' + (idx + 1)),
      selected: false,
    };
    scanRefreshAutoBox(item);
    return item;
  });
}

function scanQuadFromBox(box, kind) {
  if (kind === 'manual') {
    return [
      { x: Number(box.x0), y: Number(box.y0) },
      { x: Number(box.x1), y: Number(box.y0) },
      { x: Number(box.x1), y: Number(box.y1) },
      { x: Number(box.x0), y: Number(box.y1) },
    ];
  }
  if (Array.isArray(box.quad) && box.quad.length === 4) return box.quad;
  return scanQuadFromBox(box, 'manual');
}

function scanRefreshAutoBox(box) {
  const quad = Array.isArray(box.quad) && box.quad.length === 4 ? box.quad : null;
  if (!quad) return;
  const xs = quad.map((p) => Number(p.x || 0));
  const ys = quad.map((p) => Number(p.y || 0));
  box.x0 = Math.min(...xs);
  box.y0 = Math.min(...ys);
  box.x1 = Math.max(...xs);
  box.y1 = Math.max(...ys);
}

function scanActiveBox(r) {
  if (!r || !r.editing) return null;
  const list = r.editing.kind === 'manual' ? r.manualBoxes : r.autoBoxes;
  const box = list && list[r.editing.idx];
  if (!box) return null;
  return { kind: r.editing.kind, idx: r.editing.idx, box };
}

function scanSelectedCount(r) {
  return (r.autoBoxes || []).filter((b) => b.selected).length;
}

function scanManualClone(boxes) {
  return (boxes || []).map((b) => ({
    x0: Number(b.x0), y0: Number(b.y0), x1: Number(b.x1), y1: Number(b.y1),
    text: b.text || '', title: b.title || '',
  }));
}

function scanManualSnapshot(r) {
  return scanManualClone(r && r.manualBoxes);
}

function scanManualSame(a, b) {
  return JSON.stringify(a || []) === JSON.stringify(b || []);
}

function scanHistoryInit(r) {
  if (!r) return;
  if (!r.history || !Array.isArray(r.history.undo) || !Array.isArray(r.history.redo)) {
    r.history = { undo: [], redo: [] };
  }
}

function scanUpdateHistoryUi(r) {
  if (!r) return;
  scanHistoryInit(r);
  const undo = $('#scan-undo');
  const redo = $('#scan-redo');
  if (undo) {
    undo.disabled = !r.history.undo.length;
    undo.title = r.history.undo.length ? '撤回上一步（可撤回 ' + r.history.undo.length + ' 步）' : '没有可撤回的操作';
  }
  if (redo) {
    redo.disabled = !r.history.redo.length;
    redo.title = r.history.redo.length ? '反撤回（可反撤回 ' + r.history.redo.length + ' 步）' : '没有可反撤回的操作';
  }
}

function scanHistoryCommit(r, before) {
  if (!r) return;
  scanHistoryInit(r);
  if (scanManualSame(before, scanManualSnapshot(r))) return;
  r.history.undo.push(before);
  if (r.history.undo.length > 80) r.history.undo.shift();
  r.history.redo = [];
  scanUpdateHistoryUi(r);
}

function scanHistoryRestore(r, snapshot) {
  if (!r) return;
  r.manualBoxes = scanManualClone(snapshot);
  if (r.editing && r.editing.kind === 'manual' && r.editing.idx >= r.manualBoxes.length) {
    r.editing = null;
  }
  renderScanOverlay();
  renderScanBoxList();
}

function scanManualUndo(r) {
  if (!r) return;
  scanHistoryInit(r);
  if (!r.history.undo.length) return;
  const current = scanManualSnapshot(r);
  const prev = r.history.undo.pop();
  r.history.redo.push(current);
  if (r.history.redo.length > 80) r.history.redo.shift();
  scanHistoryRestore(r, prev);
  scanUpdateHistoryUi(r);
}

function scanManualRedo(r) {
  if (!r) return;
  scanHistoryInit(r);
  if (!r.history.redo.length) return;
  const current = scanManualSnapshot(r);
  const next = r.history.redo.pop();
  r.history.undo.push(current);
  if (r.history.undo.length > 80) r.history.undo.shift();
  scanHistoryRestore(r, next);
  scanUpdateHistoryUi(r);
}

function scanManualDelete(r, idx) {
  if (!r) return;
  const i = Number(idx);
  if (!(i >= 0 && i < r.manualBoxes.length)) return;
  const before = scanManualSnapshot(r);
  r.manualBoxes.splice(i, 1);
  if (r.editing && r.editing.kind === 'manual') {
    if (r.editing.idx === i) r.editing = null;
    else if (r.editing.idx > i) r.editing.idx -= 1;
  }
  scanHistoryCommit(r, before);
  scanUpdateHistoryUi(r);
  renderScanOverlay();
  renderScanBoxList();
}

function scanBeginEdit(kind, idx) {
  if (!scanRuntime) return;
  scanRuntime.editing = { kind, idx: Number(idx) };
  renderScanOverlay();
  renderScanBoxList();
  const wrap = $('#scan-page-wrap');
  if (wrap && wrap.scrollIntoView) {
    try { wrap.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) { wrap.scrollIntoView(); }
  }
}

function setScanStatus(html, kind) {
  const box = $('#scan-status');
  if (!box) return;
  box.className = 'muted small' + (kind === 'error' ? ' scan-status-error' : '');
  box.innerHTML = html || '';
}

function scanBoxStyle(box) {
  return 'left:' + (Number(box.x0) * 100).toFixed(2) + '%;top:' + (Number(box.y0) * 100).toFixed(2) +
    '%;width:' + ((Number(box.x1) - Number(box.x0)) * 100).toFixed(2) +
    '%;height:' + ((Number(box.y1) - Number(box.y0)) * 100).toFixed(2) + '%;';
}

function scanEditOverlayHtml(active) {
  if (!active) return '';
  const quad = scanQuadFromBox(active.box, active.kind);
  let html = '';
  quad.forEach((p, idx) => {
    html += '<div class="scan-handle" data-edit-handle="' + idx + '" style="left:' +
      (Number(p.x || 0) * 100).toFixed(2) + '%;top:' +
      (Number(p.y || 0) * 100).toFixed(2) + '%;"></div>';
  });
  const tip = active.kind === 'manual' ? '拖框体平移 · 拖四角调整' : '拖动四角调整';
  html += '<div class="scan-edit-tip"><span>' + tip + '</span>' +
    (active.kind === 'manual' ? '<button class="btn small danger" type="button" id="scan-edit-delete">删除框</button>' : '') +
    '<button class="btn small primary" type="button" id="scan-edit-done">完成</button></div>';
  return html;
}

function renderScanOverlay() {
  const overlay = $('#scan-overlay');
  if (!overlay || !scanRuntime) return;
  overlay.classList.toggle('auto-mode', scanRuntime.mode === 'auto');
  const active = scanActiveBox(scanRuntime);
  let html = '';
  if (scanRuntime.mode === 'auto') {
    let svg = '<svg class="scan-svg" viewBox="0 0 1 1" preserveAspectRatio="none">';
    scanRuntime.autoBoxes.forEach((box, idx) => {
      const quad = scanQuadFromBox(box, 'auto');
      const editing = active && active.kind === 'auto' && active.idx === idx;
      svg += '<polygon class="scan-quad' + (box.selected ? ' selected' : '') +
        (editing ? ' editing' : '') + '" data-auto-box="' + idx + '" points="' + scanQuadPoints(quad) +
        '" vector-effect="non-scaling-stroke"><title>点击选择或取消这道题</title></polygon>';
    });
    html = svg + '</svg>';
    if (active && active.kind === 'auto') html += scanEditOverlayHtml(active);
  } else {
    scanRuntime.manualBoxes.forEach((box, idx) => {
      const editing = active && active.kind === 'manual' && active.idx === idx;
      html += '<div class="scan-box manual' + (editing ? ' editing' : '') +
        '" data-manual-box="' + idx + '" style="' + scanBoxStyle(box) + '"></div>';
    });
    if (active && active.kind === 'manual') html += scanEditOverlayHtml(active);
  }
  overlay.innerHTML = html;
  const autoBoxes = $$('[data-auto-box]', overlay);
  autoBoxes.forEach((el) => {
    el.onclick = (ev) => {
      ev.stopPropagation();
      const idx = Number(el.dataset.autoBox);
      const box = scanRuntime.autoBoxes[idx];
      if (!box) return;
      box.selected = !box.selected;
      renderScanOverlay();
      renderScanBoxList();
    };
  });
  const done = $('#scan-edit-done', overlay);
  if (done) {
    done.onclick = (ev) => {
      ev.stopPropagation();
      if (!scanRuntime) return;
      scanRuntime.editing = null;
      renderScanOverlay();
      renderScanBoxList();
    };
  }
  const del = $('#scan-edit-delete', overlay);
  if (del) {
    del.onclick = (ev) => {
      ev.stopPropagation();
      if (!scanRuntime) return;
      const activeBox = scanActiveBox(scanRuntime);
      if (activeBox && activeBox.kind === 'manual') scanManualDelete(scanRuntime, activeBox.idx);
    };
  }
}

function renderScanBoxList() {
  const box = $('#scan-box-list');
  if (!box || !scanRuntime) return;
  if (scanRuntime.mode === 'auto') {
    if (!scanRuntime.autoBoxes.length) {
      box.innerHTML = '<div class="muted small">没有自动切出题目，请切换到“手动框选”。</div>';
      return;
    }
    box.innerHTML =
      '<div class="scan-box-bar"><span class="muted small">已选 ' + scanSelectedCount(scanRuntime) + ' / ' +
        scanRuntime.autoBoxes.length + ' 道</span></div>' +
      scanRuntime.autoBoxes.map((item, idx) => {
        const editing = scanRuntime.editing && scanRuntime.editing.kind === 'auto' && scanRuntime.editing.idx === idx;
        return '<div class="scan-box-row' + (item.selected ? ' selected' : '') + (editing ? ' editing' : '') +
          '" data-scan-row="' + idx + '">' +
          '<button class="btn small ghost" type="button" data-scan-toggle="' + idx + '">' + (item.selected ? '✓' : '○') + '</button>' +
          '<div class="scan-box-text"><strong>' + esc(item.title || '题目') + '</strong>' +
            '<div class="muted small">' + esc((item.text || '').slice(0, 90)) + '</div></div>' +
          '<button class="btn small ghost" type="button" data-scan-edit="' + idx + '">调整框</button>' +
        '</div>';
      }).join('');
    $$('[data-scan-toggle]', box).forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.scanToggle);
        const item = scanRuntime.autoBoxes[idx];
        if (!item) return;
        item.selected = !item.selected;
        renderScanOverlay();
        renderScanBoxList();
      };
    });
    $$('[data-scan-edit]', box).forEach((btn) => {
      btn.onclick = () => scanBeginEdit('auto', Number(btn.dataset.scanEdit));
    });
  } else {
    box.innerHTML = '<div class="muted small">在图片空白处拖动可新建题框；点框选中后可拖动平移，拖四角调整，点删除可移除。' +
      (scanRuntime.manualBoxes.length ? ' 已框 ' + scanRuntime.manualBoxes.length + ' 道。' : '') + '</div>' +
      (scanRuntime.manualBoxes.length ? scanRuntime.manualBoxes.map((item, idx) => {
        const editing = scanRuntime.editing && scanRuntime.editing.kind === 'manual' && scanRuntime.editing.idx === idx;
        return '<div class="scan-box-row' + (editing ? ' editing' : '') + '"><div class="scan-box-text"><strong>手动框 ' + (idx + 1) + '</strong>' +
          '<div class="muted small">' + esc((item.text || '').slice(0, 90) || '保存后提取 OCR 文字') + '</div></div>' +
          '<button class="btn small ghost" type="button" data-scan-edit-manual="' + idx + '">调整框</button>' +
          '<button class="btn small ghost" type="button" data-scan-remove-manual="' + idx + '">删除</button></div>';
      }).join('') : '');
    $$('[data-scan-edit-manual]', box).forEach((btn) => {
      btn.onclick = () => scanBeginEdit('manual', Number(btn.dataset.scanEditManual));
    });
    $$('[data-scan-remove-manual]', box).forEach((btn) => {
      btn.onclick = () => scanManualDelete(scanRuntime, Number(btn.dataset.scanRemoveManual));
    });
  }
  const countEl = $('#scan-selected-count');
  if (countEl) countEl.textContent = '已选 ' + scanSelectedCount(scanRuntime) + ' 道';
  scanUpdateHistoryUi(scanRuntime);
}

async function renderScanReview() {
  const review = $('#scan-review');
  if (!review || !scanRuntime) return;
  const r = scanRuntime;
  scanHistoryInit(r);
  const folderOptions = '<option value="0">未分类（根目录）</option>' +
    (r.folders || []).map((f) => '<option value="' + f.id + '">' + esc(f.path) + '</option>').join('');
  review.innerHTML =
    '<div class="card">' +
      '<div class="scan-mode-head">' +
        '<div><strong>扫描档 ' + esc(String(r.width)) + ' × ' + esc(String(r.height)) + '</strong>' +
        '<div class="muted small">自动切题会沿文字行生成斜框并拉平；默认不选中，点框/列表选择，或点全选。手动框选可自行裁定每道题的范围，点框选中后可拖动平移，支持撤回/反撤回。拍歪时可点“调整纸张/旋转”拖四角重新拉平。AI 辅助：' + (r.useAi ? '开启' : '关闭') + '</div></div>' +
        '<div class="chips">' +
          '<button class="btn small" id="scan-adjust-paper" type="button">调整纸张/旋转</button>' +
          '<button class="btn small" id="scan-again" type="button">重新扫描</button>' +
        '</div>' +
      '</div>' +
      '<div class="chips scan-mode-tabs">' +
        '<button class="btn small' + (r.mode === 'auto' ? ' primary' : '') + '" id="scan-mode-auto" type="button">自动切题</button>' +
        '<button class="btn small' + (r.mode === 'manual' ? ' primary' : '') + '" id="scan-mode-manual" type="button">手动框选</button>' +
        (r.mode === 'auto'
          ? '<button class="btn small" id="scan-select-all" type="button">全选</button>' +
            '<button class="btn small" id="scan-clear-all" type="button">全不选</button>' +
            '<span class="muted small" id="scan-selected-count" style="align-self:center">已选 ' + scanSelectedCount(r) + ' 道</span>'
          : '<button class="btn small" id="scan-undo" type="button" disabled title="撤回上一步">↶ 撤回</button>' +
            '<button class="btn small" id="scan-redo" type="button" disabled title="反撤回">↷ 反撤回</button>' +
            '<span class="muted small" style="align-self:center">选中框后可拖动平移或删除</span>') +
      '</div>' +
      '<div id="scan-page-wrap" class="scan-page-wrap" style="aspect-ratio:' + r.width + ' / ' + r.height + ';">' +
        '<img id="scan-page-img" src="' + r.pageUrl + '" alt="扫描档">' +
        '<div id="scan-overlay" class="scan-overlay"></div>' +
      '</div>' +
      '<div id="scan-box-list" class="scan-box-list"></div>' +
      '<details class="scan-ocr-details"><summary>查看 OCR 文本</summary><pre>' + esc(r.ocrText || '（本页没有识别到文字）') + '</pre></details>' +
    '</div>' +
    '<div class="card">' +
      '<h3>保存为题卡</h3>' +
      '<p class="muted small">保存后会进入“题库 → 自定义题集”；同时可以加入错题本。</p>' +
      '<div style="display:flex;align-items:center;justify-content:flex-start;gap:8px;margin:8px 0;width:100%">' +
        '<input type="checkbox" id="scan-add-mistakes" style="width:auto;flex:0 0 auto;margin:0">' +
        '<span class="muted small">同时加入错题本</span>' +
      '</div>' +
      '<label>错题本文件夹<select id="scan-mistake-folder" disabled>' + folderOptions + '</select></label>' +
      '<div class="chips" style="margin-top:10px">' +
        '<button class="btn primary" id="scan-save" type="button">保存为题卡</button>' +
        '<button class="btn" id="scan-cancel" type="button">取消</button>' +
      '</div>' +
      '<div id="scan-save-msg" class="muted small" style="margin-top:8px"></div>' +
    '</div>';
  $('#scan-mode-auto').onclick = () => { r.mode = 'auto'; r.editing = null; renderScanReview(); };
  $('#scan-mode-manual').onclick = () => { r.mode = 'manual'; r.editing = null; renderScanReview(); };
  const undoBtn = $('#scan-undo');
  const redoBtn = $('#scan-redo');
  if (undoBtn) undoBtn.onclick = () => scanManualUndo(r);
  if (redoBtn) redoBtn.onclick = () => scanManualRedo(r);
  scanUpdateHistoryUi(r);
  const selectAllBtn = $('#scan-select-all');
  const clearAllBtn = $('#scan-clear-all');
  if (selectAllBtn) {
    selectAllBtn.onclick = () => {
      r.autoBoxes.forEach((b) => { b.selected = true; });
      renderScanOverlay();
      renderScanBoxList();
    };
  }
  if (clearAllBtn) {
    clearAllBtn.onclick = () => {
      r.autoBoxes.forEach((b) => { b.selected = false; });
      renderScanOverlay();
      renderScanBoxList();
    };
  }
  $('#scan-adjust-paper').onclick = () => renderPaperEditor();
  $('#scan-again').onclick = () => viewScan();
  $('#scan-cancel').onclick = () => viewScan();
  const addCheck = $('#scan-add-mistakes');
  const folderSelect = $('#scan-mistake-folder');
  addCheck.onchange = () => { folderSelect.disabled = !addCheck.checked; };
  $('#scan-save').onclick = async () => {
    const saveBtn = $('#scan-save');
    const msg = $('#scan-save-msg');
    const boxes = r.mode === 'auto'
      ? r.autoBoxes.filter((b) => b.selected)
      : r.manualBoxes.slice();
    if (!boxes.length) {
      if (msg) msg.innerHTML = '<div class="notice red">请至少选择或框选一道题</div>';
      return;
    }
    saveBtn.disabled = true;
    saveBtn.textContent = '正在保存…';
    if (msg) msg.innerHTML = '<div class="notice">正在切题、OCR、分类并写入本地…</div>';
    try {
      const result = await api('/api/custom-bank/scan/commit', {
        method: 'POST',
        body: {
          token: r.token,
          boxes: boxes.map((b) => ({
            x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1,
            quad: Array.isArray(b.quad) && b.quad.length === 4 ? b.quad : null,
          })),
          add_to_mistakes: !!addCheck.checked,
          folder_id: addCheck.checked && folderSelect.value !== '0' ? Number(folderSelect.value) : null,
          use_ai: !!r.useAi,
        },
      });
      if (result && result.ok) {
        const added = Number(result.mistakes_added || 0);
        $('#scan-review').innerHTML =
          '<div class="card"><div class="notice green"><strong>已保存 ' + esc(String(result.card_count || 0)) + ' 张题卡</strong>' +
          '<div>已收录到自定义题集（题库 → 自定义题集）中' + (addCheck.checked ? '，错题本新增 ' + added + ' 道。' : '。') + '</div></div>' +
          '<div class="chips" style="margin-top:12px">' +
            '<button class="btn primary" id="scan-go-bank" type="button">去题库查看</button>' +
            '<button class="btn" id="scan-go-mistakes" type="button">去自定义题集</button>' +
            '<button class="btn" id="scan-again-2" type="button">再扫一页</button>' +
          '</div></div>';
        revokeScanImages();
        scanRuntime = null;
        $('#scan-go-bank').onclick = () => showView('bank');
        $('#scan-go-mistakes').onclick = () => {
          customSetState.tab = 'mistakes';
          showView('custom');
        };
        $('#scan-again-2').onclick = () => viewScan();
        setScanStatus('扫描题卡已保存到本地。');
      } else {
        if (msg) msg.innerHTML = '<div class="notice red">' + esc((result && (result.message || result.error)) || '保存失败') + '</div>';
        saveBtn.disabled = false;
        saveBtn.textContent = '保存为题卡';
      }
    } catch (e) {
      if (msg) msg.innerHTML = '<div class="notice red">保存失败：' + esc(e.message || e) + '</div>';
      saveBtn.disabled = false;
      saveBtn.textContent = '保存为题卡';
    }
  };
  renderScanOverlay();
  renderScanBoxList();
  bindScanDrawing();
}

function renderPaperEditor() {
  const review = $('#scan-review');
  const r = scanRuntime;
  if (!review || !r) return;
  if (!r.originalUrl) {
    toast('原始照片不可用，请重新扫描', 'error');
    return;
  }
  const w = Number(r.originalWidth || r.width || 1);
  const h = Number(r.originalHeight || r.height || 1);
  review.innerHTML =
    '<div class="card">' +
      '<div class="scan-mode-head">' +
        '<div><strong>调整纸张四角</strong>' +
        '<div class="muted small">拖动四个角到纸张边缘，必要时旋转；确认后重新拉平并 OCR。纯本地处理，不消耗 token。</div></div>' +
        '<button class="btn small" id="paper-back" type="button">返回</button>' +
      '</div>' +
      '<div id="paper-wrap" class="scan-page-wrap" style="aspect-ratio:' + w + ' / ' + h + ';">' +
        '<img id="paper-img" src="' + r.originalUrl + '" alt="原始照片">' +
        '<div id="paper-overlay" class="scan-overlay paper-overlay">' +
          '<svg class="paper-svg" viewBox="0 0 1 1" preserveAspectRatio="none">' +
            '<polygon class="paper-quad" points="' + scanQuadPoints(r.corners) + '"></polygon>' +
          '</svg>' +
          r.corners.map((p, idx) =>
            '<div class="corner-handle" data-corner="' + idx + '" style="left:' +
              (Number(p.x || 0) * 100).toFixed(2) + '%;top:' +
              (Number(p.y || 0) * 100).toFixed(2) + '%;"></div>'
          ).join('') +
        '</div>' +
      '</div>' +
      '<div class="chips" style="margin-top:10px">' +
        '<button class="btn small" id="paper-rotate-left" type="button">↺ 90°</button>' +
        '<button class="btn small" id="paper-rotate-right" type="button">↻ 90°</button>' +
        '<button class="btn small" id="paper-reset" type="button">恢复自动检测</button>' +
        '<button class="btn primary" id="paper-apply" type="button">拉平并识别</button>' +
        '<button class="btn" id="paper-cancel" type="button">取消</button>' +
      '</div>' +
      '<div id="paper-rotation-label" class="muted small" style="margin-top:8px">拉平后旋转：' + Number(r.rotation || 0) + '°</div>' +
      '<div id="paper-msg" class="muted small" style="margin-top:8px"></div>' +
    '</div>';
  bindPaperEditor();
}

function bindPaperEditor() {
  const r = scanRuntime;
  const overlay = $('#paper-overlay');
  if (!r || !overlay) return;
  const update = () => {
    const poly = overlay.querySelector('.paper-quad');
    if (poly) poly.setAttribute('points', scanQuadPoints(r.corners));
    overlay.querySelectorAll('.corner-handle').forEach((el) => {
      const p = r.corners[Number(el.dataset.corner)];
      if (!p) return;
      el.style.left = (Number(p.x || 0) * 100).toFixed(2) + '%';
      el.style.top = (Number(p.y || 0) * 100).toFixed(2) + '%';
    });
  };
  let drag = null;
  overlay.querySelectorAll('.corner-handle').forEach((handle) => {
    const idx = Number(handle.dataset.corner);
    handle.addEventListener('pointerdown', (ev) => {
      drag = { idx, id: ev.pointerId };
      try { handle.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
      ev.preventDefault();
      ev.stopPropagation();
    });
    handle.addEventListener('pointermove', (ev) => {
      if (!drag || drag.id !== ev.pointerId) return;
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      const y = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
      r.corners[idx] = { x, y };
      update();
    });
    const end = (ev) => {
      if (drag && drag.id === ev.pointerId) drag = null;
    };
    handle.addEventListener('pointerup', end);
    handle.addEventListener('pointercancel', end);
  });
  const label = $('#paper-rotation-label');
  const setRotation = (deg) => {
    r.rotation = ((Number(r.rotation || 0) + deg) % 360 + 360) % 360;
    if (label) label.textContent = '拉平后旋转：' + r.rotation + '°';
  };
  $('#paper-rotate-left').onclick = () => setRotation(-90);
  $('#paper-rotate-right').onclick = () => setRotation(90);
  $('#paper-reset').onclick = () => {
    r.corners = scanCornerCopy(r.autoCorners || r.corners);
    r.rotation = 0;
    update();
    if (label) label.textContent = '拉平后旋转：0°';
  };
  $('#paper-back').onclick = () => renderScanReview();
  $('#paper-cancel').onclick = () => renderScanReview();
  $('#paper-apply').onclick = applyPaperCorners;
}

async function applyPaperCorners() {
  const r = scanRuntime;
  if (!r) return;
  const btn = $('#paper-apply');
  const msg = $('#paper-msg');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '正在拉平并识别…';
  }
  if (msg) msg.innerHTML = '<div class="notice">正在按调整后的四角重新拉平、OCR…</div>';
  try {
    const res = await api('/api/custom-bank/scan/' + encodeURIComponent(r.token) + '/rewarp', {
      method: 'POST',
      body: { corners: r.corners, rotation: Number(r.rotation || 0), use_ai: !!r.useAi },
    });
    if (state.view !== 'scan' || !scanRuntime || scanRuntime.token !== r.token) return;
    if (!res || !res.ok) throw new Error((res && (res.message || res.error)) || '重新拉平失败');
    const newUrl = await fetchAuthBlobUrl(res.page_url);
    if (state.view !== 'scan' || !scanRuntime || scanRuntime.token !== r.token) return;
    revokeScanPage();
    scanPageBlobUrl = newUrl;
    scanRuntime.pageUrl = newUrl;
    scanRuntime.width = Number(res.width || scanRuntime.width || 1);
    scanRuntime.height = Number(res.height || scanRuntime.height || 1);
    scanRuntime.corners = scanCornerCopy(res.corners || scanRuntime.corners);
    scanRuntime.rotation = Number(res.rotation || 0);
    scanRuntime.corrected = true;
    scanRuntime.ocrText = res.ocr_text || '';
    scanRuntime.candidates = res.candidates || [];
    scanRuntime.autoBoxes = scanAutoBoxesFromCandidates(scanRuntime.candidates);
    scanRuntime.manualBoxes = [];
    scanRuntime.history = { undo: [], redo: [] };
    scanRuntime.editing = null;
    scanRuntime.mode = scanRuntime.autoBoxes.length ? 'auto' : 'manual';
    setScanStatus('已按调整后的四角重新拉平并 OCR，请确认切题范围。');
    await renderScanReview();
  } catch (e) {
    if (msg) msg.innerHTML = '<div class="notice red">' + esc(e.message || e) + '</div>';
    if (btn) {
      btn.disabled = false;
      btn.textContent = '拉平并识别';
    }
  }
}

function scanEditCorner(active, handleIdx, p) {
  const clamp = (v) => Math.max(0, Math.min(1, v));
  if (active.kind === 'auto') {
    const quad = active.box.quad;
    if (!Array.isArray(quad) || quad.length !== 4) return;
    quad[handleIdx] = { x: clamp(p.x), y: clamp(p.y) };
    scanRefreshAutoBox(active.box);
    return;
  }
  const box = active.box;
  const minW = 0.025, minH = 0.012;
  if (handleIdx === 0) {
    box.x0 = Math.min(clamp(p.x), box.x1 - minW);
    box.y0 = Math.min(clamp(p.y), box.y1 - minH);
  } else if (handleIdx === 1) {
    box.x1 = Math.max(clamp(p.x), box.x0 + minW);
    box.y0 = Math.min(clamp(p.y), box.y1 - minH);
  } else if (handleIdx === 2) {
    box.x1 = Math.max(clamp(p.x), box.x0 + minW);
    box.y1 = Math.max(clamp(p.y), box.y0 + minH);
  } else {
    box.x0 = Math.min(clamp(p.x), box.x1 - minW);
    box.y1 = Math.max(clamp(p.y), box.y0 + minH);
  }
  scanRefreshAutoBox(box);
}

function scanUpdateEditDom(active) {
  const overlay = $('#scan-overlay');
  if (!overlay || !active) return;
  const quad = scanQuadFromBox(active.box, active.kind);
  quad.forEach((p, idx) => {
    const handle = overlay.querySelector('[data-edit-handle="' + idx + '"]');
    if (!handle) return;
    handle.style.left = (Number(p.x || 0) * 100).toFixed(2) + '%';
    handle.style.top = (Number(p.y || 0) * 100).toFixed(2) + '%';
  });
  if (active.kind === 'auto') {
    const poly = overlay.querySelector('[data-auto-box="' + active.idx + '"]');
    if (poly) poly.setAttribute('points', scanQuadPoints(quad));
  } else {
    const boxEl = overlay.querySelector('[data-manual-box="' + active.idx + '"]');
    if (boxEl) boxEl.style.cssText = scanBoxStyle(active.box);
  }
}

function bindScanDrawing() {
  const overlay = $('#scan-overlay');
  if (!overlay) return;
  if (overlay.dataset.bound === '1') return;
  overlay.dataset.bound = '1';
  let draft = null;
  let editDrag = null;
  let moveDrag = null;
  const point = (ev) => {
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height)),
    };
  };
  overlay.addEventListener('pointerdown', (ev) => {
    if (!scanRuntime) return;
    const handle = ev.target.closest ? ev.target.closest('[data-edit-handle]') : null;
    if (handle && scanRuntime.editing) {
      editDrag = {
        idx: Number(handle.dataset.editHandle),
        id: ev.pointerId,
        before: scanRuntime.mode === 'manual' ? scanManualSnapshot(scanRuntime) : null,
      };
      try { overlay.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
      ev.preventDefault();
      ev.stopPropagation();
      return;
    }
    if (ev.target.closest && ev.target.closest('button')) return;
    if (scanRuntime.mode !== 'manual') return;
    const p = point(ev);
    if (!p) return;
    const boxEl = ev.target.closest ? ev.target.closest('[data-manual-box]') : null;
    if (boxEl) {
      const idx = Number(boxEl.dataset.manualBox);
      const box = scanRuntime.manualBoxes[idx];
      if (!box) return;
      const before = scanManualSnapshot(scanRuntime);
      try { overlay.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
      scanRuntime.editing = { kind: 'manual', idx };
      renderScanOverlay();
      renderScanBoxList();
      moveDrag = {
        idx,
        id: ev.pointerId,
        start: p,
        startBox: { x0: box.x0, y0: box.y0, x1: box.x1, y1: box.y1 },
        before,
        moved: false,
      };
      ev.preventDefault();
      ev.stopPropagation();
      return;
    }
    if (scanRuntime.editing) return;
    draft = { start: p, id: ev.pointerId };
    overlay.setPointerCapture(ev.pointerId);
    ev.preventDefault();
  });
  overlay.addEventListener('pointermove', (ev) => {
    if (editDrag) {
      if (ev.pointerId !== editDrag.id) return;
      const active = scanActiveBox(scanRuntime);
      if (!active) return;
      const p = point(ev);
      if (!p) return;
      scanEditCorner(active, editDrag.idx, p);
      scanUpdateEditDom(active);
      ev.preventDefault();
      return;
    }
    if (moveDrag) {
      if (ev.pointerId !== moveDrag.id || !scanRuntime || scanRuntime.mode !== 'manual') return;
      const p = point(ev);
      if (!p) return;
      if (!moveDrag.moved) {
        const dist = Math.hypot(p.x - moveDrag.start.x, p.y - moveDrag.start.y);
        if (dist < 0.004) return;
        moveDrag.moved = true;
      }
      const box = scanRuntime.manualBoxes[moveDrag.idx];
      if (!box) return;
      const w = moveDrag.startBox.x1 - moveDrag.startBox.x0;
      const h = moveDrag.startBox.y1 - moveDrag.startBox.y0;
      const x0 = Math.max(0, Math.min(1 - w, moveDrag.startBox.x0 + (p.x - moveDrag.start.x)));
      const y0 = Math.max(0, Math.min(1 - h, moveDrag.startBox.y0 + (p.y - moveDrag.start.y)));
      box.x0 = x0;
      box.y0 = y0;
      box.x1 = x0 + w;
      box.y1 = y0 + h;
      const active = scanActiveBox(scanRuntime);
      if (active) scanUpdateEditDom(active);
      ev.preventDefault();
      return;
    }
    if (!draft || ev.pointerId !== draft.id || !scanRuntime || scanRuntime.mode !== 'manual') return;
    const p = point(ev);
    if (!p) return;
    const x0 = Math.min(draft.start.x, p.x), y0 = Math.min(draft.start.y, p.y);
    const x1 = Math.max(draft.start.x, p.x), y1 = Math.max(draft.start.y, p.y);
    let el = overlay.querySelector('[data-scan-draft]');
    if (!el) {
      el = document.createElement('div');
      el.className = 'scan-box draft';
      el.dataset.scanDraft = '1';
      overlay.appendChild(el);
    }
    el.style.cssText = scanBoxStyle({ x0, y0, x1, y1 });
  });
  overlay.addEventListener('pointerup', (ev) => {
    if (editDrag) {
      if (ev.pointerId !== editDrag.id) return;
      const drag = editDrag;
      editDrag = null;
      if (scanRuntime && scanRuntime.mode === 'manual' && drag.before) {
        scanHistoryCommit(scanRuntime, drag.before);
      }
      renderScanOverlay();
      renderScanBoxList();
      return;
    }
    if (moveDrag) {
      if (ev.pointerId !== moveDrag.id) return;
      const drag = moveDrag;
      moveDrag = null;
      if (scanRuntime && scanRuntime.mode === 'manual' && drag.moved) {
        scanHistoryCommit(scanRuntime, drag.before);
      }
      renderScanOverlay();
      renderScanBoxList();
      return;
    }
    if (!draft || ev.pointerId !== draft.id || !scanRuntime || scanRuntime.mode !== 'manual') return;
    const p = point(ev);
    if (!p) return;
    const start = draft.start;
    const x0 = Math.min(start.x, p.x), y0 = Math.min(start.y, p.y);
    const x1 = Math.max(start.x, p.x), y1 = Math.max(start.y, p.y);
    draft = null;
    const el = overlay.querySelector('[data-scan-draft]');
    if (el) el.remove();
    if (x1 - x0 < 0.025 || y1 - y0 < 0.012) return;
    if (scanRuntime.manualBoxes.length >= 60) {
      toast('一次最多框选 60 道题', 'error');
      return;
    }
    const before = scanManualSnapshot(scanRuntime);
    scanRuntime.manualBoxes.push({ x0, y0, x1, y1, text: '', title: '手动框' + (scanRuntime.manualBoxes.length + 1) });
    scanHistoryCommit(scanRuntime, before);
    renderScanOverlay();
    renderScanBoxList();
  });
  overlay.addEventListener('pointercancel', () => {
    let restored = false;
    if (editDrag && scanRuntime && scanRuntime.mode === 'manual' && editDrag.before) {
      scanHistoryRestore(scanRuntime, editDrag.before);
      restored = true;
    }
    if (moveDrag && scanRuntime && moveDrag.before) {
      scanHistoryRestore(scanRuntime, moveDrag.before);
      restored = true;
    }
    editDrag = null;
    moveDrag = null;
    draft = null;
    const el = overlay.querySelector('[data-scan-draft]');
    if (el) el.remove();
    if (!restored && scanRuntime) {
      renderScanOverlay();
      renderScanBoxList();
    }
  });
}

async function scanPrepareFile(file, filename) {
  if (scanBusy) return;
  const seq = ++scanRequestSeq;
  scanBusy = true;
  setScanStatus('<span class="spinner"></span>正在上传扫描档并识别文字…');
  try {
    const fd = new FormData();
    const useAi = !!($('#scan-use-ai') && $('#scan-use-ai').checked);
    fd.append('file', file, filename || (file && file.name) || '扫描档.jpg');
    fd.append('use_ai', useAi ? 'true' : 'false');
    const r = await api('/api/custom-bank/scan/prepare', { method: 'POST', body: fd });
    if (seq !== scanRequestSeq || state.view !== 'scan') return;
    if (!r || !r.ok) throw new Error((r && (r.message || r.error)) || '扫描处理失败');
    let folders = [];
    try {
      const fr = await api('/api/mistakes/folders');
      folders = (fr && fr.items) || [];
    } catch (e) { /* ignore */ }
    revokeScanImages();
    scanPageBlobUrl = await fetchAuthBlobUrl(r.page_url);
    scanOriginalBlobUrl = '';
    if (r.original_url) {
      try { scanOriginalBlobUrl = await fetchAuthBlobUrl(r.original_url); } catch (e) { /* review still works */ }
    }
    if (seq !== scanRequestSeq || state.view !== 'scan') return;
    const initialCorners = scanCornerCopy(r.corners);
    scanRuntime = {
      token: r.token,
      width: Number(r.width || 1),
      height: Number(r.height || 1),
      originalWidth: Number(r.original_width || r.width || 1),
      originalHeight: Number(r.original_height || r.height || 1),
      pageUrl: scanPageBlobUrl,
      originalUrl: scanOriginalBlobUrl,
      corrected: !!r.corrected,
      useAi,
      ocrText: r.ocr_text || '',
      candidates: r.candidates || [],
      autoBoxes: scanAutoBoxesFromCandidates(r.candidates),
      corners: scanCornerCopy(initialCorners),
      autoCorners: scanCornerCopy(initialCorners),
      rotation: Number(r.rotation || 0),
      manualBoxes: [],
      history: { undo: [], redo: [] },
      editing: null,
      mode: (r.candidates || []).length ? 'auto' : 'manual',
      folders,
    };
    setScanStatus((r.corrected ? '已自动检测纸张边缘并矫正为扫描档。' : '未检测到明显纸张边缘，使用原图。') + ' OCR 完成，请确认切题范围后保存；拍歪可点“调整纸张/旋转”。');
    const aiBox = $('#scan-use-ai');
    if (aiBox) aiBox.disabled = true;
    await renderScanReview();
  } catch (e) {
    if (seq === scanRequestSeq && state.view === 'scan') {
      setScanStatus('扫描失败：' + esc(e.message || e), 'error');
    }
  } finally {
    if (seq === scanRequestSeq) scanBusy = false;
  }
}

window.__gaoshuScanResult = function (raw) {
  if (state.view !== 'scan') return;
  let result;
  try {
    result = typeof raw === 'string' ? JSON.parse(raw) : raw;
  } catch (e) {
    setScanStatus('扫描结果解析失败', 'error');
    return;
  }
  if (!result) return;
  if (!result.ok) {
    setScanStatus(esc(result.error || '扫描失败'), 'error');
    return;
  }
  try {
    const blob = base64ToBlob(result.base64, result.mime || 'image/jpeg');
    scanPrepareFile(blob, '扫描档.jpg');
  } catch (e) {
    setScanStatus('扫描图片处理失败：' + esc(e.message || e), 'error');
  }
};

async function viewScan() {
  scanRequestSeq += 1;
  scanBusy = false;
  revokeScanImages();
  scanRuntime = null;
  const main = $('#main');
  main.innerHTML =
    '<div class="page-head"><div><h2>拍照扫描</h2>' +
      '<div class="sub">拍一张题目页或从相册选图；自动检测纸张边缘、矫正透视并增强；拍歪时可手动拖四角或旋转，再 OCR、自动切题或手动框选。自动切题会沿文字行生成斜框并拉平，保存后收录进题库。</div></div></div>' +
    '<div class="card">' +
      '<div class="chips">' +
        '<button class="btn primary" id="scan-camera" type="button">📷 拍照扫描</button>' +
        '<label class="btn" for="scan-file">从相册选择</label>' +
        '<input id="scan-file" type="file" accept="image/*" style="display:none">' +
      '</div>' +
      '<p class="muted small" style="margin-top:10px">拍照会打开系统相机；照片和相册图片都会在本地自动检测纸张边缘、矫正透视并增强。若没有检测到明显纸张边缘，会保留原图；审核页仍可点“调整纸张/旋转”手动拖四角，或手动裁题。纸张四角和斜框拉平都是本地处理，不消耗 token。</p>' +
      '<div style="display:flex;align-items:center;justify-content:flex-start;gap:8px;margin:8px 0;width:100%">' +
        '<input type="checkbox" id="scan-use-ai" style="width:auto;flex:0 0 auto;margin:0">' +
        '<span class="muted small">AI 辅助识别/分类（可选，会消耗 API 额度）</span>' +
      '</div>' +
      '<div id="scan-status" class="muted small" style="margin-top:10px"></div>' +
    '</div>' +
    '<div id="scan-review"></div>';
  $('#scan-camera').onclick = () => {
    if (window.GaoshuNative && typeof window.GaoshuNative.startDocumentScan === 'function') {
      setScanStatus('<span class="spinner"></span>正在打开相机…');
      try {
        window.GaoshuNative.startDocumentScan();
      } catch (e) {
        setScanStatus('无法打开相机：' + esc(e.message || e), 'error');
      }
    } else {
      $('#scan-file').click();
    }
  };
  $('#scan-file').onchange = () => {
    const input = $('#scan-file');
    const file = input.files && input.files[0];
    input.value = '';
    if (file) scanPrepareFile(file, file.name);
  };
}

/* ============================================================ 错题集 */
let mistakeState = {
  folders: [],
  stats: {},
  selectedFolder: 'all',
  tab: 'files',
  items: [],
  graph: { nodes: [], edges: [] },
  positions: {},
  graphKey: '',
  drag: null,
};

function mistakeFolderOptions(folders) {
  return '<option value="0">未分类（根目录）</option>' +
    (folders || []).map((f) => '<option value="' + f.id + '">' + esc(f.path) + '</option>').join('');
}

function closeModalRoot() {
  const root = $('#modal-root');
  if (root) root.innerHTML = '';
}

function openInputModal(title, placeholder, initialValue) {
  return new Promise((resolve) => {
    const root = $('#modal-root');
    if (!root) { resolve(null); return; }
    root.innerHTML =
      '<div class="modal-mask"><div class="modal">' +
        '<h3>' + esc(title || '请输入') + '</h3>' +
        '<input id="prompt-input" type="text" placeholder="' + esc(placeholder || '') + '" autocomplete="off">' +
        '<div class="chips" style="margin-top:14px">' +
          '<button class="btn primary" id="prompt-ok" type="button">确定</button>' +
          '<button class="btn" id="prompt-cancel" type="button">取消</button>' +
        '</div>' +
      '</div></div>';
    const input = $('#prompt-input');
    input.value = initialValue || '';
    const done = (value) => {
      root.innerHTML = '';
      resolve(value);
    };
    $('#prompt-cancel').onclick = () => done(null);
    $('#prompt-ok').onclick = () => done(input.value.trim() || null);
    input.onkeydown = (ev) => {
      if (ev.key === 'Enter') { ev.preventDefault(); done(input.value.trim() || null); }
    };
    setTimeout(() => { input.focus(); input.select(); }, 20);
  });
}

async function openMistakeFolderModal(opts) {
  const options = opts || {};
  let folders = [];
  try {
    folders = ((await api('/api/mistakes/folders')).items || []);
  } catch (e) {
    toast('读取错题本失败：' + (e.message || e), 'error');
    return;
  }
  const root = $('#modal-root');
  if (!root) return;
  const title = options.title || '加入错题本';
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>' + esc(title) + '</h3>' +
      '<label>放到<select id="mf-folder">' + mistakeFolderOptions(folders) + '</select></label>' +
      '<label>新建文件夹（可选，在当前选择下创建）<input id="mf-new" type="text" placeholder="输入文件夹名" autocomplete="off"></label>' +
      '<div class="chips"><button class="btn small" id="mf-create" type="button">新建并选中</button></div>' +
      '<div class="chips" style="margin-top:14px">' +
        '<button class="btn primary" id="mf-ok" type="button">确定</button>' +
        '<button class="btn" id="mf-cancel" type="button">取消</button>' +
      '</div>' +
    '</div></div>';
  const select = $('#mf-folder');
  if (options.currentFolderId != null) select.value = String(options.currentFolderId);
  $('#mf-cancel').onclick = () => closeModalRoot();
  $('#mf-create').onclick = async () => {
    const input = $('#mf-new');
    const name = input.value.trim();
    if (!name) { toast('请输入文件夹名称', 'error'); return; }
    const parent = select.value === '0' ? null : Number(select.value);
    try {
      const r = await api('/api/mistakes/folders', { method: 'POST', body: { name, parent_id: parent } });
      folders = ((await api('/api/mistakes/folders')).items || []);
      select.innerHTML = mistakeFolderOptions(folders);
      if (r && r.folder) select.value = String(r.folder.id);
      input.value = '';
      toast('文件夹已创建', 'success');
    } catch (e) { toast('新建文件夹失败：' + (e.message || e), 'error'); }
  };
  $('#mf-ok').onclick = async () => {
    const folderId = select.value === '0' ? null : Number(select.value);
    closeModalRoot();
    try {
      if (options.itemId != null) {
        await api('/api/mistakes/items/' + Number(options.itemId), { method: 'PATCH', body: { folder_id: folderId } });
        toast('已移动到所选文件夹', 'success');
      } else {
        const r = await api('/api/mistakes/items', {
          method: 'POST',
          body: { kind: options.kind || 'bank', ref_id: options.refId || '', folder_id: folderId },
        });
        toast(r && r.item && r.item.created === false ? '已在错题本，已移动到所选文件夹' : '已加入错题本', 'success');
      }
      if (state.view === 'mistakes') await refreshMistakesView();
    } catch (e) { toast('操作失败：' + (e.message || e), 'error'); }
  };
}

async function openRelationModal(sourceType, sourceId) {
  let graph;
  try { graph = await api('/api/mistakes/graph'); } catch (e) { toast('读取关系图失败：' + (e.message || e), 'error'); return; }
  const nodes = graph.nodes || [];
  const source = sourceType + ':' + sourceId;
  const targets = nodes.filter((n) => n.id !== source);
  if (!targets.length) { toast('还没有其他节点可连接', 'error'); return; }
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>建立关系</h3>' +
      '<p class="muted small">可把错题、文件夹连到任意其他节点；关系名称可以自己写，例如“同类”“前置”“易错关联”。</p>' +
      '<label>连接到<select id="mr-target">' +
        targets.map((n) => '<option value="' + esc(n.id) + '">' + esc((n.type === 'folder' ? '📁 ' : '📄 ') + n.label) + '</option>').join('') +
      '</select></label>' +
      '<label>关系名称（可选）<input id="mr-label" type="text" maxlength="60" placeholder="例如：同类题 / 用到这个知识点"></label>' +
      '<div class="chips" style="margin-top:14px">' +
        '<button class="btn primary" id="mr-ok" type="button">添加关系</button>' +
        '<button class="btn" id="mr-cancel" type="button">取消</button>' +
      '</div>' +
    '</div></div>';
  $('#mr-cancel').onclick = () => closeModalRoot();
  $('#mr-ok').onclick = async () => {
    const target = String($('#mr-target').value || '').split(':');
    const label = $('#mr-label').value.trim();
    if (target.length !== 2) return;
    try {
      await api('/api/mistakes/relations', {
        method: 'POST',
        body: {
          source_type: sourceType,
          source_id: Number(sourceId),
          target_type: target[0],
          target_id: Number(target[1]),
          label,
        },
      });
      closeModalRoot();
      toast('关系已添加', 'success');
      if (state.view === 'mistakes') {
        mistakeState.tab = 'graph';
        await refreshMistakesView();
      }
    } catch (e) { toast('添加关系失败：' + (e.message || e), 'error'); }
  };
}

function openMistakeDetailModal(itemId) {
  const item = (mistakeState.items || []).find((x) => Number(x.id) === Number(itemId));
  if (!item) return;
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>' + esc(item.title || '错题详情') + '</h3>' +
      '<div class="muted small">' + esc(item.kind_label || '') + '</div>' +
      '<div id="mistake-detail-img" class="mistake-detail-img"></div>' +
      '<div class="mistake-detail-q">' + esc(item.question_text || '（没有识别到文字，查看图片）').replace(/\n/g, '<br>') + '</div>' +
      (item.answer_text ? '<details class="scan-ocr-details"><summary>查看答案解析</summary><div class="mistake-detail-a">' + esc(item.answer_text).replace(/\n/g, '<br>') + '</div></details>' : '') +
      '<div class="chips" style="margin-top:14px">' +
        '<button class="btn small" id="md-move" type="button">移动到文件夹</button>' +
        '<button class="btn small" id="md-rel" type="button">建立关系</button>' +
        '<button class="btn" id="md-close" type="button">关闭</button>' +
      '</div>' +
    '</div></div>';
  $('#md-close').onclick = () => closeModalRoot();
  $('#md-move').onclick = () => { closeModalRoot(); openMistakeFolderModal({ title: '移动到文件夹', itemId: item.id, currentFolderId: item.folder_id }); };
  $('#md-rel').onclick = () => { closeModalRoot(); openRelationModal('item', item.id); };
  if (item.has_image) {
    fetchAuthBlobUrl('/api/mistakes/items/' + Number(item.id) + '/image')
      .then((url) => {
        const box = $('#mistake-detail-img');
        if (box) box.innerHTML = '<img src="' + url + '" alt="错题快照">';
      })
      .catch(() => { const box = $('#mistake-detail-img'); if (box) box.innerHTML = '<div class="muted small">图片不可用</div>'; });
  } else {
    const box = $('#mistake-detail-img');
    if (box) box.innerHTML = '<div class="muted small">这道题没有快照图</div>';
  }
}

async function loadMistakeData() {
  const tree = await api('/api/mistakes/tree');
  mistakeState.folders = tree.folders || [];
  mistakeState.stats = tree.stats || {};
  if (mistakeState.selectedFolder !== 'all' && mistakeState.selectedFolder !== '0' &&
      !mistakeState.folders.some((f) => String(f.id) === String(mistakeState.selectedFolder))) {
    mistakeState.selectedFolder = 'all';
  }
  let q = '';
  if (mistakeState.selectedFolder === '0') q = '?folder_id=0';
  else if (mistakeState.selectedFolder !== 'all') q = '?folder_id=' + encodeURIComponent(mistakeState.selectedFolder);
  const r = await api('/api/mistakes/items' + q);
  mistakeState.items = r.items || [];
}

function mistakeFolderTreeHtml() {
  const folders = mistakeState.folders || [];
  const ids = new Set(folders.map((f) => Number(f.id)));
  const children = new Map();
  folders.forEach((f) => {
    let parent = f.parent_id == null ? 0 : Number(f.parent_id);
    if (!ids.has(parent)) parent = 0;
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(f);
  });
  const walk = (parent, depth) => (children.get(parent) || []).map((f) => {
    const active = String(mistakeState.selectedFolder) === String(f.id);
    return '<button class="mistake-folder' + (active ? ' active' : '') + '" data-mfolder="' + f.id + '" style="padding-left:' + (12 + depth * 16) + 'px" type="button">' +
        '<span>📁 ' + esc(f.name) + '</span><span class="muted small">' + Number(f.item_count || 0) + '</span>' +
      '</button>' + walk(Number(f.id), depth + 1);
  }).join('');
  const allActive = mistakeState.selectedFolder === 'all';
  const rootActive = mistakeState.selectedFolder === '0';
  return '<button class="mistake-folder' + (allActive ? ' active' : '') + '" data-mfolder="all" type="button">' +
      '<span>📚 全部错题</span><span class="muted small">' + Number((mistakeState.stats || {}).items || 0) + '</span></button>' +
    '<button class="mistake-folder' + (rootActive ? ' active' : '') + '" data-mfolder="0" type="button">' +
      '<span>📂 未分类</span><span class="muted small">' + Number((mistakeState.stats || {}).root_items || 0) + '</span></button>' +
    walk(0, 0);
}

function renderMistakeFilesBody() {
  const body = $('#mistake-body');
  if (!body) return;
  const selected = mistakeState.selectedFolder;
  const numeric = selected !== 'all' && selected !== '0';
  const current = (mistakeState.folders || []).find((f) => String(f.id) === String(selected));
  const title = selected === 'all' ? '全部错题' : selected === '0' ? '未分类' : (current ? current.name : '文件夹');
  const items = mistakeState.items || [];
  body.innerHTML =
    '<div class="mistake-toolbar">' +
      '<button class="btn small primary" id="mistake-new-folder" type="button">＋新建文件夹</button>' +
      (numeric ? '<button class="btn small" id="mistake-rename-folder" type="button">重命名</button>' +
        '<button class="btn small ghost" id="mistake-delete-folder" type="button">删除文件夹</button>' : '') +
      '<button class="btn small" id="mistake-goto-bank" type="button">去题库加错题</button>' +
      '<button class="btn small" id="mistake-goto-scan" type="button">拍照扫描加错题</button>' +
    '</div>' +
    '<div class="mistake-layout">' +
      '<aside class="mistake-folders">' +
        '<div class="mistake-pane-title">文件夹</div>' +
        mistakeFolderTreeHtml() +
      '</aside>' +
      '<section class="mistake-items">' +
        '<div class="mistake-list-head"><strong>' + esc(title) + '</strong><span class="muted small">' + items.length + ' 道题</span></div>' +
        (items.length ? items.map((item) =>
          '<article class="mistake-card">' +
            '<div class="mistake-thumb"' + (item.has_image ? ' data-mistake-img="' + item.id + '"' : '') + '>' +
              (item.has_image ? '<span class="spinner"></span>' : '<span class="muted small">无图</span>') +
            '</div>' +
            '<div class="mistake-body">' +
              '<div class="mistake-title">' + esc(item.title || '错题') + '</div>' +
              '<div class="muted small">' + esc(item.kind_label || item.kind || '') + '</div>' +
              '<div class="mistake-question">' + esc((item.question_text || '').slice(0, 180) || '（无文字，查看图片）') + '</div>' +
              '<div class="chips">' +
                '<button class="btn small" data-mistake-open="' + item.id + '" type="button">查看</button>' +
                '<button class="btn small" data-mistake-move="' + item.id + '" type="button">移动</button>' +
                '<button class="btn small" data-mistake-rel="' + item.id + '" type="button">关系</button>' +
                '<button class="btn small ghost" data-mistake-del="' + item.id + '" type="button">移出</button>' +
              '</div>' +
            '</div>' +
          '</article>'
        ).join('') : '<div class="empty">这个文件夹里还没有错题。可以从题库加入，或拍照扫描新题。</div>') +
      '</section>' +
    '</div>';
  $$('[data-mfolder]', body).forEach((btn) => {
    btn.onclick = async () => {
      mistakeState.selectedFolder = btn.dataset.mfolder;
      await refreshMistakesView();
    };
  });
  const newFolder = $('#mistake-new-folder');
  if (newFolder) newFolder.onclick = async () => {
    const name = await openInputModal('新建文件夹', '文件夹名称');
    if (!name) return;
    const parent = numeric ? Number(selected) : null;
    try {
      const r = await api('/api/mistakes/folders', { method: 'POST', body: { name, parent_id: parent } });
      if (r && r.folder) mistakeState.selectedFolder = String(r.folder.id);
      await refreshMistakesView();
    } catch (e) { toast('新建文件夹失败：' + (e.message || e), 'error'); }
  };
  const rename = $('#mistake-rename-folder');
  if (rename) rename.onclick = async () => {
    if (!current) return;
    const name = await openInputModal('重命名文件夹', '文件夹名称', current.name);
    if (!name) return;
    try {
      await api('/api/mistakes/folders/' + current.id, { method: 'PATCH', body: { name } });
      await refreshMistakesView();
    } catch (e) { toast('重命名失败：' + (e.message || e), 'error'); }
  };
  const delFolder = $('#mistake-delete-folder');
  if (delFolder) delFolder.onclick = async () => {
    if (!current) return;
    if (!confirm('删除文件夹“' + current.name + '”？里面的题目和子文件夹会移到上一级，不会删除题卡。')) return;
    try {
      await api('/api/mistakes/folders/' + current.id, { method: 'DELETE' });
      mistakeState.selectedFolder = 'all';
      await refreshMistakesView();
    } catch (e) { toast('删除文件夹失败：' + (e.message || e), 'error'); }
  };
  const toBank = $('#mistake-goto-bank');
  if (toBank) toBank.onclick = () => showView('bank');
  const toScan = $('#mistake-goto-scan');
  if (toScan) toScan.onclick = () => showView('scan');
  $$('[data-mistake-img]', body).forEach((box) => {
    const id = Number(box.dataset.mistakeImg);
    fetchAuthBlobUrl('/api/mistakes/items/' + id + '/image')
      .then((url) => { box.innerHTML = '<img src="' + url + '" alt="错题快照">'; })
      .catch(() => { box.innerHTML = '<span class="muted small">图片不可用</span>'; });
  });
  $$('[data-mistake-open]', body).forEach((btn) => { btn.onclick = () => openMistakeDetailModal(btn.dataset.mistakeOpen); });
  $$('[data-mistake-move]', body).forEach((btn) => {
    btn.onclick = () => {
      const item = items.find((x) => String(x.id) === String(btn.dataset.mistakeMove));
      openMistakeFolderModal({ title: '移动到文件夹', itemId: btn.dataset.mistakeMove, currentFolderId: item ? item.folder_id : null });
    };
  });
  $$('[data-mistake-rel]', body).forEach((btn) => { btn.onclick = () => openRelationModal('item', btn.dataset.mistakeRel); });
  $$('[data-mistake-del]', body).forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm('从错题本移出这道题？题库里的题卡不会删除。')) return;
      try {
        await api('/api/mistakes/items/' + Number(btn.dataset.mistakeDel), { method: 'DELETE' });
        await refreshMistakesView();
      } catch (e) { toast('移出失败：' + (e.message || e), 'error'); }
    };
  });
}

function ensureGraphPositions() {
  const nodes = mistakeState.graph.nodes || [];
  const pos = mistakeState.positions;
  nodes.forEach((node, idx) => {
    if (!pos[node.id]) {
      const angle = (idx / Math.max(1, nodes.length)) * Math.PI * 2;
      pos[node.id] = { x: 500 + 300 * Math.cos(angle), y: 350 + 220 * Math.sin(angle) };
    }
  });
}

function layoutGraph() {
  const nodes = mistakeState.graph.nodes || [];
  const edges = mistakeState.graph.edges || [];
  if (!nodes.length) return;
  const pos = mistakeState.positions;
  const point = (id) => pos[id] || { x: 500, y: 350 };
  for (let iter = 0; iter < 120; iter++) {
    const force = {};
    nodes.forEach((n) => { force[n.id] = { x: 0, y: 0 }; });
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        const pa = point(a.id), pb = point(b.id);
        let dx = pa.x - pb.x, dy = pa.y - pb.y;
        let dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const push = 14000 / (dist * dist);
        dx /= dist; dy /= dist;
        force[a.id].x += dx * push; force[a.id].y += dy * push;
        force[b.id].x -= dx * push; force[b.id].y -= dy * push;
      }
    }
    edges.forEach((e) => {
      const pa = point(e.source), pb = point(e.target);
      let dx = pb.x - pa.x, dy = pb.y - pa.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const pull = (dist - 190) * 0.008;
      dx /= dist; dy /= dist;
      force[e.source].x += dx * pull; force[e.source].y += dy * pull;
      force[e.target].x -= dx * pull; force[e.target].y -= dy * pull;
    });
    nodes.forEach((n) => {
      const p = pos[n.id];
      p.x = Math.max(80, Math.min(920, p.x + force[n.id].x + (500 - p.x) * 0.002));
      p.y = Math.max(60, Math.min(640, p.y + force[n.id].y + (350 - p.y) * 0.002));
    });
  }
}

function renderGraphSvg() {
  const container = $('#mistake-graph');
  if (!container) return;
  let svg = $('#mistake-graph-svg');
  if (!svg) {
    container.innerHTML = '<svg id="mistake-graph-svg" viewBox="0 0 1000 700" xmlns="http://www.w3.org/2000/svg"></svg>';
    svg = $('#mistake-graph-svg');
    bindGraphDrag(svg);
  }
  const nodes = mistakeState.graph.nodes || [];
  const edges = mistakeState.graph.edges || [];
  const pos = mistakeState.positions;
  const nodeMap = {};
  nodes.forEach((n) => { nodeMap[n.id] = n; });
  let html = '<defs><marker id="mistake-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8"></path></marker></defs><g class="graph-edges">';
  edges.forEach((e) => {
    const pa = pos[e.source], pb = pos[e.target];
    if (!pa || !pb) return;
    html += '<line x1="' + pa.x + '" y1="' + pa.y + '" x2="' + pb.x + '" y2="' + pb.y + '" marker-end="url(#mistake-arrow)"></line>';
    if (e.label) {
      html += '<text class="graph-edge-label" x="' + ((pa.x + pb.x) / 2) + '" y="' + ((pa.y + pb.y) / 2 - 6) + '">' + esc(e.label) + '</text>';
    }
  });
  html += '</g><g class="graph-nodes">';
  nodes.forEach((n) => {
    const p = pos[n.id];
    if (!p) return;
    const label = (n.label || '').length > 11 ? (n.label || '').slice(0, 11) + '…' : (n.label || '');
    const w = 150, h = 52;
    html += '<g class="graph-node ' + (n.type === 'folder' ? 'folder' : 'item') + '" data-graph-node="' + esc(n.id) + '" transform="translate(' + p.x + ',' + p.y + ')">' +
      '<rect x="' + (-w / 2) + '" y="' + (-h / 2) + '" width="' + w + '" height="' + h + '" rx="' + (n.type === 'folder' ? 20 : 10) + '"></rect>' +
      '<text x="0" y="-2" text-anchor="middle">' + esc(label) + '</text>' +
      '<text class="graph-node-sub" x="0" y="14" text-anchor="middle">' + esc((n.type === 'folder' ? '📁 ' : '') + (n.subtitle || '')) + '</text>' +
    '</g>';
  });
  html += '</g>';
  svg.innerHTML = html;
}

function bindGraphDrag(svg) {
  if (!svg || svg.dataset.bound === '1') return;
  svg.dataset.bound = '1';
  const point = (ev) => {
    const rect = svg.getBoundingClientRect();
    return {
      x: (ev.clientX - rect.left) / Math.max(1, rect.width) * 1000,
      y: (ev.clientY - rect.top) / Math.max(1, rect.height) * 700,
    };
  };
  svg.addEventListener('pointerdown', (ev) => {
    const group = ev.target.closest && ev.target.closest('[data-graph-node]');
    if (!group) return;
    const id = group.dataset.graphNode;
    const p = mistakeState.positions[id];
    if (!p) return;
    const cur = point(ev);
    mistakeState.drag = { id, dx: p.x - cur.x, dy: p.y - cur.y, pointerId: ev.pointerId };
    svg.setPointerCapture(ev.pointerId);
    ev.preventDefault();
  });
  svg.addEventListener('pointermove', (ev) => {
    const drag = mistakeState.drag;
    if (!drag || drag.pointerId !== ev.pointerId) return;
    const cur = point(ev);
    mistakeState.positions[drag.id] = {
      x: Math.max(80, Math.min(920, cur.x + drag.dx)),
      y: Math.max(60, Math.min(640, cur.y + drag.dy)),
    };
    renderGraphSvg();
  });
  const end = (ev) => {
    if (mistakeState.drag && mistakeState.drag.pointerId === ev.pointerId) mistakeState.drag = null;
  };
  svg.addEventListener('pointerup', end);
  svg.addEventListener('pointercancel', end);
}

async function renderMistakeGraphBody() {
  const body = $('#mistake-body');
  if (!body) return;
  body.innerHTML = '<div class="empty"><span class="spinner"></span>加载关系图…</div>';
  let graph;
  try { graph = await api('/api/mistakes/graph'); } catch (e) {
    body.innerHTML = '<div class="card"><div class="notice red">加载关系图失败：' + esc(e.message || e) + '</div></div>';
    return;
  }
  mistakeState.graph = { nodes: graph.nodes || [], edges: graph.edges || [] };
  const nodes = mistakeState.graph.nodes;
  const edges = mistakeState.graph.edges;
  if (!nodes.length) {
    body.innerHTML = '<div class="card"><div class="empty">还没有错题或文件夹。先加入错题，再建立关系。</div></div>';
    return;
  }
  const key = nodes.map((n) => n.id).sort().join('|');
  if (mistakeState.graphKey !== key) {
    mistakeState.graphKey = key;
    mistakeState.positions = {};
    ensureGraphPositions();
    layoutGraph();
  }
  const nodeOptions = nodes.map((n) => '<option value="' + esc(n.id) + '">' + esc((n.type === 'folder' ? '📁 ' : '📄 ') + n.label) + '</option>').join('');
  const nodeMap = {};
  nodes.forEach((n) => { nodeMap[n.id] = n; });
  const relationRows = edges.map((e) => {
    const s = nodeMap[e.source], t = nodeMap[e.target];
    return '<div class="mistake-relation-row">' +
      '<span>' + esc(s ? s.label : e.source) + ' → ' + esc(t ? t.label : e.target) + (e.label ? ' · ' + esc(e.label) : '') + '</span>' +
      '<button class="btn small ghost" data-graph-del="' + e.id + '" type="button">删除</button></div>';
  }).join('');
  body.innerHTML =
    '<div class="card">' +
      '<div class="chips">' +
        '<select id="graph-source">' + nodeOptions + '</select>' +
        '<span class="muted small">→</span>' +
        '<select id="graph-target">' + nodeOptions + '</select>' +
        '<input id="graph-label" type="text" maxlength="60" placeholder="关系名称，如：同类 / 前置">' +
        '<button class="btn small primary" id="graph-add" type="button">添加关系</button>' +
      '</div>' +
      '<p class="muted small">可以连接错题、文件夹到任意其他节点；拖动节点可调整布局。</p>' +
      '<div class="mistake-graph" id="mistake-graph"></div>' +
      '<div class="chips">' +
        '<button class="btn small" id="graph-refresh" type="button">刷新</button>' +
        '<button class="btn small ghost" id="graph-reset" type="button">重置节点位置</button>' +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>关系列表</h3>' + (relationRows || '<div class="muted small">还没有关系。可以用上面的表单创建。</div>') + '</div>';
  renderGraphSvg();
  const targetSelect = $('#graph-target');
  if (targetSelect && targetSelect.options.length > 1) targetSelect.selectedIndex = 1;
  $('#graph-add').onclick = async () => {
    const source = String($('#graph-source').value || '').split(':');
    const target = String($('#graph-target').value || '').split(':');
    if (source.length !== 2 || target.length !== 2) return;
    try {
      await api('/api/mistakes/relations', {
        method: 'POST',
        body: {
          source_type: source[0], source_id: Number(source[1]),
          target_type: target[0], target_id: Number(target[1]),
          label: $('#graph-label').value.trim(),
        },
      });
      await refreshMistakesView();
    } catch (e) { toast('添加关系失败：' + (e.message || e), 'error'); }
  };
  $('#graph-refresh').onclick = () => refreshMistakesView();
  $('#graph-reset').onclick = () => {
    mistakeState.positions = {};
    ensureGraphPositions();
    layoutGraph();
    renderGraphSvg();
  };
  $$('[data-graph-del]', body).forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api('/api/mistakes/relations/' + Number(btn.dataset.graphDel), { method: 'DELETE' });
        await refreshMistakesView();
      } catch (e) { toast('删除关系失败：' + (e.message || e), 'error'); }
    };
  });
}

async function renderMistakePage(compact) {
  const root = $('#mistake-root');
  if (!root) return;
  const tabs = '<div class="chips">' +
    '<button class="btn small' + (mistakeState.tab === 'files' ? ' primary' : '') + '" id="mistake-tab-files" type="button">文件夹</button>' +
    '<button class="btn small' + (mistakeState.tab === 'graph' ? ' primary' : '') + '" id="mistake-tab-graph" type="button">关系图</button>' +
  '</div>';
  root.innerHTML =
    (compact ? tabs : '<div class="page-head"><div><h2>错题本</h2>' +
      '<div class="sub">像文件管理器一样分文件夹；可把任何错题或文件夹连成关系图。</div></div>' + tabs + '</div>') +
    '<div id="mistake-body"></div>';
  $('#mistake-tab-files').onclick = async () => { mistakeState.tab = 'files'; await renderMistakePage(compact); };
  $('#mistake-tab-graph').onclick = async () => { mistakeState.tab = 'graph'; await renderMistakePage(compact); };
  if (mistakeState.tab === 'graph') await renderMistakeGraphBody();
  else renderMistakeFilesBody();
}

async function refreshMistakesView() {
  if (state.view === 'custom') {
    if (customSetState.tab !== 'mistakes') return;
    await loadMistakeData();
    await renderMistakePage(true);
    return;
  }
  if (state.view !== 'mistakes') return;
  await loadMistakeData();
  await renderMistakePage(false);
}

let customSetState = { tab: 'mine' };

async function viewCustomSet() {
  const main = $('#main');
  const tab = customSetState.tab || 'mine';
  main.innerHTML =
    '<div class="page-head"><div><h2>自定义题集</h2>' +
      '<div class="sub">我的上传/扫描题集与错题本合并管理；题库和抽题来源可按具体题集或错题本文件夹筛选。</div></div>' +
      '<div class="chips">' +
        '<button class="btn small' + (tab === 'mine' ? ' primary' : '') + '" id="custom-set-tab-mine" type="button">我的题集</button>' +
        '<button class="btn small' + (tab === 'mistakes' ? ' primary' : '') + '" id="custom-set-tab-mistakes" type="button">错题本</button>' +
      '</div>' +
    '</div>' +
    '<div id="custom-set-body"></div>';
  $('#custom-set-tab-mine').onclick = async () => {
    customSetState.tab = 'mine';
    await viewCustomSet();
  };
  $('#custom-set-tab-mistakes').onclick = async () => {
    customSetState.tab = 'mistakes';
    await viewCustomSet();
  };
  const body = $('#custom-set-body');
  if (tab === 'mistakes') {
    body.innerHTML = '<div id="mistake-root"><div class="empty"><span class="spinner"></span>加载错题本…</div></div>';
    try {
      await loadMistakeData();
      await renderMistakePage(true);
    } catch (e) {
      body.innerHTML = '<div class="card"><div class="notice red">加载错题本失败：' + esc(e.message || e) + '</div></div>';
    }
  } else {
    body.innerHTML = '<div id="custom-manager-root"></div>';
    await renderCustomManager($('#custom-manager-root'));
  }
}

async function viewMistakes() {
  const main = $('#main');
  main.innerHTML = '<div id="mistake-root"><div class="empty"><span class="spinner"></span>加载错题本…</div></div>';
  try {
    await loadMistakeData();
    await renderMistakePage(false);
  } catch (e) {
    main.innerHTML = '<div class="card"><div class="notice red">加载错题本失败：' + esc(e.message || e) + '</div></div>';
  }
}

/* ============================================================ 启动 */
const VIEWS = {
  dashboard: viewDashboard,
  points: viewPoints,
  bank: viewBank,
  scan: viewScan,
  custom: viewCustomSet,
  mistakes: viewMistakes,
  quiz: viewQuiz,
  analysis: viewAnalysis,
  plan: viewPlan,
  report: viewLearningReport,
  mock: viewMock,
  lectures: viewLectures,
  key: viewKey,
  pack: viewPack,
  account: viewAccount,
  billing: viewBilling,
  admin: viewAdmin,
};

async function init() {
  if (EMBED) document.body.classList.add('embed-mode');
  bindAuth();
  initAIPanel();
  initCSPanel();
  initVoiceInput();
  bindPlanFileDrop();
  bindBankFileDrop();
  document.addEventListener('click', (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('[data-mistake-add]') : null;
    if (!btn) return;
    ev.preventDefault();
    ev.stopPropagation();
    openMistakeFolderModal({
      title: '加入错题本',
      kind: btn.dataset.mistakeKind || 'bank',
      refId: btn.dataset.mistakeAdd || '',
    });
  });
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
  // Windows 本地版：账号、登录和授权全部以主机账号服务为准。
  try {
    const s = await api('/api/platform/session');
    state.platformMode = true;
    localStorage.removeItem('gs_token');
    if (!s.server_available) {
      logoutLocal();
      showPlatformAuth(s.message || '账号服务暂时不可用，请稍后重试', true);
      return;
    }
    if (s.authenticated && s.token && s.user) {
      setSession(s.token, s.user);
      return;
    }
    logoutLocal();
    showPlatformAuth(s.message || '', false);
    return;
  } catch (e) {
    // 无论是本地后端异常、旧后端没有平台接口，还是网络失败，都不能回退到本地账号。
    state.platformMode = true;
    logoutLocal();
    showPlatformAuth('账号服务暂时不可用，请稍后重试', true);
    return;
  }
}

document.addEventListener('DOMContentLoaded', init);
