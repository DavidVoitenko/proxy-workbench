import java.net.Authenticator;
import java.net.InetSocketAddress;
import java.net.PasswordAuthentication;
import java.net.ProxySelector;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

public class GatewayClient {
    public static void main(String[] args) throws Exception {
        URI gateway = URI.create(System.getenv().getOrDefault("PROXY_WORKBENCH_GATEWAY", "http://127.0.0.1:8899"));
        String token = System.getenv("PROXY_WORKBENCH_GATEWAY_TOKEN");
        int port = gateway.getPort() > 0 ? gateway.getPort() : 8899;

        HttpClient.Builder builder = HttpClient.newBuilder()
                .proxy(ProxySelector.of(new InetSocketAddress(gateway.getHost(), port)))
                .connectTimeout(Duration.ofSeconds(10));

        if (token != null && !token.isEmpty()) {
            builder.authenticator(new Authenticator() {
                @Override
                protected PasswordAuthentication getPasswordAuthentication() {
                    if (getRequestorType() != RequestorType.PROXY
                            || !gateway.getHost().equalsIgnoreCase(getRequestingHost())
                            || getRequestingPort() != port) {
                        return null;
                    }
                    return new PasswordAuthentication("user", token.toCharArray());
                }
            });
        }

        HttpClient client = builder.build();
        HttpRequest request = HttpRequest.newBuilder(URI.create("https://example.com/"))
                .timeout(Duration.ofSeconds(15))
                .GET()
                .build();
        HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
        System.out.println("HTTP " + response.statusCode() + " (" + response.body().length() + " chars)");
    }
}
