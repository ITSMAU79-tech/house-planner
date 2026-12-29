<?php

require_once __DIR__ . '/_lib.php';

$mlEnv = getenv('ML_SERVICE_URL');
if ($mlEnv === false || $mlEnv === '') {
    $mlEnv = $_SERVER['ML_SERVICE_URL'] ?? ($_ENV['ML_SERVICE_URL'] ?? '');
}
if ($mlEnv === '' && function_exists('apache_getenv')) {
    $apacheEnv = apache_getenv('ML_SERVICE_URL');
    if ($apacheEnv !== false) {
        $mlEnv = $apacheEnv;
    }
}
$mlBaseUrl = rtrim((string)($mlEnv !== '' ? $mlEnv : 'https://house-planner-ml.onrender.com'), '/'); 'http://127.0.0.1:8001'), '/');

const ML_MAX_BODY = 65536;
const ML_ACTIONS = [
    'materials' => 'materials',
    'cost' => 'cost',
    'contractors' => 'contractors',
    'add_contractor' => 'contractors/add',
    'my_contractors' => 'contractors/list',
    'remove_contractor' => 'contractors/remove',
];

$config = load_config();
require_auth($config);
// Only the admin may change the contractor list.
if (in_array($_GET['action'] ?? '', ['add_contractor', 'remove_contractor'], true)) {
    require_admin($config);
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if ($method !== 'POST') {
    header('Allow: POST');
    fail(405, 'method_not_allowed', 'Use POST');
}

$action = (string)($_GET['action'] ?? '');
if (!array_key_exists($action, ML_ACTIONS)) {
    fail(404, 'unknown_action', 'Unknown action. Use one of: ' . implode(', ', array_keys(ML_ACTIONS)));
}

$type = strtolower((string)($_SERVER['CONTENT_TYPE'] ?? ''));
if (strpos($type, 'application/json') !== 0) {
    fail(415, 'bad_content_type', 'Send the body as application/json');
}

$raw = (string)file_get_contents('php://input', false, null, 0, ML_MAX_BODY + 1);
if (strlen($raw) > ML_MAX_BODY) {
    fail(413, 'too_large', 'Request is too large');
}
$decoded = json_decode($raw, true);
if (json_last_error() !== JSON_ERROR_NONE || !is_array($decoded)) {
    fail(400, 'bad_json', 'Request body must be a JSON object');
}

if (!function_exists('curl_init')) {
    fail(500, 'no_curl', 'The PHP curl extension is required for the ML service');
}

$ch = curl_init($mlBaseUrl . '/' . ML_ACTIONS[$action]);
curl_setopt_array($ch, [
    CURLOPT_POST => true,
    CURLOPT_POSTFIELDS => json_encode($decoded === [] ? new stdClass() : $decoded),
    CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 5,
    CURLOPT_TIMEOUT => 60,
]);
$body = curl_exec($ch);
$status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
$errno = curl_errno($ch);
$err = curl_error($ch);
curl_close($ch);

if ($body === false || $status === 0) {
    fail(
        503,
        'ml_unavailable',
        "ML request failed to {$mlBaseUrl} (curl {$errno}: {$err}). Start locally with: python -m uvicorn api_server:app --host 127.0.0.1 --port 8001"
    );
}

$out = json_decode((string)$body, true);
if (!is_array($out)) {
    fail(502, 'ml_bad_response', 'The ML service sent an unreadable answer');
}
if ($status >= 400) {
    $msg = isset($out['error']) && is_string($out['error']) ? $out['error'] : 'The ML service rejected the request';
    fail($status === 422 ? 422 : 502, 'ml_error', $msg);
}
send_json(200, $out);