<?php

// Tells the page whether the signed-in person is the admin or a normal user.
//   GET api/role.php  ->  {"role":"admin"} or {"role":"user"}
// The page uses this only to hide buttons. The real check is on the server
// (ml.php refuses add_contractor / remove_contractor unless the role is admin).

require __DIR__ . '/_lib.php';

$config = load_config();
require_auth($config);
send_json(200, ['role' => auth_role($config)]);
