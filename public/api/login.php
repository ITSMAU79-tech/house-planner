<?php

require __DIR__ . '/_lib.php';

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'POST') {
    header('Allow: POST');
    fail(405, 'method_not_allowed', tr('POST only', 'только POST'));
}
if (trim((string)($_SERVER['HTTP_X_REQUESTED_WITH'] ?? '')) === '') {
    fail(403, 'csrf', tr('X-Requested-With header required', 'нужен заголовок X-Requested-With'));
}

$config = load_config();
if (is_demo()) {
    send_json(200, ['ok' => true, 'demo' => true]);
}
$token = (string)($config['hauth'] ?? '');
$hash = (string)($config['password_hash'] ?? '');
// The user account shares the admin password; only the username differs. (Optional: set 'user_password_hash' in config.php to give it its own password.)
$userHash = (string)($config['user_password_hash'] ?? $hash);
$userName = (string)($config['user_username'] ?? 'user');
// Username comes from config key "username"; falls back to "admin" if not set.
$expectedUser = (string)($config['username'] ?? 'admin');
$body = json_decode((string)file_get_contents('php://input', false, null, 0, 4096), true);
$password = is_array($body) && is_string($body['password'] ?? null) ? $body['password'] : '';
$username = is_array($body) && is_string($body['username'] ?? null) ? trim($body['username']) : '';

// Always run both checks so the response time does not reveal which one failed.
$passOk = $hash !== '' && $password !== '' && password_verify($password, $hash);
$userOk = $username !== '' && hash_equals(strtolower($expectedUser), strtolower($username));

// Second account with the restricted "user" role (cannot add or remove contractors).
$userPassOk = $userHash !== '' && $password !== '' && password_verify($password, $userHash);
$userUserOk = $username !== '' && hash_equals(strtolower($userName), strtolower($username));

$role = null;
if ($token !== '' && $passOk && $userOk) {
    $role = 'admin';
} elseif ($token !== '' && $userPassOk && $userUserOk) {
    $role = 'user';
}

if ($role === null) {
    sleep(1);
    fail(401, 'wrong_password', tr('wrong username or password', 'неверный логин или пароль'));
}

header(auth_cookie($role === 'admin' ? $token : user_token($config), 31536000), true);
send_json(200, ['ok' => true, 'role' => $role]);
