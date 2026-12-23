<?php

namespace App\Services;

use Illuminate\Http\Client\PendingRequest;
use Illuminate\Http\Client\Response;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Session;

class ApiClient
{
    /** Request attribute set when the backend refuses the session's token. */
    public const AUTH_REJECTED = 'api_auth_rejected';

    protected string $baseUrl;

    public function __construct()
    {
        $this->baseUrl = rtrim(config('services.api.base_url', 'http://localhost:8000'), '/');
    }

    protected function request(int $timeout = 30): PendingRequest
    {
        $r = Http::baseUrl($this->baseUrl)->timeout($timeout)->connectTimeout(5)->acceptJson();
        $token = Session::get('api_token');
        if ($token) {
            // 401: missing/invalid token. 403: the backend's older reply for an expired token
            // (it has no other use of 403). RequireAuth turns the flag into a login redirect.
            $r = $r->withToken($token)->throw(function (Response $response) {
                if (in_array($response->status(), [401, 403], true)) {
                    self::forgetSession();
                    request()->attributes->set(self::AUTH_REJECTED, true);
                }
            });
        }

        return $r;
    }

    public static function forgetSession(): void
    {
        Session::forget(['api_token', 'user_email', 'api_token_expires_at', 'dev_auto_login']);
    }

    /** @return array<string,mixed> */
    public function login(string $email, string $password): array
    {
        return $this->request()->post('/auth/login', compact('email', 'password'))->throw()->json();
    }

    /** @return array<string,mixed> */
    public function register(string $email, string $password): array
    {
        return $this->request()->post('/auth/register', compact('email', 'password'))->throw()->json();
    }

    /** @return array<string,mixed> */
    public function me(): array
    {
        return $this->request()->get('/auth/me')->throw()->json();
    }

    /** @return array<int,array<string,mixed>> */
    public function getRuns(array $params = []): array
    {
        return $this->request()->get('/analysis/runs', $params)->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getRun(int $id): array
    {
        return $this->request()->get("/analysis/runs/{$id}")->throw()->json() ?? [];
    }

    /** @return array<int,array<string,mixed>> */
    public function getRunAttempts(int $id): array
    {
        return $this->request()->get("/analysis/runs/{$id}/attempts")->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getRunReport(int $id): array
    {
        return $this->request()->get("/analysis/runs/{$id}/report")->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function runAsync(string $filePath, string $originalName, array $params): array
    {
        return $this->request()
            ->attach('file', (string) file_get_contents($filePath), $originalName)
            ->post('/analysis/run-async', $params)
            ->throw()
            ->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getJobStatus(string $jobId): array
    {
        return $this->request()->get("/analysis/status/{$jobId}")->throw()->json() ?? [];
    }

    /** @return array<int,array<string,mixed>> */
    public function getDatasets(array $params = []): array
    {
        return $this->request()->get('/datasets', $params)->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getDataset(int $id): array
    {
        return $this->request()->get("/datasets/{$id}")->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getDatasetProfile(int $id): array
    {
        return $this->request()->get("/datasets/{$id}/profile")->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getMemoryStats(): array
    {
        return $this->request()->get('/memory/stats')->throw()->json() ?? [];
    }

    /** @return array<int,array<string,mixed>> */
    public function getMemory(array $params = []): array
    {
        return $this->request()->get('/memory', $params)->throw()->json() ?? [];
    }

    /**
     * Generic JSON GET against an allow-listed backend path.
     *
     * @return array<mixed>
     */
    public function get(string $path, array $query = [], int $timeout = 30): array
    {
        return $this->request($timeout)->get($path, $query)->throw()->json() ?? [];
    }

    /**
     * Generic JSON POST against an allow-listed backend path.
     *
     * @return array<mixed>
     */
    public function postJson(string $path, array $body = [], int $timeout = 30): array
    {
        return $this->request($timeout)->asJson()->post($path, $body)->throw()->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function startWorkflow(array $body): array
    {
        return $this->postJson('/analysis/jobs', $body);
    }

    /** @return array<string,mixed> */
    public function getJobWithEvents(string $jobId, int $after = 0): array
    {
        return $this->get("/analysis/status/{$jobId}", ['include_events' => 'true', 'after' => $after], 15);
    }

    /** @return array<string,mixed> */
    public function uploadDataset(string $filePath, string $originalName): array
    {
        return $this->request(60)
            ->attach('file', (string) file_get_contents($filePath), $originalName)
            ->post('/datasets/upload')
            ->throw()
            ->json() ?? [];
    }

    /** @return array<string,mixed> */
    public function getRunStats(array $params = []): array
    {
        return $this->get('/analysis/runs/stats', $params);
    }

    /** @return array<int,array<string,mixed>> */
    public function compareRuns(array $params = []): array
    {
        return $this->get('/analysis/runs/compare', $params);
    }

    /** @return array<string,mixed> */
    public function exportRun(int $id): array
    {
        return $this->get("/analysis/runs/{$id}/export", [], 30);
    }

    /** @return array<string,mixed> */
    public function getExperienceStats(): array
    {
        return $this->get('/memory/experiences/stats');
    }

    /** @return array<string,mixed> */
    public function getExperiences(array $params = []): array
    {
        return $this->get('/memory/experiences', $params);
    }

    /** @return array<string,mixed> */
    public function getSystemStatus(): array
    {
        return $this->get('/system/status', [], 10);
    }

    /** @return array<int,array<string,mixed>> */
    public function getJobs(array $params = []): array
    {
        return $this->get('/analysis/jobs', $params);
    }
}
