using System;
using System.Net;
using System.Net.Http;
using System.Threading.Tasks;

var gatewayUrl = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY") ?? "http://127.0.0.1:8899";
var token = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_TOKEN");

var proxy = new WebProxy(new Uri(gatewayUrl));
if (!string.IsNullOrEmpty(token))
{
    proxy.Credentials = new NetworkCredential("user", token);
}

using var handler = new HttpClientHandler
{
    Proxy = proxy,
    UseProxy = true,
};
using var client = new HttpClient(handler)
{
    Timeout = TimeSpan.FromSeconds(15),
};

var response = await client.GetAsync("https://example.com/");
var body = await response.Content.ReadAsStringAsync();
Console.WriteLine($"HTTP {(int)response.StatusCode} ({body.Length} chars)");
