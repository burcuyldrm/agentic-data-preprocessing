<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Support\ApiError;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\RequestException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;

/**
 * Browser-facing JSON endpoints used by Alpine components.
 *
 * Every method maps to exactly one allow-listed FastAPI endpoint. The JWT
 * stays in the server-side session; the browser never sees it, and the
 * Gemini key never leaves the Python backend.
 */
class ApiProxyController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function job(Request $request, string $jobId): JsonResponse
    {
        return $this->forward(fn () => $this->api->getJobWithEvents($jobId, max(0, (int) $request->query('after', 0))));
    }

    public function jobs(Request $request): JsonResponse
    {
        return $this->forward(fn () => $this->api->getJobs(['limit' => min(50, (int) $request->query('limit', 10))]));
    }

    public function startJob(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'query' => ['nullable', 'string', 'min:5', 'max:500', 'required_without:dataset_id'],
            'dataset_id' => ['nullable', 'integer', 'min:1', 'required_without:query'],
            'target' => ['nullable', 'string', 'max:200'],
            'task_type' => ['nullable', 'in:classification,regression'],
            'experiment_mode' => ['required', 'in:A,B,C,D,ALL'],
            'max_attempts' => ['nullable', 'integer', 'min:1', 'max:5'],
            'random_seed' => ['nullable', 'integer', 'min:0', 'max:1000000'],
            'llm_mode' => ['nullable', 'in:auto,deterministic'],
            'constraints' => ['nullable', 'array'],
            'constraints.row_count_min' => ['nullable', 'integer', 'min:1'],
            'constraints.row_count_max' => ['nullable', 'integer', 'min:1'],
            'constraints.feature_count_min' => ['nullable', 'integer', 'min:1'],
            'constraints.feature_count_max' => ['nullable', 'integer', 'min:1'],
            'sources' => ['nullable', 'array'],
            'sources.*' => ['in:openml,uci'],
        ]);

        $body = array_filter($validated, fn ($value) => $value !== null && $value !== '' && $value !== []);
        if (isset($body['constraints'])) {
            $body['constraints'] = array_map('intval', array_filter($body['constraints'], fn ($v) => $v !== null && $v !== ''));
            if ($body['constraints'] === []) {
                unset($body['constraints']);
            }
        }

        return $this->forward(fn () => $this->api->startWorkflow($body), 202);
    }

    public function researchSearch(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'query' => ['required', 'string', 'min:3', 'max:500'],
            'llm_mode' => ['nullable', 'in:auto,deterministic'],
            'sources' => ['nullable', 'array'],
            'sources.*' => ['in:openml,uci'],
            'constraints' => ['nullable', 'array'],
        ]);

        return $this->forward(fn () => $this->api->postJson('/research/search', array_filter($validated), 120));
    }

    public function researchRegister(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'source' => ['required', 'in:openml,uci'],
            'source_id' => ['required', 'string', 'max:40', 'regex:/^[A-Za-z0-9_\-]+$/'],
            'name' => ['nullable', 'string', 'max:200'],
            'intent' => ['nullable', 'array'],
        ]);

        return $this->forward(fn () => $this->api->postJson('/research/register', array_filter($validated), 120));
    }

    public function datasetPreview(int $id): JsonResponse
    {
        return $this->forward(fn () => $this->api->get("/datasets/{$id}/preview", [], 30));
    }

    public function datasetProfile(Request $request, int $id): JsonResponse
    {
        $query = array_filter([
            'target' => $request->query('target'),
            'task_type' => in_array($request->query('task_type'), ['classification', 'regression'], true)
                ? $request->query('task_type') : null,
        ]);

        return $this->forward(fn () => $this->api->get("/datasets/{$id}/profile/full", $query, 60));
    }

    public function uploadDataset(Request $request): JsonResponse
    {
        $request->validate(['file' => ['required', 'file', 'mimes:csv,txt', 'max:51200']]);
        $file = $request->file('file');

        return $this->forward(
            fn () => $this->api->uploadDataset($file->getRealPath(), $file->getClientOriginalName()),
            201,
        );
    }

    public function memoryExperiences(Request $request): JsonResponse
    {
        $query = array_filter($request->only(['limit', 'offset', 'task_type', 'status', 'q', 'best_only']),
            fn ($v) => $v !== null && $v !== '');

        return $this->forward(fn () => $this->api->getExperiences($query));
    }

    public function memoryExperience(int $id): JsonResponse
    {
        return $this->forward(fn () => $this->api->get("/memory/experiences/{$id}"));
    }

    public function systemStatus(): JsonResponse
    {
        return $this->forward(fn () => $this->api->getSystemStatus());
    }

    public function exportRun(Request $request, int $runId): Response|JsonResponse
    {
        try {
            $data = $this->api->exportRun($runId);
        } catch (\Throwable $e) {
            return $this->error($e);
        }

        if ($request->query('format') === 'csv') {
            $rows = [['attempt', 'status', 'decision_source', 'imputation_numeric', 'imputation_categorical',
                'scaling_method', 'encoding_method', 'outlier_handling', 'feature_selection',
                'cv_primary_score', 'cv_secondary_score', 'cv_primary_std', 'duration_seconds', 'rationale', 'error_message']];
            foreach ($data['attempts'] ?? [] as $attempt) {
                $rows[] = [
                    $attempt['attempt_number'] ?? '', $attempt['status'] ?? '', $attempt['decision_source'] ?? '',
                    $attempt['imputation_numeric'] ?? '', $attempt['imputation_categorical'] ?? '',
                    $attempt['scaling_method'] ?? '', $attempt['encoding_method'] ?? '',
                    $attempt['outlier_handling'] ?? '', $attempt['feature_selection'] ?? '',
                    $attempt['cv_primary_score'] ?? '', $attempt['cv_secondary_score'] ?? '',
                    $attempt['cv_scores_detail']['std'] ?? $attempt['cv_primary_std'] ?? '', $attempt['duration_seconds'] ?? '',
                    $attempt['rationale'] ?? '', $attempt['error_message'] ?? '',
                ];
            }
            $handle = fopen('php://temp', 'r+');
            fwrite($handle, "\xEF\xBB\xBF"); // UTF-8 BOM: Excel shows Turkish characters correctly
            foreach ($rows as $row) {
                fputcsv($handle, array_map($this->csvCell(...), $row), escape: '');
            }
            rewind($handle);
            $csv = stream_get_contents($handle);
            fclose($handle);

            return response($csv, 200, [
                'Content-Type' => 'text/csv; charset=UTF-8',
                'Content-Disposition' => "attachment; filename=\"adi-analysis-{$runId}-attempts.csv\"",
            ]);
        }

        return response()->json($data, 200, [
            'Content-Disposition' => "attachment; filename=\"adi-analysis-{$runId}.json\"",
        ], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
    }

    /**
     * Free text (e.g. an LLM rationale) must not be evaluated as a spreadsheet formula.
     */
    protected function csvCell(mixed $value): mixed
    {
        return is_string($value) && ! is_numeric($value) && preg_match('/^[=+\-@\t\r]/', $value) ? "'".$value : $value;
    }

    /**
     * Run a backend call and convert failures into safe JSON errors.
     */
    protected function forward(callable $call, int $successStatus = 200): JsonResponse
    {
        try {
            return response()->json($call(), $successStatus);
        } catch (\Throwable $e) {
            return $this->error($e);
        }
    }

    protected function error(\Throwable $e): JsonResponse
    {
        if ($e instanceof ConnectionException) {
            return response()->json([
                'error' => 'Backend servisine ulaşılamadı veya istek zaman aşımına uğradı.',
                'backend_unreachable' => true,
            ], 503);
        }

        if ($e instanceof RequestException) {
            $status = $e->response->status();
            if ($status === 429) {
                $seconds = ApiError::retryAfter($e);

                return response()->json(
                    ['error' => ApiError::rateLimitMessage($e), 'retry_after' => $seconds],
                    429,
                    $seconds ? ['Retry-After' => $seconds] : [],
                );
            }

            return response()->json([
                'error' => ApiError::detail($e) ?? 'Backend isteği başarısız oldu (HTTP '.$status.').',
            ], $status);
        }

        report($e);

        return response()->json(['error' => 'Beklenmeyen bir hata oluştu.'], 500);
    }
}
