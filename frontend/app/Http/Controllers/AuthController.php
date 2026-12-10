<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Services\DevAutoLoginService;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

class AuthController extends Controller
{
    public function __construct(
        protected ApiClient $api,
        protected DevAutoLoginService $devAuth,
    ) {}

    public function showLogin(): View|RedirectResponse
    {
        if (session()->has('api_token')) {
            return redirect()->route('dashboard');
        }

        // Dev auto-login: skip the form entirely in local env when enabled
        if ($this->devAuth->attempt()) {
            return redirect()->route('dashboard');
        }

        return view('auth.login', [
            'devAutoLoginAvailable' => $this->devAuth->isAvailable(),
        ]);
    }

    public function login(Request $request): RedirectResponse
    {
        $request->validate([
            'email'    => ['required', 'email'],
            'password' => ['required', 'min:8'],
        ]);

        try {
            $data = $this->api->login($request->email, $request->password);
            $this->storeSession($data['access_token'], $request->email);

            return redirect()->route('dashboard');
        } catch (\Throwable $e) {
            $status  = isset($e->response) ? $e->response->status() : 0;
            $message = match ($status) {
                401     => 'E-posta veya parola hatalı.',
                422     => 'Geçersiz giriş bilgileri.',
                default => 'Giriş yapılamadı. Backend çalışıyor mu? (http://localhost:8000)',
            };

            return back()->withInput()->with('error', $message);
        }
    }

    public function showRegister(): View|RedirectResponse
    {
        if (session()->has('api_token')) {
            return redirect()->route('dashboard');
        }

        return view('auth.register');
    }

    public function register(Request $request): RedirectResponse
    {
        $request->validate([
            'email'    => ['required', 'email'],
            'password' => ['required', 'min:8', 'confirmed'],
        ]);

        try {
            $this->api->register($request->email, $request->password);
            // Auto-login after successful registration
            $data = $this->api->login($request->email, $request->password);
            $this->storeSession($data['access_token'], $request->email);

            return redirect()->route('dashboard')->with('success', 'Hesabınız oluşturuldu. Hoş geldiniz!');
        } catch (\Throwable $e) {
            $status  = isset($e->response) ? $e->response->status() : 0;
            $message = match ($status) {
                409     => 'Bu e-posta adresi zaten kayıtlı.',
                422     => 'Parola en az 8 karakter olmalıdır.',
                default => 'Kayıt başarısız. Lütfen tekrar deneyin.',
            };

            return back()->withInput()->with('error', $message);
        }
    }

    public function logout(Request $request): RedirectResponse
    {
        session()->forget(['api_token', 'user_email', 'api_token_expires_at', 'dev_auto_login']);

        return redirect()->route('login')->with('success', 'Başarıyla çıkış yaptınız.');
    }

    /**
     * Store the JWT and its expiry in the session.
     */
    private function storeSession(string $token, string $email): void
    {
        session([
            'api_token'            => $token,
            'user_email'           => $email,
            'api_token_expires_at' => DevAutoLoginService::extractExpiry($token),
        ]);
    }
}
