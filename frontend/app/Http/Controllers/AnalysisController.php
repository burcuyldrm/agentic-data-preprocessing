<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

class AnalysisController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function create(): View
    {
        $datasets = [];
        try {
            $datasets = $this->api->getDatasets(['limit' => 100]);
        } catch (\Throwable) {
        }

        return view('analysis.create', compact('datasets'));
    }

    public function store(Request $request): RedirectResponse
    {
        $request->validate([
            'file' => ['required', 'file', 'mimes:csv,txt', 'max:51200'],
            'target' => ['required', 'string', 'max:100'],
            'experiment_mode' => ['required', 'in:A,B,C,D'],
            'max_attempts' => ['required', 'integer', 'min:1', 'max:5'],
            'task_type' => ['nullable', 'in:classification,regression'],
            'llm_mode' => ['nullable', 'in:auto,deterministic'],
        ]);

        $file = $request->file('file');
        $params = [
            'target' => $request->target,
            'experiment_mode' => $request->experiment_mode,
            'max_attempts' => (int) $request->max_attempts,
            'random_seed' => (int) $request->input('random_seed', 42),
            'llm_mode' => $request->input('llm_mode', 'auto'),
        ];
        if ($request->filled('task_type')) {
            $params['task_type'] = $request->input('task_type');
        }

        try {
            $result = $this->api->runAsync(
                $file->getRealPath(),
                $file->getClientOriginalName(),
                $params
            );
            $jobId = $result['job_id'];

            return redirect()->route('analysis.workspace', $jobId);
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            $message = match ($status) {
                422 => 'Geçersiz analiz parametreleri. Hedef sütunu ve modu kontrol edin.',
                default => 'Analiz başlatılamadı. Backend çalışıyor mu?',
            };

            return back()->withInput()->with('error', $message);
        }
    }

    public function workspace(string $jobId): View
    {
        return view('analysis.workspace', compact('jobId'));
    }

    /**
     * Opens the most recent workflow job of the current user, if any.
     */
    public function latestWorkspace(): RedirectResponse
    {
        try {
            $jobs = $this->api->getJobs(['limit' => 1]);
            if (! empty($jobs[0]['job_id'])) {
                return redirect()->route('analysis.workspace', $jobs[0]['job_id']);
            }
        } catch (\Throwable) {
            return redirect()->route('analysis.history')->with('error', 'Backend servisine ulaşılamadı.');
        }

        return redirect()->route('analysis.create')->with('error', 'Henüz başlatılmış bir iş yok. Yeni bir analiz başlatın.');
    }

    public function jobStatus(string $jobId): JsonResponse
    {
        try {
            $status = $this->api->getJobStatus($jobId);

            return response()->json($status);
        } catch (\Throwable $e) {
            $httpStatus = method_exists($e, 'response') ? $e->response?->status() : 500;

            return response()->json(['error' => 'Durum sorgulanamadı.'], $httpStatus ?: 500);
        }
    }

    public function report(int $runId): View
    {
        $run = [];
        $report = null;
        $attempts = [];
        $error = null;

        try {
            $run = $this->api->getRun($runId);
            $attempts = $this->api->getRunAttempts($runId);
        } catch (\Throwable $e) {
            $error = 'Analiz detayları alınamadı.';
        }

        try {
            $report = $this->api->getRunReport($runId);
        } catch (\Throwable) {
            // Report may not exist yet
        }

        return view('analysis.report', compact('run', 'report', 'attempts', 'error', 'runId'));
    }

    public function history(Request $request): View|RedirectResponse
    {
        $runs = [];
        $jobs = [];
        $total = 0;
        $error = null;
        $perPage = 20;
        $filters = [
            'status' => (string) $request->query('status', ''),
            'experiment_mode' => in_array($request->query('mode'), ['A', 'B', 'C', 'D'], true) ? $request->query('mode') : '',
            'q' => mb_substr((string) $request->query('q', ''), 0, 100),
            'dataset_id' => ctype_digit((string) $request->query('dataset_id', '')) ? (int) $request->query('dataset_id') : null,
        ];
        $statusFilter = $filters['status'];
        $page = max(1, (int) $request->query('page', 1));

        $params = array_filter($filters, fn ($v) => $v !== '' && $v !== null);
        $params = array_merge($params, ['limit' => $perPage, 'offset' => ($page - 1) * $perPage]);

        try {
            $runs = $this->api->getRuns($params);
            $total = (int) ($this->api->getRunStats(array_diff_key($params, ['limit' => 1, 'offset' => 1]))['total'] ?? count($runs));
            if ($page === 1 && ! array_filter($filters)) {
                $jobs = array_values(array_filter(
                    $this->api->getJobs(['limit' => 10]),
                    fn ($job) => in_array($job['status'], ['running', 'failed', 'interrupted'], true) && empty($job['run_id'])
                ));
            }
        } catch (\Throwable $e) {
            $status = method_exists($e, 'response') ? $e->response?->status() : 0;
            if ($status === 401) {
                session()->forget(['api_token', 'user_email']);

                return redirect()->route('login')->with('error', 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.');
            }
            $error = $status === 0
                ? 'Backend\'e bağlanılamadı. Servis çalışıyor mu?'
                : 'Analiz geçmişi alınamadı. (HTTP '.$status.')';
        }

        $lastPage = max(1, (int) ceil($total / $perPage));

        return view('analysis.history', compact('runs', 'jobs', 'error', 'statusFilter', 'filters', 'page', 'lastPage', 'total'));
    }

    public function apiRuns(Request $request): JsonResponse
    {
        try {
            $params = ['limit' => (int) $request->query('limit', 20)];
            if ($request->query('status')) {
                $params['status'] = $request->query('status');
            }
            $runs = $this->api->getRuns($params);

            return response()->json($runs);
        } catch (\Throwable) {
            return response()->json([]);
        }
    }
}
