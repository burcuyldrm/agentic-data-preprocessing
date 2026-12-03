<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

class AuthController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function showLogin(): View|RedirectResponse
    {
        if (session()->has('api_token')) {
            return redirect()->route('dashboard');
        }

        return view('auth.login');
    }

    public function login(Request $request): RedirectResponse
    {
        $request->validate([
            'email' => ['required', 'email'],
            'password' => ['required', 'min:8'],
        ]);

        try {
            $data = $this->api->login($request->email, $request->password);
            session([
                'api_token' => $data['access_token'],
                'user_email' => $request->email,
            ]);

            return redirect()->route('dashboard');
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $message = match ($status) {
                401 => 'E-posta veya parola hatalı.',
                422 => 'Geçersiz giriş bilgileri.',
                default => 'Giriş yapılamadı. Backend çalışıyor mu?',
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
            'email' => ['required', 'email'],
            'password' => ['required', 'min:8', 'confirmed'],
        ]);

        try {
            $this->api->register($request->email, $request->password);
            // Auto-login after registration
            $data = $this->api->login($request->email, $request->password);
            session([
                'api_token' => $data['access_token'],
                'user_email' => $request->email,
            ]);

            return redirect()->route('dashboard')->with('success', 'Hesabınız oluşturuldu. Hoş geldiniz!');
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $message = match ($status) {
                409 => 'Bu e-posta adresi zaten kayıtlı.',
                422 => 'Parola en az 8 karakter olmalıdır.',
                default => 'Kayıt başarısız. Lütfen tekrar deneyin.',
            };

            return back()->withInput()->with('error', $message);
        }
    }

    public function logout(Request $request): RedirectResponse
    {
        session()->forget(['api_token', 'user_email']);

        return redirect()->route('login')->with('success', 'Başarıyla çıkış yaptınız.');
    }
}
