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
  { value: '自定义', label: '自定义题库' },
];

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
  const token = state.token;
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text)
      .then(() => { if (token === state.token) toast('已复制', 'success'); })
      .catch(() => { if (token === state.token) prompt('复制下面内容：', text); });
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
let nativeVoiceToken = null;
const nativeVoice = !!(window.chrome && window.chrome.webview);

function stopMediaStream(stream) {
  try { if (stream) stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* 已停止 */ }
}

function resetVoiceInput() {
  voiceTarget = null;
  if (nativeVoice && nativeVoiceToken !== null) {
    nativeVoiceToken = null;
    try { window.chrome.webview.postMessage({ type: 'voice-stop' }); } catch (e) { /* 已停止 */ }
  }
  const rec = window.__voiceRecognition;
  window.__voiceRecognition = null;
  try { if (rec) rec.abort(); } catch (e) { /* 已停止 */ }
  if (voiceRecorder) {
    voiceRecorder.ondataavailable = voiceRecorder.onstop = null;
    try { if (voiceRecorder.state !== 'inactive') voiceRecorder.stop(); } catch (e) { /* 已停止 */ }
    voiceRecorder = null;
  }
  stopMediaStream(voiceStream);
  voiceStream = null;
  voiceBusy = voiceListening = false;
  setVoiceButton('🎤 语音输入', false);
}

function isVoiceTarget(el) {
  if (!el || !el.matches) return false;
  if (el.matches('textarea')) return true;
  if (el.matches('input[type=text], input[type=search], input[type=email], input[type=url], input[type=tel]')) return true;
  return !!el.isContentEditable;
}

function insertVoiceText(text) {
  if (!voiceTarget || !voiceTarget.isConnected || !text) return;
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
      if (rec !== window.__voiceRecognition) return;
      voiceListening = true;
      voiceBusy = true;
      setVoiceButton('🔴 正在听…', true);
    };
    rec.onresult = (ev) => {
      if (rec !== window.__voiceRecognition) return;
      const text = Array.from(ev.results || []).map((r) => (r[0] && r[0].transcript) || '').join('').trim();
      if (text) {
        insertVoiceText(text);
        toast('语音已填入', 'success');
      }
    };
    rec.onerror = (ev) => {
      if (rec !== window.__voiceRecognition) return;
      if (ev && (ev.error === 'not-allowed' || ev.error === 'service-not-allowed')) {
        toast('没有麦克风权限：请在浏览器/系统中允许本页面使用麦克风', 'error');
      } else if (ev && ev.error === 'no-speech') {
        toast('没有听到声音，请再说一次', 'error');
      } else {
        toast('语音识别失败：请下载本地语音模型，或检查麦克风/网络', 'error');
      }
    };
    rec.onend = () => {
      if (rec !== window.__voiceRecognition) return;
      window.__voiceRecognition = null;
      voiceListening = false;
      voiceBusy = false;
      setVoiceButton('🎤 语音输入', false);
    };
    rec.start();
  } catch (e) {
    window.__voiceRecognition = null;
    voiceBusy = false;
    toast('语音输入启动失败：' + (e.message || e), 'error');
  }
}

async function startVoiceRecording() {
  const token = state.token;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    startWebSpeechFallback();
    return;
  }
  voiceBusy = true;
  setVoiceButton('正在准备麦克风…', true);
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (token !== state.token) { stopMediaStream(stream); return; }
    voiceStream = stream;
    const chunks = [];
    const recorder = new MediaRecorder(stream);
    voiceRecorder = recorder;
    recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = async () => {
      stopMediaStream(stream);
      if (token !== state.token || recorder !== voiceRecorder) return;
      voiceStream = null;
      voiceRecorder = null;
      setVoiceButton('识别中…', true);
      try {
        const blob = new Blob(chunks, { type: (chunks[0] && chunks[0].type) || 'audio/webm' });
        if (!blob.size) { setVoiceButton('🎤 语音输入', false); voiceBusy = false; toast('没有录到声音', 'error'); return; }
        const wav = await blobToWav16k(blob);
        if (token !== state.token) return;
        const fd = new FormData();
        fd.append('audio', wav, 'voice.wav');
        const r = await api('/api/voice/transcribe', { method: 'POST', body: fd });
        if (token !== state.token) return;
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
        if (token !== state.token) return;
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
    if (token !== state.token) return;
    resetVoiceInput();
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
  if (nativeVoice && !window.__nativeVoiceBound) {
    window.__nativeVoiceBound = true;
    window.chrome.webview.addEventListener('message', (ev) => {
      let data = ev && ev.data;
      if (typeof data === 'string') {
        try { data = JSON.parse(data); } catch (e) { return; }
      }
      if (!data || !data.type || nativeVoiceToken !== state.token) return;
      if (data.type === 'voice-state') {
        if (data.state === 'listening') {
          voiceListening = true;
          voiceBusy = true;
          setVoiceButton('🔴 正在听…', true);
        } else {
          nativeVoiceToken = null;
          voiceListening = false;
          voiceBusy = false;
          setVoiceButton('🎤 语音输入', false);
        }
      } else if (data.type === 'voice-result') {
        if (!voiceListening) return;
        nativeVoiceToken = null;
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
        nativeVoiceToken = null;
        voiceListening = false;
        voiceBusy = false;
        setVoiceButton('🎤 语音输入', false);
        toast('语音识别失败：' + (data.message || '请检查麦克风'), 'error');
      }
    });
  }
  btn.onclick = () => {
    if (nativeVoice) {
      if (voiceListening || voiceBusy) {
        nativeVoiceToken = null;
        try { window.chrome.webview.postMessage({ type: 'voice-stop' }); } catch (e) { /* 忽略 */ }
        voiceListening = false;
        voiceBusy = false;
        setVoiceButton('🎤 语音输入', false);
        return;
      }
      if (!voiceTarget) { toast('先点一下要填写的输入框，再点语音输入', 'error'); return; }
      nativeVoiceToken = state.token;
      voiceBusy = true;
      setVoiceButton('正在准备麦克风…', true);
      try { window.chrome.webview.postMessage({ type: 'voice-start' }); }
      catch (e) { nativeVoiceToken = null; voiceBusy = false; setVoiceButton('🎤 语音输入', false); toast('桌面语音启动失败', 'error'); }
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
  uploadController: null,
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
};

function defaultQuizState() {
  return {
    filter: { sections: [], sources: [], tags: [], scope: 'plan' },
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
  const token = state.token;
  if (!token) return;
  try {
    const [t, s] = await Promise.all([
      api('/api/activity/ai/latest?mode=teacher'),
      api('/api/activity/ai/latest?mode=support'),
    ]);
    if (token !== state.token) return;
    // 首屏请求可能晚于发送、切换历史或「新对话」，此时不覆盖已选会话。
    for (const [holder, latest, render] of [[state.ai, t, renderAIPanel], [state.cs, s, renderCSPanel]]) {
      if (holder.sessionId || holder.sending || holder.messages.length) continue;
      holder.messages = (latest.messages || []).map((m) => ({ role: m.role, content: m.content }));
      holder.sessionId = latest.session_id || newAISessionId();
      render();
    }
  } catch (e) { /* 历史加载失败不影响聊天 */ }
}

async function openAIHistory(mode) {
  const token = state.token;
  const root = $('#modal-root');
  if (!root || !token) return;
  mode = mode === 'support' ? 'support' : 'teacher';
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>' + (mode === 'support' ? 'AI 客服历史' : 'AI 老师历史') + '</h3>' +
      '<p class="muted small">历史对话保存在服务器；点一条会加载到对应面板。</p>' +
      '<div id="ai-history-list"><div class="empty"><span class="spinner"></span>加载中…</div></div>' +
      '<div class="row"><button class="btn" id="ai-history-close" type="button">关闭</button></div>' +
    '</div></div>';
  const list = $('#ai-history-list');
  const current = () => token === state.token && $('#ai-history-list') === list;
  let selection = 0;
  $('#ai-history-close').onclick = () => { root.innerHTML = ''; };
  try {
    const r = await api('/api/activity/ai/sessions?mode=' + mode + '&limit=30');
    if (!current()) return;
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
        if (!current()) return;
        const holder = mode === 'support' ? state.cs : state.ai;
        if (holder.sending) { toast('请等本次回复完成后再切换对话'); return; }
        const sessionId = ensureSession(holder);
        const count = holder.messages.length;
        const request = ++selection;
        const selected = () => current() && request === selection && holder.sessionId === sessionId && holder.messages.length === count;
        try {
          const h = await api('/api/activity/ai/history?mode=' + mode + '&session_id=' + encodeURIComponent(b.dataset.aiSession));
          if (!selected()) return;
          holder.messages = (h.items || []).map((m) => ({ role: m.role, content: m.content }));
          holder.sessionId = b.dataset.aiSession;
          root.innerHTML = '';
          if (mode === 'support') { toggleCSPanel(true); renderCSPanel(); }
          else { toggleAIPanel(true); renderAIPanel(); }
        } catch (e) { if (selected()) toast(e.message, 'error'); }
      };
    });
  } catch (e) {
    if (!current()) return;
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

const ADMIN_STATUS = '管理员 · 免做分享与问卷';

function isAdmin(user = state.user) {
  return !!user && (user.is_admin === true || user.is_admin === 1);
}

// 业务记录只使用接口给出的展示名，不能用本地账号或用户列表反查。
function businessUsername(row) {
  if (!row || row.user_id === null || isAdmin(row) || !row.username) return '匿名用户';
  return isAdmin() && row.user_id === state.user.id ? '匿名用户' : row.username;
}

function userHasAccess() {
  const u = state.user;
  if (!u) return false;
  // 高数本体永久免费：旧套餐值与到期时间只在历史记录中保留，不再阻挡使用；
  // 使用前问卷门槛由服务端 access_gate 单独控制。
  return true;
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

function checkSession(token) {
  if (token !== state.token) throw Object.assign(new Error('登录账号已切换'), { code: 'session_changed' });
}

function showRequestError(error) {
  if (error.code !== 'session_changed') toast(error.message, 'error');
}

async function api(path, opts = {}) {
  const token = state.token;
  const headers = Object.assign({}, opts.headers || {});
  if (token) headers['Authorization'] = 'Bearer ' + token;
  let body = opts.body;
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  } else if (body && typeof AbortController !== 'undefined') {
    if (!state.uploadController) state.uploadController = new AbortController();
    opts = Object.assign({ signal: state.uploadController.signal }, opts);
  }
  let res;
  try {
    res = await fetch(path, Object.assign({}, opts, { headers, body }));
  } catch (e) {
    checkSession(token);
    const err = new Error('无法连接服务器，请确认服务已启动');
    err.network = true;
    throw err;
  }
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  // 换号后，旧请求的业务数据、401 和到期状态都不能落到新会话。
  checkSession(token);
  if (!res.ok) {
    const d = data.detail;
    const msg = (d && d.message) || (typeof d === 'string' ? d : '') || data.message || ('请求失败（' + res.status + '）');
    const err = new Error(msg);
    err.status = res.status;
    err.code = d && d.code;
    err.detail = d;
    err.data = data;
    if (res.status === 401 && token && !path.startsWith('/api/auth/')) {
      setTimeout(() => {
        if (token !== state.token) return;
        logoutLocal();
        toast(msg || '登录已失效，请重新登录', 'error');
      }, 0);
    }
    if (err.code === 'access_gate' && token && !isAdmin()) {
      setTimeout(() => { if (token === state.token) maybeShowAccessGate(); }, 0);
    }
    throw err;
  }
  return data;
}

/* ============================================================ 注册前置：专属分享链接与 3 位访客 */
const reg = {
  status: null,
  starting: false,
  refreshing: false,
  submitting: false,
  expired: false,
  error: '',
  msg: '',
  timer: null,
  delay: 4000,
  seq: 0,
};

function isLocalOnlyLink(link) {
  try {
    const host = (new URL(link, location.origin).hostname || '').toLowerCase();
    return host === '127.0.0.1' || host === 'localhost' || host === '[::1]' || host === '::1';
  } catch (e) { return false; }
}

function regIsActive() {
  const panel = $('#register-panel');
  return !state.token && !!panel && !panel.classList.contains('hidden') && !$('#auth-view').classList.contains('hidden');
}

function regNormalize(d) {
  if (!d || typeof d !== 'object') return null;
  if (typeof d.share_link !== 'string' || typeof d.share_visits !== 'number' || typeof d.share_done !== 'boolean') return null;
  const required = Number(d.share_required);
  return {
    share_link: d.share_link,
    share_visits: Math.max(0, Math.floor(Number(d.share_visits) || 0)),
    share_required: required > 0 ? Math.floor(required) : 3,
    share_done: !!d.share_done,
    expires_at: typeof d.expires_at === 'string' ? d.expires_at : '',
  };
}

function regLinkHref(status) {
  const raw = (status && status.share_link) || '';
  if (!raw) return '';
  try { return new URL(raw, location.origin).href; } catch (e) { return raw; }
}

function regStopAuto() {
  if (reg.timer) clearTimeout(reg.timer);
  reg.timer = null;
}

function regSchedule() {
  regStopAuto();
  if (!regIsActive() || document.hidden || reg.starting || reg.refreshing || reg.expired) return;
  if (!reg.status || reg.status.share_done) return;
  reg.timer = setTimeout(() => {
    reg.timer = null;
    if (regIsActive() && !document.hidden) regRefresh(false);
  }, reg.delay);
}

function regLeave() {
  regStopAuto();
  reg.seq++;
  reg.starting = false;
  reg.refreshing = false;
}

function regReset() {
  regLeave();
  reg.status = null;
  reg.submitting = false;
  reg.expired = false;
  reg.error = '';
  reg.msg = '';
  reg.delay = 4000;
  const form = $('#register-form');
  if (form) form.reset();
  regRender();
}

function regRender() {
  if (!$('#register-panel')) return;
  const status = reg.status;
  const link = regLinkHref(status);
  const ready = !!(status && status.share_done);
  const startBtn = $('#reg-start-btn');
  if (startBtn) {
    startBtn.disabled = reg.starting || reg.submitting;
    startBtn.classList.toggle('hidden', !!status);
    startBtn.textContent = reg.starting ? '正在获取专属分享链接…'
      : (reg.expired || reg.error ? '重新获取专属分享链接' : '获取专属分享链接');
  }
  const intro = $('#reg-share-intro');
  if (intro) intro.classList.toggle('hidden', ready);
  const shareBox = $('#reg-share-box');
  if (shareBox) shareBox.classList.toggle('hidden', !status || ready);
  const doneBox = $('#reg-share-done');
  if (doneBox) {
    const required = (status && status.share_required) || 3;
    doneBox.textContent = ready
      ? '✅ 已完成：专属分享链接已有 ' + status.share_visits + ' / ' + required + ' 位访客打开，请在下方创建账号（注册后填写使用前问卷即可使用）。'
      : '';
    doneBox.classList.toggle('hidden', !ready);
  }
  if (status) {
    const required = status.share_required || 3;
    const progressText = $('#reg-share-progress');
    if (progressText) progressText.textContent = '已有 ' + status.share_visits + ' / ' + required + ' 位访客打开';
    const stateTag = $('#reg-share-state');
    if (stateTag) {
      stateTag.textContent = status.share_done ? '已达标' : '还差 ' + Math.max(0, required - status.share_visits) + ' 位';
      stateTag.className = 'tag ' + (status.share_done ? 'green' : 'amber');
    }
    const bar = $('#reg-share-bar');
    if (bar) bar.style.width = Math.min(100, Math.round(status.share_visits / required * 100)) + '%';
    const linkInput = $('#reg-share-link');
    if (linkInput) linkInput.value = link;
    const localNotice = $('#reg-local-notice');
    if (localNotice) localNotice.classList.toggle('hidden', !(link && isLocalOnlyLink(link)));
  }
  const errBox = $('#reg-msg');
  if (errBox) {
    errBox.textContent = reg.error || '';
    errBox.classList.toggle('hidden', !reg.error);
  }
  const shareMsg = $('#reg-share-msg');
  if (shareMsg) {
    let text = reg.msg || '';
    if (!text && status && !ready) {
      text = '链接 24 小时内有效；请让新访客打开，自己在当前浏览器打开不计数。每 4 秒自动更新进度，离开本页自动停止，也可点「刷新进度」。';
    }
    shareMsg.textContent = text;
  }
  const accountStep = $('#reg-step-account');
  if (accountStep) accountStep.classList.toggle('hidden', !ready);
  const submitBtn = $('#reg-submit');
  if (submitBtn) submitBtn.disabled = !ready || reg.submitting || reg.starting;
  const step1 = document.querySelector('.reg-step[data-reg-step="1"]');
  const step2 = document.querySelector('.reg-step[data-reg-step="2"]');
  if (step1) step1.className = 'reg-step ' + (ready ? 'done' : ((status || reg.starting) ? 'active' : ''));
  if (step2) step2.className = 'reg-step ' + (ready ? 'active' : '');
  const copyBtn = $('#reg-copy-link');
  const copyTextBtn = $('#reg-copy-text');
  const refreshBtn = $('#reg-refresh-btn');
  if (copyBtn) copyBtn.disabled = !link;
  if (copyTextBtn) copyTextBtn.disabled = !link;
  if (refreshBtn) {
    refreshBtn.disabled = reg.refreshing || reg.starting || !status;
    refreshBtn.textContent = reg.refreshing ? '刷新中…' : '刷新进度';
  }
}
async function regStart() {
  if (state.token) return;
  const seq = ++reg.seq;
  regStopAuto();
  reg.starting = true;
  reg.refreshing = false;
  reg.expired = false;
  reg.error = '';
  reg.msg = '';
  reg.status = null;
  reg.delay = 4000;
  regRender();
  try {
    let data = await api('/api/auth/registration/start', { method: 'POST', credentials: 'same-origin', cache: 'no-store' });
    if (seq !== reg.seq || state.token) return;
    if (!regNormalize(data)) {
      data = await api('/api/auth/registration/status', { credentials: 'same-origin', cache: 'no-store' });
      if (seq !== reg.seq || state.token) return;
    }
    const norm = regNormalize(data);
    if (!norm) throw new Error('服务器返回的分享进度格式不正确');
    reg.status = norm;
  } catch (e) {
    if (seq !== reg.seq || state.token) return;
    if (e.status === 410 || e.code === 'registration_expired') {
      reg.expired = true;
      reg.error = '分享凭证已过期，请重新获取专属分享链接。';
    } else {
      reg.error = '获取专属分享链接失败：' + (e.message || '请稍后重试');
    }
  } finally {
    if (seq === reg.seq && !state.token) {
      reg.starting = false;
      if (regIsActive()) regRender();
      regSchedule();
    }
  }
}

async function regRefresh(manual, keepMsg) {
  if (reg.starting || reg.refreshing || state.token || !regIsActive()) return null;
  const seq = reg.seq;
  reg.refreshing = true;
  if (manual && !keepMsg) { reg.msg = '正在刷新进度…'; regRender(); }
  else if (manual) regRender();
  try {
    const data = await api('/api/auth/registration/status', { credentials: 'same-origin', cache: 'no-store' });
    if (seq !== reg.seq) return null;
    const norm = regNormalize(data);
    if (!norm) throw new Error('服务器返回的分享进度格式不正确');
    const wasDone = !!(reg.status && reg.status.share_done);
    reg.status = norm;
    reg.expired = false;
    if (!keepMsg) { reg.error = ''; reg.msg = ''; }
    reg.delay = 4000;
    if (norm.share_done && !wasDone) toast('已有 ' + norm.share_required + ' 位访客打开专属分享链接，可以注册了', 'success');
    return norm;
  } catch (e) {
    if (seq !== reg.seq) return null;
    if (e.status === 410 || e.code === 'registration_expired') {
      reg.status = null;
      reg.expired = true;
      reg.error = '分享凭证已过期，请重新获取专属分享链接。';
      reg.msg = '';
      regStopAuto();
    } else {
      reg.msg = '刷新进度失败：' + (e.message || '请稍后重试');
      if (!manual) reg.delay = Math.min(reg.delay * 2, 15000);
    }
    return null;
  } finally {
    if (seq === reg.seq) {
      reg.refreshing = false;
      if (regIsActive()) { regRender(); regSchedule(); }
    }
  }
}

function regEnter() {
  if (state.token || !$('#register-panel')) return;
  regRender();
  regStart();
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) { regStopAuto(); return; }
  if (regIsActive() && reg.status && !reg.status.share_done && !reg.expired) regRefresh(false);
});

/* ============================================================ 登录 / 注册 */
function setSession(token, user) {
  if (state.token && state.token !== token) logoutLocal();
  resetVoiceInput();
  state.token = token;
  state.user = user;
  state.onboardingShown = false;
  state.onboardingSkipped = false;
  state.quiz = defaultQuizState();
  state.cs = { messages: [], sending: false, sessionId: '' };
  state.ai.messages = [];
  state.ai.sessionId = '';
  localStorage.setItem('gs_token', token);
  showApp();
}

async function logout() {
  const token = state.token;
  try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
  if (token === state.token) logoutLocal();
}

function logoutLocal() {
  if (state.token && state.token === localStorage.getItem('gs_token')) localStorage.removeItem('gs_token');
  if (state.user) {
    $('#login-form').reset();
    $('#register-form').reset();
    $('#forgot-form').reset();
    $('#forgot-question').textContent = '';
  }
  state.token = '';
  state.user = null;
  resetVoiceInput();
  stopMediaStream(quickShotStream);
  quickShotStream = null;
  quickShotBusy = false;
  if (pdfPageObserver) pdfPageObserver.disconnect();
  if (qCropObserver) qCropObserver.disconnect();
  state.view = 'dashboard';
  state.account = null;
  state.providers = null;
  state.taxonomy = null;
  state.pendingPoint = null;
  state.currentPoint = null;
  state.pointIndex = [];
  state.bankFilter = null;
  state.pendingLecture = null;
  state.currentLecture = null;
  state.lectureDetail = null;
  state.selectedSections = [];
  state.planFocus = '';
  state.materialFiles = [];
  state.customFiles = [];
  if (state.uploadController) state.uploadController.abort();
  state.uploadController = null;
  releaseQuizImages();
  state.quiz = defaultQuizState();
  state.ai.messages = [];
  state.ai.sessionId = '';
  state.ai.quote = '';
  state.ai.image = '';
  state.ai.open = false;
  state.ai.sending = false;
  state.ai.mode = 'teacher';
  state.ai.saved = {};
  state.cs = { messages: [], sending: false, sessionId: '' };
  clearTimeout(toastTimer);
  $('#toast').className = 'toast hidden';
  $('#toast').textContent = '';
  $('#main').innerHTML = '';
  $('#sidebar').innerHTML = '';
  $('#sidebar').classList.remove('open');
  $('#modal-root').innerHTML = '';
  $('#child-modal-root').innerHTML = '';
  $('#ai-input').value = '';
  const aiImageInput = $('#ai-image-input');
  if (aiImageInput) aiImageInput.value = '';
  const csInput = $('#cs-input');
  if (csInput) csInput.value = '';
  const csChat = $('#cs-chat');
  if (csChat) csChat.innerHTML = '';
  const csSuggest = $('#cs-suggest');
  if (csSuggest) csSuggest.innerHTML = '';
  updateChip();
  setAIContext('');
  updateAIModeUI();
  renderAIPanel();
  document.body.classList.remove('ai-open');
  panelZ = 80;
  const aiPanel = $('#ai-panel');
  resetPanel(aiPanel);
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.add('hidden');
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.add('hidden');
  const csPanel = $('#cs-panel');
  resetPanel(csPanel);
  document.body.classList.remove('cs-open');
  const aiSel = $('#ai-select-btn');
  if (aiSel) { aiSel.classList.add('hidden'); delete aiSel.dataset.text; }
  $('#app-view').classList.add('hidden');
  $('#auth-view').classList.remove('hidden');
  $('#login-form').classList.remove('hidden');
  $('#register-panel').classList.add('hidden');
  $('#forgot-form').classList.add('hidden');
  regReset();
  const voiceBtn = $('#voice-btn');
  if (voiceBtn) voiceBtn.classList.add('hidden');
  $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === 'login'));
}

function showApp() {
  $('#modal-root').innerHTML = '';
  $('#auth-view').classList.add('hidden');
  $('#app-view').classList.remove('hidden');
  loadSelectedSections();
  loadPlanFocus();
  const aiFab = $('#ai-fab');
  if (aiFab) aiFab.classList.add('hidden');
  const csFab = $('#cs-fab');
  if (csFab) csFab.classList.remove('hidden');
  const voiceBtn = $('#voice-btn');
  if (voiceBtn) voiceBtn.classList.remove('hidden');
  const aiPanel = $('#ai-panel');
  if (aiPanel) aiPanel.classList.add('hidden');
  const csPanel = $('#cs-panel');
  if (csPanel) csPanel.classList.add('hidden');
  document.body.classList.remove('ai-open', 'cs-open');
  state.ai.open = false;
  buildSidebar();
  updateChip();
  $('#main').innerHTML = '<div class="card"><div class="empty"><span class="spinner"></span>正在检查使用权限…</div></div>';
  const token = state.token;
  setTimeout(() => { if (token && token === state.token) startupFlow(); }, 500);
}

async function startupFlow() {
  const token = state.token;
  if (!token) return;
  // 使用前问卷优先于 API Key 引导：新账号必须先填完问卷，不被引导弹窗抢占。
  if (await maybeShowAccessGate()) return;
  if (token !== state.token) return;
  const opened = await maybeOnboardApiKey();
  if (opened || token !== state.token) return;
  showNormalApp();
}

async function continueAfterOnboarding() {
  const token = state.token;
  if (!token) return;
  if (await maybeShowAccessGate()) return;
  if (token !== state.token) return;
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
}

/* 首次进入（没有 API Key）时：只让用户粘贴一个 DeepSeek API Key，自动配好文字+视觉两个模型 */
async function maybeOnboardApiKey() {
  if (EMBED) return false;
  const token = state.token;
  if (!token || !userHasAccess() || state.onboardingShown || state.onboardingSkipped) return false;
  state.onboardingShown = true;
  try {
    const acc = await api('/api/account');
    if (token !== state.token) return false;
    if (acc.api_key && acc.api_key.has_key) return false;
  } catch (e) { return false; }
  openApiKeyOnboarding();
  return true;
}

function openApiKeyOnboarding() {
  const token = state.token;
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
      if (token !== state.token) return;
      root.innerHTML = '';
      toast('API Key 已保存', 'success');
      continueAfterOnboarding();
    } catch (e) {
      if (token !== state.token) return;
      msg('<div class="notice red" style="margin-top:8px">' + esc(e.message) + '</div>');
      btn.disabled = false;
      btn.textContent = '保存并开始';
    }
  };
  setTimeout(() => { const inp = $('#onboarding-key'); if (token === state.token && inp) inp.focus(); }, 100);
}

async function maybeShowAccessGate() {
  const token = state.token;
  if (!token || isAdmin()) return false;
  let g;
  try {
    g = await api('/api/access/status');
  } catch (e) {
    if (token !== state.token || e.code === 'session_changed') return false;
    // 校验失败不能默认放行学习内容：停留在阻挡界面并提供重试。
    showGateLoadError(e);
    return true;
  }
  if (token !== state.token || isAdmin()) return false;
  if (!g || typeof g.gate_required !== 'boolean' || typeof g.gate_done !== 'boolean') {
    showGateLoadError(new Error('服务器返回的使用权限状态格式不正确'));
    return true;
  }
  if (g.gate_required && !g.gate_done) {
    showAccessGate(g);
    return true;
  }
  return false;
}

function showGateLoadError(error) {
  const root = $('#modal-root');
  const token = state.token;
  if (!root || !token || isAdmin()) return;
  root.innerHTML =
    '<div class="modal-mask gate-mask"><div class="modal gate-modal-narrow">' +
      '<h3>暂时无法确认使用权限</h3>' +
      '<p class="muted small">无法校验使用前问卷状态，暂时不能进入学习内容。请检查网络或稍后重试。</p>' +
      '<div class="notice red">' + esc((error && error.message) || '状态校验失败') + '</div>' +
      '<div class="row">' +
        '<button class="btn" id="gate-status-logout" type="button">退出登录</button>' +
        '<button class="btn primary" id="gate-status-retry" type="button">重试</button>' +
      '</div>' +
    '</div></div>';
  const retry = $('#gate-status-retry');
  if (retry) retry.onclick = () => {
    if (token !== state.token) return;
    root.innerHTML = '';
    startupFlow();
  };
  const out = $('#gate-status-logout');
  if (out) out.onclick = () => { logout(); };
}

function gateShareUrl(g) {
  const raw = g.share_link || '';
  try { return new URL(raw, location.origin).href; } catch (e) { return raw; }
}

function showAccessGate(g) {
  const root = $('#modal-root');
  const token = state.token;
  if (!root || !token || isAdmin() || !g) return;
  const link = g.share_link ? gateShareUrl(g) : '';
  const localOnly = !!(link && isLocalOnlyLink(link));
  const shareDone = !!g.share_done;
  const surveyDone = !!g.survey_done;
  const required = Number(g.share_required || 3);
  const questions = Array.isArray(g.survey_questions) ? g.survey_questions : [];
  const shareHtml = shareDone ? '' :
    '<div class="gate-block">' +
      '<h4>分享报名进度</h4>' +
      '<p class="muted small">请先把专属分享链接分享给 ' + required + ' 位新访客在浏览器中打开（24 小时内有效，自己打开不计数）。当前已有 <strong>' + Number(g.share_visits || 0) + ' / ' + required + '</strong> 位访客打开。</p>' +
      (localOnly ? '<div class="notice red">这是仅本机可打开的本地链接（127.0.0.1 / localhost / [::1]），发给别人无法访问。请联系管理员在管理后台配置公网地址。</div>' : '') +
      (link ? '<label>我的专属分享链接<input id="gate-share-link" readonly value="' + esc(link) + '"></label>' +
        '<div class="chips" style="margin-bottom:8px"><button class="btn small primary" id="gate-copy-link" type="button">复制链接</button>' +
        '<button class="btn small" id="gate-refresh" type="button">刷新进度</button></div>' : '') +
    '</div>';
  const surveyHtml = surveyDone
    ? '<div class="notice green">✅ 问卷已完成</div>'
    : questions.map((q) => q.type === 'choice'
      ? '<div class="gate-q"><label>' + esc(q.label) + (q.required ? ' <span class="reg-required">*</span>' : '') + '</label><select data-survey="' + esc(q.id) + '"><option value="">请选择</option>' +
        (q.options || []).map((o) => '<option value="' + esc(o) + '">' + esc(o) + '</option>').join('') + '</select></div>'
      : '<div class="gate-q"><label>' + esc(q.label) + (q.required ? ' <span class="reg-required">*</span>' : '') + '</label><input data-survey="' + esc(q.id) + '" placeholder="' + esc(q.placeholder || '') + '"></div>'
    ).join('') + (questions.length
      ? '<div class="chips"><button class="btn small primary" id="gate-survey-submit" type="button">提交问卷</button></div>'
      : '<div class="notice red">问卷题目加载失败，请刷新后重试。</div>');
  root.innerHTML =
    '<div class="modal-mask gate-mask"><div class="modal wide gate-modal gate-modal-narrow">' +
      '<h3>使用前问卷</h3>' +
      '<p class="muted small">高数 AI 学习包本体永久免费，无会员、无到期限制。新注册账号填写这份约 1 分钟的问卷后即可使用；历史老账号和管理员无需填写。</p>' +
      '<div class="gate-card">' +
        shareHtml +
        '<div class="gate-block">' +
          (shareDone ? '' : '<h4>填写使用前问卷</h4>') +
          surveyHtml +
        '</div>' +
      '</div>' +
      '<div class="row">' +
        '<button class="btn" id="gate-logout" type="button">退出登录</button>' +
        '<button class="btn primary" id="gate-enter" type="button"' + (shareDone && surveyDone ? '' : ' disabled') + '>完成并进入</button>' +
      '</div>' +
      '<div id="gate-msg" class="muted small" aria-live="polite"></div>' +
    '</div></div>';

  const gateMsg = (text) => { const el = $('#gate-msg'); if (el) el.textContent = text || ''; };
  const refresh = async () => {
    try {
      const ng = await api('/api/access/status');
      if (token !== state.token) return null;
      showAccessGate(ng);
      return ng;
    } catch (e) {
      if (token === state.token) gateMsg(e.message || '刷新失败');
      return null;
    }
  };
  const copyLinkBtn = $('#gate-copy-link');
  if (copyLinkBtn) {
    copyLinkBtn.onclick = () => {
      copyText(link);
      gateMsg(localOnly ? '已复制，但这是仅本机链接，别人无法打开。' : '已复制专属分享链接；新访客打开链接后进度会自动更新。');
    };
  }
  const refreshBtn = $('#gate-refresh');
  if (refreshBtn) {
    refreshBtn.onclick = async () => {
      const ng = await refresh();
      if (!ng || token !== state.token) return;
      const msgEl = $('#gate-msg');
      if (msgEl) msgEl.textContent = ng.gate_done ? '使用前步骤已完成，可以进入软件。' : '进度已刷新，还差分享或问卷，请继续完成。';
    };
  }
  $('#gate-logout').onclick = () => { logout(); };
  const surveyBtn = $('#gate-survey-submit');
  if (surveyBtn) {
    surveyBtn.onclick = async () => {
      const answers = {};
      $$('[data-survey]', root).forEach((el) => { answers[el.getAttribute('data-survey')] = (el.value || '').trim(); });
      const missing = questions.find((q) => q.required && !answers[q.id]);
      if (missing) { gateMsg('请先回答：' + missing.label); return; }
      surveyBtn.disabled = true;
      try {
        const ng = await api('/api/access/survey', { method: 'POST', body: { answers } });
        if (token !== state.token) return;
        toast('问卷已提交', 'success');
        showAccessGate(ng);
        const doneMsg = $('#gate-msg');
        if (doneMsg) doneMsg.textContent = ng && ng.gate_done ? '问卷已完成，点击「完成并进入」即可使用。' : '问卷已保存，请继续完成剩余步骤。';
      } catch (e) {
        if (token !== state.token) return;
        gateMsg(e.message || '提交失败');
        surveyBtn.disabled = false;
      }
    };
  }
  $('#gate-enter').onclick = async () => {
    if (!(shareDone && surveyDone)) { gateMsg('还差分享或问卷，请先完成。'); return; }
    try {
      const ng = await api('/api/access/status');
      if (token !== state.token) return;
      if (ng.gate_required && !ng.gate_done) { showAccessGate(ng); toast('还差一点，继续完成上面的步骤', 'error'); return; }
      root.innerHTML = '';
      startupFlow();
    } catch (e) { if (token === state.token) gateMsg(e.message || '进入失败'); }
  };
}

function updateChip() {
  const u = state.user;
  let suffix = '';
  if (isAdmin()) suffix = ' · ' + ADMIN_STATUS;
  else if (u) suffix = ' · 本体免费';
  $('#user-chip').textContent = u ? (u.username + suffix) : '';
}

function bindAuth() {
  $$('.auth-tabs .tab').forEach((tab) => {
    tab.onclick = () => {
      const name = tab.dataset.tab;
      $$('.auth-tabs .tab').forEach((t) => t.classList.toggle('active', t === tab));
      $('#login-form').classList.toggle('hidden', name !== 'login');
      $('#register-panel').classList.toggle('hidden', name !== 'register');
      $('#forgot-form').classList.add('hidden');
      if (name === 'register') regEnter(); else regLeave();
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
      if (e.code !== 'session_changed') toast(e.message || '登录失败', 'error');
    }
  };

  $('#register-form').onsubmit = async (ev) => {
    ev.preventDefault();
    if (reg.submitting) return;
    if (!reg.status || !reg.status.share_done) {
      reg.msg = '请先完成第一步：获取专属分享链接并让 ' + ((reg.status && reg.status.share_required) || 3) + ' 位访客打开，再提交注册。';
      if (regIsActive()) regRender();
      if (reg.status) regRefresh(true, true);
      return;
    }
    const payload = {
      username: $('#reg-username').value.trim(),
      password: $('#reg-password').value,
      email: $('#reg-email').value.trim() || null,
      recovery_question: $('#reg-question').value.trim() || null,
      recovery_answer: $('#reg-answer').value.trim() || null,
      device_id: getDeviceId(),
      device_name: getDeviceName(),
    };
    reg.submitting = true;
    reg.error = '';
    regRender();
    try {
      const r = await api('/api/auth/register', { method: 'POST', body: payload, credentials: 'same-origin', cache: 'no-store' });
      if (!r || !r.token || !r.user) throw new Error('注册返回数据异常，请重试');
      regLeave();
      reg.submitting = false;
      setSession(r.token, r.user);
      toast('注册成功，已自动登录', 'success');
    } catch (e) {
      if (e.code === 'session_changed') { reg.submitting = false; return; }
      reg.submitting = false;
      if (e.status === 403 && e.code === 'share_required') {
        reg.msg = e.message || '分享任务尚未完成或分享凭证已失效，请先完成第一步。';
        regRefresh(true, true);
      } else {
        reg.error = e.message || '注册失败';
        if (regIsActive()) regRender();
      }
    }
  };

  $('#link-forgot').onclick = (ev) => {
    ev.preventDefault();
    regLeave();
    $('#login-form').classList.add('hidden');
    $('#register-panel').classList.add('hidden');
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
      if (e.code !== 'session_changed') toast(e.message || '查询失败', 'error');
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
      if (e.code !== 'session_changed') toast(e.message || '重置失败', 'error');
    }
  };

  $('#reg-start-btn').onclick = () => regStart();
  $('#reg-refresh-btn').onclick = () => { regRefresh(true); };
  $('#reg-copy-link').onclick = () => {
    const link = regLinkHref(reg.status);
    if (!link) return;
    copyText(link);
    reg.msg = isLocalOnlyLink(link) ? '已复制，但这是仅本机链接，别人无法打开。' : '已复制专属分享链接；请让新访客在浏览器中打开，进度会自动更新。';
    regRender();
  };
  $('#reg-copy-text').onclick = () => {
    const link = regLinkHref(reg.status);
    if (!link) return;
    copyText('我在用「高数 AI 学习包」备考高数，题库、速成课、复习计划和模拟卷都能用；点这个链接看看：' + link);
    reg.msg = isLocalOnlyLink(link) ? '已复制转发文案，但这是仅本机链接，别人无法打开。' : '已复制转发文案；新访客打开链接后进度会自动更新。';
    regRender();
  };

  $('#btn-logout').onclick = logout;
  window.addEventListener('storage', (ev) => {
    if ((ev.key === 'gs_token' || ev.key === null) && state.token && state.token !== localStorage.getItem('gs_token')) logoutLocal();
  });
  $('#menu-toggle').onclick = () => $('#sidebar').classList.toggle('open');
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
  { id: 'points', label: '课本', icon: '📚' },
];
const SETTINGS_NAV = [
  { id: 'key', label: '我的 API Key', icon: '🔑' },
  { id: 'account', label: '账号与设备', icon: '👤' },
  { id: 'feedback', label: '我的反馈', icon: '💬', admin: true },
  { id: 'admin', label: '管理后台', icon: '🛠️', admin: true },
];

function canShowNavItem(item) {
  return !item.admin || isAdmin();
}

function canShowView(view) {
  return NAV.concat(SETTINGS_NAV).some((n) => n.id === view && canShowNavItem(n));
}

function buildSidebar() {
  const sb = $('#sidebar');
  if (!sb) return;
  const itemHtml = (n) =>
    '<button class="nav-item ' + (n.id === state.view ? 'active' : '') + '" data-view="' + n.id + '">' +
    '<span class="nav-icon">' + n.icon + '</span>' + esc(n.label) + '</button>';
  const main = NAV.filter(canShowNavItem).map(itemHtml).join('');
  const settings = SETTINGS_NAV.filter(canShowNavItem).map(itemHtml).join('');
  sb.innerHTML = main +
    '<div class="nav-settings"><div class="nav-section-title">⚙ 设置</div>' + settings + '</div>';
  $$('.nav-item', sb).forEach((b) => {
    b.onclick = () => { sb.classList.remove('open'); showView(b.dataset.view); };
  });
}

const VIEW_LABELS = {
  dashboard: '应考首页',
  points: '课本',
  bank: '题库',
  quiz: '抽题模式',
  analysis: '考情分析',
  plan: '智能生成复习计划',
  report: '学习报告',
  lectures: '速成课',
  mock: '模拟卷生成',
  key: '我的 API Key',
  account: '账号与设备',
  feedback: '我的反馈',
  admin: '管理后台',
};

async function showView(view) {
  if (!state.user) return;
  const token = state.token;
  if (!canShowView(view)) view = 'dashboard';
  state.view = view;
  setAIContext(VIEW_LABELS[view] || '');
  logActivity('page', view, VIEW_LABELS[view] || view, view);
  buildSidebar();
  const main = $('#main');
  main.innerHTML = '<div class="empty"><span class="spinner"></span>加载中…</div>';
  try {
    await VIEWS[view]();
  } catch (e) {
    if (token !== state.token || view !== state.view) return;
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
  const token = state.token;
  const u = state.user;
  const admin = isAdmin();
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>应考首页</h2>' +
      '<div class="sub">你好，' + esc(u.username) + (admin ? '（' + ADMIN_STATUS + '）' : '') +
      '。开始使用前，一次检查账号、AI 服务、学习资料和本机组件是否就绪。</div></div></div>' +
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
      (admin ? '<button class="btn small" data-go="admin">管理后台</button>' : '') +
    '</div></div>';

  let running = false;
  const deepBtn = $('#btn-preflight-deep');
  const quickBtn = $('#btn-preflight-quick');
  const current = () => token === state.token && state.view === 'dashboard' && $('#btn-preflight-deep') === deepBtn;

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
            (it.action && canShowView(it.action.view) ? '<button class="btn small" type="button" data-preflight-view="' + esc(it.action.view) + '">' +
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
      if (current()) renderPreflight(data);
    } catch (e) {
      if (!current()) return;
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
    if (!slot.isConnected) return;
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
  const token = state.token;
  const t = await ensureTaxonomy();
  if (token !== state.token || state.view !== 'points') return;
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
          if (!entry.isIntersecting || !entry.target.isConnected) return;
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
          '<span class="muted small">AI 识别切出的自定义题卡</span>' +
          (card.has_original ? '<button class="btn small ghost" type="button" data-qsource="' + esc(card.id) + '">查看原文件位置</button>' : '')) +
      '</div>' +
      (card.custom
        ? '<details class="qcard-sol"><summary>查看 AI 识别题干</summary><div class="md">' + mdToHtml(card.stem || '') + '</div></details>' +
          (card.solution ? '<details class="qcard-sol"><summary>查看 AI 解答</summary><div class="md">' + mdToHtml(card.solution) + '</div></details>' : '')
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
      '<span class="tag ' + srcCls + '">' + esc(card.source) + '</span>' +
      '<span class="qcard-no">' + esc(card.number) + '</span>' +
      '<span class="muted small">' + esc(meta) + '</span>' +
      '<span class="qcard-actions">' +
        '<span class="qcard-drag" draggable="true" data-qdrag="' + esc(card.id) + '" title="拖到右侧 AI 对话框提问">⠿ 拖到 AI</span>' +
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
      '<p class="muted small">' + esc(card.source_name || '自定义题库') + ' · 高亮框是当前题卡在原始页面中的位置</p>' +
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
      } catch (e) { showRequestError(e); }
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
      } catch (e) { showRequestError(e); }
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
        if (entry.isIntersecting && entry.target.isConnected) {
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
    if (!el.isConnected) return;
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
    if (!slot.isConnected) return;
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
  const token = state.token;
  try {
    const res = await fetch('/api/bank/crop?card_id=' + encodeURIComponent(card.id), {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (token !== state.token) return;
    if (!res.ok) {
      toast('题目截图暂时生成失败，请稍后再试，或点「查看完整原书页」', 'error');
      return;
    }
    const dataUrl = await blobToDataUrl(await res.blob());
    if (token !== state.token) return;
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
    if (token !== state.token) return;
    toast(e.message, 'error');
  }
}

async function viewBank() {
  const token = state.token;
  const current = () => token === state.token && state.view === 'bank';
  const t = await ensureTaxonomy();
  if (!current()) return;
  let tagCatalog = [];
  try { tagCatalog = (await api('/api/bank/tags')).items || []; } catch (e) { tagCatalog = []; }
  if (!current()) return;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>题库</h2>' +
      '<div class="sub">教材例题 + 课后习题 + 你自己的题库；每道题一张题卡，自动打知识点标签，可按标签筛选，可让 AI 老师讲解</div></div></div>' +
    '<div class="card">' +
      '<h3>自定义题库</h3>' +
      '<p class="muted small">上传你自己的题目 PDF 或图片，系统自动按题号识别并截成题卡，AI 自动归类到考点、打上知识点标签，切好的题卡会和原题库放在同一个列表里。支持 PDF / PNG / JPG / JPEG / WEBP / BMP；扫描件会本地 OCR。</p>' +
      '<div class="toolbar">' +
        '<input type="file" id="custom-file" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp" multiple>' +
        '<button class="btn primary" id="btn-custom-upload" type="button">' + esc(customUploadLabel()) + '</button>' +
        '<span class="muted small" id="custom-hint"></span>' +
      '</div>' +
      '<div id="custom-queue" class="mat-queue"></div>' +
      '<div class="muted small mat-drop-tip">📥 也可以直接把文件从桌面拖到本页任意位置，松开即开始切题；可一次拖多个，也可分多次拖入累积</div>' +
      '<div id="custom-sources" class="custom-sources"></div>' +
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
      '<div class="muted small" id="bank-count" style="margin-top:8px"></div>' +
      '<div id="bank-list" class="qcard-list"></div>' +
      '<div style="text-align:center;margin-top:12px"><button class="btn" id="btn-bank-more" type="button" style="display:none">加载更多</button></div>' +
    '</div>' +
    '<div id="bank-drop-overlay" class="plan-drop-overlay hidden">' +
      '<div class="plan-drop-box"><div class="plan-drop-icon">📥</div><div><strong>松开鼠标，上传并开始切题</strong>' +
      '<div class="muted small">支持一次拖多个 PDF / 图片；扫描件会自动 OCR，切好的题卡进入「自定义题库」</div></div></div>' +
    '</div>';
  const sourceMs = $('#bank-source-ms');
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
  initMs(sourceMs, () => load(true));
  initMs(chapterMs, () => { rebuildSections(); load(true); });
  initMs(sectionMs, () => load(true));
  initMs(tagMs, () => load(true));
  let offset = 0;
  const load = async (reset) => {
    if (!current()) return;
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
    if (tags.length) params.set('tag', tags.join(','));
    params.set('limit', '20');
    params.set('offset', String(offset));
    try {
      const r = await api('/api/bank/cards?' + params.toString());
      if (!current()) return;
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
    } catch (e) { if (current()) toast(e.message, 'error'); }
  };
  const loadCustomSources = async () => {
    if (!current()) return;
    const box = $('#custom-sources');
    if (!box) return;
    try {
      const r = await api('/api/custom-bank/sources');
      if (!current()) return;
      const items = r.items || [];
      if (!items.length) {
        box.innerHTML = '<div class="muted small" style="margin-top:8px">还没有上传自定义题库。</div>';
        return;
      }
      box.innerHTML = items.map((s) =>
        '<div class="custom-source-row"><div><strong>' + esc(s.filename) + '</strong>' +
        '<span class="muted small"> · ' + (s.status === 'done' ? (s.card_count + ' 张题卡') : (s.status === 'error' ? ('处理失败：' + esc(s.error || '')) : '处理中…')) +
        '</span></div><button class="btn small ghost" type="button" data-custom-del="' + esc(s.id) + '">删除</button></div>').join('');
      $$('#custom-sources [data-custom-del]').forEach((b) => {
        b.onclick = async () => {
          if (!current()) return;
          if (!confirm('删除这个自定义题库及其所有题卡？')) return;
          try {
            await api('/api/custom-bank/sources/' + b.dataset.customDel, { method: 'DELETE' });
            await loadCustomSources();
            await load(true);
          } catch (e) { if (current()) toast(e.message, 'error'); }
        };
      });
    } catch (e) {
      box.innerHTML = '<div class="muted small">更新失败</div>';
    }
  };
  $('#btn-bank-search').onclick = () => load(true);
  $('#bank-q').onkeydown = (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); load(true); } };
  $('#btn-bank-more').onclick = () => load(false);
  const customInput = $('#custom-file');
  customInput.onchange = () => {
    if (!current()) return;
    addCustomFiles(customInput.files);
    customInput.value = '';
  };
  $('#btn-custom-upload').onclick = async () => {
    if (!current()) return;
    const files = (state.customFiles || []).slice();
    const btn = $('#btn-custom-upload');
    const hint = $('#custom-hint');
    if (!files.length) { toast('请先选择或拖入 PDF / 图片文件', 'error'); return; }
    btn.disabled = true;
    customInput.disabled = true;
    let ok = 0;
    const errors = [];
    const failed = [];
    for (let i = 0; i < files.length; i++) {
      const fd = new FormData();
      fd.append('file', files[i]);
      hint.textContent = '正在识别 ' + (i + 1) + '/' + files.length + '：' + files[i].name + '（扫描件会稍慢）…';
      try {
        const r = await api('/api/custom-bank/upload', { method: 'POST', body: fd });
        ok += 1;
        hint.textContent = files[i].name + ' 切出 ' + r.cards + ' 张题卡';
      } catch (e) {
        failed.push(files[i]);
        errors.push(files[i].name + '：' + e.message);
      }
      // 换号后不再提交下一个文件，也不回填旧队列和文件名。
      if (token !== state.token) return;
    }
    btn.disabled = false;
    customInput.disabled = false;
    state.customFiles = failed;
    if (!current()) return;
    renderCustomQueue();
    hint.textContent = ok ? ('已完成 ' + ok + ' 个文件' + (errors.length ? '；失败 ' + errors.length + ' 个，失败项已留在待上传列表' : '')) : '处理失败';
    if (errors.length) toast(errors.join('\n'), 'error');
    if (ok) {
      // 上传后直接筛到“自定义题库”，让新切出的题卡立刻出现
      $('#bank-q').value = '';
      msSetValues(chapterMs, []);
      rebuildSections();
      msSetValues(sectionMs, []);
      msSetValues(sourceMs, ['自定义']);
      msSetValues(tagMs, []);
      await loadCustomSources();
      await load(true);
    } else {
      await loadCustomSources();
    }
  };
  renderCustomQueue();
  loadCustomSources();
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
  const token = state.token;
  const res = await fetch(url, { headers: { Authorization: 'Bearer ' + token } });
  if (!res.ok) throw new Error('图片加载失败');
  const blob = await res.blob();
  checkSession(token);
  return URL.createObjectURL(blob);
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
  if (tags.length) params.set('tag', tags.join(','));
  try {
    const r = await api('/api/bank/pool?' + params.toString());
    if (q !== state.quiz) return;
    q.pool = r.items || [];
    q.queue = shuffleArray(q.pool);
    q.appliedSections = sections.slice();
    q.loaded = true;
    q.loading = false;
    if (!q.pool.length) { renderQuizStage(); return; }
    await drawQuizCard();
  } catch (e) {
    if (q !== state.quiz) return;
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
    if (q !== state.quiz) return;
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
    if (q !== state.quiz) return;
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
      if (q !== state.quiz) return;
    } catch (e) {
      if (q !== state.quiz) return;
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
      } catch (e) { showRequestError(e); }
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
  const token = state.token;
  const current = () => token === state.token && state.view === 'quiz';
  const t = await ensureTaxonomy();
  if (!current()) return;
  let quizTags = [];
  try { quizTags = (await api('/api/bank/tags')).items || []; } catch (e) { quizTags = []; }
  if (!current()) return;
  const q = state.quiz;
  const validIds = new Set(t.chapters.flatMap((ch) => ch.sections.map((s) => s.id)));
  if (!Array.isArray(q.filter.sections)) q.filter.sections = [];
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
  initMs(sourceMs, () => { q.filter.sources = msValues(sourceMs); loadQuizPool(); });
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
  const token = state.token;
  try {
    const res = await fetch(url, { headers: { Authorization: 'Bearer ' + token } });
    if (!res.ok) throw new Error('文件下载失败');
    const blob = await res.blob();
    if (token !== state.token) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = String(filename || 'download.pdf').replace(/[\\/:*?"<>|]/g, '_');
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  } catch (e) {
    if (token === state.token) toast(e.message || '文件下载失败', 'error');
  }
}

function mockTypeInputs() {
  return [['choice', '选择题'], ['fill', '填空题'], ['judge', '判断题'], ['big', '大题']].map(([key, label]) =>
    '<label>' + label + '数量<input type="number" id="mock-type-' + key + '" min="0" max="80" value="0"></label>').join('');
}

async function viewMock() {
  const token = state.token;
  const current = () => token === state.token && state.view === 'mock';
  const t = await ensureTaxonomy();
  if (!current()) return;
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
            '<option value="">全部</option>' +
          '</select></label>' +
        '</div>' +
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
      const body = {
        minutes,
        section_ids: sectionIds,
        include_materials: $('#mock-use-materials').checked,
        source: $('#mock-source').value,
        type_counts: typeCounts,
        title: '',
      };
      const r = await api('/api/mock-exams', { method: 'POST', body });
      if (!current()) return;
      $('#mock-hint').textContent = '已生成 ' + r.question_count + ' 道题，预计约 ' + r.estimated_minutes + ' 分钟；PDF 已保存。';
      openMockExamModal(r);
      loadMockList();
    } catch (e) {
      if (!current()) return;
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
        } catch (e) { showRequestError(e); }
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
      } catch (e) { showRequestError(e); }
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
  const token = state.token;
  const current = () => token === state.token && state.view === 'analysis';
  const t = await ensureTaxonomy();
  if (!current()) return;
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
    if (!current()) return;
    addMaterialFiles(matInput.files);
    matInput.value = '';
  };
  renderMaterialQueue();

  $('#mat-form').onsubmit = async (ev) => {
    ev.preventDefault();
    if (!current()) return;
    const files = (state.materialFiles || []).slice();
    if (!files.length) { toast('请先选择文件（可多次点选择文件累加）', 'error'); return; }
    const btn = $('#mat-upload');
    btn.disabled = true;
    matInput.disabled = true;
    const hintEl = $('#mat-hint');
    hintEl.textContent = '';
    const reports = [];
    const failedFiles = [];
    const failed = [];
    let okCount = 0;
    try {
      for (const [i, f] of files.entries()) {
        btn.innerHTML = '<span class="spinner"></span>分析 ' + (i + 1) + '/' + files.length + '…';
        hintEl.textContent = '正在分析第 ' + (i + 1) + '/' + files.length + ' 个：' + f.name;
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
        // 切换账号后，旧队列不得继续上传或写回报告。
        if (token !== state.token) return;
      }
      state.materialFiles = failedFiles;
      if (!current()) return;
      renderMaterialQueue();
      loadMaterialList();
      let hint = '已分析 ' + okCount + ' 个文件';
      if (failed.length) hint += '，失败 ' + failed.length + ' 个：' + failed.map((x) => x.name).join('、');
      hint += '；报告已保存，点开查看。';
      hintEl.textContent = hint;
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
  const token = state.token;
  const current = () => token === state.token && state.view === 'plan';
  await ensureTaxonomy();
  if (!current()) return;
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
    if (!current()) return;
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
      if (!current()) return;
      openPlanReportModal(r);
      loadPlanList();
    } catch (e) {
      if (!current()) return;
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
        } catch (e) { showRequestError(e); }
      };
    });
    $$('#plan-list [data-plan-del]', el).forEach((b) => {
      b.onclick = async () => {
        try {
          await api('/api/plans/' + b.dataset.planDel, { method: 'DELETE' });
          loadPlanList();
          toast('已删除', 'success');
        } catch (e) { showRequestError(e); }
      };
    });
  } catch (e) {
    el.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

async function viewLearningReport() {
  const token = state.token;
  const current = () => token === state.token && state.view === 'report';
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
  const list = $('#activity-list');
  $('#btn-gen-report').onclick = async () => {
    if (!current()) return;
    const btn = $('#btn-gen-report');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>生成中…';
    try {
      const r = await api('/api/activity/report', { method: 'POST', body: { days: Number($('#report-days').value) } });
      if (!current()) return;
      currentMarkdown = r.markdown || '';
      out.innerHTML = mdToHtml(currentMarkdown) || '<div class="empty">暂无内容</div>';
      renderMath(out);
      exportBtn.disabled = !currentMarkdown;
      note.textContent = (r.ai_used ? 'AI 已结合日志与对话生成' : '使用离线模板生成（配置 API Key 后可让 AI 写得更细）') +
        ' · 活动 ' + (r.events || 0) + ' 条 · AI 消息 ' + (r.ai_messages || 0) + ' 条';
      logActivity('report', 'view_learning_report', '最近 ' + (r.days || 7) + ' 天', 'report');
    } catch (e) {
      if (!current()) return;
      out.innerHTML = '<div class="notice red">' + esc(e.message) + '</div>';
    } finally {
      btn.disabled = false;
      btn.textContent = '生成学习报告';
    }
  };
  exportBtn.onclick = () => {
    if (!current() || !currentMarkdown) return;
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
    if (!current()) return;
    const items = r.items || [];
    list.innerHTML = items.length
      ? items.map((e) => '<div class="kv"><span><span class="tag gray">' + esc(e.kind) + '</span> ' +
          esc(e.action) + (e.detail ? ' · ' + esc(e.detail) : '') + '</span>' +
          '<span class="muted small">' + esc(String(e.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
      : '<div class="empty">暂无学习日志</div>';
  } catch (e) {
    if (current()) list.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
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
  if (!info && target !== 'lecture') { toast('找不到这个考点', 'error'); return; }
  if (hasReportModal()) {
    if (target === 'lecture') {
      const lec = info && lectureForChapter(info.chapter_id);
      if (!lec) toast('这一章暂时没有对应速成课，请从列表选择', 'error');
      openChildModule('lectures', [sid], lec ? lec.id : '', lec ? '速成课 · ' + info.title : '速成课');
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
    const lec = info && lectureForChapter(info.chapter_id);
    if (!lec) toast('这一章暂时没有对应速成课，请从列表选择', 'error');
    state.pendingLecture = lec ? lec.id : null;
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
        } catch (e) { showRequestError(e); }
      };
    });
    $$('#mat-list [data-mat-view]', el).forEach((b) => {
      b.onclick = async (ev) => {
        ev.stopPropagation();
        try {
          const it = await api('/api/materials/' + b.dataset.matView);
          openMaterialReportModal([it]);
        } catch (e) { showRequestError(e); }
      };
    });
    $$('#mat-list [data-mat-del]', el).forEach((b) => {
      b.onclick = async (ev) => {
        ev.stopPropagation();
        try {
          await api('/api/materials/' + b.dataset.matDel, { method: 'DELETE' });
          loadMaterialList();
          toast('已删除', 'success');
        } catch (e) { showRequestError(e); }
      };
    });
  } catch (e) {
    el.innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}

/* ============================================================ 速成课 */
async function viewLectures() {
  const token = state.token;
  const current = () => token === state.token && state.view === 'lectures';
  if (state.pendingLecture) {
    const lid = state.pendingLecture;
    state.pendingLecture = null;
    try {
      const detail = await api('/api/lectures/' + encodeURIComponent(lid));
      if (!current()) return;
      state.currentLecture = lid;
      state.lectureDetail = detail;
    } catch (e) {
      if (!current()) return;
      state.currentLecture = null;
      state.lectureDetail = null;
      toast(e.status === 404 ? '这节课已下线，请从列表重新选择' : e.message, 'error');
    }
  }
  if (state.currentLecture && state.lectureDetail) { renderLectureDetail(); return; }
  const r = await api('/api/lectures');
  if (!current()) return;
  const lecs = r.lectures;
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>速成课</h2>' +
      '<div class="sub">共 ' + lecs.length + ' 节 · 按讲或知识点查看完整讲义，可让 AI 讲解本讲' +
      (isAdmin() ? '；管理员可生成视频分镜脚本（创作者自用）' : '') + '</div></div></div>' +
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
    c.onclick = () => {
      state.pendingLecture = c.dataset.lec;
      return showView('lectures');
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
        (isAdmin()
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
const CS_EMPTY = '我是高数 AI 学习包的 AI 客服。<br>软件怎么用、功能在哪里、API Key 怎么配、报名分享和使用前问卷怎么完成，都可以问我；<br>有不满或建议，点右上角「反馈 / 申诉」，我会把问题整理成文档提交给开发者。';
const CS_SUGGEST = ['这个软件怎么用？', 'API Key 怎么配置？', '报名分享和问卷怎么完成？', '我要反馈一个问题'];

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
  const token = state.token;
  const history = state.cs.messages.slice(-8).map((m) => ({ role: m.role, content: m.content }));
  state.cs.messages.push({ role: 'user', content: q });
  const reply = { role: 'assistant', content: '（正在整理…）' };
  state.cs.messages.push(reply);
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
    reply.content = r.answer || '';
  } catch (e) {
    reply.content = '出错了：' + e.message;
  } finally {
    if (state.token === token) {
      state.cs.sending = false;
      renderCSPanel();
    }
  }
}

let panelZ = 80;

function dockPanel(panel) {
  panel.classList.remove('floating', 'ai-dragover');
  panel.removeAttribute('style');
}

function resetPanel(panel) {
  if (!panel) return;
  dockPanel(panel);
  panel.classList.add('hidden');
}

function bringPanelFront(panel) {
  panelZ = Math.min(94, Math.max(80, panelZ + 1));
  panel.style.zIndex = String(panelZ);
}

function initPanelWindow(panel) {
  if (!panel) return;
  const head = panel.querySelector('.ai-panel-head');
  const handle = panel.querySelector('.panel-resize');
  if (!head) return;
  const floatPanel = () => {
    const r = panel.getBoundingClientRect();
    panel.classList.add('floating');
    panel.style.left = r.left + 'px';
    panel.style.top = r.top + 'px';
    panel.style.width = r.width + 'px';
    panel.style.height = r.height + 'px';
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
    return r;
  };
  panel.addEventListener('pointerdown', () => bringPanelFront(panel), true);

  head.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0) return;
    if (ev.target.closest('button, a, input, textarea, select, .panel-resize')) return;
    const token = state.token;
    const r = floatPanel();
    const sx = ev.clientX;
    const sy = ev.clientY;
    const left0 = r.left;
    const top0 = r.top;
    ev.preventDefault();
    head.setPointerCapture(ev.pointerId);
    const move = (e) => {
      if (token !== state.token) return;
      const left = Math.max(0, Math.min(window.innerWidth - 120, left0 + e.clientX - sx));
      const top = Math.max(0, Math.min(window.innerHeight - 60, top0 + e.clientY - sy));
      panel.style.left = left + 'px';
      panel.style.top = top + 'px';
    };
    const up = (e) => {
      try { head.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
      head.removeEventListener('pointermove', move);
      head.removeEventListener('pointerup', up);
      head.removeEventListener('pointercancel', up);
    };
    head.addEventListener('pointermove', move);
    head.addEventListener('pointerup', up);
    head.addEventListener('pointercancel', up);
  });

  if (handle) {
    handle.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      const token = state.token;
      const r = floatPanel();
      const sx = ev.clientX;
      const sy = ev.clientY;
      const left0 = r.left;
      const top0 = r.top;
      const w0 = r.width;
      const h0 = r.height;
      ev.preventDefault();
      ev.stopPropagation();
      handle.setPointerCapture(ev.pointerId);
      const move = (e) => {
        if (token !== state.token) return;
        let width = Math.max(320, w0 - (e.clientX - sx));
        width = Math.min(width, window.innerWidth - 8);
        const left = Math.max(0, Math.min(left0 + (w0 - width), window.innerWidth - width));
        const height = Math.max(220, Math.min(window.innerHeight - top0, h0 + (e.clientY - sy)));
        panel.style.left = left + 'px';
        panel.style.top = top0 + 'px';
        panel.style.width = width + 'px';
        panel.style.height = height + 'px';
      };
      const up = (e) => {
        try { handle.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
        handle.removeEventListener('pointermove', move);
        handle.removeEventListener('pointerup', up);
        handle.removeEventListener('pointercancel', up);
      };
      handle.addEventListener('pointermove', move);
      handle.addEventListener('pointerup', up);
      handle.addEventListener('pointercancel', up);
    });
  }

  head.addEventListener('dblclick', (ev) => {
    if (ev.target.closest('button, a, input, textarea, select')) return;
    dockPanel(panel);
    toast('已恢复右侧停靠', 'success');
  });
}

function focusPanelInput(selector, panel) {
  const token = state.token;
  setTimeout(() => {
    const inp = $(selector);
    if (token === state.token && !panel.classList.contains('hidden') && inp) inp.focus();
  }, 60);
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
  if (open) focusPanelInput('#cs-input', panel);
}

function initCSPanel() {
  if (!$('#cs-panel')) return;
  initPanelWindow($('#cs-panel'));
  $('#cs-fab').onclick = () => toggleCSPanel(true);
  $('#cs-close').onclick = () => toggleCSPanel(false);
  const csHistoryBtn = $('#cs-history-btn');
  if (csHistoryBtn) csHistoryBtn.onclick = () => openAIHistory('support');
  $('#cs-new').onclick = () => { state.cs.messages = []; $('#cs-input').value = ''; state.cs.sessionId = newAISessionId(); renderCSPanel(); };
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
    focusPanelInput('#ai-input', panel);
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
let quickShotStream = null;

async function startQuickShot() {
  if (!state.token) return;
  const token = state.token;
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
    if (token !== state.token) return;
    quickShotStream = stream;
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
    if (token !== state.token) return;
    const w = video.videoWidth || 1280;
    const h = video.videoHeight || 720;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    canvas.getContext('2d').drawImage(video, 0, 0, w, h);
    openShotModal(canvas.toDataURL('image/png'));
  } catch (e) {
    if (token !== state.token) return;
    const msg = e && e.name === 'NotAllowedError' ? '已取消截图或没有授予屏幕共享权限' : ((e && e.message) || '截图失败');
    toast('截图失败：' + msg + '。也可以先用系统截图，再 Ctrl+V 粘贴到这里。', 'error');
  } finally {
    stopMediaStream(stream);
    if (token === state.token) {
      quickShotStream = null;
      quickShotBusy = false;
    }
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
  const token = state.token;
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
    const dataUrl = await readFileAsDataUrl(file);
    if (token !== state.token) return;
    state.ai.image = dataUrl;
    if (state.ai.mode !== 'teacher') setAIMode('teacher');
    toggleAIPanel(true);
    renderAIPanel();
    const inp = $('#ai-input');
    if (inp && !inp.value.trim()) inp.value = promptText || '请识别图片里的题目并讲解。';
  } catch (e) {
    if (token !== state.token) return;
    toast(e.message, 'error');
  }
}

async function attachPdfPageToAI(page) {
  const token = state.token;
  const pageNo = Number(page);
  if (!pageNo) return;
  try {
    const res = await fetch('/api/source-page/textbook/' + pageNo, {
      headers: { Authorization: 'Bearer ' + state.token },
    });
    if (!res.ok) throw new Error('原书页图加载失败');
    const blob = await res.blob();
    if (token !== state.token) return;
    const file = new File([blob], 'textbook-page-' + pageNo + '.png', { type: 'image/png' });
    await attachAIImageFile(file, '请讲解这一页教材内容。');
  } catch (e) {
    if (token !== state.token) return;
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
        const token = state.token;
        try {
          const card = await api('/api/bank/cards/' + encodeURIComponent(cardId));
          if (token !== state.token) return;
          askAIAboutCard(card);
        } catch (e) { if (token === state.token) toast(e.message, 'error'); }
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
  const deferSelection = (delay) => {
    const token = state.token;
    setTimeout(() => { if (token && token === state.token) handleTextSelection(); }, delay);
  };
  document.addEventListener('mouseup', () => deferSelection(10));
  document.addEventListener('touchend', () => deferSelection(300));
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
  const token = state.token;
  const reply = { role: 'assistant', content: '（思考中…）' };
  state.ai.messages.push(reply);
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
    reply.content = r.answer;
    reply.sources = r.sources;
  } catch (e) {
    reply.content = '出错了：' + e.message;
  } finally {
    if (state.token === token) {
      state.ai.sending = false;
      renderAIPanel();
    }
  }
}

/* 反馈 / 申诉弹窗：AI 客服把用户零碎的话整理成文档，提交给开发者（管理员） */
function openFeedbackComposer(prefill) {
  const token = state.token;
  const root = $('#modal-root');
  if (!root) return;
  root.innerHTML =
    '<div class="modal-mask"><div class="modal wide">' +
      '<h3>反馈 / 申诉</h3>' +
      '<p class="muted small">写清你遇到的问题或不满，AI 客服会帮你整理成一份结构化文档，提交给开发者（管理员）。</p>' +
      '<label>你的问题 / 不满<textarea id="fb-raw" placeholder="例如：上传复习资料一直失败，提示文件里没有提取到文字；或者：使用体验我不太满意…">' + esc(prefill || '') + '</textarea></label>' +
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
  const rawInput = $('#fb-raw');
  const current = () => token === state.token && $('#fb-raw') === rawInput;
  const msg = (html) => { const el = $('#fb-msg'); if (current() && el) el.innerHTML = html; };
  $('#fb-close').onclick = () => { root.innerHTML = ''; };
  $('#fb-organize').onclick = async () => {
    const text = $('#fb-raw').value.trim();
    if (text.length < 2) { msg('<div class="notice red" style="margin-top:8px">先写点内容再整理</div>'); return; }
    const btn = $('#fb-organize');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>整理中…';
    try {
      const r = await api('/api/support/organize', { method: 'POST', body: { text } });
      if (!current()) return;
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
      if (!current()) return;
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
  const token = state.token;
  const current = () => token === state.token && state.view === 'key';
  const [acc, prov] = await Promise.all([api('/api/account'), api('/api/account/providers')]);
  if (!current()) return;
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
  if (!current()) return;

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
    if (!current()) return;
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
        if (!current()) return;
        toast(text, text.indexOf('未通过') >= 0 ? 'error' : 'success');
        showView('key');
      } catch (e) {
        if (!current()) return;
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
      if (!current()) return;
      showMsg(true, r.message);
      toast('已保存', 'success');
      showView('key');
    } catch (e) { showMsg(false, e.message); }
  };
  $('#btn-key-delete').onclick = async () => {
    if (!(await confirmModal('确定删除已保存的 API Key？删除后 AI 功能将不可用或使用离线兜底。', '删除 API Key', '删除'))) return;
    if (!current()) return;
    try {
      await api('/api/account/key', { method: 'DELETE' });
      if (!current()) return;
      toast('已删除', 'success');
      showView('key');
    } catch (e) { if (current()) toast(e.message, 'error'); }
  };
  const importBtn = $('#btn-import-local');
  if (importBtn) {
    importBtn.onclick = async () => {
      try {
        const r = await api('/api/account/key/import-local', { method: 'POST' });
        if (!current()) return;
        toast(r.message || '已导入', 'success');
        showView('key');
      } catch (e) { if (current()) toast(e.message, 'error'); }
    };
  }
}

/* ============================================================ 账号与设备 */
async function viewAccount() {
  const token = state.token;
  const [acc, fb] = await Promise.all([api('/api/account'), api('/api/feedback')]);
  if (token !== state.token || state.view !== 'account') return;
  state.account = acc;
  const u = acc.user;
  const dev = acc.active_device || {};
  const admin = isAdmin();
  const planLine = admin ? ADMIN_STATUS : '本体免费（永久有效，无到期限制）';
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>账号与设备</h2><div class="sub">单设备登录 · 高数本体永久免费 · 密码与设备安全</div></div></div>' +
    '<div class="grid cols-2">' +
      '<div class="card"><h3>账号信息</h3>' +
        '<div class="kv"><span>用户名</span><span>' + esc(u.username) + '</span></div>' +
        '<div class="kv"><span>邮箱</span><span>' + esc(u.email || '未填写') + '</span></div>' +
        '<div class="kv"><span>' + (admin ? '身份' : '权益') + '</span><span>' + esc(planLine) + '</span></div>' +
        '<div class="kv"><span>当前设备</span><span>' + esc(dev.device_name || '未知') + '</span></div>' +
      '</div>' +
      '<div class="card"><h3>修改密码</h3>' +
        '<form id="pwd-form">' +
          '<label>原密码<input type="password" id="pwd-old" required autocomplete="current-password"></label>' +
          '<label>新密码（' + (admin ? '12–128 位' : '至少 6 位') + '）<input type="password" id="pwd-new" required autocomplete="new-password"' +
            (admin ? ' minlength="12" maxlength="128"' : '') + '></label>' +
          (admin ? '<p class="muted small">大写字母、小写字母、数字、特殊字符至少包含三类，且不能与用户名相同。</p>' : '') +
          '<button type="submit" class="btn primary">修改密码</button>' +
        '</form>' +
        '<p class="muted small" style="margin-top:8px">' + (admin
          ? '修改密码后，所有设备都需要重新登录。忘记密码请联系服务器管理者在本机重置。'
          : '修改密码后，其他设备上的登录会被注销（当前设备保留）。忘记密码时，在登录页用注册时填的密保问题重置。') + '</p>' +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>单设备登录说明</h3>' +
      '<p class="muted small">同一账号同时只能在一台设备登录。在另一台设备登录时，系统会提示并强制下线原设备。这样能防止账号被多人共用；请勿把账号密码或 API Key 转发给他人。</p>' +
      '<button class="btn danger" id="btn-account-logout">退出登录</button>' +
    '</div>' +
    feedbackCard(fb.items);
  $('#pwd-form').onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api('/api/auth/change_password', { method: 'POST', body: { old_password: $('#pwd-old').value, new_password: $('#pwd-new').value } });
      if (token !== state.token) return;
      if (admin) {
        logoutLocal();
        toast('密码已修改，请重新登录', 'success');
        return;
      }
      if (state.view !== 'account') return;
      toast('密码已修改', 'success');
      $('#pwd-old').value = '';
      $('#pwd-new').value = '';
    } catch (e) { showRequestError(e); }
  };
  $('#btn-account-logout').onclick = logout;
  bindFeedback();
}

/* 意见反馈：保留提交与历史状态，不再与任何奖励、减免或解锁挂钩。 */
function feedbackCard(items) {
  return '<div class="card"><h3>意见反馈</h3>' +
    '<p class="muted small">告诉我们哪里不好用、想要什么功能。反馈仅用于改进软件；如需整理成工单，可用右下角「💬 AI 客服 → 反馈 / 申诉」。</p>' +
    '<textarea id="fb-content" placeholder="告诉我们哪里不好用、想要什么功能…"></textarea>' +
    '<button class="btn primary" id="btn-fb" style="margin-top:8px">提交反馈</button>' +
    '<div id="fb-list" style="margin-top:12px">' +
      (items.length ? items.map((f) => {
        const accepted = f.status === 'accepted';
        const rejected = f.status === 'rejected';
        return '<div class="kv"><span>' + esc(f.content) + '</span><span class="tag ' +
          (accepted ? 'green' : rejected ? 'gray' : 'amber') + '">' +
          (accepted ? '已采纳' : rejected ? '未采纳' : '待处理') + '</span></div>';
      }).join('') : '<div class="empty">暂无反馈记录</div>') +
    '</div></div>';
}

function bindFeedback() {
  const { token, view } = state;
  const input = $('#fb-content');
  $('#btn-fb').onclick = async () => {
    const content = input.value.trim();
    if (!content || token !== state.token) return;
    try {
      const r = await api('/api/feedback', { method: 'POST', body: { content } });
      if (token !== state.token) return;
      toast(r.message, 'success');
      input.value = '';
      if (state.view === view) await showView(view);
    } catch (e) { if (token === state.token) toast(e.message, 'error'); }
  };
}

async function viewFeedback() {
  if (!isAdmin()) return;
  const token = state.token;
  const fb = await api('/api/feedback');
  if (token !== state.token || !isAdmin() || state.view !== 'feedback') return;
  $('#main').innerHTML = '<div class="page-head"><div><h2>我的反馈</h2></div>' +
    '<button class="btn" id="btn-ticket" type="button">反馈 / 申诉工单</button></div>' + feedbackCard(fb.items);
  $('#btn-ticket').onclick = () => openFeedbackComposer('');
  bindFeedback();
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
  if (!isAdmin() || state.view !== 'admin') return;
  const token = state.token;
  const current = () => token === state.token && state.view === 'admin' && isAdmin();
  const refresh = () => { if (current()) showView('admin'); };
  const [ov, fb, sup, gro, surveys, act, ailog, intro] = await Promise.all([
    api('/api/admin/overview'), api('/api/admin/feedback?status=pending'),
    api('/api/admin/support/tickets'), api('/api/admin/growth'), api('/api/admin/surveys'),
    api('/api/admin/activity?limit=100&days=30'), api('/api/admin/ai-history?limit=100'),
    api('/api/admin/intro'),
  ]);
  if (!current()) return;
  const growthCfg = (gro && gro.growth) || {};
  const surveyLabels = { source: '来源', purpose: '用途', usage_mode: '使用方式', improve: '希望功能' };
  // 仅展示服务端筛选过的普通用户记录；不从其他列表补全身份。
  const ordinaryRows = (result) => (result && Array.isArray(result.items) ? result.items : [])
    .filter((row) => row && !isAdmin(row) && row.user_id !== null && row.user_id !== state.user.id);
  const activityRows = ordinaryRows(act);
  const aiRows = ordinaryRows(ailog);
  const surveyRows = ordinaryRows(surveys);
  const surveyedIds = new Set(surveyRows.map((s) => s.user_id));
  const fbItems = (fb && Array.isArray(fb.items)) ? fb.items : [];
  const supItems = (sup && Array.isArray(sup.items)) ? sup.items : [];
  const n = (v) => Number(v || 0);
  $('#main').innerHTML =
    '<div class="page-head"><div><h2>管理后台</h2><div class="sub">反馈工单、使用前问卷、介绍文章与分享地址</div></div></div>' +
    '<div class="grid cols-4">' +
      '<div class="stat-card"><div class="num">' + n(ov && ov.users) + '</div><div class="label">普通用户</div></div>' +
      '<div class="stat-card"><div class="num">' + n(ov && ov.pending_feedback) + '</div><div class="label">待审建议</div></div>' +
      '<div class="stat-card"><div class="num">' + n(ov && ov.pending_support) + '</div><div class="label">待处理工单</div></div>' +
      '<div class="stat-card"><div class="num">' + n(ov && ov.materials) + '</div><div class="label">资料分析</div></div>' +
    '</div>' +
    '<div class="card"><h3>分享地址设置</h3>' +
      '<p class="muted small">高数 AI 学习包本体永久免费，无会员、无到期限制。新用户需先让 3 位新访客打开专属分享链接才能注册，注册后填写使用前问卷即可使用；历史普通账号和管理员无需补做，有效门槛始终开启。</p>' +
      '<div class="grid cols-2">' +
        '<label>分享后跳转的固定链接（可选，留空时打开介绍文章）<input id="growth-share-url" placeholder="https://…" value="' + esc(growthCfg.share_url || '') + '"></label>' +
        '<label>公网地址（可选，用于生成完整分享链接；未配置时使用相对路径 /join/…）<input id="growth-public-base" placeholder="例如 https://你的域名" value="' + esc(growthCfg.public_base_url || '') + '"></label>' +
      '</div>' +
      '<div class="chips" style="margin-top:8px"><button class="btn primary" id="btn-growth-save" type="button">保存分享地址</button></div><div id="growth-msg"></div>' +
    '</div>' +
    '<div class="card">' +
      '<h3>介绍文章（分享落地页）</h3>' +
      '<p class="muted small">未设置上方固定链接时，用户打开报名分享链接（<code>/join/…</code>）会跳到这篇文章。保存后内容即公开，请勿填写账号、密钥或其他隐私信息。</p>' +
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
        (activityRows.length
          ? activityRows.slice(0, 60).map((e) => '<div class="kv"><span><strong>' + esc(businessUsername(e)) + '</strong> · ' +
              '<span class="tag gray">' + esc(e.kind) + '</span> ' + esc(e.action) +
              (e.detail ? ' · ' + esc(String(e.detail).slice(0, 160)) : '') +
              '</span><span class="muted small">' + esc(String(e.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
          : '<div class="empty">暂无学习日志</div>') +
      '</div>' +
      '<div class="card"><h3>AI 对话日志（最近 100 条）</h3>' +
        '<p class="muted small">仅显示普通用户与 AI 老师 / AI 客服的对话摘要；「学习报告」只查看自己的记录。</p>' +
        (aiRows.length
          ? aiRows.slice(0, 100).map((m) => '<div class="kv"><span><strong>' + esc(businessUsername(m)) + '</strong> ' +
              '<span class="tag ' + (m.mode === 'support' ? 'green' : 'amber') + '">' + (m.mode === 'support' ? '客服' : '老师') + '</span> ' +
              (m.role === 'user' ? '问' : '答') + '：' + esc(String(m.content || '').slice(0, 220)) +
              '</span><span class="muted small">' + esc(String(m.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
          : '<div class="empty">暂无 AI 对话日志</div>') +
      '</div>' +
    '</div>' +
    '<div class="card"><h3>使用前问卷</h3>' +
      (surveyRows.length
        ? surveyRows.map((s) => '<div class="kv"><span><strong>' + esc(businessUsername(s)) + '</strong> · ' +
            Object.entries(s.answers || {}).filter(([, v]) => v).map(([k, v]) => esc(surveyLabels[k] || k) + '：' + esc(v)).join(' · ') +
            '</span><span class="muted small">' + esc(String(s.created_at || '').slice(0, 16).replace('T', ' ')) + '</span></div>').join('')
        : '<div class="empty">还没有问卷回复</div>') +
    '</div>' +
    '<div class="card"><h3>待审建议</h3>' +
      (fbItems.length
        ? fbItems.map((f) => '<div class="kv"><span><strong>' + esc(businessUsername(f)) + '</strong>：' + esc(f.content) +
          '</span><span class="chips"><button class="btn small btn-success" data-fb-ok="' + f.id + '">采纳</button>' +
          '<button class="btn small danger" data-fb-no="' + f.id + '">拒绝</button></span></div>').join('')
        : '<div class="empty">没有待审建议</div>') +
    '</div>' +
    '<div class="card"><h3>反馈 / 申诉工单（AI 客服整理）</h3>' +
      '<p class="muted small">AI 客服整理的工单保存在服务器 data/support/ 目录。Markdown 导出仅包含当前列表，最多 200 条。</p>' +
      (supItems.length
        ? '<div class="chips" style="margin-bottom:8px"><button class="btn small" id="btn-export-tickets" type="button">导出当前列表（最多 200 条）</button></div>' +
          supItems.map((t) => '<div class="card" style="padding:12px 14px;margin-bottom:10px">' +
            '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">' +
              '<strong>#' + t.id + ' ' + esc(t.title) + '</strong>' +
              '<span class="chips">' +
                '<span class="tag ' + (t.status === 'resolved' ? 'green' : t.status === 'rejected' ? 'gray' : 'amber') + '">' + esc(t.status_label || t.status) + '</span>' +
                '<button class="btn small" data-ticket-status="processing" data-ticket-id="' + t.id + '">处理中</button>' +
                '<button class="btn small btn-success" data-ticket-status="resolved" data-ticket-id="' + t.id + '">已解决</button>' +
                '<button class="btn small danger" data-ticket-status="rejected" data-ticket-id="' + t.id + '">拒绝</button>' +
              '</span>' +
            '</div>' +
            '<div class="muted small">' + esc(businessUsername(t)) + ' · ' + esc(t.category) + ' · 严重程度 ' + esc(t.severity) + ' · ' + esc(String(t.created_at || '').slice(0, 16).replace('T', ' ')) + '</div>' +
            '<details style="margin-top:6px"><summary class="small">查看整理后的文档</summary>' +
              '<div class="md">' + mdToHtml(t.organized_md || '') + '</div>' +
              '<div class="muted small" style="margin-top:6px">用户原话：' + esc(t.raw_text || '') + '</div>' +
            '</details>' +
          '</div>').join('')
        : '<div class="empty">暂无反馈 / 申诉</div>') +
    '</div>' +
    '<div class="card"><h3>普通用户</h3>' +
      '<p class="muted small">只读列表。历史账号与管理员免做使用前问卷；「使用前问卷」列显示是否已提交过问卷。</p>' +
      '<div id="admin-users"><div class="empty"><span class="spinner"></span>加载中…</div></div>' +
    '</div>';

  $('#btn-growth-save').onclick = async () => {
    if (!current()) return;
    const btn = $('#btn-growth-save');
    btn.disabled = true;
    try {
      await api('/api/admin/growth', {
        method: 'PUT',
        body: {
          share_url: $('#growth-share-url').value.trim(),
          public_base_url: $('#growth-public-base').value.trim(),
        },
      });
      if (token !== state.token) return;
      toast('分享地址已保存', 'success');
      refresh();
    } catch (e) {
      if (current()) toast(e.message, 'error');
    } finally {
      if (current() && $('#btn-growth-save')) $('#btn-growth-save').disabled = false;
    }
  };

  const introBody = $('#intro-body');
  const editing = () => current() && $('#intro-body') === introBody;
  $$('#main [data-md-insert]').forEach((b) => {
    b.onclick = () => { if (editing()) insertMarkdownAtCursor(introBody, b.dataset.mdInsert); };
  });
  $('#btn-intro-save').onclick = async () => {
    if (!editing()) return;
    const btn = $('#btn-intro-save');
    btn.disabled = true;
    try {
      await api('/api/admin/intro', {
        method: 'PUT',
        body: {
          title: $('#intro-title').value.trim(),
          subtitle: $('#intro-subtitle').value.trim(),
          cover: $('#intro-cover').value.trim(),
          body: introBody.value,
          cta_text: $('#intro-cta-text').value.trim(),
          cta_url: $('#intro-cta-url').value.trim(),
          download_text: $('#intro-download-text').value.trim(),
          download_url: $('#intro-download-url').value.trim(),
          contact: $('#intro-contact').value.trim(),
          share_desc: $('#intro-share-desc').value.trim(),
        },
      });
      if (editing()) toast('介绍文章已保存，/intro 已更新', 'success');
    } catch (e) { if (editing()) toast(e.message, 'error'); }
    finally { if (editing()) btn.disabled = false; }
  };

  const decide = async (id, accept) => {
    try { const r = await api('/api/admin/feedback/' + id + '/decision', { method: 'POST', body: { accept } }); toast(r.message, 'success'); refresh(); } catch (e) { if (current()) toast(e.message, 'error'); }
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
        refresh();
      } catch (e) { if (current()) toast(e.message, 'error'); }
    };
  });
  const exportTickets = $('#btn-export-tickets');
  if (exportTickets) {
    exportTickets.onclick = () => {
      if (!current()) return;
      const md = supItems.map((t) =>
        '---\n\n# ' + t.id + ' · ' + t.title + '\n\n' +
        '- 提交人：' + businessUsername(t) + '\n- 分类：' + t.category + '\n- 严重程度：' + t.severity + '\n' +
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

  const el = $('#admin-users');
  api('/api/admin/users').then((r) => {
    if (!current() || !el) return;
    const users = ((r && Array.isArray(r.users)) ? r.users : []).filter((u) => u && !isAdmin(u) && u.id !== state.user.id);
    if (!users.length) { el.innerHTML = '<div class="empty">暂无普通用户</div>'; return; }
    el.innerHTML = '<table class="data"><thead><tr><th>ID</th><th>用户名</th><th>邮箱</th><th>注册时间</th><th>使用前问卷</th></tr></thead><tbody>' +
      users.map((u) => '<tr><td>' + esc(u.id) + '</td><td>' + esc(u.username) + '</td><td>' + esc(u.email || '—') +
        '</td><td>' + esc(String(u.created_at || '—').slice(0, 16).replace('T', ' ')) +
        '</td><td>' + (surveyedIds.has(u.id) ? '<span class="tag green">已提交</span>' : '<span class="tag gray">未提交 / 免填</span>') +
        '</td></tr>').join('') + '</tbody></table>';
  }).catch(() => {
    if (current() && el) el.innerHTML = '<div class="empty">用户列表加载失败，请刷新重试</div>';
  });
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

/* ============================================================ 启动 */
const VIEWS = {
  dashboard: viewDashboard,
  points: viewPoints,
  bank: viewBank,
  quiz: viewQuiz,
  analysis: viewAnalysis,
  plan: viewPlan,
  report: viewLearningReport,
  mock: viewMock,
  lectures: viewLectures,
  key: viewKey,
  account: viewAccount,
  feedback: viewFeedback,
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
  if (state.token) {
    const token = state.token;
    try {
      const r = await api('/api/auth/me');
      state.user = r.user;
      showApp();
      return;
    } catch (e) {
      if (token === state.token) logoutLocal();
      return;
    }
  }
  logoutLocal();
}

document.addEventListener('DOMContentLoaded', init);
