<?php

require_once __DIR__ . '/_lib.php';

const OSM_ENDPOINTS = [
    'https://overpass-api.de/api/interpreter',
    'https://overpass.kumi.systems/api/interpreter',
    'https://overpass.private.coffee/api/interpreter',
    'https://overpass.openstreetmap.fr/api/interpreter',
];
const OSM_MAX_QUERY = 4000;

$config = load_config();
require_auth($config);

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'POST') {
    header('Allow: POST');
    fail(405, 'method_not_allowed', 'Use POST');
}

$type = strtolower((string)($_SERVER['CONTENT_TYPE'] ?? ''));
if (strpos($type, 'application/json') !== 0) {
    fail(415, 'bad_content_type', 'Send the body as application/json');
}

$raw = (string)file_get_contents('php://input', false, null, 0, 16384);
$body = json_decode($raw, true);
$query = is_array($body) ? ($body['query'] ?? null) : null;
if (!is_string($query) || $query === '' || strlen($query) > OSM_MAX_QUERY || strpos($query, '[out:json]') !== 0) {
    fail(400, 'bad_query', 'The map query is not valid');
}

if (!function_exists('curl_init')) {
    fail(500, 'no_curl', 'The PHP curl extension is required for the map check');
}

$errors = [];
foreach (OSM_ENDPOINTS as $url) {
    $host = (string)parse_url($url, PHP_URL_HOST);
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => 'data=' . rawurlencode($query),
        CURLOPT_HTTPHEADER => ['Content-Type: application/x-www-form-urlencoded', 'Accept: application/json'],
        CURLOPT_USERAGENT => 'HousePlannerStudentProject/1.0 (local land check)',
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT => 30,
    ]);
    $out = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlError = curl_error($ch);
    curl_close($ch);

    if ($out === false) {
        $errors[] = $host . ': ' . ($curlError !== '' ? $curlError : 'no answer');
        continue;
    }
    $json = json_decode((string)$out, true);
    if ($status === 200 && is_array($json) && isset($json['elements'])) {
        send_raw_json(200, (string)$out);
    }
    $plain = trim((string)preg_replace('/\s+/', ' ', strip_tags((string)$out)));
    $pos = stripos($plain, 'error');
    $errors[] = $host . ' (status ' . $status . '): ' . substr($pos === false ? $plain : substr($plain, $pos), 0, 160);
}

fail(502, 'osm_unavailable', 'All map data servers failed. ' . implode(' | ', $errors));
