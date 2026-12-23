<?php

/*
 * Arayüzde kullanılan doğrulama kurallarının Türkçe iletileri.
 * Burada olmayan kurallar için Laravel'in İngilizce iletisine düşülür.
 */
return [
    'array' => ':Attribute bir liste olmalıdır.',
    'confirmed' => ':Attribute tekrarı eşleşmiyor.',
    'email' => ':Attribute geçerli bir e-posta adresi olmalıdır.',
    'file' => ':Attribute bir dosya olmalıdır.',
    'in' => 'Seçilen :attribute geçersiz.',
    'integer' => ':Attribute tam sayı olmalıdır.',
    'max' => [
        'array' => ':Attribute en fazla :max öğe içerebilir.',
        'file' => ':Attribute en fazla :max KB olabilir.',
        'numeric' => ':Attribute en fazla :max olabilir.',
        'string' => ':Attribute en fazla :max karakter olabilir.',
    ],
    'mimes' => ':Attribute yalnızca şu türlerde olabilir: :values.',
    'min' => [
        'array' => ':Attribute en az :min öğe içermelidir.',
        'file' => ':Attribute en az :min KB olmalıdır.',
        'numeric' => ':Attribute en az :min olmalıdır.',
        'string' => ':Attribute en az :min karakter olmalıdır.',
    ],
    'regex' => ':Attribute biçimi geçersiz.',
    'required' => ':Attribute zorunludur.',
    'required_without' => ':Attribute veya :values alanlarından biri zorunludur.',
    'string' => ':Attribute metin olmalıdır.',
    'uploaded' => ':Attribute yüklenemedi; dosya sunucunun yükleme sınırını aşıyor olabilir.',

    'custom' => [
        'file' => [
            'max' => 'CSV dosyası 50 MB sınırını aşıyor.',
            'mimes' => 'Yalnızca CSV dosyaları desteklenir.',
        ],
    ],

    'attributes' => [
        'constraints' => 'kısıtlar',
        'constraints.feature_count_max' => 'en çok özellik sayısı',
        'constraints.feature_count_min' => 'en az özellik sayısı',
        'constraints.row_count_max' => 'en çok satır sayısı',
        'constraints.row_count_min' => 'en az satır sayısı',
        'dataset_id' => 'veri seti',
        'email' => 'e-posta',
        'experiment_mode' => 'deney modu',
        'file' => 'CSV dosyası',
        'llm_mode' => 'LLM modu',
        'max_attempts' => 'maksimum deneme',
        'name' => 'ad',
        'password' => 'parola',
        'query' => 'analiz isteği',
        'random_seed' => 'rastgele tohum',
        'source' => 'kaynak',
        'source_id' => 'kaynak kimliği',
        'sources' => 'kaynaklar',
        'sources.*' => 'kaynak',
        'target' => 'hedef sütun',
        'task_type' => 'görev türü',
    ],
];
