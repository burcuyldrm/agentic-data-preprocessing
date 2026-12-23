<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Services\DevAutoLoginService;
use App\Support\ApiError;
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
            'email' => ['required', 'email'],
            'password' => ['required', 'min:8'],
        ]);

        try {
            $data = $this->api->login($request->email, $request->password);
            $this->storeSession($data['access_token'], $request->email);

            return redirect()->route('dashboard');
        } catch (\Throwable $e) {
            $message = match (ApiError::status($e)) {
                401 => 'E-posta veya parola hatalı.',
                422 => 'Geçersiz giriş bilgileri.',
                default => ApiError::message($e, 'Giriş yapılamadı.'),
            };

            return back()->withInput($request->only('email'))->with('error', $message);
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
            'email' => ['required', 'email'],
            'password' => ['required', 'string', 'min:8', 'confirmed', $this->maxPasswordBytes(...)],
        ]);

        try {
            $this->api->register($request->email, $request->password);
            // Auto-login after successful registration
            $data = $this->api->login($request->email, $request->password);
            $this->storeSession($data['access_token'], $request->email);

            return redirect()->route('dashboard')->with('success', 'Hesabınız oluşturuldu. Hoş geldiniz!');
        } catch (\Throwable $e) {
            $message = match (ApiError::status($e)) {
                409 => 'Bu e-posta adresi zaten kayıtlı.',
                422 => 'Kayıt bilgileri kabul edilmedi. '.(ApiError::detail($e) ?? 'E-posta ve parolayı kontrol edin.'),
                default => ApiError::message($e, 'Kayıt tamamlanamadı.'),
            };

            return back()->withInput($request->only('email'))->with('error', $message);
        }
    }

    public function logout(Request $request): RedirectResponse
    {
        ApiClient::forgetSession();
        $request->session()->regenerate();

        return redirect()->route('login')->with('success', 'Başarıyla çıkış yaptınız.');
    }

    /**
     * bcrypt accepts at most 72 bytes; Turkish letters take two, so Laravel's max (characters) is not enough.
     */
    private function maxPasswordBytes(string $attribute, mixed $value, \Closure $fail): void
    {
        if (is_string($value) && strlen($value) > 72) {
            $fail('Parola en fazla 72 bayt olabilir (ç, ğ, ı, ö, ş, ü gibi harfler 2 bayt sayılır).');
        }
    }

    /**
     * Store the JWT and its expiry in a fresh session (prevents session fixation).
     */
    private function storeSession(string $token, string $email): void
    {
        session()->regenerate();
        session([
            'api_token' => $token,
            'user_email' => $email,
            'api_token_expires_at' => DevAutoLoginService::extractExpiry($token),
        ]);
    }
}
