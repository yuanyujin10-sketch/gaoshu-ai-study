using System.Diagnostics;
using System.Net.Http;
using System.Net.Sockets;
using System.Speech.Recognition;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace GaoshuAI;

internal sealed record DesktopConfig(
    [property: JsonPropertyName("url")] string Url,
    [property: JsonPropertyName("auto_start_local")] bool AutoStartLocal);

internal static class Program
{
    private static Process? _server;
    private static bool _startedServer;
    private static string _url = "http://127.0.0.1:8000/";

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var baseDir = AppContext.BaseDirectory;
        var config = LoadConfig(baseDir);
        if (args.Length > 0 && !string.IsNullOrWhiteSpace(args[0])) config = new DesktopConfig(args[0], false);
        _url = NormalizeUrl(config.Url);
        Log($"start base={baseDir} url={_url} auto={config.AutoStartLocal}");

        if (config.AutoStartLocal && IsLocalUrl(_url))
        {
            var uri = new Uri(_url);
            if (PortOpen(uri.Port) && !IsCompatibleLocalService(uri.Port))
            {
                Log("port-occupied-by-incompatible-service");
                MessageBox.Show(
                    "检测到旧版本或残留的本地服务正在占用端口。\n请先完全退出旧版高数 AI 学习包及其后台进程，再重新打开本版本。\n本版本不会连接旧版本地服务。",
                    "高数 AI 学习包",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning);
                return;
            }
            if (!PortOpen(uri.Port))
            {
                var root = FindProjectRoot(baseDir);
                Log($"root={root ?? "<null>"} port={uri.Port}");
                if (root is not null)
                {
                    _server = StartLocalServer(root, uri.Port);
                    _startedServer = _server is not null;
                    Log($"server={(root is null ? "<null>" : _server?.Id.ToString() ?? "<null>")}");
                    WaitPort(uri.Port, 25);
                    Log($"port open after wait={PortOpen(uri.Port)}");
                }
                if (!PortOpen(uri.Port))
                {
                    var entered = PromptForServerUrl(baseDir, "本地服务没有启动成功。\n请输入可以访问的服务器地址（例如 https://你的域名）：");
                    if (string.IsNullOrWhiteSpace(entered)) return;
                    _url = NormalizeUrl(entered);
                    config = new DesktopConfig(_url, IsLocalUrl(_url));
                    SaveConfig(baseDir, config);
                }
            }
        }

        EnsureDesktopShortcut();
        Application.ThreadException += (_, e) => Log("ui-exception: " + e.Exception);
        Application.Run(new MainForm(_url));
        Log("app-exit");
    }

    private static void EnsureDesktopShortcut()
    {
        var exe = Environment.ProcessPath;
        var desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        try
        {
            if (string.IsNullOrWhiteSpace(exe) || !File.Exists(exe)) return;
            if (string.IsNullOrWhiteSpace(desktop)) return;
            var lnk = Path.Combine(desktop, "高数 AI 学习包.lnk");
            var shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType is null) return;
            dynamic shell = Activator.CreateInstance(shellType)!;
            dynamic shortcut = shell.CreateShortcut(lnk);
            shortcut.TargetPath = exe;
            shortcut.WorkingDirectory = AppContext.BaseDirectory;
            shortcut.IconLocation = exe + ",0";
            shortcut.Description = "高数 AI 学习包";
            shortcut.Save();
            Log("desktop-shortcut: " + lnk);
        }
        catch (Exception ex)
        {
            Log("desktop-shortcut-com-error: " + ex.Message);
            CreateShortcutViaPowerShell(exe!, desktop);
        }
    }

    private static void CreateShortcutViaPowerShell(string exe, string desktop)
    {
        try
        {
            var lnk = Path.Combine(desktop, "高数 AI 学习包.lnk");
            string q(string value) => value.Replace("'", "''");
            var script =
                "$ws = New-Object -ComObject WScript.Shell; " +
                "$sc = $ws.CreateShortcut('" + q(lnk) + "'); " +
                "$sc.TargetPath = '" + q(exe) + "'; " +
                "$sc.WorkingDirectory = '" + q(AppContext.BaseDirectory) + "'; " +
                "$sc.IconLocation = '" + q(exe) + ",0'; " +
                "$sc.Description = '高数 AI 学习包'; " +
                "$sc.Save()";
            var encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(script));
            using var p = Process.Start(new ProcessStartInfo
            {
                FileName = "powershell.exe",
                Arguments = "-NoProfile -NonInteractive -EncodedCommand " + encoded,
                UseShellExecute = false,
                CreateNoWindow = true,
            });
            p?.WaitForExit(15000);
            Log("desktop-shortcut-fallback: " + (File.Exists(lnk) ? "ok" : "not-created"));
        }
        catch (Exception ex)
        {
            Log("desktop-shortcut-fallback-error: " + ex.Message);
        }
    }

    internal static void StopServer()
    {
        if (!_startedServer || _server is null) return;
        try
        {
            if (!_server.HasExited) _server.Kill(true);
        }
        catch { /* 忽略 */ }
    }

    private static DesktopConfig LoadConfig(string baseDir)
    {
        var file = Path.Combine(baseDir, "desktop-config.json");
        try
        {
            if (File.Exists(file))
            {
                var cfg = JsonSerializer.Deserialize<DesktopConfig>(
                    File.ReadAllText(file),
                    new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
                if (cfg is not null && !string.IsNullOrWhiteSpace(cfg.Url))
                    return new DesktopConfig(NormalizeUrl(cfg.Url), cfg.AutoStartLocal);
            }
        }
        catch { /* 使用默认 */ }
        return new DesktopConfig("http://127.0.0.1:8000/", true);
    }

    private static void SaveConfig(string baseDir, DesktopConfig cfg)
    {
        try
        {
            File.WriteAllText(
                Path.Combine(baseDir, "desktop-config.json"),
                JsonSerializer.Serialize(cfg, new JsonSerializerOptions { WriteIndented = true }));
        }
        catch { /* 忽略 */ }
    }

    private static string NormalizeUrl(string? value)
    {
        var text = (value ?? "").Trim();
        if (text.Length == 0) return "http://127.0.0.1:8000/";
        if (!text.Contains("://")) text = "http://" + text;
        if (!Uri.TryCreate(text, UriKind.Absolute, out var uri)) return "http://127.0.0.1:8000/";
        return uri.ToString();
    }

    private static bool IsLocalUrl(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri)) return false;
        var host = uri.Host.ToLowerInvariant();
        return host == "127.0.0.1" || host == "localhost" || host == "::1";
    }

    private static string? PromptForServerUrl(string baseDir, string prompt)
    {
        using var form = new Form
        {
            Text = "高数 AI 学习包 · 服务器地址",
            Width = 520,
            Height = 220,
            StartPosition = FormStartPosition.CenterScreen,
            FormBorderStyle = FormBorderStyle.FixedDialog,
            MaximizeBox = false,
            MinimizeBox = false,
        };
        var label = new Label { Left = 18, Top = 16, Width = 470, Height = 52, Text = prompt };
        var input = new TextBox { Left = 18, Top = 76, Width = 470, Text = "http://127.0.0.1:8000/" };
        var ok = new Button { Text = "连接", Left = 300, Top = 122, Width = 88, DialogResult = DialogResult.OK };
        var cancel = new Button { Text = "退出", Left = 396, Top = 122, Width = 88, DialogResult = DialogResult.Cancel };
        form.Controls.AddRange(new Control[] { label, input, ok, cancel });
        form.AcceptButton = ok;
        form.CancelButton = cancel;
        return form.ShowDialog() == DialogResult.OK ? input.Text.Trim() : null;
    }

    private static string PrepareLocalData(string root)
    {
        // 本地版默认放到用户自己的 LocalAppData；测试/运维可通过 GAOSHU_DATA_DIR 显式隔离数据目录。
        var overrideData = Environment.GetEnvironmentVariable("GAOSHU_DATA_DIR");
        var local = !string.IsNullOrWhiteSpace(overrideData)
            ? overrideData
            : Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "GaoshuAI",
                "data");
        Directory.CreateDirectory(local);
        var bundled = Path.Combine(root, "data");
        if (!Directory.Exists(bundled)) return local;

        var sw = System.Diagnostics.Stopwatch.StartNew();
        var copied = 0;
        foreach (var name in new[] { "question_bank.json", "kb.json", "kb_chunks.json", "pricing.json" })
        {
            var src = Path.Combine(bundled, name);
            var dst = Path.Combine(local, name);
            if (File.Exists(src) && !File.Exists(dst))
            {
                File.Copy(src, dst, overwrite: false);
                copied++;
            }
        }
        foreach (var name in new[] { "question_crops", "page_cache" })
        {
            var srcDir = Path.Combine(bundled, name);
            if (!Directory.Exists(srcDir)) continue;
            foreach (var src in Directory.EnumerateFiles(srcDir, "*", SearchOption.AllDirectories))
            {
                var rel = Path.GetRelativePath(bundled, src);
                var dst = Path.Combine(local, rel);
                if (File.Exists(dst)) continue;
                Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
                File.Copy(src, dst, overwrite: false);
                copied++;
            }
        }
        Log($"local-data={local} copied={copied} elapsed={sw.ElapsedMilliseconds}ms");
        return local;
    }

    private static bool IsCompatibleLocalService(int port)
    {
        try
        {
            using var handler = new SocketsHttpHandler
            {
                UseProxy = false,
                ConnectTimeout = TimeSpan.FromSeconds(2),
            };
            using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(2) };
            var text = client.GetStringAsync($"http://127.0.0.1:{port}/api/platform/build").GetAwaiter().GetResult();
            using var doc = JsonDocument.Parse(text);
            var version = doc.RootElement.TryGetProperty("version", out var v) ? v.GetString() : null;
            var assemblyVersion = typeof(Program).Assembly.GetName().Version;
            var expected = assemblyVersion is null
                ? ""
                : $"{assemblyVersion.Major}.{assemblyVersion.Minor}.{assemblyVersion.Build}";
            return !string.IsNullOrEmpty(version) && version == expected;
        }
        catch
        {
            return false;
        }
    }

    private static string? FindProjectRoot(string baseDir)
    {
        var dir = baseDir;
        for (var i = 0; i < 8 && !string.IsNullOrEmpty(dir); i++)
        {
            if (File.Exists(Path.Combine(dir, "app", "main.py"))) return dir;
            var parent = Directory.GetParent(dir)?.FullName;
            if (parent is null) break;
            dir = parent;
        }
        return null;
    }

    private static string? FindPython(string root)
    {
        var candidates = new List<string>
        {
            Path.Combine(root, "python", "python.exe"),
            Path.Combine(root, ".venv", "Scripts", "python.exe"),
            Environment.GetEnvironmentVariable("GAOSHU_PYTHON") ?? "",
            @"D:\Pythonn\python.exe",
            "python",
        };
        foreach (var c in candidates)
        {
            if (string.IsNullOrWhiteSpace(c)) continue;
            if (Path.IsPathRooted(c) && File.Exists(c)) return c;
            if (!Path.IsPathRooted(c))
            {
                try
                {
                    using var p = Process.Start(new ProcessStartInfo
                    {
                        FileName = "where.exe",
                        Arguments = c,
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        CreateNoWindow = true,
                    });
                    if (p is not null && p.StandardOutput.ReadToEnd().Trim().Length > 0) return c;
                }
                catch { /* 继续 */ }
            }
        }
        return null;
    }

    private static Process? StartLocalServer(string root, int port)
    {
        try
        {
            var py = FindPython(root);
            if (py is null) return null;
            var localData = PrepareLocalData(root);
            var psi = new ProcessStartInfo
            {
                FileName = py,
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            // 本地版自带运行时；不设置 GAOSHU_ACCESS_GATE，账号/问卷门槛由主机账号服务决定。
            psi.Environment["GAOSHU_LOCAL_MODE"] = "1";
            psi.Environment["GAOSHU_DATA_DIR"] = localData;
            psi.Environment["PYTHONNOUSERSITE"] = "1";
            psi.Environment["PYTHONUTF8"] = "1";
            psi.ArgumentList.Add("-m");
            psi.ArgumentList.Add("uvicorn");
            psi.ArgumentList.Add("app.main:app");
            psi.ArgumentList.Add("--host");
            psi.ArgumentList.Add("127.0.0.1");
            psi.ArgumentList.Add("--port");
            psi.ArgumentList.Add(port.ToString());
            var p = Process.Start(psi);
            if (p is not null)
            {
                p.OutputDataReceived += (_, e) => { if (e.Data is not null) Log("server-out: " + e.Data); };
                p.ErrorDataReceived += (_, e) => { if (e.Data is not null) Log("server-err: " + e.Data); };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
            }
            return p;
        }
        catch (Exception ex)
        {
            Log("server-start-error: " + ex);
            return null;
        }
    }

    private static bool PortOpen(int port)
    {
        try
        {
            using var c = new TcpClient();
            var t = c.ConnectAsync("127.0.0.1", port);
            return t.Wait(700) && c.Connected;
        }
        catch { return false; }
    }

    internal static void Log(string message)
    {
        var line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + message + Environment.NewLine;
        try { File.AppendAllText(Path.Combine(AppContext.BaseDirectory, "desktop.log"), line); } catch { }
        try
        {
            var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "GaoshuAI");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "desktop.log"), line);
        }
        catch { /* 忽略 */ }
    }

    private static void WaitPort(int port, int seconds)
    {
        var sw = Stopwatch.StartNew();
        while (sw.Elapsed.TotalSeconds < seconds)
        {
            if (PortOpen(port)) return;
            Thread.Sleep(300);
        }
    }
}

internal sealed class MainForm : Form
{
    private readonly WebView2 _web = new() { Dock = DockStyle.Fill };
    private readonly string _url;
    private SpeechRecognitionEngine? _voiceEngine;

    public MainForm(string url)
    {
        _url = url;
        Text = "高数 AI 学习包（桌面版）";
        Width = 1240;
        Height = 900;
        MinimumSize = new Size(900, 640);
        StartPosition = FormStartPosition.CenterScreen;
        Controls.Add(_web);
        Load += async (_, __) =>
        {
            Program.Log("form-load");
            try
            {
                try
                {
                    CoreWebView2Environment.GetAvailableBrowserVersionString();
                }
                catch
                {
                    var setup = Path.Combine(AppContext.BaseDirectory, "MicrosoftEdgeWebView2Setup.exe");
                    if (File.Exists(setup))
                    {
                        try
                        {
                            using var p = Process.Start(new ProcessStartInfo
                            {
                                FileName = setup,
                                Arguments = "/silent /install",
                                UseShellExecute = true,
                            });
                            p?.WaitForExit(120000);
                        }
                        catch { /* 交给后面的错误提示 */ }
                    }
                }
                var dataDir = Path.Combine(AppContext.BaseDirectory, "wv2data");
                Directory.CreateDirectory(dataDir);
                var env = await CoreWebView2Environment.CreateAsync(null, dataDir);
                await _web.EnsureCoreWebView2Async(env);
                var core = _web.CoreWebView2;
                core.Settings.AreDefaultContextMenusEnabled = true;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.AreDevToolsEnabled = true;
                core.Settings.IsPasswordAutosaveEnabled = false;
                core.Settings.IsGeneralAutofillEnabled = false;
                try
                {
                    await core.Profile.ClearBrowsingDataAsync(
                        CoreWebView2BrowsingDataKinds.PasswordAutosave |
                        CoreWebView2BrowsingDataKinds.GeneralAutofill);
                }
                catch { /* 清不掉也不影响启动 */ }
                core.PermissionRequested += (_, e) =>
                {
                    // 语音输入、粘贴图片
                    if (e.PermissionKind == CoreWebView2PermissionKind.Microphone ||
                        e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead)
                        e.State = CoreWebView2PermissionState.Allow;
                };
                core.NewWindowRequested += (_, e) =>
                {
                    e.Handled = true;
                    try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); } catch { }
                };
                core.WebMessageReceived += (_, e) => HandleWebMessage(core, e);
                core.Navigate(_url);
                Program.Log("navigate " + _url);
            }
            catch (Exception ex)
            {
                Program.Log("form-load-error: " + ex);
                MessageBox.Show(
                    "WebView2 启动失败：" + ex.Message +
                    "\n\n请安装 Microsoft Edge WebView2 Runtime 后重试，或先用浏览器打开：\n" + _url,
                    "高数 AI 学习包");
                try { Process.Start(new ProcessStartInfo(_url) { UseShellExecute = true }); } catch { }
            }
        };
        FormClosed += (_, __) =>
        {
            Program.Log("form-closed");
            try { _voiceEngine?.Dispose(); } catch { }
            Program.StopServer();
        };
    }

    private void HandleWebMessage(CoreWebView2 core, CoreWebView2WebMessageReceivedEventArgs e)
    {
        try
        {
            using var doc = JsonDocument.Parse(e.WebMessageAsJson);
            var type = doc.RootElement.GetProperty("type").GetString();
            if (type == "voice-start")
            {
                StartNativeVoice(core);
            }
            else if (type == "voice-stop")
            {
                try { _voiceEngine?.RecognizeAsyncCancel(); } catch { }
                Post(core, new { type = "voice-state", state = "idle" });
            }
        }
        catch { /* 忽略非语音消息 */ }
    }

    private void StartNativeVoice(CoreWebView2 core)
    {
        try
        {
            if (_voiceEngine is null)
            {
                var recognizers = SpeechRecognitionEngine.InstalledRecognizers();
                var zh = recognizers.FirstOrDefault(r =>
                    r.Culture.Name.StartsWith("zh", StringComparison.OrdinalIgnoreCase));
                _voiceEngine = zh is not null ? new SpeechRecognitionEngine(zh) : new SpeechRecognitionEngine();
                _voiceEngine.SetInputToDefaultAudioDevice();
                _voiceEngine.LoadGrammar(new DictationGrammar());
                _voiceEngine.SpeechRecognized += (_, args) =>
                {
                    Post(core, new { type = "voice-result", text = args.Result?.Text ?? "" });
                };
                _voiceEngine.SpeechRecognitionRejected += (_, __) =>
                {
                    Post(core, new { type = "voice-result", text = "" });
                };
                _voiceEngine.RecognizeCompleted += (_, args) =>
                {
                    if (args.Error is not null)
                        Post(core, new { type = "voice-error", message = args.Error.Message });
                    else
                        Post(core, new { type = "voice-state", state = "idle" });
                };
            }
            _voiceEngine.RecognizeAsync(RecognizeMode.Single);
            Post(core, new { type = "voice-state", state = "listening" });
        }
        catch (Exception ex)
        {
            Post(core, new { type = "voice-error", message = ex.Message });
        }
    }

    private static void Post(CoreWebView2 core, object message)
    {
        try { core.PostWebMessageAsJson(JsonSerializer.Serialize(message)); } catch { }
    }
}
