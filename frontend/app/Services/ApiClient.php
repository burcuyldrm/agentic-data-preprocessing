<?php

namespace App\Services;

use Illuminate\Http\Client\PendingRequest;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Session;

class ApiClient
{
    protected string $baseUrl;

    public function __construct()
    {
        $this->baseUrl = rtrim(config('services.api.base_url', 'http://localhost:8000'), '/');
    }

    protected function request(): PendingRequest
    {
        $r = Http::baseUrl($this->baseUrl)->timeout(30)->acceptJson();
        $token = Session::get('api_token');
        if ($token) {
            $r = $r->withToken($token);
        }

        return $r;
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
}
