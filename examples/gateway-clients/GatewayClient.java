import java.io.IOException;
import java.net.Authenticator;
import java.net.InetSocketAddress;
import java.net.PasswordAuthentication;
import java.net.ProxySelector;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.time.Duration;

public class GatewayClient {
    public static void main(String[] args) throws InterruptedException {
        String gatewayPort = System.getenv("PROXY_WORKBENCH_GATEWAY_PORT");
        String defaultGateway = gatewayPort == null || gatewayPort.isBlank()
                ? "http://127.0.0.1:8899" : "http://127.0.0.1:" + gatewayPort;
        URI gateway = URI.create(System.getenv().getOrDefault("PROXY_WORKBENCH_GATEWAY", defaultGateway));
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
        HttpRequest request = HttpRequest.newBuilder(URI.create("https://example.org/"))
                .timeout(Duration.ofSeconds(15))
                .GET()
                .build();
        try {
            HttpResponse<Void> response = client.send(request, HttpResponse.BodyHandlers.discarding());
            System.out.println("HTTP " + response.statusCode());
            if (response.statusCode() == 407) {
                System.err.println("Check PROXY_WORKBENCH_GATEWAY_TOKEN.");
            }
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                System.exit(1);
            }
        } catch (HttpTimeoutException error) {
            System.err.println("Gateway request timed out.");
            System.exit(1);
        } catch (IOException error) {
            System.err.println("Gateway request failed. For HTTP 407, check PROXY_WORKBENCH_GATEWAY_TOKEN.");
            System.exit(1);
        }
    }
}
