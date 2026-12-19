"""Hisse evreni: model bu adaylar arasından profile göre en iyi 25'i seçer.

Her satır: (Yahoo sembolü, haber aramasında kullanılacak isim, sektör)
Yeni hisse eklemek için listeye bir satır eklemen yeterli. Verisi gelmeyen sembol otomatik atlanır.
"""

TR = [
    ("AEFES.IS", "Anadolu Efes", "Gıda/İçecek"), ("AGHOL.IS", "Anadolu Grubu", "Holding"),
    ("AKBNK.IS", "Akbank", "Banka"), ("AKSA.IS", "Aksa Akrilik", "Kimya"),
    ("AKSEN.IS", "Aksa Enerji", "Enerji"), ("ALARK.IS", "Alarko Holding", "Holding"),
    ("ARCLK.IS", "Arcelik", "Dayanıklı tüketim"), ("ASELS.IS", "Aselsan", "Savunma"),
    ("ASTOR.IS", "Astor Enerji", "Enerji ekipmanı"), ("AYGAZ.IS", "Aygaz", "Enerji"),
    ("BIMAS.IS", "BIM Birlesik Magazalar", "Perakende"), ("BRSAN.IS", "Borusan Mannesmann", "Metal"),
    ("BRYAT.IS", "Borusan Yatirim", "Holding"), ("CCOLA.IS", "Coca-Cola Icecek", "Gıda/İçecek"),
    ("CIMSA.IS", "Cimsa", "Çimento"), ("DOAS.IS", "Dogus Otomotiv", "Otomotiv"),
    ("DOHOL.IS", "Dogan Holding", "Holding"), ("ECILC.IS", "Eczacibasi Ilac", "Sağlık"),
    ("EGEEN.IS", "Ege Endustri", "Otomotiv yan sanayi"), ("EKGYO.IS", "Emlak Konut", "GYO"),
    ("ENJSA.IS", "Enerjisa", "Enerji"), ("ENKAI.IS", "Enka Insaat", "İnşaat"),
    ("EREGL.IS", "Eregli Demir Celik", "Metal"), ("FROTO.IS", "Ford Otosan", "Otomotiv"),
    ("GARAN.IS", "Garanti BBVA", "Banka"), ("GESAN.IS", "Girisim Elektrik", "Enerji ekipmanı"),
    ("GUBRF.IS", "Gubre Fabrikalari", "Kimya"), ("HALKB.IS", "Halkbank", "Banka"),
    ("HEKTS.IS", "Hektas", "Kimya"), ("ISCTR.IS", "Is Bankasi", "Banka"),
    ("ISMEN.IS", "Is Yatirim", "Aracı kurum"), ("KCHOL.IS", "Koc Holding", "Holding"),
    ("KONTR.IS", "Kontrolmatik", "Teknoloji"), ("KOZAL.IS", "Koza Altin", "Madencilik"),
    ("KRDMD.IS", "Kardemir", "Metal"), ("LOGO.IS", "Logo Yazilim", "Teknoloji"),
    ("MAVI.IS", "Mavi Giyim", "Perakende"), ("MGROS.IS", "Migros", "Perakende"),
    ("MPARK.IS", "MLP Saglik", "Sağlık"), ("ODAS.IS", "Odas Elektrik", "Enerji"),
    ("OTKAR.IS", "Otokar", "Savunma"), ("OYAKC.IS", "Oyak Cimento", "Çimento"),
    ("PETKM.IS", "Petkim", "Kimya"), ("PGSUS.IS", "Pegasus Airlines", "Havayolu"),
    ("SAHOL.IS", "Sabanci Holding", "Holding"), ("SASA.IS", "Sasa Polyester", "Kimya"),
    ("SELEC.IS", "Selcuk Ecza", "Sağlık"), ("SISE.IS", "Sisecam", "Cam"),
    ("SKBNK.IS", "Sekerbank", "Banka"), ("SOKM.IS", "Sok Marketler", "Perakende"),
    ("TAVHL.IS", "TAV Havalimanlari", "Ulaştırma"), ("TCELL.IS", "Turkcell", "Telekom"),
    ("THYAO.IS", "Turkish Airlines", "Havayolu"), ("TKFEN.IS", "Tekfen Holding", "Holding"),
    ("TOASO.IS", "Tofas", "Otomotiv"), ("TSKB.IS", "TSKB Sinai Kalkinma", "Banka"),
    ("TTKOM.IS", "Turk Telekom", "Telekom"), ("TTRAK.IS", "Turk Traktor", "Otomotiv"),
    ("TUPRS.IS", "Tupras", "Enerji"), ("TURSG.IS", "Turkiye Sigorta", "Sigorta"),
    ("ULKER.IS", "Ulker", "Gıda/İçecek"), ("VAKBN.IS", "Vakifbank", "Banka"),
    ("VESBE.IS", "Vestel Beyaz Esya", "Dayanıklı tüketim"), ("VESTL.IS", "Vestel", "Dayanıklı tüketim"),
    ("YKBNK.IS", "Yapi Kredi", "Banka"), ("ZOREN.IS", "Zorlu Enerji", "Enerji"),
    ("ANSGR.IS", "Anadolu Sigorta", "Sigorta"), ("ALBRK.IS", "Albaraka Turk", "Banka"),
    ("KARSN.IS", "Karsan", "Otomotiv"), ("CANTE.IS", "Can2 Termik", "Enerji"),
]

US = [
    ("AAPL", "Apple", "Teknoloji"), ("MSFT", "Microsoft", "Yazılım/YZ"), ("NVDA", "Nvidia", "Yarı iletken/YZ"),
    ("GOOGL", "Alphabet Google", "Yazılım/YZ"), ("AMZN", "Amazon", "E-ticaret/Bulut"), ("META", "Meta Platforms", "Yazılım/YZ"),
    ("AVGO", "Broadcom", "Yarı iletken/YZ"), ("TSLA", "Tesla", "Otomotiv"), ("TSM", "TSMC", "Yarı iletken/YZ"),
    ("AMD", "Advanced Micro Devices", "Yarı iletken/YZ"), ("ORCL", "Oracle", "Yazılım/YZ"), ("CRM", "Salesforce", "Yazılım"),
    ("ADBE", "Adobe", "Yazılım"), ("INTC", "Intel", "Yarı iletken"), ("QCOM", "Qualcomm", "Yarı iletken"),
    ("TXN", "Texas Instruments", "Yarı iletken"), ("MU", "Micron Technology", "Yarı iletken/YZ"), ("AMAT", "Applied Materials", "Yarı iletken"),
    ("LRCX", "Lam Research", "Yarı iletken"), ("KLAC", "KLA Corporation", "Yarı iletken"), ("ASML", "ASML", "Yarı iletken"),
    ("ARM", "Arm Holdings", "Yarı iletken/YZ"), ("SMCI", "Super Micro Computer", "Donanım/YZ"), ("PLTR", "Palantir", "Yazılım/YZ"),
    ("SNOW", "Snowflake", "Yazılım"), ("NOW", "ServiceNow", "Yazılım"), ("IBM", "IBM", "Yazılım"),
    ("CSCO", "Cisco", "Ağ"), ("ANET", "Arista Networks", "Ağ/YZ"), ("DELL", "Dell Technologies", "Donanım/YZ"),
    ("MRVL", "Marvell Technology", "Yarı iletken/YZ"), ("NFLX", "Netflix", "Medya"), ("UBER", "Uber", "Platform"),
    ("SHOP", "Shopify", "E-ticaret"), ("PANW", "Palo Alto Networks", "Siber güvenlik"), ("CRWD", "CrowdStrike", "Siber güvenlik"),
    ("ZS", "Zscaler", "Siber güvenlik"), ("NET", "Cloudflare", "Siber güvenlik"), ("DDOG", "Datadog", "Yazılım"),
    ("MDB", "MongoDB", "Yazılım"), ("INTU", "Intuit", "Yazılım"), ("ADI", "Analog Devices", "Yarı iletken"),
    ("NXPI", "NXP Semiconductors", "Yarı iletken"), ("CDNS", "Cadence Design", "Yazılım"), ("SNPS", "Synopsys", "Yazılım"),
    ("WDAY", "Workday", "Yazılım"), ("COIN", "Coinbase", "Finans/Kripto"), ("JPM", "JPMorgan", "Banka"),
    ("V", "Visa", "Ödeme"), ("MA", "Mastercard", "Ödeme"), ("BRK-B", "Berkshire Hathaway", "Holding"),
    ("LLY", "Eli Lilly", "İlaç"), ("UNH", "UnitedHealth", "Sağlık"), ("JNJ", "Johnson & Johnson", "İlaç"),
    ("XOM", "Exxon Mobil", "Enerji"), ("WMT", "Walmart", "Perakende"), ("COST", "Costco", "Perakende"),
    ("PG", "Procter & Gamble", "Tüketim"), ("KO", "Coca-Cola", "Tüketim"), ("PEP", "PepsiCo", "Tüketim"),
    ("HD", "Home Depot", "Perakende"), ("BAC", "Bank of America", "Banka"), ("DIS", "Walt Disney", "Medya"),
    ("NKE", "Nike", "Tüketim"), ("MCD", "McDonald's", "Tüketim"), ("CAT", "Caterpillar", "Sanayi"),
    ("GE", "GE Aerospace", "Sanayi"), ("BA", "Boeing", "Sanayi"), ("AXP", "American Express", "Finans"),
    ("GS", "Goldman Sachs", "Finans"), ("MS", "Morgan Stanley", "Finans"), ("ABBV", "AbbVie", "İlaç"),
    ("MRK", "Merck", "İlaç"), ("PFE", "Pfizer", "İlaç"), ("TMO", "Thermo Fisher", "Sağlık"),
    ("ISRG", "Intuitive Surgical", "Sağlık"), ("BKNG", "Booking Holdings", "Seyahat"), ("VST", "Vistra", "Enerji/YZ altyapı"),
    ("CEG", "Constellation Energy", "Enerji/YZ altyapı"), ("VRT", "Vertiv", "YZ altyapı"), ("APP", "AppLovin", "Yazılım/YZ"),
]

MARKETS = {
    "TR": {"stocks": TR, "index": "XU100.IS", "index_name": "BIST100", "fx": None, "market_query": "Turkey economy",
           "lang_query": "sourcelang:turkish"},
    "US": {"stocks": US, "index": "SPY", "index_name": "S&P 500", "fx": "USDTRY=X", "market_query": "Wall Street stocks",
           "lang_query": "sourcelang:english"},
}

# ufuk anahtarı -> işlem günü. Kısa ufuklar haftalık, uzunlar aylık örneklemeyle eğitilir.
HORIZONS = {"1g": 1, "1h": 5, "1a": 21, "3a": 63, "6a": 126, "12a": 252}
HORIZON_LABELS = {"1g": "1 gün", "1h": "1 hafta", "1a": "1 ay", "3a": "3 ay", "6a": "6 ay", "12a": "12 ay"}
SHORT = {"1g", "1h"}


def names(market: str) -> dict[str, str]:
    return {t: n for t, n, _ in MARKETS[market]["stocks"]}


def sectors(market: str) -> dict[str, str]:
    return {t: s for t, _, s in MARKETS[market]["stocks"]}
