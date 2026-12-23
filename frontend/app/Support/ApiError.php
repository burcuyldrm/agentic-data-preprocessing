<?php

namespace App\Support;

use Illuminate\Http\Client\RequestException;
use Throwable;

/**
 * Turns failed FastAPI calls into safe, user-facing Turkish messages.
 */
class ApiError
{
    /**
     * HTTP status returned by the backend, or 0 when no response was received.
     */
    public static function status(Throwable $e): int
    {
        return $e instanceof RequestException ? $e->response->status() : 0;
    }

    /**
     * The backend's own `detail` text (validation errors are joined), if any.
     */
    public static function detail(Throwable $e): ?string
    {
        if (! $e instanceof RequestException) {
            return null;
        }

        $detail = $e->response->json('detail');
        if (is_array($detail)) {
            $detail = collect($detail)->map(fn ($d) => is_array($d) ? ($d['msg'] ?? '') : (string) $d)->filter()->implode('; ');
        }

        return is_string($detail) && $detail !== '' ? $detail : null;
    }

    /**
     * Seconds from a numeric Retry-After header.
     */
    public static function retryAfter(Throwable $e): ?int
    {
        $value = $e instanceof RequestException ? $e->response->header('Retry-After') : '';

        return ctype_digit($value) ? (int) $value : null;
    }

    public static function rateLimitMessage(Throwable $e): string
    {
        return self::waitMessage(self::retryAfter($e));
    }

    public static function waitMessage(?int $seconds): string
    {
        return 'Çok fazla istek gönderildi. '.($seconds
            ? "Lütfen {$seconds} saniye sonra tekrar deneyin."
            : 'Lütfen biraz bekleyip tekrar deneyin.');
    }

    /**
     * Message for a page banner: distinguishes unreachable, rate-limited and failed calls.
     */
    public static function message(Throwable $e, string $fallback): string
    {
        return match ($status = self::status($e)) {
            0 => 'Backend servisine ulaşılamadı. FastAPI sunucusunun çalıştığını kontrol edin.',
            429 => self::rateLimitMessage($e),
            default => "{$fallback} (HTTP {$status})",
        };
    }
}
