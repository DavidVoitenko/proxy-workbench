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
        System.setProperty("jdk.http.auth.tunneling.disabledSchemes", "");
        URI target = URI.create(System.getenv().getOrDefault("PROXY_WORKBENCH_TEST_URL", "https://example.com/"));
        if (target.getHost() == null || !("http".equalsIgnoreCase(target.getScheme())
                || "https".equalsIgnoreCase(target.getScheme()))) {
            throw new IllegalArgumentException("Expected an HTTP or HTTPS test URL");
        }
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
                    return new PasswordAuthentication("workbench", token.toCharArray());
                }
            });
        }

        HttpClient client = builder.build();
        HttpRequest request = HttpRequest.newBuilder(target)
                .timeout(Duration.ofSeconds(15))
                .GET()
                .build();
        HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
        System.out.println("HTTP " + response.statusCode() + " (" + response.body().length() + " chars)");
        if (response.statusCode() >= 400) {
            System.exit(1);
        }
    }
}
