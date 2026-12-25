<?php

namespace App\Kafka;

use Junges\Kafka\Contracts\ConsumerMessage;
use Junges\Kafka\Contracts\MessageDeserializer;

/**
 * Leaves the body untouched so decoding happens inside the handler, where the error policy
 * applies. A library-level decode failure would bypass skip/retry.
 */
class RawDeserializer implements MessageDeserializer
{
    public function deserialize(ConsumerMessage $message): ConsumerMessage
    {
        return $message;
    }
}
