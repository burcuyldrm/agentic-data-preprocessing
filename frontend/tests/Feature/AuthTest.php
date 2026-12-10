<?php

namespace Tests\Feature;

use App\Services\ApiClient;
use App\Services\DevAutoLoginService;
use GuzzleHttp\Psr7\Response as GuzzleResponse;
use Illuminate\Http\Client\RequestException;
use Illuminate\Http\Client\Response as ClientResponse;
use Mockery;
use Mockery\MockInterface;
use Tests\TestCase;

/**
 * Authentication tests covering:
 *   - Login page renders
 *   - Successful login → dashboard redirect + session set
 *   - Failed login (wrong password → 401 → correct Turkish error)
 *   - Failed login (backend down)
 *   - Validation rules (email format, password length)
 *   - Registration → auto-login → dashboard redirect
 *   - Registration conflict (409 → correct Turkish error)
 *   - Logout → session cleared
 *   - DEV_AUTO_LOGIN: sets session and redirects
 *   - DEV_AUTO_LOGIN: disabled when flag is false
 *   - DEV_AUTO_LOGIN: unavailable outside local env (production safety)
 *   - RequireAuth: redirect to login when no session
 *   - RequireAuth: expired token → clears session, shows expiry message
 *   - RequireAuth: expired token + dev auto-login → re-logs in automatically
 *   - JWT expiry extraction from token payload
 */
class AuthTest extends TestCase
{
    // ---------------------------------------------------------------------------
    // Helpers
    // ---------------------------------------------------------------------------

    private function mockApiClient(callable $configure): void
    {
        $this->instance(ApiClient::class, Mockery::mock(ApiClient::class, $configure));
    }

    private function mockDevAutoLogin(callable $configure): void
    {
        $this->instance(DevAutoLoginService::class, Mockery::mock(DevAutoLoginService::class, $configure));
    }

    /** Build a fake JWT whose exp is $seconds from now. */
    private function makeFakeToken(int $seconds = 1800): string
    {
        $header  = rtrim(strtr(base64_encode(json_encode(['alg' => 'HS256', 'typ' => 'JWT'])), '+/', '-_'), '=');
        $payload = rtrim(strtr(base64_encode(json_encode([
            'sub'     => 'test@test.com',
            'user_id' => 1,
            'exp'     => now()->addSeconds($seconds)->timestamp,
        ])), '+/', '-_'), '=');

        return "$header.$payload.fakesig";
    }

    /**
     * Build a real RequestException with the given HTTP status.
     * Uses GuzzleHttp\Psr7\Response so ClientResponse->status() works correctly.
     */
    private function makeHttpException(int $status): RequestException
    {
        $response = new ClientResponse(new GuzzleResponse($status));

        return new RequestException($response);
    }

    // ---------------------------------------------------------------------------
    // Login page
    // ---------------------------------------------------------------------------

    public function test_login_page_loads(): void
    {
        $this->mockDevAutoLogin(function (MockInterface $m) {
            $m->expects('attempt')->once()->andReturn(false);
            $m->allows('isAvailable')->andReturn(false);
        });

        $this->get('/login')
            ->assertStatus(200)
            ->assertSee('Giriş Yap');
    }

    // ---------------------------------------------------------------------------
    // Successful login
    // ---------------------------------------------------------------------------

    public function test_successful_login_redirects_to_dashboard(): void
    {
        $token = $this->makeFakeToken();

        $this->mockApiClient(fn (MockInterface $m) => $m
            ->expects('login')
            ->with('user@test.com', 'Password1!')
            ->andReturn(['access_token' => $token]));

        $this->post('/login', ['email' => 'user@test.com', 'password' => 'Password1!'])
            ->assertRedirect('/dashboard');

        $this->assertTrue(session()->has('api_token'));
        $this->assertSame($token, session('api_token'));
        $this->assertSame('user@test.com', session('user_email'));
        $this->assertNotNull(session('api_token_expires_at'));
    }

    // ---------------------------------------------------------------------------
    // Failed login — 401 → correct Turkish message
    // ---------------------------------------------------------------------------

    public function test_wrong_password_returns_turkish_error(): void
    {
        $this->mockApiClient(fn (MockInterface $m) => $m
            ->expects('login')
            ->andThrow($this->makeHttpException(401)));

        $this->post('/login', ['email' => 'user@test.com', 'password' => 'WrongPass1!'])
            ->assertRedirect()
            ->assertSessionHas('error', 'E-posta veya parola hatalı.');
    }

    // ---------------------------------------------------------------------------
    // Failed login — backend down (non-HTTP exception)
    // ---------------------------------------------------------------------------

    public function test_backend_unavailable_returns_helpful_error(): void
    {
        $this->mockApiClient(fn (MockInterface $m) => $m
            ->expects('login')
            ->andThrow(new \RuntimeException('Connection refused')));

        $this->post('/login', ['email' => 'user@test.com', 'password' => 'Password1!'])
            ->assertRedirect()
            ->assertSessionHas('error');

        $this->assertStringContainsString('Backend', session('error'));
    }

    // ---------------------------------------------------------------------------
    // Validation rules
    // ---------------------------------------------------------------------------

    public function test_login_requires_valid_email_format(): void
    {
        $this->post('/login', ['email' => 'not-an-email', 'password' => 'Password1!'])
            ->assertSessionHasErrors('email');
    }

    public function test_login_requires_minimum_password_length(): void
    {
        $this->post('/login', ['email' => 'user@test.com', 'password' => 'short'])
            ->assertSessionHasErrors('password');
    }

    // ---------------------------------------------------------------------------
    // Registration
    // ---------------------------------------------------------------------------

    public function test_registration_then_auto_login_redirects_to_dashboard(): void
    {
        $token = $this->makeFakeToken();

        $this->mockApiClient(function (MockInterface $m) use ($token) {
            $m->expects('register')
                ->with('new@test.com', 'NewPass1!')
                ->andReturn(['message' => 'ok', 'user_id' => 5]);

            $m->expects('login')
                ->with('new@test.com', 'NewPass1!')
                ->andReturn(['access_token' => $token]);
        });

        $this->post('/register', [
            'email'                 => 'new@test.com',
            'password'              => 'NewPass1!',
            'password_confirmation' => 'NewPass1!',
        ])->assertRedirect('/dashboard');

        $this->assertSame($token, session('api_token'));
    }

    public function test_registration_conflict_returns_turkish_error(): void
    {
        $this->mockApiClient(fn (MockInterface $m) => $m
            ->expects('register')
            ->andThrow($this->makeHttpException(409)));

        $this->post('/register', [
            'email'                 => 'existing@test.com',
            'password'              => 'Password1!',
            'password_confirmation' => 'Password1!',
        ])->assertRedirect()
          ->assertSessionHas('error', 'Bu e-posta adresi zaten kayıtlı.');
    }

    // ---------------------------------------------------------------------------
    // Logout
    // ---------------------------------------------------------------------------

    public function test_logout_clears_all_session_keys(): void
    {
        $this->withSession([
            'api_token'            => 'some.fake.token',
            'user_email'           => 'user@test.com',
            'api_token_expires_at' => now()->addMinutes(20)->timestamp,
            'dev_auto_login'       => false,
        ]);

        $this->post('/logout')->assertRedirect('/login');

        $this->assertFalse(session()->has('api_token'));
        $this->assertFalse(session()->has('user_email'));
        $this->assertFalse(session()->has('api_token_expires_at'));
    }

    // ---------------------------------------------------------------------------
    // DEV_AUTO_LOGIN — sets session and redirects on /login visit
    // ---------------------------------------------------------------------------

    public function test_dev_auto_login_sets_session_and_redirects(): void
    {
        $token = $this->makeFakeToken();

        $this->mockDevAutoLogin(function (MockInterface $m) use ($token) {
            $m->expects('attempt')->once()->andReturnUsing(function () use ($token) {
                session([
                    'api_token'            => $token,
                    'user_email'           => 'dev@local.test',
                    'api_token_expires_at' => now()->addMinutes(29)->timestamp,
                    'dev_auto_login'       => true,
                ]);

                return true;
            });
            $m->allows('isAvailable')->andReturn(true);
        });

        $this->get('/login')->assertRedirect('/dashboard');
        $this->assertSame($token, session('api_token'));
        $this->assertTrue(session('dev_auto_login'));
    }

    // ---------------------------------------------------------------------------
    // DEV_AUTO_LOGIN — disabled when DEV_AUTO_LOGIN=false
    // ---------------------------------------------------------------------------

    public function test_dev_auto_login_does_not_trigger_when_disabled(): void
    {
        $this->mockDevAutoLogin(function (MockInterface $m) {
            $m->expects('attempt')->once()->andReturn(false);
            $m->allows('isAvailable')->andReturn(false);
        });

        $this->get('/login')
            ->assertStatus(200)
            ->assertSee('Giriş Yap');

        $this->assertFalse(session()->has('api_token'));
    }

    // ---------------------------------------------------------------------------
    // DEV_AUTO_LOGIN — production safety (service checks APP_ENV=local)
    // ---------------------------------------------------------------------------

    public function test_dev_auto_login_service_unavailable_outside_local_env(): void
    {
        // Tests run with APP_ENV=testing, which is NOT 'local'.
        // The service must therefore refuse — regardless of the config flag.
        $svc = new DevAutoLoginService($this->app->make(ApiClient::class));
        $this->assertFalse($svc->isAvailable());
        $this->assertFalse($svc->attempt());
    }

    // ---------------------------------------------------------------------------
    // RequireAuth — no session → redirect to login
    // ---------------------------------------------------------------------------

    public function test_protected_route_redirects_when_no_session(): void
    {
        $this->mockDevAutoLogin(fn (MockInterface $m) => $m
            ->expects('attempt')->once()->andReturn(false));

        $this->get('/dashboard')->assertRedirect('/login');
    }

    // ---------------------------------------------------------------------------
    // RequireAuth — expired token → clear session, show expiry message
    // ---------------------------------------------------------------------------

    public function test_expired_token_clears_session_and_shows_expiry_message(): void
    {
        $this->mockDevAutoLogin(fn (MockInterface $m) => $m
            ->expects('attempt')->once()->andReturn(false));

        $this->withSession([
            'api_token'            => 'old.fake.token',
            'user_email'           => 'user@test.com',
            'api_token_expires_at' => now()->subMinutes(5)->timestamp,
        ]);

        $this->get('/dashboard')->assertRedirect('/login');
        $this->assertFalse(session()->has('api_token'));
        $this->assertStringContainsString('doldu', session('error', ''));
    }

    // ---------------------------------------------------------------------------
    // RequireAuth — expired token + dev auto-login → automatic re-login
    // ---------------------------------------------------------------------------

    public function test_expired_token_triggers_dev_auto_re_login(): void
    {
        $newToken = $this->makeFakeToken();

        $this->mockDevAutoLogin(fn (MockInterface $m) => $m
            ->expects('attempt')->once()->andReturnUsing(function () use ($newToken) {
                session([
                    'api_token'            => $newToken,
                    'user_email'           => 'dev@local.test',
                    'api_token_expires_at' => now()->addMinutes(29)->timestamp,
                    'dev_auto_login'       => true,
                ]);

                return true;
            }));

        $this->withSession([
            'api_token'            => 'old.fake.token',
            'user_email'           => 'dev@local.test',
            'api_token_expires_at' => now()->subMinutes(5)->timestamp,
        ]);

        // Should redirect back to same URL (not to /login) for seamless re-auth
        $this->get('/dashboard')->assertRedirect('/dashboard');
        $this->assertSame($newToken, session('api_token'));
    }

    // ---------------------------------------------------------------------------
    // JWT expiry extraction
    // ---------------------------------------------------------------------------

    public function test_extract_expiry_reads_jwt_exp_claim(): void
    {
        $expected = now()->addMinutes(30)->timestamp;
        $header   = rtrim(strtr(base64_encode(json_encode(['alg' => 'HS256'])), '+/', '-_'), '=');
        $payload  = rtrim(strtr(base64_encode(json_encode(['exp' => $expected])), '+/', '-_'), '=');
        $token    = "$header.$payload.fakesig";

        $this->assertSame($expected, DevAutoLoginService::extractExpiry($token));
    }

    public function test_extract_expiry_falls_back_on_malformed_token(): void
    {
        $result = DevAutoLoginService::extractExpiry('not.a.valid.jwt');
        $this->assertGreaterThan(now()->timestamp, $result);
    }
}
