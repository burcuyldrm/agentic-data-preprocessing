<?php

namespace App\Http\Controllers;

use App\Services\ApiClient;
use App\Support\ApiError;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\View\View;

class AnalysisController extends Controller
{
    public function __construct(protected ApiClient $api) {}

    public function create(Request $request): View
    {
        $datasetId = $this->idParam($request);
        $datasets = [];
        $error = null;
        try {
            $datasets = $this->api->getDatasets(['limit' => 100]);
        } catch (\Throwable $e) {
            $error = ApiError::message($e, 'Kayıtlı veri setleri alınamadı.');
        }

        return view('analysis.create', compact('datasets', 'datasetId', 'error'));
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
            $message = match (ApiError::status($e)) {
                413, 422 => ApiError::detail($e) ?? 'Geçersiz analiz parametreleri. Hedef sütunu ve modu kontrol edin.',
                default => ApiError::message($e, 'Analiz başlatılamadı.'),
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
        } catch (\Throwable $e) {
            return redirect()->route('analysis.history')->with('error', ApiError::message($e, 'İşler alınamadı.'));
        }

        return redirect()->route('analysis.create')->with('error', 'Henüz başlatılmış bir iş yok. Yeni bir analiz başlatın.');
    }

    public function jobStatus(string $jobId): JsonResponse
    {
        try {
            $status = $this->api->getJobStatus($jobId);

            return response()->json($status);
        } catch (\Throwable $e) {
            return response()->json(['error' => ApiError::message($e, 'Durum sorgulanamadı.')], ApiError::status($e) ?: 503);
        }
    }

    /**
     * Result report. The run detail already contains the attempts and the final report (null
     * while unfinished). The backend answers 404 both for unknown runs and other users' runs.
     */
    public function report(int $runId): Response
    {
        $run = [];
        $error = null;
        $status = 200;

        try {
            $run = $this->api->getRun($runId);
        } catch (\Throwable $e) {
            $status = ApiError::status($e) === 404 ? 404 : 200;
            $error = $status === 404
                ? 'Rapor bulunamadı. Bu analiz size ait değil veya silinmiş olabilir.'
                : ApiError::message($e, 'Analiz detayları alınamadı.');
        }

        return response()->view('analysis.report', compact('run', 'error', 'runId'), $status);
    }

    public function history(Request $request): View
    {
        $runs = [];
        $jobs = [];
        $total = 0;
        $error = null;
        $perPage = 20;
        $filters = [
            'status' => is_string($request->query('status')) ? $request->query('status') : '',
            'experiment_mode' => in_array($request->query('mode'), ['A', 'B', 'C', 'D'], true) ? $request->query('mode') : '',
            'q' => is_string($request->query('q')) ? mb_substr($request->query('q'), 0, 100) : '',
            'dataset_id' => $this->idParam($request),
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
                    fn ($job) => $job['status'] !== 'completed' && empty($job['run_id'])
                ));
            }
        } catch (\Throwable $e) {
            $error = ApiError::message($e, 'Analiz geçmişi alınamadı.');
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
        } catch (\Throwable $e) {
            return response()->json(['error' => ApiError::message($e, 'Analizler alınamadı.')], ApiError::status($e) ?: 503);
        }
    }
}
