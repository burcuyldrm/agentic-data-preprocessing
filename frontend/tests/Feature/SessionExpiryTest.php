<?php

namespace Tests\Feature;

use App\Services\DevAutoLoginService;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Http;
use Mockery;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

/**
 * Sign-in failures and backend-side token rejection (FastAPI faked with Http::fake).
 */
class SessionExpiryTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        config(['services.api.base_url' => 'http://backend.test']);
        $this->instance(DevAutoLoginService::class, Mockery::mock(DevAutoLoginService::class, function ($mock) {
            $mock->allows('attempt')->andReturn(false);
            $mock->allows('isAvailable')->andReturn(false);
        }));
    }

    private function authed(): self
    {
        return $this->withSession([
            'api_token' => 'header.payload.sig',
            'user_email' => 'demo@example.com',
            'api_token_expires_at' => now()->addHour()->timestamp,
        ]);
    }

    /** @return array<string,array{string,int}> */
    public static function protectedPages(): array
    {
        $cases = [];
        foreach (['/dashboard', '/analysis/new', '/analysis/history', '/analysis/workspace', '/analysis/5/report',
            '/datasets', '/datasets/3/profile', '/experiments', '/memory', '/system'] as $page) {
            foreach ([401, 403] as $status) {
                $cases["{$page} {$status}"] = [$page, $status];
            }
        }

        return $cases;
    }

    #[DataProvider('protectedPages')]
    public function test_page_redirects_to_login_when_backend_rejects_token(string $page, int $status): void
    {
        Http::fake(['backend.test/*' => Http::response(['detail' => 'Token süresi dolmuş.'], $status)]);

        $this->authed()->get($page)
            ->assertRedirect('/login')
            ->assertSessionHas('error', 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.')
            ->assertSessionMissing('api_token');
    }

    public function test_json_request_gets_login_url_when_backend_rejects_token(): void
    {
        Http::fake(['backend.test/*' => Http::response(['detail' => 'Not authenticated'], 401)]);

        $this->authed()->getJson('/api/jobs/job-1')
            ->assertStatus(401)
            ->assertJson(['auth_required' => true, 'login_url' => route('login')])
            ->assertSessionMissing('api_token');
    }

    public function test_pages_require_login_without_session(): void
    {
        Http::fake();

        foreach (['/analysis/5/report', '/analysis/job-1/workspace', '/analysis/history', '/datasets/3/profile'] as $page) {
            $this->get($page)->assertRedirect('/login');
        }
        $this->getJson('/api/runs/5/export')->assertStatus(401);

        Http::assertNothingSent();
    }

    public function test_wrong_password_is_not_treated_as_expired_session(): void
    {
        Http::fake(['backend.test/auth/login' => Http::response(['detail' => 'E-posta veya parola hatalı.'], 401)]);

        $this->from('/login')->post('/login', ['email' => 'a@b.com', 'password' => 'YanlisParola1'])
            ->assertRedirect('/login')
            ->assertSessionHas('error', 'E-posta veya parola hatalı.')
            ->assertSessionMissing('_old_input.password');
    }

    public function test_login_rate_limit_shows_wait_time(): void
    {
        Http::fake(['backend.test/auth/login' => Http::response(['detail' => 'Too many'], 429, ['Retry-After' => '42'])]);

        $this->post('/login', ['email' => 'a@b.com', 'password' => 'Parola123!'])
            ->assertSessionHas('error', 'Çok fazla istek gönderildi. Lütfen 42 saniye sonra tekrar deneyin.');
    }

    public function test_login_reports_unreachable_backend(): void
    {
        Http::fake(fn () => throw new ConnectionException('down'));

        $this->post('/login', ['email' => 'a@b.com', 'password' => 'Parola123!'])
            ->assertSessionHas('error', 'Backend servisine ulaşılamadı. FastAPI sunucusunun çalıştığını kontrol edin.');
    }

    public function test_form_validation_messages_are_turkish(): void
    {
        $this->post('/register', ['email' => 'gecersiz', 'password' => 'Parola123!', 'password_confirmation' => 'farkli'])
            ->assertSessionHasErrors([
                'email' => 'E-posta geçerli bir e-posta adresi olmalıdır.',
                'password' => 'Parola tekrarı eşleşmiyor.',
            ]);
    }

    public function test_password_limit_is_counted_in_bytes(): void
    {
        Http::fake(['backend.test/*' => Http::response(['detail' => 'kayıtlı'], 409)]);
        $register = fn (string $password) => $this->post('/register', ['email' => 'a@b.com', 'password' => $password, 'password_confirmation' => $password]);

        $register(str_repeat('ş', 37))->assertSessionHasErrors(['password' => 'Parola en fazla 72 bayt olabilir (ç, ğ, ı, ö, ş, ü gibi harfler 2 bayt sayılır).']);
        Http::assertNothingSent();
        $register(str_repeat('ş', 36))->assertSessionHasNoErrors();
        Http::assertSentCount(1);
    }
}
