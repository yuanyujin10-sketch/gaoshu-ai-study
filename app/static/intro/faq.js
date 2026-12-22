(function () {
  const faqs = [
    {
      id: 'browser',
      label: '浏览器下载拦截',
      title: '浏览器提示“很少人下载”怎么办',
      html: `
        <div class="faq-note">这是因为安装包没有商业代码签名，Edge、Chrome 或 Windows 会先把未签名的下载标成“很少人下载”或“已保护你的电脑”。如果是从官网下载的安装包，可以按步骤保留。</div>
        <h4>Microsoft Edge</h4>
        <ol>
          <li>点右上角的下载图标，打开下载列表。</li>
          <li>在警告卡片右上角点 <span class="faq-key">…</span>（三个点）。不是浏览器主菜单，也不是软件界面。</li>
          <li>选择 <span class="faq-key">保留</span>。</li>
          <li>如果还有提示，点 <span class="faq-key">显示详细信息</span> → <span class="faq-key">仍然保留</span>。</li>
          <li>点 <span class="faq-key">打开文件</span> 运行安装器。</li>
        </ol>
        <h4>Windows SmartScreen</h4>
        <ol>
          <li>弹窗说“Windows 已保护你的电脑”时，点 <span class="faq-key">更多信息</span>。</li>
          <li>点 <span class="faq-key">仍要运行</span>。</li>
        </ol>
        <h4>Google Chrome</h4>
        <ol>
          <li>在下载项右侧点 <span class="faq-key">…</span> 或“保留”。</li>
          <li>如果提示危险，点 <span class="faq-key">仍然保留</span>，再点“打开”。</li>
        </ol>
        <p>完整图文步骤：<a class="faq-link" href="/static/intro/install-help.html" target="_blank" rel="noopener">查看安装教程</a></p>
        <p>如果文件不是从官网下载的，或 SHA-256 对不上，请不要运行。</p>
      `
    },
    {
      id: 'edge-slow',
      label: 'Edge 下载很慢',
      title: 'Edge 下载很慢、Chrome 正常？',
      html: `
        <p>如果同一个官网安装包在 Chrome 下载正常、Edge 很慢，通常不是文件损坏，也不一定是小主机本身的问题。Edge 的下载安全检查、安全 DNS、HTTP/3（QUIC）或系统代理路径都可能导致差异。</p>
        <h4>最快的办法</h4>
        <p>先用 Chrome 下载同一个官网安装包，下载完成后正常安装即可；安装包内容和账号数据不受浏览器影响。</p>
        <h4>Edge 可以这样排查</h4>
        <ol>
          <li>打开 Edge「设置 → 隐私、搜索和服务 → 安全性」，临时关闭「Microsoft Defender SmartScreen」和「增强 Microsoft Edge 的安全性」，下载完再打开。</li>
          <li>在同一设置页关闭「使用安全 DNS」，重新下载测试。</li>
          <li>在地址栏打开 <code>edge://flags/#enable-quic</code>，将 Experimental QUIC protocol 设为 Disabled，重启 Edge 再试；这只是排查 HTTP/3 线路问题。</li>
          <li>检查系统代理/VPN：如果开着代理，先用 Chrome 或关闭代理对比；如果关闭代理后能下，就换一个稳定节点。</li>
          <li>仍然慢时，用支持断点续传的下载工具下载这个 456MB 的完整安装包。</li>
        </ol>
        <div class="faq-note">临时关闭安全功能只用于这次下载，完成后请重新打开。只运行官网下载且 SHA-256 匹配的安装包。</div>
      `
    },
    {
      id: 'space',
      label: '安装目录与空间',
      title: '安装时选哪个目录，需要多少空间',
      html: `
        <p>默认安装到 <code>%LOCALAPPDATA%\\Programs\\GaoshuAI</code>，安装向导里可以改成 D 盘等空间充足的位置。</p>
        <ul>
          <li>建议至少预留 <strong>2GB</strong>；完整解压内容约 815MB，另外还有下载和安装临时空间。</li>
          <li>系统盘空间不足时，容易出现解压失败或错误码 2147500037。</li>
          <li>用户数据在 <code>%LOCALAPPDATA%\\GaoshuAI\\data</code>，更新或卸载不会主动删除。</li>
        </ul>
        <div class="faq-ok">安装失败后可以只清理程序目录 <code>%LOCALAPPDATA%\\Programs\\GaoshuAI</code>，不要删除用户数据目录。</div>
        <p>更好的做法：先关闭旧软件，再清理空间，然后重新运行官网的完整离线安装包。</p>
      `
    },
    {
      id: 'apikey',
      label: 'DeepSeek API Key',
      title: '需要下载 DeepSeek 吗？API Key 怎么配？',
      html: `
        <p>不需要下载 DeepSeek 桌面端或手机端，也不需要安装 DSH 或本地模型。软件通过联网调用 DeepSeek 官方 API。</p>
        <h4>需要准备</h4>
        <ol>
          <li>高数 AI 学习包自己的账号，用于登录、注册分享和问卷。</li>
          <li>DeepSeek 开放平台账号：<code>platform.deepseek.com</code>。</li>
          <li>在开放平台创建一个 API Key；完整复制，通常以 <span class="faq-key">sk-</span> 开头。</li>
          <li>DeepSeek 账户需要有可用余额或额度；API 按实际用量计费。</li>
        </ol>
        <h4>在软件里保存</h4>
        <ol>
          <li>左侧「设置 → 我的 API Key」。</li>
          <li>粘贴 DeepSeek API Key，点「验证并保存」。</li>
          <li>默认模型为 deepseek-flash，文字和视觉共用同一个 Key。</li>
        </ol>
        <div class="faq-note">不要把 API Key 发给别人，也不要贴到聊天里。如果提示“Key 无效或没有权限”，优先确认复制的是开放平台的完整 Key，且以 sk- 开头。</div>
      `
    },
    {
      id: 'account',
      label: '注册与使用前问卷',
      title: '注册分享和问卷怎么完成',
      html: `
        <p>注册前需要把专属分享链接发给 <strong>3 位不同的真实访客</strong> 打开，不能自己反复打开凑数。</p>
        <p>完成注册后，按页面提示填写使用前问卷；问卷完成后就能进入软件。如果注册分享已经完成，注册后只显示问卷，不会再次要求转发。</p>
        <p>账号密码由主机账号服务管理，本地不保存明文密码；同一账号同时只能登录一台设备。</p>
      `
    },
    {
      id: 'install',
      label: '安装、更新与卸载',
      title: '怎么安装、更新和卸载',
      html: `
        <ol>
          <li>关闭正在运行的旧软件。</li>
          <li>运行官网下载的完整离线安装包；安装过程不需要再联网下载。</li>
          <li>更新时再次运行新版安装包，默认沿用上次安装目录。</li>
          <li>卸载从开始菜单的“卸载 高数 AI 学习包”或 Windows 设置进入。</li>
          <li>卸载会删除程序文件，但用户数据目录 <code>%LOCALAPPDATA%\\GaoshuAI\\data</code> 会保留。</li>
        </ol>
        <p>如果下载很慢，可能是用户网络到 CDN 的线路拥堵，不是安装包损坏。安装器只负责校验和安装；下载问题请按教程保留文件并避开高峰重试。</p>
      `
    }
  ];

  function buildModal() {
    const root = document.createElement('div');
    root.id = 'faq-modal';
    root.className = 'faq-modal';
    root.setAttribute('aria-hidden', 'true');
    root.innerHTML = `
      <div class="faq-backdrop" data-faq-close></div>
      <div class="faq-dialog" role="dialog" aria-modal="true" aria-labelledby="faq-title">
        <div class="faq-head">
          <h2 id="faq-title">常见问题</h2>
          <button type="button" class="faq-close" data-faq-close aria-label="关闭">×</button>
        </div>
        <div class="faq-body">
          <nav class="faq-nav" aria-label="教程列表"></nav>
          <section class="faq-content" id="faq-content"></section>
        </div>
      </div>
    `;
    document.body.appendChild(root);
    return root;
  }

  document.addEventListener('DOMContentLoaded', function () {
    const openBtn = document.getElementById('faq-open');
    if (!openBtn) return;
    const modal = buildModal();
    const nav = modal.querySelector('.faq-nav');
    const content = modal.querySelector('#faq-content');
    let activeId = faqs[0].id;

    faqs.forEach(function (faq) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = faq.label;
      b.addEventListener('click', function () { select(faq.id); });
      nav.appendChild(b);
    });

    function select(id) {
      const faq = faqs.find(function (f) { return f.id === id; }) || faqs[0];
      activeId = faq.id;
      nav.querySelectorAll('button').forEach(function (b) {
        b.classList.toggle('active', b.textContent === faq.label);
      });
      content.innerHTML = '<h3>' + faq.title + '</h3>' + faq.html;
      content.scrollTop = 0;
    }

    function openModal() {
      modal.classList.add('open');
      modal.setAttribute('aria-hidden', 'false');
      document.body.classList.add('faq-modal-open');
      select(activeId);
      const closeBtn = modal.querySelector('.faq-close');
      if (closeBtn) closeBtn.focus();
    }

    function closeModal() {
      modal.classList.remove('open');
      modal.setAttribute('aria-hidden', 'true');
      document.body.classList.remove('faq-modal-open');
      openBtn.focus();
    }

    openBtn.addEventListener('click', openModal);
    modal.querySelectorAll('[data-faq-close]').forEach(function (el) {
      el.addEventListener('click', closeModal);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && modal.classList.contains('open')) closeModal();
    });
    select(activeId);
  });
})();
