<?php

namespace App\Http\Middleware;

use App\Services\DevAutoLoginService;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class RequireAuth
{
    public function handle(Request $request, Closure $next): Response
    {
        $token   = session('api_token');
        $expires = session('api_token_expires_at');

        // No token at all
        if (! $token) {
            return $this->handleUnauthenticated($request);
        }

        // Token has expired (we stored the exp claim on login)
        if ($expires && now()->timestamp >= (int) $expires) {
            session()->forget(['api_token', 'user_email', 'api_token_expires_at', 'dev_auto_login']);

            return $this->handleUnauthenticated($request, expired: true);
        }

        return $next($request);
    }

    private function handleUnauthenticated(Request $request, bool $expired = false): Response
    {
        /** @var DevAutoLoginService $devAuth */
        $devAuth = app(DevAutoLoginService::class);

        if ($devAuth->attempt()) {
            // Re-dispatch to the same URL with the new session in place
            return redirect($request->fullUrl());
        }

        $message = $expired
            ? 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.'
            : 'Lütfen önce giriş yapın.';

        return redirect()->route('login')->with('error', $message);
    }
}
