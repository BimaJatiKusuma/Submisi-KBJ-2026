<?php

// Diagnostic only (step 3 latency): time each stage of a request inside a producer pod.
// Run: kubectl exec <pod> -- php docker/probe.php

$t0 = microtime(true);
$lap = function (string $name) use (&$t0) {
    $now = microtime(true);
    printf("%-28s %7.1f ms\n", $name, ($now - $t0) * 1000);
    $t0 = $now;
};

$base = getenv('APP_BASE') ?: '/app';
require $base.'/vendor/autoload.php';
$app = require $base.'/bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();
$lap('laravel bootstrap');

$host = config('database.connections.pgsql.host');
gethostbyname($host);
$lap("dns $host (v4)");

Illuminate\Support\Facades\DB::select('select 1');
$lap('pg connect + select 1');

Illuminate\Support\Facades\DB::select('select 1');
$lap('pg select 1 (warm)');

foreach (['default' => [], 'v4' => ['broker.address.family' => 'v4']] as $label => $opts) {
    Junges\Kafka\Facades\Kafka::publish()
        ->onTopic('probe.latency')
        ->withConfigOptions(['acks' => '1'] + $opts)
        ->withKafkaKey('probe')
        ->withBody(['probe' => true])
        ->send();
    $lap("laravel-kafka send ($label)");
}
