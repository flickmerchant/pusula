"""Pusula - genel ayarlar.

Buradaki sembolleri/kodları değiştirerek takip edilen varlıkları ayarlayabilirsin.
"""

APP_NAME = "Pusula"
APP_SUBTITLE = "Kişisel yatırım karar destek sistemi"

# Dağılım motorunun kullandığı ana varlık sınıfları (hepsi TL bazında hesaplanır)
ASSETS = {
    "TL": "TL / Para Piyasası",
    "ALTIN": "Gram Altın",
    "BIST": "Türkiye Borsası (BIST100)",
    "ABD": "ABD Borsası (Nasdaq-100, TL)",
    "USD": "Dolar",
}

ASSET_COLORS = {
    "TL": "#6b7a8f",
    "ALTIN": "#d4a017",
    "BIST": "#c0392b",
    "ABD": "#2e86de",
    "USD": "#27ae60",
}

# Yahoo Finance sembolleri
YAHOO = {
    "USDTRY": "USDTRY=X",
    "EURTRY": "EURTRY=X",
    "GOLD_USD_OZ": "GC=F",
    "SILVER_USD_OZ": "SI=F",
    "BIST100": "XU100.IS",
    "NASDAQ100": "QQQ",
    "SP500": "SPY",
}

# Bölüm sayfalarında izlenen hisseler
BIST_WATCHLIST = ["THYAO.IS", "ASELS.IS", "BIMAS.IS", "KCHOL.IS", "TUPRS.IS", "GARAN.IS", "AKBNK.IS", "FROTO.IS"]
US_AI_WATCHLIST = ["NVDA", "MSFT", "GOOGL", "AMZN", "META", "AVGO", "TSM", "AMD"]

# TCMB EVDS seri kodları  (EVDS 3 üzerinden doğrulanmalı - ilk kurulumda kontrol edeceğiz)
EVDS_SERIES = {
    "TUFE": "TP.FG.J0",          # TÜFE (2003=100), aylık
    "FONLAMA": "TP.APIFON4",     # TCMB ağırlıklı ortalama fonlama maliyeti (%), günlük
}

# TEFAS'ta izlenecek fon kodları (sen kendi fonlarını Ayarlar'dan ekleyebilirsin)
TEFAS_FUNDS_DEFAULT = []

# Fed resmi RSS akışları
FED_FEEDS = {
    "Fed basın açıklamaları (para politikası)": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "Fed konuşmaları ve ifadeleri": "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml",
}

# Türkçe haber RSS akışları (çalışmayan olursa buradan değiştirilebilir)
TR_FEEDS = {
    "AA Ekonomi": "https://www.aa.com.tr/tr/rss/default?cat=ekonomi",
    "Bloomberg HT": "https://www.bloomberght.com/rss",
}

# Risk profilleri: her varlık için en fazla ağırlık ve TL'de tutulacak en az pay
RISK_PROFILES = {
    "Temkinli": {"min_tl": 0.40, "max_weight": 0.30, "label": "Düşüşleri sevmem"},
    "Dengeli": {"min_tl": 0.20, "max_weight": 0.40, "label": "Rahatsız olurum ama beklerim"},
    "Cesur": {"min_tl": 0.10, "max_weight": 0.50, "label": "Geçici düşüşleri kabul ederim"},
}
DEFAULT_RISK = "Cesur"

REBALANCE_MONTHS = 3       # 3 ayda bir yeniden dengeleme
MIN_TRAIN_MONTHS = 36      # Bir modelin karar vermeden önce görmesi gereken en az geçmiş
CACHE_TTL_SECONDS = 6 * 3600
