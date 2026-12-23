<?php

namespace Tests\Feature;

use App\Services\DevAutoLoginService;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Request as ClientRequest;
use Illuminate\Http\UploadedFile;
use Illuminate\Support\Facades\Http;
use Mockery;
use Tests\TestCase;

/**
 * Dataset, job, report, history and comparison screens against a mocked FastAPI (Http::fake).
 */
class AnalysisScreensTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        config(['services.api.base_url' => 'http://backend.test']);
        Http::preventStrayRequests();
        $this->instance(DevAutoLoginService::class, Mockery::mock(DevAutoLoginService::class, function ($mock) {
            $mock->allows('attempt')->andReturn(false);
        }));
        $this->withSession([
            'api_token' => 'header.payload.sig',
            'user_email' => 'demo@example.com',
            'api_token_expires_at' => now()->addHour()->timestamp,
        ]);
    }

    /** @return array<string,mixed> */
    private function runDetail(array $overrides = []): array
    {
        return array_merge([
            'id' => 5, 'status' => 'completed', 'experiment_mode' => 'C', 'dataset_id' => 3, 'dataset_name' => 'kredi.csv',
            'target_column' => 'churn', 'task_type' => 'classification', 'llm_mode' => 'llm', 'random_seed' => 42,
            'attempt_count' => 2, 'max_attempts' => 5, 'started_at' => '2026-12-20 10:00:00', 'error_message' => null,
            'termination_reason' => 'early_stopping', 'memory_hit' => null, 'job_id' => 'job-1', 'attempts' => [], 'report' => null,
        ], $overrides);
    }

    // ------------------------------------------------------------------ security

    public function test_views_never_render_unescaped_html(): void
    {
        $files = array_merge(
            glob(resource_path('views/*.blade.php')),
            glob(resource_path('views/*/*.blade.php')),
            glob(resource_path('js/*.js')),
        );
        $this->assertNotEmpty($files);

        foreach ($files as $file) {
            $this->assertDoesNotMatchRegularExpression(
                '/x-html|\{!!|innerHTML|outerHTML|insertAdjacentHTML|document\.write/',
                file_get_contents($file),
                "Kaçışsız HTML: {$file}",
            );
        }
    }

    public function test_malicious_dataset_name_is_escaped(): void
    {
        $name = '<img src=x onerror=alert(1)>\'"</script>';
        Http::fake(['backend.test/datasets*' => Http::response([['id' => 1, 'name' => $name, 'source' => 'upload', 'file_available' => true]])]);

        foreach (['/datasets', '/analysis/new?dataset_id=1'] as $page) {
            $html = $this->get($page)->assertOk()->getContent();
            $this->assertStringNotContainsString('<img src=x', $html);
        }
    }

    public function test_dataset_id_query_parameter_accepts_digits_only(): void
    {
        Http::fake(['backend.test/datasets*' => Http::response([])]);

        $this->get('/analysis/new?dataset_id=../../x')->assertOk()->assertSee('newAnalysis([], null)', false);
        $this->get('/analysis/new?dataset_id[]=1')->assertOk();
    }

    // ------------------------------------------------------------------ dataset selection and start

    public function test_search_passes_candidates_with_license_through(): void
    {
        Http::fake(['backend.test/research/search' => Http::response([
            'status' => 'candidates_found', 'candidates' => [['name' => 'heart', 'source' => 'openml', 'source_id' => '53', 'license' => 'CC BY 4.0']],
        ])]);

        $this->postJson('/api/research/search', ['query' => 'kalp hastalığı', 'llm_mode' => 'deterministic'])
            ->assertOk()->assertJsonPath('candidates.0.license', 'CC BY 4.0');
    }

    public function test_upload_rejects_non_csv_before_calling_backend(): void
    {
        Http::fake();

        $this->postJson('/api/datasets/upload', ['file' => UploadedFile::fake()->image('foto.png')])
            ->assertStatus(422)->assertJsonPath('errors.file.0', 'Yalnızca CSV dosyaları desteklenir.');
        $this->postJson('/api/datasets/upload', ['file' => UploadedFile::fake()->create('buyuk.csv', 51201, 'text/csv')])
            ->assertStatus(422)->assertJsonPath('errors.file.0', 'CSV dosyası 50 MB sınırını aşıyor.');

        Http::assertNothingSent();
    }

    public function test_upload_shows_backend_csv_validation_error(): void
    {
        Http::fake(['backend.test/datasets/upload' => Http::response(['detail' => 'CSV doğrulama hatası: tek sütun'], 422)]);

        $this->postJson('/api/datasets/upload', ['file' => UploadedFile::fake()->createWithContent('a.csv', "x\n1\n")])
            ->assertStatus(422)->assertJson(['error' => 'CSV doğrulama hatası: tek sütun']);
    }

    public function test_start_job_shows_invalid_target_error(): void
    {
        Http::fake(['backend.test/analysis/jobs' => Http::response(['detail' => 'Bu veri seti için hedef sütun seçilmelidir.'], 422)]);

        $this->postJson('/api/jobs', ['dataset_id' => 3, 'experiment_mode' => 'B'])
            ->assertStatus(422)->assertJson(['error' => 'Bu veri seti için hedef sütun seçilmelidir.']);
    }

    public function test_form_start_opens_workspace_and_reports_backend_validation(): void
    {
        $form = fn () => ['file' => UploadedFile::fake()->createWithContent('a.csv', "x,y\n1,2\n"), 'target' => 'y', 'experiment_mode' => 'A', 'max_attempts' => 1];

        Http::fake(['backend.test/analysis/run-async' => Http::sequence()
            ->push(['job_id' => 'job-9', 'status' => 'running'], 202)
            ->push(['detail' => "Hedef sütun 'y' bulunamadı."], 422)]);

        $this->post('/analysis', $form())->assertRedirect('/analysis/job-9/workspace');
        $this->post('/analysis', $form())->assertSessionHas('error', "Hedef sütun 'y' bulunamadı.");
    }

    public function test_rate_limited_start_returns_wait_time(): void
    {
        Http::fake(['backend.test/analysis/jobs' => Http::response(['detail' => 'limit'], 429, ['Retry-After' => '30'])]);

        $this->postJson('/api/jobs', ['dataset_id' => 3, 'experiment_mode' => 'B'])
            ->assertStatus(429)
            ->assertHeader('Retry-After', '30')
            ->assertJson(['error' => 'Çok fazla istek gönderildi. Lütfen 30 saniye sonra tekrar deneyin.', 'retry_after' => 30]);
    }

    // ------------------------------------------------------------------ jobs

    public function test_running_completed_and_failed_jobs_are_forwarded_unchanged(): void
    {
        Http::fake(['backend.test/analysis/status/*' => Http::sequence()
            ->push(['job_id' => 'j', 'status' => 'running', 'phase' => 'queued'])
            ->push(['job_id' => 'j', 'status' => 'completed', 'run_id' => 5])
            ->push(['job_id' => 'j', 'status' => 'failed', 'error' => 'Hedef sütun bulunamadı', 'termination_reason' => 'target_missing'])]);

        $this->getJson('/api/jobs/j')->assertOk()->assertJson(['status' => 'running', 'phase' => 'queued']);
        $this->getJson('/api/jobs/j')->assertOk()->assertJson(['status' => 'completed', 'run_id' => 5]);
        $this->getJson('/api/jobs/j')->assertOk()->assertJson(['status' => 'failed', 'error' => 'Hedef sütun bulunamadı']);
    }

    public function test_workspace_page_carries_turkish_labels(): void
    {
        $this->get('/analysis/job-1/workspace')->assertOk()
            ->assertSee('rule_based_feedback', false)
            ->assertSee('llm_fallback_rule_based', false)
            ->assertSee('Bu iş size ait değil veya silinmiş olabilir.');
    }

    public function test_history_lists_queued_running_and_failed_jobs(): void
    {
        Http::fake([
            'backend.test/analysis/runs/stats*' => Http::response(['total' => 0]),
            'backend.test/analysis/runs*' => Http::response([]),
            'backend.test/analysis/jobs*' => Http::response([
                ['job_id' => 'q-1', 'status' => 'running', 'current_stage' => 'queued', 'dataset_id' => 1],
                ['job_id' => 'r-1', 'status' => 'running', 'current_stage' => 'profiling_started', 'dataset_id' => 1],
                ['job_id' => 'f-1', 'status' => 'failed', 'current_stage' => 'done', 'dataset_id' => 1, 'error_message' => 'CSV okunamadı'],
            ]),
        ]);

        $this->get('/analysis/history')->assertOk()
            ->assertSeeInOrder(['Sırada', 'Çalışıyor', 'Başarısız', 'CSV okunamadı'])
            ->assertSee('Henüz analiz yok.');
    }

    public function test_history_error_is_not_shown_as_empty_history(): void
    {
        Http::fake(fn () => throw new ConnectionException('down'));

        $this->get('/analysis/history')->assertOk()
            ->assertSee('Backend servisine ulaşılamadı')
            ->assertSee('Liste alınamadı.')
            ->assertDontSee('Henüz analiz yok.');
    }

    // ------------------------------------------------------------------ report

    public function test_report_shows_strategy_attempts_and_turkish_labels(): void
    {
        $strategy = ['imputation_numeric' => 'median', 'scaling_method' => 'robust'];
        Http::fake(['backend.test/analysis/runs/5' => Http::response($this->runDetail([
            'attempts' => [
                ['attempt_number' => 1, 'status' => 'success', 'strategy_id' => 7, 'decision_source' => 'rule_based_feedback', 'cv_primary_score' => 0.8123, 'duration_seconds' => 1.5, 'rationale' => 'Çarpıklık yüksek'] + $strategy,
                ['attempt_number' => 2, 'status' => 'invalid', 'strategy_id' => 8, 'decision_source' => 'llm_fallback_rule_based', 'cv_primary_score' => null, 'error_message' => 'İzin listesi dışı'] + $strategy,
            ],
            'report' => ['best_strategy_id' => 7, 'best_strategy' => $strategy, 'cv_primary_score' => 0.8123, 'final_test_primary_score' => 0.7901, 'total_provider_calls' => 2, 'selection_rationale' => 'En yüksek CV skoru'],
        ]))]);

        $this->get('/analysis/5/report')->assertOk()
            ->assertSee('0.8123')->assertSee('0.7901')->assertSee('En yüksek CV skoru')->assertSee('Çarpıklık yüksek')
            ->assertSee('Kural tabanlı (geri bildirim)')
            ->assertSee('LLM yedeği (kural tabanlı)')
            ->assertSee('Geçersiz (reddedildi)')
            ->assertSee('Erken durdurma');
    }

    public function test_failed_and_running_reports_show_no_invented_scores(): void
    {
        Http::fake(['backend.test/analysis/runs/5' => Http::sequence()
            ->push($this->runDetail(['status' => 'failed', 'error_message' => 'Tüm denemeler başarısız']))
            ->push($this->runDetail(['status' => 'running']))]);

        $this->get('/analysis/5/report')->assertOk()
            ->assertSee('Bu analiz başarısız oldu.')->assertSee('Tüm denemeler başarısız')
            ->assertSee('Deneme kaydı yok.')->assertSee('Strateji kaydı yok.');
        $this->get('/analysis/5/report')->assertOk()->assertSee('Çalışıyor')->assertSee('Sonuçlar analiz tamamlanınca görünür.');
    }

    public function test_other_users_report_is_404_with_message(): void
    {
        Http::fake(['backend.test/analysis/runs/5*' => Http::response(['detail' => 'Analiz çalıştırması bulunamadı: id=5'], 404)]);

        $this->get('/analysis/5/report')->assertNotFound()->assertSee('Bu analiz size ait değil veya silinmiş olabilir.');
        $this->getJson('/api/runs/5/export')->assertNotFound();
    }

    public function test_csv_export_neutralises_spreadsheet_formulas(): void
    {
        Http::fake(['backend.test/analysis/runs/5/export' => Http::response(['attempts' => [
            ['attempt_number' => 1, 'cv_primary_score' => -0.5, 'rationale' => '=HYPERLINK("http://kotu.test")'],
        ]])]);

        $csv = $this->get('/api/runs/5/export?format=csv')->assertOk()->getContent();
        $this->assertStringContainsString("'=HYPERLINK", $csv);
        $this->assertStringContainsString(',-0.5,', $csv);
    }

    public function test_report_names_source_of_manually_selected_dataset(): void
    {
        Http::fake(['backend.test/analysis/runs/5' => Http::sequence()
            ->push($this->runDetail(['dataset_source' => 'openml', 'source_dataset_id' => '53', 'research' => null]))
            ->push($this->runDetail(['dataset_source' => 'upload', 'source_dataset_id' => null, 'research' => null]))]);

        $this->get('/analysis/5/report')->assertOk()
            ->assertSee('OpenML:53')->assertSee('href="https://www.openml.org/d/53"', false)
            ->assertSee('Bilinmiyor / doğrulanmadı')->assertDontSee('araştırma yapılmadı');
        $this->get('/analysis/5/report')->assertOk()->assertSee('Kullanıcının yüklediği CSV dosyası.');
    }

    public function test_report_shows_license_recorded_by_backend(): void
    {
        $known = ['dataset_source' => 'uci', 'source_dataset_id' => '45', 'license' => 'CC BY 4.0', 'license_status' => 'known', 'license_source' => 'https://archive.ics.uci.edu/dataset/45'];
        $unknown = ['license' => null, 'license_status' => 'unknown', 'license_source' => null];
        $candidate = ['source' => 'uci', 'source_id' => '45', 'license' => 'CC0'];
        Http::fake(['backend.test/analysis/runs/5' => Http::sequence()
            ->push($this->runDetail($known + ['research' => null]))
            ->push($this->runDetail($known + ['research' => ['source' => 'uci', 'source_dataset_id' => '45', 'top_candidates' => [$candidate]]]))
            // Run stored before licences were recorded: the researched candidate still carries it.
            ->push($this->runDetail(array_merge($known, $unknown) + ['research' => ['source' => 'uci', 'source_dataset_id' => '45', 'top_candidates' => [$candidate]]]))
            ->push($this->runDetail(['dataset_source' => 'upload', 'source_dataset_id' => null, 'research' => null] + $unknown))]);

        foreach ([1, 2] as $_) {
            $this->get('/analysis/5/report')->assertOk()
                ->assertSee('CC BY 4.0')->assertSee('kaynağın beyanı')->assertSee('UCI:45')
                ->assertDontSee('CC0')->assertDontSee('Bilinmiyor / doğrulanmadı');
        }
        $this->get('/analysis/5/report')->assertOk()->assertSee('CC0')->assertDontSee('Bilinmiyor / doğrulanmadı');
        $this->get('/analysis/5/report')->assertOk()
            ->assertSee('Bilinmiyor / doğrulanmadı')->assertDontSee('kaynağın beyanı');
    }

    public function test_license_text_and_link_are_escaped(): void
    {
        $evil = ['license' => '<img src=x onerror=alert(1)>', 'license_status' => 'known', 'license_source' => 'javascript:alert(1)'];
        $dataset = ['id' => 3, 'name' => 'x', 'source' => 'openml', 'source_dataset_id' => '53'] + $evil;
        Http::fake([
            'backend.test/analysis/runs/5' => Http::response($this->runDetail(['dataset_source' => 'openml', 'source_dataset_id' => '53'] + $evil)),
            'backend.test/datasets/3' => Http::response($dataset),
            'backend.test/datasets?*' => Http::response([$dataset]),
        ]);

        foreach (['/analysis/5/report', '/datasets', '/datasets/3/profile'] as $page) {
            $html = $this->get($page)->assertOk()->assertSee('<img src=x onerror=alert(1)>')->getContent();
            $this->assertStringNotContainsString('<img src=x', $html);
            $this->assertStringNotContainsString('javascript:alert', $html);
        }
    }

    public function test_dataset_screens_show_license_or_unknown(): void
    {
        $known = ['id' => 3, 'name' => 'x', 'source' => 'openml', 'source_dataset_id' => '53', 'license' => 'Public', 'license_source' => 'https://www.openml.org/api/v1/json/data/53'];
        $upload = ['id' => 4, 'name' => 'y.csv', 'source' => 'upload', 'license' => null, 'license_status' => 'unknown'];
        Http::fake([
            'backend.test/datasets/3' => Http::response($known),
            'backend.test/datasets/4' => Http::response($upload),
            'backend.test/datasets?*' => Http::response([$known, $upload]),
        ]);

        $this->get('/datasets')->assertOk()->assertSeeInOrder(['Public', 'Bilinmiyor / doğrulanmadı']);
        $this->get('/datasets/3/profile')->assertOk()->assertSee('Public')->assertDontSee('Bilinmiyor / doğrulanmadı');
        $this->get('/datasets/4/profile')->assertOk()->assertSee('Bilinmiyor / doğrulanmadı');
    }

    public function test_missing_backend_profile_and_file_path_do_not_break_screens(): void
    {
        Http::fake([
            // The summary profile is 404 until the user has analysed the dataset; the page must not depend on it.
            'backend.test/datasets/3/profile' => Http::response(['detail' => 'Profil bulunamadı'], 404),
            'backend.test/datasets/3/profile/full*' => Http::response(['detail' => 'Hedef sütun belirtilmeli (target).'], 422),
            'backend.test/datasets/9/profile/full*' => Http::response(['detail' => 'Veri seti bulunamadı: id=9'], 404),
            'backend.test/datasets/3' => Http::response(['id' => 3, 'name' => 'x', 'source' => 'openml']),
            'backend.test/research/register' => Http::response(['status' => 'success', 'dataset_id' => 3, 'dataset_name' => 'x', 'row_count' => 10]),
            'backend.test/analysis/runs/5' => Http::response($this->runDetail(['extended_profile' => null, 'research' => ['status' => 'success', 'dataset_name' => 'x']])),
        ]);

        $this->get('/datasets/3/profile')->assertOk()->assertSee('Hedef değişken');
        $this->getJson('/api/datasets/3/profile')->assertStatus(422)->assertJson(['error' => 'Hedef sütun belirtilmeli (target).']);
        $this->getJson('/api/datasets/9/profile')->assertNotFound()->assertJsonStructure(['error']);
        $this->postJson('/api/research/register', ['source' => 'openml', 'source_id' => '53'])->assertOk()->assertJsonPath('dataset_id', 3);
        $this->get('/analysis/5/report')->assertOk()->assertSee('Profil kaydı yok.');
        Http::assertNotSent(fn (ClientRequest $r) => str_ends_with($r->url(), '/datasets/3/profile'));
    }

    public function test_report_and_history_times_are_rendered_in_browser_time_zone(): void
    {
        Http::fake([
            'backend.test/analysis/runs/5' => Http::response($this->runDetail()),
            'backend.test/analysis/runs/stats*' => Http::response(['total' => 1]),
            'backend.test/analysis/runs*' => Http::response([$this->runDetail()]),
            'backend.test/analysis/jobs*' => Http::response([]),
        ]);

        foreach (['/analysis/5/report', '/analysis/history'] as $page) {
            $this->get($page)->assertOk()
                ->assertSee("adi.datetime('2026-12-20 10:00:00')", false)
                ->assertSee('2026-12-20 10:00:00 UTC');
        }
    }

    public function test_workspace_links_to_target_selection_when_target_is_missing(): void
    {
        $this->get('/analysis/job-1/workspace')->assertOk()
            ->assertSee("job.termination_reason === 'target_missing' && job.dataset_id", false)
            ->assertSee('Hedef sütunu seçip yeniden başlat');
    }

    // ------------------------------------------------------------------ comparison and dashboard

    public function test_comparison_marks_missing_modes_and_empty_state(): void
    {
        $mode = ['run_id' => 5, 'cv_primary_score' => 0.81, 'cv_secondary_score' => null, 'final_test_primary_score' => 0.79, 'final_test_secondary_score' => null,
            'attempts' => 1, 'provider_calls' => 0, 'duration_seconds' => 1.2, 'memory_hit' => null, 'termination_reason' => 'completed', 'best_strategy' => null];
        Http::fake([
            'backend.test/analysis/runs/compare*' => Http::sequence()
                ->push([['dataset_id' => 3, 'dataset_name' => 'kredi.csv', 'target_column' => 'churn', 'random_seed' => 42, 'task_type' => 'classification', 'complete' => false, 'modes' => ['A' => $mode, 'B' => $mode, 'C' => null, 'D' => null]]])
                ->push([]),
            'backend.test/datasets*' => Http::response([]),
        ]);

        $this->get('/experiments')->assertOk()->assertSee('Eksik modlar: C, D')->assertSee('0.8100')
            ->assertSee('Bu mod için tamamlanmış çalıştırma yok.')->assertSee('compareChart(', false);
        $this->get('/experiments')->assertOk()->assertSee('Henüz tamamlanmış analiz yok.');
    }

    public function test_dashboard_shows_dash_for_panels_that_failed(): void
    {
        Http::fake([
            'backend.test/analysis/runs/stats*' => Http::response(['total' => 4]),
            'backend.test/analysis/runs*' => Http::response([]),
            'backend.test/analysis/jobs*' => Http::response([['job_id' => 'q-1', 'status' => 'running', 'current_stage' => 'queued']]),
            'backend.test/*' => Http::response([], 500),
        ]);

        $html = $this->get('/dashboard')->assertOk()->assertSee('Sırada')->getContent();
        $this->assertMatchesRegularExpression('/metric-value">—<\/div><div class="metric-label">Kayıtlı veri seti/', $html);
        Http::assertSent(fn (ClientRequest $r) => str_contains($r->url(), '/system/status'));
    }
}
