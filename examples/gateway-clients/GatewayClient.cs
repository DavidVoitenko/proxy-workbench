using System;
using System.Net;
using System.Net.Http;
using System.Threading.Tasks;

var port = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_PORT");
var gatewayUrl = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY")
    ?? (port is null ? "http://127.0.0.1:8899" : $"http://127.0.0.1:{port}");
var token = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_TOKEN");

var proxy = new WebProxy(new Uri(gatewayUrl));
if (!string.IsNullOrEmpty(token))
{
    proxy.Credentials = new NetworkCredential("workbench", token);
}

var handler = new SocketsHttpHandler
{
    Proxy = proxy,
    UseProxy = true,
};
using var client = new HttpClient(handler)
{
    Timeout = TimeSpan.FromSeconds(15),
};

try
{
    using var response = await client.GetAsync("https://example.org/");
    Console.WriteLine($"{(int)response.StatusCode} {response.ReasonPhrase}");
    return response.IsSuccessStatusCode ? 0 : 1;
}
catch (HttpRequestException error)
{
    Console.Error.WriteLine($"Gateway request failed ({error.HttpRequestError}).");
    if (error.HttpRequestError == HttpRequestError.ProxyTunnelError)
        Console.Error.WriteLine("For 407, check PROXY_WORKBENCH_GATEWAY_TOKEN.");
    return 1;
}
catch (TaskCanceledException)
{
    Console.Error.WriteLine("Gateway request timed out.");
    return 1;
}
