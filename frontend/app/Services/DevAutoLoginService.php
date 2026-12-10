<?php

namespace App\Services;

use Illuminate\Support\Facades\Session;
use Throwable;

/**
 * Handles automatic login for local development.
 *
 * Safety constraints:
 *   - Requires APP_ENV=local (never runs in production)
 *   - Requires DEV_AUTO_LOGIN=true in .env
 *   - Uses a dedicated dev account (dev@local.test by default)
 *   - Fully respects FastAPI authorization — no backend bypass
 */
class DevAutoLoginService
{
    public function __construct(protected ApiClient $api) {}

    public function isAvailable(): bool
    {
        return config('services.dev_auto_login.enabled', false)
            && app()->environment('local');
    }

    /**
     * Attempt dev auto-login: register (ignore 409 conflict) then login.
     *
     * Sets session keys: api_token, user_email, api_token_expires_at,
     * dev_auto_login (flag for middleware to detect dev sessions).
     *
     * @return bool  True when session was successfully established.
     */
    public function attempt(): bool
    {
        if (! $this->isAvailable()) {
            return false;
        }

        $email    = config('services.dev_auto_login.email');
        $password = config('services.dev_auto_login.password');

        // Register — ignore 409 (account already exists on subsequent runs)
        try {
            $this->api->register($email, $password);
        } catch (Throwable $e) {
            $status = isset($e->response) ? $e->response->status() : 0;
            if ($status !== 409) {
                return false;
            }
        }

        // Login and store token + expiry in session
        try {
            $data    = $this->api->login($email, $password);
            $token   = $data['access_token'] ?? null;

            if (! $token) {
                return false;
            }

            Session::put('api_token', $token);
            Session::put('user_email', $email);
            Session::put('api_token_expires_at', self::extractExpiry($token));
            Session::put('dev_auto_login', true);

            return true;
        } catch (Throwable) {
            return false;
        }
    }

    public function isDevSession(): bool
    {
        return (bool) Session::get('dev_auto_login', false);
    }

    /**
     * Decode the JWT exp claim without verifying the signature.
     * Returns a Unix timestamp, or now+25min as fallback.
     */
    public static function extractExpiry(string $token): int
    {
        $parts = explode('.', $token);

        if (count($parts) === 3) {
            $payload = base64_decode(strtr($parts[1], '-_', '+/'));
            $data    = json_decode($payload, true);

            if (isset($data['exp']) && is_int($data['exp'])) {
                return $data['exp'];
            }
        }

        // Fallback: assume 25 min from now (5 min buffer before 30 min default)
        return now()->addMinutes(25)->timestamp;
    }
}
