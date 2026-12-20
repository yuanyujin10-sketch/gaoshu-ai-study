using System.Text.Json;
using GaoshuAI;

if (args.Length is not (2 or 3))
{
    Console.Error.WriteLine("usage: desktop-link-runner <root-url> <16-hex-instance-id> [timeout-ms]");
    return 2;
}
int timeoutMs = 7000;
if (args.Length == 3 && (!int.TryParse(args[2], out timeoutMs) || timeoutMs <= 0))
{
    Console.Error.WriteLine("invalid timeout-ms");
    return 2;
}
PrecheckResult result = StudyLinkPrecheck.CheckAsync(args[0], args[1], timeoutMs).GetAwaiter().GetResult();
Console.WriteLine(JsonSerializer.Serialize(new
{
    ok = result.Ok,
    kind = result.Kind.ToString(),
    stage = result.Stage,
    message = result.Message,
}));
return result.Ok ? 0 : 1;
