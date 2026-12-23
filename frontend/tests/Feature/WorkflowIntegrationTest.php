<?php

namespace Tests\Feature;

use App\Services\DevAutoLoginService;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Request as ClientRequest;
use Illuminate\Support\Facades\Http;
use Mockery;
use Tests\TestCase;

/**
 * Laravel ↔ FastAPI workflow integration (backend faked with Http::fake; no network, no LLM).
 */
class WorkflowIntegrationTest extends TestCase
{
    private const TOKEN = 'header.payload.sig';

    protected function setUp(): void
    {
        parent::setUp();
        config(['services.api.base_url' => 'http://backend.test']);
        $this->instance(DevAutoLoginService::class, Mockery::mock(DevAutoLoginService::class, function ($mock) {
            $mock->shouldReceive('attempt')->andReturn(false);
        }));
    }

    private function authed(): self
    {
        return $this->withSession([
            'api_token' => self::TOKEN,
            'user_email' => 'demo@example.com',
            'api_token_expires_at' => now()->addHour()->timestamp,
        ]);
    }

    public function test_json_endpoints_return_401_json_without_session(): void
    {
        $this->getJson('/api/jobs/abc-123')
            ->assertStatus(401)
            ->assertJson(['auth_required' => true]);
    }

    public function test_start_job_forwards_to_backend_with_server_side_token(): void
    {
        Http::fake(['backend.test/analysis/jobs' => Http::response(['job_id' => 'job-1', 'status' => 'running', 'duplicate' => false], 202)]);

        $this->authed()->postJson('/api/jobs', [
            'query' => 'Kalp hastalığı riskini tahmin et',
            'experiment_mode' => 'D',
            'llm_mode' => 'deterministic',
            'constraints' => ['row_count_min' => '100', 'row_count_max' => ''],
        ])->assertStatus(202)->assertJson(['job_id' => 'job-1']);

        Http::assertSent(function (ClientRequest $request) {
            return $request->url() === 'http://backend.test/analysis/jobs'
                && $request->hasHeader('Authorization', 'Bearer '.self::TOKEN)
                && $request['query'] === 'Kalp hastalığı riskini tahmin et'
                && $request['constraints'] === ['row_count_min' => 100];
        });
    }

    public function test_start_job_requires_query_or_dataset(): void
    {
        Http::fake();

        $this->authed()->postJson('/api/jobs', ['experiment_mode' => 'D'])->assertStatus(422);
        $this->authed()->postJson('/api/jobs', ['dataset_id' => 3, 'experiment_mode' => 'Z'])->assertStatus(422);

        Http::assertNothingSent();
    }

    public function test_job_status_proxy_passes_events_and_hides_token(): void
    {
        Http::fake(['backend.test/analysis/status/*' => Http::response([
            'job_id' => 'job-1', 'status' => 'running', 'agents' => ['research' => 'running'],
            'events' => [['seq' => 1, 'agent' => 'research', 'event_type' => 'research_started', 'message' => 'x', 'payload' => null, 'timestamp' => '2026-12-17 10:00:00']],
        ])]);

        $response = $this->authed()->getJson('/api/jobs/job-1?after=0')->assertOk();
        $response->assertJsonPath('events.0.event_type', 'research_started');
        $this->assertStringNotContainsString(self::TOKEN, $response->getContent());

        Http::assertSent(fn (ClientRequest $request) => str_contains($request->url(), 'include_events=true'));
    }

    public function test_backend_errors_are_mapped_to_safe_messages(): void
    {
        Http::fake(['backend.test/analysis/status/*' => Http::response(['detail' => 'İş bulunamadı: job_id=x'], 404)]);
        $this->authed()->getJson('/api/jobs/x')->assertStatus(404)->assertJson(['error' => 'İş bulunamadı: job_id=x']);

        Http::fake(['backend.test/*' => fn () => throw new ConnectionException('down')]);
        $this->authed()->getJson('/api/jobs/x')->assertStatus(503)->assertJson(['backend_unreachable' => true]);
    }

    public function test_research_register_validates_source_id(): void
    {
        Http::fake();

        $this->authed()->postJson('/api/research/register', ['source' => 'openml', 'source_id' => '../../etc'])->assertStatus(422);
        $this->authed()->postJson('/api/research/register', ['source' => 'kaggle', 'source_id' => '53'])->assertStatus(422);

        Http::assertNothingSent();
    }

    public function test_dashboard_uses_real_aggregates(): void
    {
        Http::fake([
            'backend.test/analysis/runs/stats*' => Http::response(['total' => 7, 'completed' => 5, 'running' => 0, 'failed' => 2, 'datasets_analyzed' => 2, 'by_mode' => [], 'jobs' => ['running' => 1, 'completed' => 5, 'failed' => 2, 'total' => 8]]),
            'backend.test/analysis/runs*' => Http::response([]),
            'backend.test/analysis/jobs*' => Http::response([]),
            'backend.test/memory/experiences/stats' => Http::response(['total' => 11, 'successful' => 9, 'failed' => 2, 'hits' => 1, 'misses' => 3]),
            'backend.test/datasets*' => Http::response([]),
            'backend.test/system/status' => Http::response(['database' => ['status' => 'ok', 'journal_mode' => 'wal'], 'llm' => ['provider' => 'gemini', 'api_key_configured' => true, 'workflow_call_budget' => 15]]),
        ]);

        $this->authed()->get('/dashboard')
            ->assertOk()
            ->assertSee('7')
            ->assertSee('11')
            ->assertDontSee('Son 30 günde')
            ->assertDontSee('TÜBİTAK');
    }

    public function test_export_csv_contains_attempt_rows(): void
    {
        Http::fake(['backend.test/analysis/runs/5/export' => Http::response([
            'id' => 5,
            'attempts' => [['attempt_number' => 1, 'status' => 'success', 'decision_source' => 'llm', 'scaling_method' => 'standard', 'cv_primary_score' => 0.81, 'rationale' => 'test']],
        ])]);

        $response = $this->authed()->get('/api/runs/5/export?format=csv')->assertOk();
        $this->assertStringContainsString('text/csv', $response->headers->get('Content-Type'));
        $this->assertStringContainsString('0.81', $response->getContent());
    }

    public function test_workspace_and_system_pages_render(): void
    {
        Http::fake(['backend.test/system/status' => Http::response([], 503)]);

        $this->authed()->get('/analysis/job-1/workspace')->assertOk()->assertSee('Ajan Çalışma Alanı');
        $this->authed()->get('/system')->assertOk()->assertSee('Backend servisine ulaşılamadı');
    }
}
