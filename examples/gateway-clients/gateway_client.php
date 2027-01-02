<?php
declare(strict_types=1);

$gateway = getenv('PROXY_WORKBENCH_GATEWAY') ?: 'http://127.0.0.1:8899';
$token = getenv('PROXY_WORKBENCH_GATEWAY_TOKEN');

$target = getenv('PROXY_WORKBENCH_TEST_URL') ?: 'https://example.com/';
if (!filter_var($target, FILTER_VALIDATE_URL)
    || !in_array(strtolower((string) parse_url($target, PHP_URL_SCHEME)), ['http', 'https'], true)) {
    fwrite(STDERR, "Expected an HTTP or HTTPS test URL\n");
    exit(1);
}
$ch = curl_init($target);
if ($ch === false) {
    fwrite(STDERR, "Failed to initialize cURL\n");
    exit(1);
}

curl_setopt_array($ch, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 15,
    CURLOPT_PROXY => $gateway,
    CURLOPT_NOPROXY => '', // Send even loopback test requests through the gateway.
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
]);

if ($token !== false && $token !== '') {
    curl_setopt($ch, CURLOPT_PROXYUSERPWD, 'workbench:' . $token);
}

$body = curl_exec($ch);
if ($body === false) {
    fwrite(STDERR, 'Request failed: ' . curl_error($ch) . "\n");
    curl_close($ch);
    exit(1);
}

$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
if ($status === 0 || $status >= 400) {
    fwrite(STDERR, "HTTP {$status}\n");
    exit(1);
}
echo "HTTP {$status} (" . strlen($body) . " bytes)\n";
