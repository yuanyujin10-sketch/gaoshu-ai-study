using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Text;
using System.Text.Json;

namespace GaoshuAI;

public enum PrecheckErrorKind
{
    None, Unconfigured, InvalidUrl, InvalidInstanceId, Timeout, Network, TlsCertificate,
    RedirectRejected, OldServer, UnsupportedVersion, WrongService, MalformedResponse,
    InstanceMismatch, HostMarkerUnavailable, HttpError, Unexpected
}
public sealed record PrecheckResult(bool Ok, PrecheckErrorKind Kind, string Message, int Stage);
public static class StudyLinkValidation
{
    public const string ServiceName = "gaoshu-ai-study";
    public const int RequiredVersion = 1;
    public const int InstanceIdLength = 16;
    private static bool IsLoopbackHost(Uri uri) =>
        uri.Host.ToLowerInvariant() is "127.0.0.1" or "localhost" or "::1" or "[::1]"
        || uri.DnsSafeHost.ToLowerInvariant() is "127.0.0.1" or "localhost" or "::1" or "[::1]";
    public static bool TryNormalizeRootUrl(string? value, out string normalized, out string error)
    {
        normalized = ""; error = "";
        string text = (value ?? "").Trim();
        if (text.Length == 0) { error = "尚未填写服务器根地址。"; return false; }
        if (text.Any(c => char.IsWhiteSpace(c) || char.IsControl(c))) { error = "服务器根地址不能包含空白或控制字符。"; return false; }
        if (!text.Contains("://", StringComparison.Ordinal)) { error = "请填写以 https:// 开头的完整根地址（仅本机回环测试可用 http://127.0.0.1、http://localhost 或 http://[::1]）。"; return false; }
        if (!Uri.TryCreate(text, UriKind.Absolute, out var uri)) { error = "服务器根地址格式无效。"; return false; }
        string scheme = uri.Scheme.ToLowerInvariant();
        if (scheme is not ("https" or "http")) { error = "服务器根地址只支持 https；本机回环测试可使用 http。"; return false; }
        if (uri.UserInfo.Length > 0) { error = "服务器根地址不能包含用户名或密码。"; return false; }
        if (uri.Query.Length > 0 || uri.Fragment.Length > 0) { error = "服务器根地址不能包含查询参数或 # 片段。"; return false; }
        if (string.IsNullOrEmpty(uri.Host)) { error = "服务器根地址缺少主机名。"; return false; }
        if (uri.AbsolutePath is not ("/" or "")) { error = "请填写根地址，不要在地址后附加路径。"; return false; }
        if (scheme == "http" && !IsLoopbackHost(uri)) { error = "只有本机回环地址（127.0.0.1、localhost、[::1]）可以使用 http；正式服务器请填写 https 根地址。"; return false; }
        normalized = uri.GetLeftPart(UriPartial.Authority) + "/";
        return true;
    }
    public static bool TryNormalizeInstanceId(string? value, out string normalized, out string error)
    {
        normalized = ""; error = "";
        string text = (value ?? "").Trim();
        if (text.Length == 0) { error = "尚未填写 16 位实例码。"; return false; }
        if (text.Length != InstanceIdLength || !text.All(Uri.IsHexDigit)) { error = "实例码应为 16 位十六进制字符（0-9、a-f，可填大写）。"; return false; }
        normalized = text.ToLowerInvariant();
        return true;
    }
    public static bool IsSameOrigin(string? rootUrl, string? candidateUrl)
    {
        if (!Uri.TryCreate(rootUrl, UriKind.Absolute, out var root) || !Uri.TryCreate(candidateUrl, UriKind.Absolute, out var candidate)) return false;
        if (candidate.UserInfo.Length > 0) return false;
        string rootScheme = root.Scheme.ToLowerInvariant(); string candidateScheme = candidate.Scheme.ToLowerInvariant();
        if (rootScheme is not ("https" or "http") || candidateScheme != rootScheme) return false;
        if (candidateScheme == "http" && (!IsLoopbackHost(root) || !IsLoopbackHost(candidate))) return false;
        return string.Equals(root.IdnHost, candidate.IdnHost, StringComparison.OrdinalIgnoreCase) && root.Port == candidate.Port;
    }
    public static bool IsSafeExternalUrl(string? candidateUrl)
    {
        if (string.IsNullOrEmpty(candidateUrl) || candidateUrl.Any(char.IsControl)) return false;
        if (!Uri.TryCreate(candidateUrl, UriKind.Absolute, out var candidate) || candidate.UserInfo.Length > 0) return false;
        string scheme = candidate.Scheme.ToLowerInvariant();
        return scheme == "https" || (scheme == "http" && IsLoopbackHost(candidate));
    }
}
public static class StudyLinkPrecheck
{
    private const int DefaultTimeoutMilliseconds = 7000;
    private const int MaxResponseBytes = 64 * 1024;
    private const string InstanceHeader = "X-Gaoshu-Instance";
    private static readonly string[] InfoFields = ["service", "version"];
    private static readonly string[] CheckFields = ["service", "version", "instance_id"];
    private static readonly JsonDocumentOptions JsonOptions = new()
    { AllowTrailingCommas = false, CommentHandling = JsonCommentHandling.Disallow, MaxDepth = 8 };
    private sealed record HttpReply(int Status, string? Body, PrecheckResult? Failure);
    public static PrecheckResult Check(string? rootUrl, string? instanceId) =>
        CheckAsync(rootUrl, instanceId).GetAwaiter().GetResult();
    public static async Task<PrecheckResult> CheckAsync(string? rootUrl, string? instanceId, int timeoutMilliseconds = DefaultTimeoutMilliseconds, CancellationToken cancellationToken = default)
    {
        string urlText = (rootUrl ?? "").Trim();
        if (urlText.Length == 0) return Fail(PrecheckErrorKind.Unconfigured, 0, "尚未配置服务器根地址，请填写后再连接。");
        if (!StudyLinkValidation.TryNormalizeRootUrl(urlText, out var baseUrl, out var error)) return Fail(PrecheckErrorKind.InvalidUrl, 0, error);
        string codeText = (instanceId ?? "").Trim();
        if (codeText.Length == 0) return Fail(PrecheckErrorKind.Unconfigured, 0, "尚未配置 16 位实例码，请填写后再连接。");
        if (!StudyLinkValidation.TryNormalizeInstanceId(codeText, out var code, out error)) return Fail(PrecheckErrorKind.InvalidInstanceId, 0, error);
        int requestTimeoutMs = timeoutMilliseconds > 0 ? timeoutMilliseconds : DefaultTimeoutMilliseconds;
        int stage = 1;
        try
        {
            using var handler = new HttpClientHandler { AllowAutoRedirect = false, UseCookies = false, UseProxy = false, AutomaticDecompression = DecompressionMethods.None };
            using var client = new HttpClient(handler) { Timeout = Timeout.InfiniteTimeSpan };
            var info = await GetAsync(client, new Uri(new Uri(baseUrl), "api/admin-directory/info"), null, requestTimeoutMs, cancellationToken).ConfigureAwait(false);
            if (info.Failure is not null) return info.Failure with { Stage = stage };
            if (info.Status == 404) return Fail(PrecheckErrorKind.OldServer, stage, "目标服务没有 /api/admin-directory/info 接口（HTTP 404），可能是旧版学习软件或其他服务，已拒绝连接。");
            if (info.Status != 200) return Fail(PrecheckErrorKind.HttpError, stage, $"版本信息接口返回 HTTP {info.Status}，无法确认服务。");
            if (ReadInfo(info.Body, stage) is { } infoError) return infoError;
            stage = 2;
            var check = await GetAsync(client, new Uri(new Uri(baseUrl), "api/study-link/v1/check"), code, requestTimeoutMs, cancellationToken).ConfigureAwait(false);
            if (check.Failure is not null) return check.Failure with { Stage = stage };
            if (check.Status == 404) return Fail(PrecheckErrorKind.OldServer, stage, "目标服务不支持实例校验接口 /api/study-link/v1/check（HTTP 404），可能是旧版学习软件，已拒绝连接。");
            if (check.Status == 409) return Fail(PrecheckErrorKind.InstanceMismatch, stage, "实例码与目标数据实例不匹配（HTTP 409），请核对两端填写的实例码是否来自同一实例。");
            if (check.Status == 503) return Fail(PrecheckErrorKind.HostMarkerUnavailable, stage, "主机实例标记文件缺失、与数据库不一致或不可用（HTTP 503），已拒绝连接，请联系主机人员核对 study-instance.txt。");
            if (check.Status != 200) return Fail(PrecheckErrorKind.HttpError, stage, $"实例校验接口返回 HTTP {check.Status}，已拒绝连接。");
            return ReadCheck(check.Body, code, stage) ?? new PrecheckResult(true, PrecheckErrorKind.None, "连接预检通过。", stage);
        }
        catch (Exception ex)
        {
            bool timedOut = false, network = false, tls = false;
            for (Exception? current = ex; current is not null; current = current.InnerException)
            {
                if (current is AuthenticationException) tls = true;
                if (current is OperationCanceledException or TimeoutException) timedOut = true;
                if (current is SocketException or IOException or WebException) network = true;
            }
            if (tls) return Fail(PrecheckErrorKind.TlsCertificate, stage, "服务器 HTTPS 证书校验失败，已拒绝连接。请检查服务器证书和根地址。");
            if (timedOut) return Fail(PrecheckErrorKind.Timeout, stage, "连接服务器超时，已停止预检。请检查网络后重试。");
            if (network || ex is HttpRequestException) return Fail(PrecheckErrorKind.Network, stage, "无法连接到服务器，请检查根地址、网络和防火墙设置后重试。");
            return Fail(PrecheckErrorKind.Unexpected, stage, "连接预检出现未预期错误，已停止。");
        }
    }
    private static async Task<HttpReply> GetAsync(HttpClient client, Uri url, string? instanceCode, int timeout, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, url);
        request.Headers.Accept.ParseAdd("application/json");
        if (instanceCode is not null && !request.Headers.TryAddWithoutValidation(InstanceHeader, instanceCode))
            return new HttpReply(0, null, Fail(PrecheckErrorKind.Unexpected, 0, "无法设置实例校验请求头，已停止连接。"));
        using var cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        cts.CancelAfter(timeout);
        using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cts.Token).ConfigureAwait(false);
        int status = (int)response.StatusCode;
        if (status is >= 300 and <= 399) return new HttpReply(status, null, Fail(PrecheckErrorKind.RedirectRejected, 0, $"服务器返回了重定向（HTTP {status}），已拒绝继续连接。请确认填写的是正确的根地址。"));
        if (status != 200) return new HttpReply(status, null, null);
        await using var stream = await response.Content.ReadAsStreamAsync(cts.Token).ConfigureAwait(false);
        using var memory = new MemoryStream();
        byte[] buffer = new byte[4096]; int read;
        while ((read = await stream.ReadAsync(buffer, cts.Token).ConfigureAwait(false)) > 0)
        {
            if (memory.Length + read > MaxResponseBytes) return new HttpReply(status, null, Fail(PrecheckErrorKind.MalformedResponse, 0, "服务器响应过大，不符合严格 JSON 契约，已拒绝连接。"));
            memory.Write(buffer, 0, read);
        }
        try { return new HttpReply(status, new UTF8Encoding(false, true).GetString(memory.ToArray()), null); }
        catch (DecoderFallbackException) { return new HttpReply(status, null, Fail(PrecheckErrorKind.MalformedResponse, 0, "服务器响应不是有效的 UTF-8 JSON，已拒绝连接。")); }
    }
    private static PrecheckResult? TryReadStrictObject(string? body, string[] fields, int stage, out JsonDocument? document)
    {
        document = null;
        if (string.IsNullOrEmpty(body)) return Fail(PrecheckErrorKind.MalformedResponse, stage, "服务器响应为空，已拒绝连接。");
        JsonDocument parsed;
        try { parsed = JsonDocument.Parse(body, JsonOptions); }
        catch (JsonException) { return Fail(PrecheckErrorKind.MalformedResponse, stage, "服务器响应不是有效的严格 JSON，已拒绝连接。"); }
        var root = parsed.RootElement;
        if (root.ValueKind != JsonValueKind.Object)
        { parsed.Dispose(); return Fail(PrecheckErrorKind.MalformedResponse, stage, "服务器响应不是严格 JSON 对象，已拒绝连接。"); }
        var seen = new HashSet<string>(StringComparer.Ordinal);
        int count = 0; bool valid = true;
        foreach (var property in root.EnumerateObject())
            if (++count > fields.Length || !seen.Add(property.Name) || !fields.Contains(property.Name)) valid = false;
        if (!valid || count != fields.Length)
        { parsed.Dispose(); return Fail(PrecheckErrorKind.MalformedResponse, stage, "服务器响应字段重复、缺失或多余，不符合严格 JSON 契约，已拒绝连接。"); }
        document = parsed;
        return null;
    }
    private static bool TryReadVersion(JsonElement element, out int version)
    {
        version = 0;
        if (element.ValueKind != JsonValueKind.Number) return false;
        string raw = element.GetRawText();
        if (raw.Contains('.') || raw.Contains('e') || raw.Contains('E')) return false;
        return element.TryGetInt32(out version);
    }
    private static PrecheckResult? ReadInfo(string? body, int stage)
    {
        if (TryReadStrictObject(body, InfoFields, stage, out var document) is { } failure) return failure;
        using (var doc = document!)
        {
            var root = doc.RootElement;
            var service = root.GetProperty("service");
            if (service.ValueKind != JsonValueKind.String || !TryReadVersion(root.GetProperty("version"), out int version))
                return Fail(PrecheckErrorKind.MalformedResponse, stage, "版本信息响应字段类型无效，已拒绝连接。");
            if (service.GetString() != StudyLinkValidation.ServiceName)
                return Fail(PrecheckErrorKind.WrongService, stage, "服务标识不一致，目标不是高数 AI 学习软件，已拒绝连接。");
            if (version != StudyLinkValidation.RequiredVersion)
                return Fail(PrecheckErrorKind.UnsupportedVersion, stage, $"服务版本不兼容：需要 V1，服务器返回版本 {version}，已拒绝连接。");
        }
        return null;
    }
    private static PrecheckResult? ReadCheck(string? body, string code, int stage)
    {
        if (TryReadStrictObject(body, CheckFields, stage, out var document) is { } failure) return failure;
        using (var doc = document!)
        {
            var root = doc.RootElement;
            var service = root.GetProperty("service");
            var instance = root.GetProperty("instance_id");
            if (service.ValueKind != JsonValueKind.String || instance.ValueKind != JsonValueKind.String || !TryReadVersion(root.GetProperty("version"), out int version))
                return Fail(PrecheckErrorKind.MalformedResponse, stage, "实例校验响应字段类型无效，已拒绝连接。");
            if (service.GetString() != StudyLinkValidation.ServiceName)
                return Fail(PrecheckErrorKind.WrongService, stage, "实例校验响应的服务标识不一致，已拒绝连接。");
            if (version != StudyLinkValidation.RequiredVersion)
                return Fail(PrecheckErrorKind.UnsupportedVersion, stage, "实例校验响应的版本与 V1 不一致，已拒绝连接。");
            if (!string.Equals(instance.GetString(), code, StringComparison.Ordinal))
                return Fail(PrecheckErrorKind.InstanceMismatch, stage, "实例校验响应的实例码与填写内容不一致，已拒绝连接，请核对两端配置。");
        }
        return null;
    }
    private static PrecheckResult Fail(PrecheckErrorKind kind, int stage, string message) => new(false, kind, message, stage);
}