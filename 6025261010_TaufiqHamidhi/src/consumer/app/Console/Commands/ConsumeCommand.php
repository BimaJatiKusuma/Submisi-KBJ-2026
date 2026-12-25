<?php

namespace App\Console\Commands;

use App\Kafka\PegawaiHandler;
use App\Kafka\RawDeserializer;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;
use Junges\Kafka\Facades\Kafka;

/**
 * Replaces the package's kafka:consume, whose consumer always runs with auto-commit on.
 */
class ConsumeCommand extends Command
{
    protected $signature = 'kafka:consume';

    protected $description = 'Consume pegawai.events into pegawai_replika (manual commit, ERROR_POLICY).';

    /** Set on SIGTERM/SIGINT/SIGQUIT; lets the retry loop give up without committing. */
    public static bool $stopping = false;

    public function handle(): int
    {
        // Registered before the package consumer, which chains to previously installed handlers.
        pcntl_async_signals(true);
        foreach ([SIGTERM, SIGINT, SIGQUIT] as $signal) {
            pcntl_signal($signal, function () {
                self::$stopping = true;
            });
        }

        $context = [
            'topic' => config('testbed.topic'),
            'group_id' => config('testbed.group_id'),
            'policy' => config('testbed.error_policy'),
            'serde' => config('testbed.serde'),
        ];
        Log::info('consumer_start', $context);

        Kafka::consumer([config('testbed.topic')], config('testbed.group_id'))
            ->withManualCommit()
            ->withOptions(config('testbed.kafka_options'))
            ->usingDeserializer(new RawDeserializer)
            ->withHandler(new PegawaiHandler)
            ->build()
            ->consume();

        Log::info('consumer_stop', $context);

        return self::SUCCESS;
    }
}
