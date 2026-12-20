using System.Diagnostics;
using System.Speech.Recognition;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace GaoshuAI;

internal sealed record DesktopConfig(
    [property: JsonPropertyName("url")] string Url,
    [property: JsonPropertyName("instance_id")] string InstanceId,
    [property: JsonPropertyName("auto_start_local")] bool AutoStartLocal);

internal static class Program
{
    private const string AppTitle = "高数 AI 学习包";

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Log("start");
        string baseDir = AppContext.BaseDirectory;
        string startUrl;

        if (args.Length > 0)
        {
            if (args.Length != 2)
            {
                ShowError("命令行参数无效。\n用法：GaoshuAI.exe <根地址> <16位实例码>\n不提供参数时使用已保存或配置文件中的设置。");
                return;
            }
            string normalizedUrl;
            string normalizedCode;
            string validationError;
            if (!StudyLinkValidation.TryNormalizeRootUrl(args[0], out normalizedUrl, out validationError))
            {
                ShowError("命令行参数无效：\n" + validationError);
                return;
            }
            if (!StudyLinkValidation.TryNormalizeInstanceId(args[1], out normalizedCode, out validationError))
            {
                ShowError("命令行参数无效：\n" + validationError);
                return;
            }
            PrecheckResult cliResult = RunPrecheck(normalizedUrl, normalizedCode);
            if (!cliResult.Ok)
            {
                Log("precheck-failed: " + cliResult.Kind);
                ShowError("连接预检失败：\n" + cliResult.Message);
                return;
            }
            Log("precheck-ok");
            startUrl = normalizedUrl;
        }
        else
        {
            string? configNotice;
            DesktopConfig config = LoadConfig(baseDir, out configNotice);
            string urlInput = config.Url ?? "";
            string instanceInput = config.InstanceId ?? "";
            string loadedUrl = urlInput.Trim();
            string loadedInstanceId = instanceInput.Trim();
            while (true)
            {
                string normalizedUrl;
                string normalizedCode;
                string urlError;
                string codeError;
                bool urlOk = StudyLinkValidation.TryNormalizeRootUrl(urlInput, out normalizedUrl, out urlError);
                bool codeOk = StudyLinkValidation.TryNormalizeInstanceId(instanceInput, out normalizedCode, out codeError);
                if (!urlOk || !codeOk)
                {
                    string reason;
                    if (!string.IsNullOrEmpty(configNotice))
                    {
                        reason = configNotice;
                    }
                    else if (!urlOk && !codeOk)
                    {
                        reason = "请填写服务器根地址和 16 位实例码，然后连接校验。";
                    }
                    else if (!urlOk)
                    {
                        reason = urlError;
                    }
                    else
                    {
                        reason = codeError;
                    }
                    if (!PromptForConnection(reason, urlInput, instanceInput, out urlInput, out instanceInput))
                    {
                        return;
                    }
                    configNotice = null;
                    continue;
                }
                PrecheckResult result = RunPrecheck(normalizedUrl, normalizedCode);
                if (result.Ok)
                {
                    Log("precheck-ok");
                    startUrl = normalizedUrl;
                    bool settingsChanged = !string.Equals(loadedUrl, normalizedUrl, StringComparison.Ordinal)
                        || !string.Equals(loadedInstanceId, normalizedCode, StringComparison.Ordinal);
                    if (settingsChanged)
                    {
                        string? saveError = SaveConfig(baseDir, new DesktopConfig(normalizedUrl, normalizedCode, false));
                        if (saveError is not null)
                        {
                            MessageBox.Show(
                                "连接预检已通过，但保存设置失败：\n" + saveError + "\n本次可以继续使用，下次启动需要重新填写。",
                                AppTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                        }
                    }
                    break;
                }
                Log("precheck-failed: " + result.Kind);
                DialogResult choice = MessageBox.Show(
                    "连接预检失败：\n" + result.Message +
                    "\n\n“是”：用当前设置重试\n“否”：修改根地址和实例码\n“取消”：退出",
                    AppTitle, MessageBoxButtons.YesNoCancel, MessageBoxIcon.Warning);
                if (choice == DialogResult.Cancel)
                {
                    return;
                }
                if (choice == DialogResult.No)
                {
                    if (!PromptForConnection("请修改服务器根地址和实例码，然后重新校验。", urlInput, instanceInput, out urlInput, out instanceInput))
                    {
                        return;
                    }
                }
            }
        }

        EnsureDesktopShortcut();
        Application.ThreadException += (_, e) => Log("ui-exception: " + e.Exception.GetType().Name);
        Application.Run(new MainForm(startUrl));
        Log("app-exit");
    }

    private static PrecheckResult RunPrecheck(string url, string instanceId)
    {
        return Task.Run(() => StudyLinkPrecheck.Check(url, instanceId)).GetAwaiter().GetResult();
    }

    private static void ShowError(string message)
    {
        MessageBox.Show(message, AppTitle, MessageBoxButtons.OK, MessageBoxIcon.Error);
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
            if (File.Exists(lnk)) return;
            var shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType is null) return;
            dynamic shell = Activator.CreateInstance(shellType)!;
            dynamic shortcut = shell.CreateShortcut(lnk);
            shortcut.TargetPath = exe;
            shortcut.WorkingDirectory = AppContext.BaseDirectory;
            shortcut.IconLocation = exe + ",0";
            shortcut.Description = "高数 AI 学习包";
            shortcut.Save();
            Log("desktop-shortcut-created");
        }
        catch (Exception)
        {
            Log("desktop-shortcut-error");
            if (!string.IsNullOrWhiteSpace(exe) && !string.IsNullOrWhiteSpace(desktop))
                CreateShortcutViaPowerShell(exe, desktop);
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
        catch (Exception)
        {
            Log("desktop-shortcut-fallback-error");
        }
    }

    private static DesktopConfig LoadConfig(string baseDir, out string? notice)
    {
        notice = null;
        string file = Path.Combine(baseDir, "desktop-config.json");
        if (!File.Exists(file))
        {
            return new DesktopConfig("", "", false);
        }
        try
        {
            string text = File.ReadAllText(file, Encoding.UTF8);
            DesktopConfig? cfg = JsonSerializer.Deserialize<DesktopConfig>(
                text,
                new JsonSerializerOptions { PropertyNameCaseInsensitive = false });
            if (cfg is null)
            {
                notice = "配置文件内容为空或格式无效，请重新填写服务器根地址和 16 位实例码。";
                return new DesktopConfig("", "", false);
            }
            return new DesktopConfig((cfg.Url ?? "").Trim(), (cfg.InstanceId ?? "").Trim(), false);
        }
        catch (Exception)
        {
            notice = "配置文件读取失败，请重新填写服务器根地址和 16 位实例码。";
            return new DesktopConfig("", "", false);
        }
    }

    private static string? SaveConfig(string baseDir, DesktopConfig config)
    {
        try
        {
            string file = Path.Combine(baseDir, "desktop-config.json");
            string json = JsonSerializer.Serialize(config, new JsonSerializerOptions { WriteIndented = true });
            File.WriteAllText(file, json + Environment.NewLine, new UTF8Encoding(false));
            return null;
        }
        catch (Exception)
        {
            return "无法写入程序目录的 desktop-config.json。";
        }
    }

    private static bool PromptForConnection(
        string reason,
        string initialUrl,
        string initialInstanceId,
        out string normalizedUrl,
        out string normalizedInstanceId)
    {
        normalizedUrl = "";
        normalizedInstanceId = "";
        string resultUrl = "";
        string resultInstanceId = "";
        using var form = new Form
        {
            Text = AppTitle + " · 连接设置",
            Width = 650,
            Height = 330,
            StartPosition = FormStartPosition.CenterScreen,
            FormBorderStyle = FormBorderStyle.FixedDialog,
            MaximizeBox = false,
            MinimizeBox = false,
        };
        var reasonLabel = new Label { Left = 18, Top = 14, Width = 600, Height = 44, Text = reason };
        var urlLabel = new Label
        {
            Left = 18,
            Top = 62,
            Width = 600,
            Height = 26,
            Text = "服务器根地址（正式使用请填写 https 根地址；仅本机回环测试可用 http://127.0.0.1、http://localhost 或 http://[::1]）",
        };
        var urlInput = new TextBox { Left = 18, Top = 92, Width = 600, Text = initialUrl ?? "" };
        var codeLabel = new Label
        {
            Left = 18,
            Top = 130,
            Width = 600,
            Height = 22,
            Text = "16 位实例码（向主机人员核对；可填大写，程序会自动转为小写）",
        };
        var codeInput = new TextBox { Left = 18, Top = 156, Width = 600, Text = initialInstanceId ?? "" };
        var hint = new Label
        {
            Left = 18,
            Top = 206,
            Width = 360,
            Height = 42,
            Text = "连接前会先核对服务版本和实例码；不会自动启动本地服务。",
        };
        var ok = new Button { Text = "连接并校验", Left = 390, Top = 200, Width = 112, Height = 34 };
        var cancel = new Button { Text = "退出", Left = 514, Top = 200, Width = 104, Height = 34, DialogResult = DialogResult.Cancel };
        ok.Click += (_, __) =>
        {
            string urlOut;
            string codeOut;
            string error;
            if (!StudyLinkValidation.TryNormalizeRootUrl(urlInput.Text, out urlOut, out error))
            {
                MessageBox.Show(error, AppTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                urlInput.Focus();
                return;
            }
            if (!StudyLinkValidation.TryNormalizeInstanceId(codeInput.Text, out codeOut, out error))
            {
                MessageBox.Show(error, AppTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                codeInput.Focus();
                return;
            }
            urlInput.Text = urlOut;
            codeInput.Text = codeOut;
            resultUrl = urlOut;
            resultInstanceId = codeOut;
            form.DialogResult = DialogResult.OK;
        };
        form.Controls.AddRange(new Control[] { reasonLabel, urlLabel, urlInput, codeLabel, codeInput, hint, ok, cancel });
        form.AcceptButton = ok;
        form.CancelButton = cancel;
        if (form.ShowDialog() != DialogResult.OK) return false;
        normalizedUrl = resultUrl;
        normalizedInstanceId = resultInstanceId;
        return true;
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
                core.PermissionRequested += (_, e) =>
                {
                    if ((e.PermissionKind == CoreWebView2PermissionKind.Microphone ||
                         e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead) &&
                        StudyLinkValidation.IsSameOrigin(_url, e.Uri))
                    {
                        e.State = CoreWebView2PermissionState.Allow;
                    }
                };
                core.NewWindowRequested += (_, e) =>
                {
                    e.Handled = true;
                    if (!StudyLinkValidation.IsSafeExternalUrl(e.Uri))
                    {
                        Program.Log("new-window-blocked");
                        return;
                    }
                    try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); } catch { }
                };
                core.NavigationStarting += (_, e) =>
                {
                    if (!StudyLinkValidation.IsSameOrigin(_url, e.Uri))
                    {
                        e.Cancel = true;
                        Program.Log("navigation-blocked");
                    }
                };
                core.ServerCertificateErrorDetected += (_, e) =>
                {
                    e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
                    Program.Log("certificate-error");
                };
                core.WebMessageReceived += (_, e) => HandleWebMessage(core, e);
                core.Navigate(_url);
                Program.Log("navigate");
            }
            catch (Exception ex)
            {
                Program.Log("form-load-error: " + ex.GetType().Name);
                DialogResult choice = MessageBox.Show(
                    "WebView2 启动失败。请安装 Microsoft Edge WebView2 Runtime 后重试，或使用默认浏览器打开已通过预检的地址。\n\n是否用默认浏览器打开？",
                    "高数 AI 学习包",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Warning);
                if (choice == DialogResult.Yes && StudyLinkValidation.IsSafeExternalUrl(_url))
                {
                    try { Process.Start(new ProcessStartInfo(_url) { UseShellExecute = true }); } catch { }
                }
            }
        };
        FormClosed += (_, __) =>
        {
            Program.Log("form-closed");
            try { _voiceEngine?.Dispose(); } catch { }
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