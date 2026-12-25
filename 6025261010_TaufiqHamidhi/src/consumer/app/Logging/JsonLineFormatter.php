<?php

namespace App\Logging;

use Monolog\Formatter\NormalizerFormatter;
use Monolog\LogRecord;

/**
 * One JSON object per line: ts (epoch ms), level, event, event_id, pod, then context.
 * The log message is used as the event name, e.g. Log::info('produced', [...]).
 */
class JsonLineFormatter extends NormalizerFormatter
{
    public function format(LogRecord $record): string
    {
        $context = $this->normalize($record->context);
        $line = [
            'ts' => (int) floor((float) $record->datetime->format('U.u') * 1000),
            'level' => strtolower($record->level->getName()),
            'event' => $record->message,
            'event_id' => $context['event_id'] ?? null,
            'pod' => config('testbed.pod'),
        ];
        unset($context['event_id']);

        return json_encode($line + $context, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE)."\n";
    }
}
