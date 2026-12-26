<?php
declare(strict_types=1);

$gateway = getenv('PROXY_WORKBENCH_GATEWAY') ?: 'http://127.0.0.1:8899';
$token = getenv('PROXY_WORKBENCH_GATEWAY_TOKEN');

$ch = curl_init('https://example.com/');
if ($ch === false) {
    fwrite(STDERR, "Failed to initialize cURL\n");
    exit(1);
}

curl_setopt_array($ch, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 15,
    CURLOPT_PROXY => $gateway,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
]);

if ($token !== false && $token !== '') {
    curl_setopt($ch, CURLOPT_PROXYUSERPWD, 'user:' . $token);
}

$body = curl_exec($ch);
if ($body === false) {
    fwrite(STDERR, 'Request failed: ' . curl_error($ch) . "\n");
    curl_close($ch);
    exit(1);
}

$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
echo "HTTP {$status} (" . strlen($body) . " bytes)\n";
