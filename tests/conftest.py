import os

# JWT auth testlerinden önce set edilmesi gereken env değişkenleri.
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")

# LLM sağlayıcısını stub olarak zorla — .env'de gemini/openai tanımlı olsa bile
# otomatik test süiti gerçek API çağrısı yapmamalıdır (AI-03 bütçe tükenmesi riski).
# os.environ["LLM_PROVIDER"] yerine hard-assign: setdefault, shell'de set edilmiş
# ortam değişkenlerini geçmez; burada zorunlu güvence istiyoruz.
os.environ["LLM_PROVIDER"] = "stub"
