using System;
using System.Net;
using System.Net.Http;
using System.Threading.Tasks;

var gatewayUrl = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY") ?? "http://127.0.0.1:8899";
var token = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_TOKEN");
var target = new Uri(Environment.GetEnvironmentVariable("PROXY_WORKBENCH_TEST_URL") ?? "https://example.com/");
if (target.Scheme != Uri.UriSchemeHttp && target.Scheme != Uri.UriSchemeHttps)
{
    throw new ArgumentException("Expected an HTTP or HTTPS test URL");
}

var proxy = new WebProxy(new Uri(gatewayUrl));
if (!string.IsNullOrEmpty(token))
{
    proxy.Credentials = new NetworkCredential("workbench", token);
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

using var response = await client.GetAsync(target);
var body = await response.Content.ReadAsStringAsync();
Console.WriteLine($"HTTP {(int)response.StatusCode} ({body.Length} chars)");
response.EnsureSuccessStatusCode();
