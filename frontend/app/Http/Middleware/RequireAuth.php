<?php

namespace App\Http\Middleware;

use App\Services\ApiClient;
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
            ApiClient::forgetSession();
            $expired = true;
            $token = null;
        }

        if ($token) {
            return $this->proceed($request, $next);
        }

        /** @var DevAutoLoginService $devAuth */
        $devAuth = app(DevAutoLoginService::class);

        if ($devAuth->attempt()) {
            // JSON (polling) requests continue with the new session in place;
            // page requests are re-dispatched to the same URL.
            return $request->expectsJson() ? $this->proceed($request, $next) : redirect($request->fullUrl());
        }

        return $this->unauthenticated($request, $expired);
    }

    /**
     * Run the request; if the backend refused the token meanwhile, ask for a new login
     * instead of showing a page built from failed calls.
     */
    private function proceed(Request $request, Closure $next): Response
    {
        $response = $next($request);

        return $request->attributes->get(ApiClient::AUTH_REJECTED)
            ? $this->unauthenticated($request, true)
            : $response;
    }

    private function unauthenticated(Request $request, bool $expired): Response
    {
        $message = $expired
            ? 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.'
            : 'Lütfen önce giriş yapın.';

        if ($request->expectsJson()) {
            // The browser script follows login_url; the login page then shows the reason.
            session()->flash('error', $message);

            return response()->json([
                'error' => $expired ? 'Oturumunuzun süresi doldu.' : 'Oturum bulunamadı.',
                'auth_required' => true,
                'login_url' => route('login'),
            ], 401);
        }

        return redirect()->route('login')->with('error', $message);
    }
}
