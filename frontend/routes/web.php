<?php

use App\Http\Controllers\AnalysisController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\DashboardController;
use App\Http\Controllers\DatasetController;
use App\Http\Controllers\ExperimentController;
use App\Http\Controllers\MemoryController;
use App\Http\Middleware\RequireAuth;
use Illuminate\Support\Facades\Route;

Route::get('/', fn () => redirect()->route('dashboard'));

// Auth routes (unauthenticated)
Route::get('/login', [AuthController::class, 'showLogin'])->name('login');
Route::post('/login', [AuthController::class, 'login'])->name('login.post');
Route::get('/register', [AuthController::class, 'showRegister'])->name('register');
Route::post('/register', [AuthController::class, 'register'])->name('register.post');
Route::post('/logout', [AuthController::class, 'logout'])->name('logout');

// Protected routes
Route::middleware(RequireAuth::class)->group(function () {
    Route::get('/dashboard', [DashboardController::class, 'index'])->name('dashboard');

    // Analysis lifecycle
    Route::get('/analysis/new', [AnalysisController::class, 'create'])->name('analysis.create');
    Route::post('/analysis', [AnalysisController::class, 'store'])->name('analysis.store');
    Route::get('/analysis/history', [AnalysisController::class, 'history'])->name('analysis.history');
    Route::get('/analysis/{jobId}/workspace', [AnalysisController::class, 'workspace'])->name('analysis.workspace');
    Route::get('/analysis/{runId}/report', [AnalysisController::class, 'report'])->name('analysis.report');

    // JSON polling endpoint (called by browser JS)
    Route::get('/api/job-status/{jobId}', [AnalysisController::class, 'jobStatus'])->name('analysis.job-status');
    Route::get('/api/runs', [AnalysisController::class, 'apiRuns'])->name('analysis.api-runs');

    // Datasets
    Route::get('/datasets', [DatasetController::class, 'index'])->name('datasets.index');
    Route::get('/datasets/{id}/profile', [DatasetController::class, 'profile'])->name('datasets.profile');

    // Experiments
    Route::get('/experiments', [ExperimentController::class, 'index'])->name('experiments.index');

    // Experience Memory
    Route::get('/memory', [MemoryController::class, 'index'])->name('memory.index');
});
