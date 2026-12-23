<?php

namespace App\Support;

/**
 * Turkish labels for backend codes. Blade uses them directly; the layout
 * also hands them to resources/js/app.js so both sides stay identical.
 */
class Labels
{
    public const JOB_STATUS = [
        'queued' => 'Sırada',
        'pending' => 'Sırada',
        'running' => 'Çalışıyor',
        'completed' => 'Tamamlandı',
        'failed' => 'Başarısız',
        'interrupted' => 'Yarıda kaldı',
        'cancelled' => 'İptal edildi',
    ];

    public const ATTEMPT_STATUS = [
        'success' => 'Başarılı',
        'failed' => 'Başarısız',
        'failure' => 'Başarısız',
        'invalid' => 'Geçersiz (reddedildi)',
        'rejected' => 'Reddedildi',
    ];

    public const DECISION_SOURCE = [
        'baseline' => 'Sabit temel',
        'rule_based_profile' => 'Kural tabanlı (profil)',
        'rule_based_feedback' => 'Kural tabanlı (geri bildirim)',
        'llm' => 'LLM',
        'llm_fallback_stub' => 'LLM yedeği (deterministik)',
        'llm_fallback_rule_based' => 'LLM yedeği (kural tabanlı)',
        'deterministic_candidates' => 'Deterministik aday listesi',
        'custom_client' => 'Özel istemci',
        'memory_reuse' => 'Bellekten',
        'memory_adapted' => 'Bellekten (uyarlanmış)',
    ];

    public const TERMINATION = [
        'completed' => 'Tamamlandı (tek deneme)',
        'single_attempt_protocol' => 'Tek deneme protokolü (Mod A/B)',
        'max_attempts_reached' => 'Maksimum deneme sayısına ulaşıldı',
        'time_limit_reached' => 'Süre sınırına ulaşıldı',
        'llm_call_limit_reached' => 'LLM çağrı bütçesi tükendi',
        'strategies_exhausted' => 'Yeni strateji kalmadı',
        'early_stopping' => 'Erken durdurma (2 iyileşmeyen deneme)',
        'consecutive_failures' => 'Ardışık başarısız denemeler',
        'evaluation_failed' => 'Değerlendirme başarısız',
        'no_suitable_dataset' => 'Uygun veri seti bulunamadı',
        'research_failed' => 'Araştırma başarısız',
        'dataset_missing' => 'Veri seti dosyası bulunamadı',
        'target_missing' => 'Hedef değişken belirlenemedi',
        'llm_configuration_error' => 'LLM yapılandırma hatası',
        'workflow_error' => 'Beklenmeyen iş akışı hatası',
        'interrupted' => 'Backend yeniden başlatıldı (yarıda kaldı)',
    ];

    public const MODE = [
        'A' => 'Mod A — Sabit temel ön işleme',
        'B' => 'Mod B — Kural tabanlı strateji',
        'C' => 'Mod C — Geri bildirim döngüsü',
        'D' => 'Mod D — Geri bildirim + deneyim belleği',
        'ALL' => 'A/B/C/D toplu karşılaştırma',
    ];

    public const RESEARCH_STATUS = [
        'success' => 'Başarılı',
        'partial' => 'Kısmi',
        'failed' => 'Başarısız',
        'no_suitable_dataset' => 'Uygun veri seti yok',
        'candidates_found' => 'Adaylar bulundu',
    ];

    public const TASK_TYPE = [
        'classification' => 'Sınıflandırma',
        'regression' => 'Regresyon',
    ];

    /**
     * Label for a code; unknown codes are shown as they are, missing ones as a dash.
     *
     * @param  array<string,string>  $map
     */
    public static function get(array $map, ?string $code): string
    {
        return $code === null || $code === '' ? '—' : ($map[$code] ?? $code);
    }

    /**
     * Metric value; four decimals are noise for errors in the thousands (e.g. a price RMSE).
     */
    public static function number(mixed $value, int $decimals = 4): string
    {
        return is_numeric($value) ? number_format((float) $value, abs((float) $value) >= 1000 ? min($decimals, 2) : $decimals) : '—';
    }

    /**
     * A job waiting for a worker counts as queued even while its status is "running".
     *
     * @param  array<string,mixed>  $job
     */
    public static function jobStatus(array $job): string
    {
        $queued = ($job['phase'] ?? $job['current_stage'] ?? null) === 'queued';

        return $queued && in_array($job['status'] ?? '', ['running', 'pending', 'queued'], true) ? 'queued' : (string) ($job['status'] ?? '');
    }

    /** @return array<string,array<string,string>> */
    public static function forBrowser(): array
    {
        return [
            'jobStatus' => self::JOB_STATUS,
            'attemptStatus' => self::ATTEMPT_STATUS,
            'decision' => self::DECISION_SOURCE,
            'termination' => self::TERMINATION,
            'mode' => self::MODE,
            'research' => self::RESEARCH_STATUS,
            'taskType' => self::TASK_TYPE,
        ];
    }
}
