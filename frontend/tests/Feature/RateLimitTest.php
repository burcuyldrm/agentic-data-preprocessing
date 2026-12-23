<?php

namespace Tests\Feature;

use App\Services\DevAutoLoginService;
use Illuminate\Support\Facades\Http;
use Mockery;
use Tests\TestCase;

/**
 * Browser-side throttles: separate counters per user and per endpoint (FastAPI faked).
 */
class RateLimitTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        config(['services.api.base_url' => 'http://backend.test']);
        $this->instance(DevAutoLoginService::class, Mockery::mock(DevAutoLoginService::class, function ($mock) {
            $mock->allows('attempt')->andReturn(false);
        }));
        Http::fake([
            'backend.test/auth/login' => Http::response(['detail' => 'hatalı'], 401),
            'backend.test/auth/register' => Http::response(['detail' => 'kayıtlı'], 409),
            'backend.test/*' => Http::response(['status' => 'success', 'candidates' => []]),
        ]);
    }

    private function as(string $email): self
    {
        return $this->withSession([
            'api_token' => 'header.payload.sig',
            'user_email' => $email,
            'api_token_expires_at' => now()->addHour()->timestamp,
        ]);
    }

    public function test_users_and_endpoints_do_not_share_a_counter(): void
    {
        $search = fn (string $email) => $this->as($email)->postJson('/api/research/search', ['query' => 'kalp hastalığı']);
        $register = fn (string $email) => $this->as($email)->postJson('/api/research/register', ['source' => 'openml', 'source_id' => '53']);

        for ($i = 0; $i < 10; $i++) {
            $search('ayse@example.com')->assertOk();
        }
        $blocked = $search('ayse@example.com')->assertStatus(429)->assertHeader('Retry-After');
        $this->assertStringContainsString('saniye sonra tekrar deneyin', $blocked->json('error'));
        $search('AYSE@example.com')->assertStatus(429);

        $register('ayse@example.com')->assertOk();
        $search('mehmet@example.com')->assertOk();
    }

    public function test_repeated_login_for_one_account_is_limited(): void
    {
        $login = fn (string $email) => $this->from('/login')->post('/login', ['email' => $email, 'password' => 'YanlisParola1']);

        for ($i = 0; $i < 10; $i++) {
            $login('a@example.com')->assertSessionHas('error', 'E-posta veya parola hatalı.');
        }
        $login('a@example.com')->assertRedirect('/login');
        $this->assertStringContainsString('Çok fazla istek gönderildi.', session('error'));
        Http::assertSentCount(10);

        $login('b@example.com')->assertSessionHas('error', 'E-posta veya parola hatalı.');
    }

    public function test_twenty_users_behind_one_address_can_sign_in_and_register(): void
    {
        for ($i = 0; $i < 20; $i++) {
            $this->post('/login', ['email' => "u{$i}@example.com", 'password' => 'YanlisParola1'])
                ->assertSessionHas('error', 'E-posta veya parola hatalı.');
            $this->post('/register', ['email' => "u{$i}@example.com", 'password' => 'Parola123!', 'password_confirmation' => 'Parola123!'])
                ->assertSessionHas('error', 'Bu e-posta adresi zaten kayıtlı.');
        }
    }

    public function test_one_address_cannot_try_unlimited_accounts(): void
    {
        for ($i = 0; $i < 60; $i++) {
            $this->post('/login', ['email' => "u{$i}@example.com", 'password' => 'YanlisParola1']);
        }
        $this->post('/login', ['email' => 'son@example.com', 'password' => 'YanlisParola1']);

        $this->assertStringContainsString('Çok fazla istek gönderildi.', session('error'));
        Http::assertSentCount(60);
    }
}
