<?php

namespace App\Providers;

use App\Support\ApiError;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;
use Symfony\Component\HttpFoundation\Response;

class AppServiceProvider extends ServiceProvider
{
    /** Requests per minute for each signed-in user; every endpoint has its own counter. */
    private const USER_LIMITS = [
        'jobs-start' => 20,
        'research-search' => 10,
        'research-register' => 10,
        'dataset-upload' => 10,
    ];

    /**
     * Register any application services.
     */
    public function register(): void
    {
        //
    }

    /**
     * Bootstrap any application services.
     */
    public function boot(): void
    {
        foreach (self::USER_LIMITS as $name => $perMinute) {
            RateLimiter::for($name, fn (Request $request) => $this->limit(
                $perMinute,
                // The app has no Laravel user: the session's e-mail identifies the FastAPI account.
                session('user_email') ? 'user:'.mb_strtolower(session('user_email')) : 'ip:'.$request->ip(),
            ));
        }

        // The tight limit is per account and address; the per-address one is wide enough
        // for a classroom or office behind a single public IP.
        foreach (['login', 'register'] as $name) {
            RateLimiter::for($name, function (Request $request) {
                $email = is_string($request->input('email')) ? mb_strtolower(trim($request->input('email'))) : '';

                return [
                    $this->limit(60, 'ip:'.$request->ip()),
                    $this->limit(10, 'email:'.$email.'|'.$request->ip()),
                ];
            });
        }
    }

    private function limit(int $perMinute, string $key): Limit
    {
        return Limit::perMinute($perMinute)->by($key)->response(function (Request $request, array $headers): Response {
            $seconds = isset($headers['Retry-After']) ? (int) $headers['Retry-After'] : null;
            $message = ApiError::waitMessage($seconds);

            return $request->expectsJson()
                ? response()->json(['error' => $message, 'retry_after' => $seconds], 429, $headers)
                : back()->withInput($request->only('email'))->with('error', $message);
        });
    }
}
