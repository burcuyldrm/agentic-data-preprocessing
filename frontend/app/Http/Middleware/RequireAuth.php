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
        $token = session('api_token');
        $expires = session('api_token_expires_at');

        $expired = false;
        if ($token && $expires && now()->timestamp >= (int) $expires) {
            session()->forget(['api_token', 'user_email', 'api_token_expires_at', 'dev_auto_login']);
            $expired = true;
            $token = null;
        }

        if ($token) {
            return $next($request);
        }

        /** @var DevAutoLoginService $devAuth */
        $devAuth = app(DevAutoLoginService::class);

        if ($devAuth->attempt()) {
            // JSON (polling) requests continue with the new session in place;
            // page requests are re-dispatched to the same URL.
            return $request->expectsJson() ? $next($request) : redirect($request->fullUrl());
        }

        if ($request->expectsJson()) {
            return response()->json([
                'error' => $expired ? 'Oturumunuzun süresi doldu.' : 'Oturum bulunamadı.',
                'auth_required' => true,
                'login_url' => route('login'),
            ], 401);
        }

        $message = $expired
            ? 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.'
            : 'Lütfen önce giriş yapın.';

        return redirect()->route('login')->with('error', $message);
    }
}
