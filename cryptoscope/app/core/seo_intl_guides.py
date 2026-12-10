"""Localized BOFU & quantitative methodology guides (en, es, de, fr, pt-br) with HTML comparison tables."""

from __future__ import annotations

from typing import Any

INTL_GUIDES: dict[str, list[dict[str, Any]]] = {
    "en": [
        {
            "slug": "meanx-vs-tradingview-yahoo-finance",
            "title": "MEANX vs TradingView & Yahoo Finance for Quantitative Pairs Trading",
            "meta_desc": "Side-by-side comparison of MEANX, TradingView, and Yahoo Finance for cointegration testing, rolling 120d Z-score screening, and net-of-fees out-of-sample backtesting.",
            "kicker": "Comparison · BOFU",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Yahoo Finance and TradingView are built for single-ticker charts and news, not statistical arbitrage. "
                "When screening 84 crypto coins (3,486 pairs) or 50 US stocks (1,225 pairs), manual charting breaks down. "
                "Here is an objective feature comparison."
            ),
            "table": {
                "caption": "Quantitative Feature Matrix: MEANX vs TradingView vs Yahoo Finance",
                "headers": ["Capability", "MEANX Quant Lab", "TradingView", "Yahoo Finance"],
                "rows": [
                    ["Automated multi-thousand pair cointegration", "Yes (Engle-Granger daily across 4,600+ pairs)", "No (manual 2-ticker ratio charts only)", "No"],
                    ["Rolling 120-day hedge ratio & Z-score", "Built-in with AR(1) mean-reversion forecast", "Requires custom Pine Script per pair", "No"],
                    ["Halflife & multi-window stability (60/120/252d)", "Computed automatically for every pair", "No", "No"],
                    ["70/30 out-of-sample backtest with fees & funding", "Yes (4x 0.02% taker fee + 0.01%/8h funding)", "Single-asset Strategy Tester only", "No"],
                    ["Volatility regime filter (Normal / Elevated / Stress)", "Built-in market regime guard", "Manual indicator setup", "No"],
                ],
            },
            "sections": [
                {
                    "id": "why-stats-not-predictions",
                    "heading": "Statistics Over Subjective Price Targets",
                    "paragraphs": [
                        "Financial portals focus on analyst price targets and opinionated headlines. MEANX focuses strictly "
                        "on reproducible quantitative metrics: residual stationarity (Engle-Granger p-value), rolling Z-score "
                        "dispersion, mean-reversion speed (halflife), and honest out-of-sample net PnL.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Does MEANX replace TradingView for chart execution?", "a": "MEANX complements TradingView: use MEANX to screen thousands of pairs in 2 minutes and validate out-of-sample statistics, then execute on your preferred broker or exchange."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "eth"), ("stocks", "aapl"), ("stocks", "spy")],
        },
        {
            "slug": "cointegration-vs-correlation-pairs-trading",
            "title": "Cointegration vs Correlation: Why High-Correlation Pairs Still Break Down",
            "meta_desc": "Understand the mathematical difference between Pearson correlation and Engle-Granger cointegration, multiple-testing control (p <= 0.01), and rolling stability windows.",
            "kicker": "Methodology · Quant Lab",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Two assets can share a 0.92 Pearson correlation while drifting permanently apart. "
                "Statistical arbitrage requires a stationary spread — which is exactly what cointegration tests."
            ),
            "table": {
                "caption": "Pearson Correlation vs Engle-Granger Cointegration",
                "headers": ["Property", "Pearson Correlation", "Engle-Granger Cointegration"],
                "rows": [
                    ["Measures", "Co-movement of daily returns", "Stationarity of the hedged price spread"],
                    ["Guarantees mean reversion?", "No — spread can trend indefinitely", "Statistically tested via ADF on residuals"],
                    ["Multiple-testing control", "Prone to spurious pairs in large universes", "Strict p <= 0.01 (crypto) / p <= 0.05 (equities)"],
                    ["Regime breakdown detection", "Lags structural shifts", "Verified across 60/120/252-day rolling windows"],
                ],
            },
            "sections": [
                {
                    "id": "multiple-testing",
                    "heading": "Controlling False Positives Across 3,400+ Pairs",
                    "paragraphs": [
                        "Testing 3,486 crypto pairs at p <= 0.05 yields roughly 175 false positives purely by chance. "
                        "MEANX enforces p <= 0.01 on crypto and validates rolling sub-windows so broken historical relationships are filtered out automatically.",
                    ],
                },
            ],
            "faqs": [
                {"q": "What is a healthy halflife for a cointegrated pair?", "a": "Between 5 and 60 trading days. Shorter than 3 days is easily eaten by slippage; longer than 90 days ties up capital and accumulates funding costs."},
            ],
            "related_assets": [("crypto", "sol"), ("crypto", "avax"), ("stocks", "msft"), ("stocks", "nvda")],
        },
        {
            "slug": "z-score-and-halflife-explained",
            "title": "Rolling Z-Score & Halflife: A Quantitative Guide to Mean-Reversion Spreads",
            "meta_desc": "How rolling 120-day Z-score thresholds (±2.0), reversal-entry filters (z_turning), and Ornstein-Uhlenbeck halflife work together in MEANX.",
            "kicker": "Signals · Mean Reversion",
            "read_minutes": 4,
            "updated_at": "2026-12-10",
            "lead": (
                "Standardizing a hedged pair spread into a Z-score puts every crypto and equity pair on the same "
                "dimensionless scale, enabling disciplined entry, sizing, and exit rules."
            ),
            "table": {
                "caption": "Z-Score Regimes & Quantitative Interpretation",
                "headers": ["Z-Score Zone", "Statistical State", "Standard Pair Action"],
                "rows": [
                    ["Z >= +2.0", "Leg A stretched above Leg B (>2 std dev)", "Short A / Long B (subject to cointegration & turning)"],
                    ["Z <= -2.0", "Leg A stretched below Leg B (<-2 std dev)", "Long A / Short B (subject to cointegration & turning)"],
                    ["-0.5 to +0.5", "Spread reverted to 120-day equilibrium", "Take profit / flatten both legs"],
                    ["|Z| > 3.5", "Tail event / potential regime shift", "Risk review or stop-loss"],
                ],
            },
            "sections": [
                {
                    "id": "rolling-window",
                    "heading": "Why a 120-Day Rolling Window Beats Full-History Normalization",
                    "paragraphs": [
                        "Full-history mean and standard deviation go stale after macro or protocol shifts. "
                        "Refitting the hedge ratio and Z-score on a 120-day rolling window tracks the active market regime while preserving statistical sample size.",
                    ],
                },
            ],
            "faqs": [
                {"q": "What does the z_turning filter do?", "a": "If a spread is still widening aggressively against the mean-reversion direction, MEANX caps signal strength to 'Forming' to warn against catching a falling knife."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "link"), ("stocks", "jpm"), ("stocks", "xom")],
        },
        {
            "slug": "out-of-sample-backtesting-fees-funding",
            "title": "Honest Out-of-Sample Crypto & Equity Backtesting: Modeling Fees and Funding",
            "meta_desc": "Why naive in-sample backtests overstate pairs-trading returns and how MEANX models 70/30 out-of-sample splits, 4x taker fees, and 0.01%/8h perpetual funding.",
            "kicker": "Backtesting · Risk",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Most retail backtests ignore transaction friction and evaluate performance on the same data used to "
                "select the pair. MEANX enforces strict out-of-sample accounting."
            ),
            "table": {
                "caption": "Naive Backtest vs MEANX Out-of-Sample Model",
                "headers": ["Dimension", "Naive Backtest", "MEANX OOS Engine"],
                "rows": [
                    ["Data split", "100% in-sample (look-ahead bias)", "70% train / 30% unseen out-of-sample test"],
                    ["Execution fees", "0% or single-leg only", "4x taker fee (0.02% entry & exit on both legs)"],
                    ["Crypto funding", "Ignored", "0.01% per 8-hour funding interval modeled"],
                    ["Thin-market spikes", "Unfiltered exchange prints", "MEXC daily closes reconciled against Binance (>3% override)"],
                ],
            },
            "sections": [
                {
                    "id": "reconciliation",
                    "heading": "Protecting Signals From Illiquid Exchange Wicks",
                    "paragraphs": [
                        "Thin altcoin books occasionally print anomalous daily closes that fabricate artificial Z-score spikes. "
                        "MEANX cross-checks every MEXC daily close against Binance spot and overrides outliers exceeding 3%.",
                    ],
                },
            ],
            "faqs": [
                {"q": "What is OOS Net PnL?", "a": "Average percentage return per completed trade during the unseen 30% out-of-sample test window after deducting all taker fees and funding costs."},
            ],
            "related_assets": [("crypto", "eth"), ("crypto", "doge"), ("stocks", "qqq"), ("stocks", "gld")],
        },
    ],
    "es": [
        {
            "slug": "meanx-vs-tradingview-yahoo-finance",
            "title": "MEANX vs TradingView y Yahoo Finance para Trading Cuantitativo de Pares",
            "meta_desc": "Comparativa técnica de MEANX, TradingView y Yahoo Finance en cointegración, Z-score móvil de 120 días y backtesting out-of-sample neto de comisiones.",
            "kicker": "Comparativa · BOFU",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Yahoo Finance y TradingView están diseñados para gráficos individuales y noticias, no para arbitraje "
                "estadístico. Al evaluar miles de pares diarios en cripto y acciones, el análisis manual no escala."
            ),
            "table": {
                "caption": "Matriz Cuantitativa: MEANX vs TradingView vs Yahoo Finance",
                "headers": ["Capacidad", "MEANX Quant Lab", "TradingView", "Yahoo Finance"],
                "rows": [
                    ["Cointegración automática de miles de pares", "Sí (Engle-Granger diario en 4 600+ pares)", "No (solo ratios manuales)", "No"],
                    ["Hedge ratio y Z-score móvil 120d", "Integrado con pronóstico AR(1)", "Requiere Pine Script por par", "No"],
                    ["Halflife y estabilidad (60/120/252d)", "Calculado automáticamente", "No", "No"],
                    ["Backtest 70/30 neto de comisiones y funding", "Sí (4× 0.02% + 0.01%/8h funding)", "Solo estrategias de 1 activo", "No"],
                    ["Filtro de régimen de volatilidad", "Guardia automática (Normal / Elevated / Stress)", "Manual", "No"],
                ],
            },
            "sections": [
                {
                    "id": "stats-over-opinions",
                    "heading": "Estadística Reproducible en Lugar de Opiniones",
                    "paragraphs": [
                        "MEANX no publica recomendaciones financieras subjetivas: calcula estacionariedad de residuos, "
                        "dispersión Z-score, velocidad de reversión (halflife) y PnL neto out-of-sample.",
                    ],
                },
            ],
            "faqs": [
                {"q": "¿Puedo combinar MEANX con TradingView?", "a": "Sí: usa MEANX para filtrar miles de pares cointegrados en 2 minutos y TradingView para revisar niveles de ejecución."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "eth"), ("stocks", "aapl"), ("stocks", "spy")],
        },
        {
            "slug": "cointegration-vs-correlation-pairs-trading",
            "title": "Cointegración vs Correlación: Por Qué los Pares Correlacionados Fallan",
            "meta_desc": "Diferencia matemática entre correlación de Pearson y cointegración de Engle-Granger, control de falsos positivos (p <= 0.01) y ventanas de estabilidad.",
            "kicker": "Metodología · Quant Lab",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Dos activos pueden tener correlación 0.92 y separarse durante meses sin volver jamás. "
                "El arbitraje estadístico exige un spread estacionario: eso mide la cointegración."
            ),
            "table": {
                "caption": "Correlación de Pearson vs Cointegración de Engle-Granger",
                "headers": ["Propiedad", "Correlación de Pearson", "Cointegración de Engle-Granger"],
                "rows": [
                    ["Qué mide", "Dirección de retornos diarios", "Estacionariedad del spread cubierto"],
                    ["¿Garantiza reversión a la media?", "No — puede divergir indefinidamente", "Probado estadísticamente con test ADF"],
                    ["Control de pruebas múltiples", "Genera falsos pares en universos grandes", "Umbral estricto p <= 0.01 (cripto) / 0.05 (acciones)"],
                    ["Detección de ruptura", "Lenta ante cambios de régimen", "Validada en ventanas móviles 60/120/252d"],
                ],
            },
            "sections": [
                {
                    "id": "multiple-testing",
                    "heading": "Control de Falsos Positivos en 3 400+ Pares",
                    "paragraphs": [
                        "Al probar 3 486 pares cripto con p <= 0.05, unos 175 pasarían por puro azar. "
                        "MEANX aplica p <= 0.01 en cripto y exige estabilidad en ventanas móviles.",
                    ],
                },
            ],
            "faqs": [
                {"q": "¿Cuál es un halflife saludable?", "a": "Entre 5 y 60 días hábiles: menos de 3 días se consume en comisiones y más de 90 días inmoviliza capital."},
            ],
            "related_assets": [("crypto", "sol"), ("crypto", "avax"), ("stocks", "msft"), ("stocks", "nvda")],
        },
        {
            "slug": "z-score-and-halflife-explained",
            "title": "Z-Score Móvil y Halflife: Guía Cuantitativa de Reversión a la Media",
            "meta_desc": "Cómo funcionan los umbrales Z-score (±2.0) en ventana de 120 días, el filtro de giro z_turning y el cálculo de halflife en MEANX.",
            "kicker": "Señales · Reversión a la Media",
            "read_minutes": 4,
            "updated_at": "2026-12-10",
            "lead": (
                "Normalizar el spread cubierto en Z-score permite comparar cualquier par de cripto o acciones "
                "bajo reglas objetivas de entrada, tamaño y salida."
            ),
            "table": {
                "caption": "Zonas de Z-Score e Interpretación Cuantitativa",
                "headers": ["Zona Z-Score", "Estado Estadístico", "Acción Estándar"],
                "rows": [
                    ["Z >= +2.0", "Activo A extendido sobre B (>2σ)", "Corto A / Largo B (con cointegración válida)"],
                    ["Z <= -2.0", "Activo A descontado frente a B (<-2σ)", "Largo A / Corto B (con cointegración válida)"],
                    ["-0.5 a +0.5", "Spread de vuelta al equilibrio 120d", "Cierre de posición / toma de beneficios"],
                    ["|Z| > 3.5", "Evento extremo o ruptura estructural", "Revisión de riesgo o stop-loss"],
                ],
            },
            "sections": [
                {
                    "id": "rolling-window",
                    "heading": "Por Qué 120 Días Supera a la Historia Completa",
                    "paragraphs": [
                        "Una media histórica de varios años queda obsoleta tras cambios macroeconómicos. "
                        "Recalibrar beta y Z-score en 120 días refleja el régimen actual con solidez estadística.",
                    ],
                },
            ],
            "faqs": [
                {"q": "¿Qué hace el filtro z_turning?", "a": "Cuando el spread sigue abriéndose en contra, limita la fuerza de señal a 'Formándose' para evitar entradas prematuras."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "link"), ("stocks", "jpm"), ("stocks", "xom")],
        },
        {
            "slug": "out-of-sample-backtesting-fees-funding",
            "title": "Backtesting Out-of-Sample Honesto: Comisiones y Funding en Cripto y Acciones",
            "meta_desc": "Por qué los backtests ingenuos exageran ganancias y cómo MEANX modela división 70/30, 4× comisiones taker y funding 0.01%/8h.",
            "kicker": "Backtest · Riesgo",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "La mayoría de backtests minoristas omiten costes reales y evalúan en los mismos datos de ajuste. "
                "MEANX aplica contabilidad out-of-sample estricta."
            ),
            "table": {
                "caption": "Backtest Ingenuo vs Motor Out-of-Sample de MEANX",
                "headers": ["Dimensión", "Backtest Ingenuo", "Motor OOS MEANX"],
                "rows": [
                    ["División de datos", "100% in-sample (sobreajuste)", "70% entrenamiento / 30% prueba no vista"],
                    ["Comisiones", "0% o una sola pata", "4× taker fee (0.02% entrada y salida en ambas patas)"],
                    ["Funding perpetuo", "Ignorado", "0.01% por cada intervalo de 8 horas"],
                    ["Mechas en mercados finos", "Precios sin filtrar", "Cierres MEXC conciliados contra Binance (>3%)"],
                ],
            },
            "sections": [
                {
                    "id": "reconciliation",
                    "heading": "Protección Contra Anomalías de Liquidez",
                    "paragraphs": [
                        "En altcoins menos líquidas un cierre aislado puede falsear el Z-score. "
                        "MEANX compara diariamente cada cierre de MEXC contra Binance spot y corrige desviaciones superiores al 3%.",
                    ],
                },
            ],
            "faqs": [
                {"q": "¿Qué es el PnL Neto OOS?", "a": "Rendimiento porcentual promedio por operación en el 30% de datos fuera de muestra tras descontar comisiones y funding."},
            ],
            "related_assets": [("crypto", "eth"), ("crypto", "doge"), ("stocks", "qqq"), ("stocks", "gld")],
        },
    ],
    "de": [
        {
            "slug": "meanx-vs-tradingview-yahoo-finance",
            "title": "MEANX vs TradingView & Yahoo Finance für Quantitatives Pairs Trading",
            "meta_desc": "Objektiver Vergleich von MEANX, TradingView und Yahoo Finance bei Kointegrationstests, 120-Tage-Z-Score-Screening und Netto-Out-of-Sample-Backtesting.",
            "kicker": "Vergleich · BOFU",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Yahoo Finance und TradingView sind für Einzelcharts und Nachrichten gebaut, nicht für statistische "
                "Arbitrage. Bei tausenden täglichen Krypto- und Aktienpaaren stößt manuelle Chartanalyse an Grenzen."
            ),
            "table": {
                "caption": "Funktionsvergleich: MEANX vs TradingView vs Yahoo Finance",
                "headers": ["Funktion", "MEANX Quant-Labor", "TradingView", "Yahoo Finance"],
                "rows": [
                    ["Automatische Kointegration tausender Paare", "Ja (Engle-Granger täglich über 4.600+ Paare)", "Nein (nur manuelle Ratio-Charts)", "Nein"],
                    ["Rollierendes 120T Hedge-Ratio & Z-Score", "Integriert mit AR(1)-Prognose", "Nur per eigenem Pine Script", "Nein"],
                    ["Halflife & Stabilität (60/120/252T)", "Automatisch berechnet", "Nein", "Nein"],
                    ["70/30 Out-of-Sample-Backtest nach Gebühren", "Ja (4× 0,02% + 0,01%/8h Funding)", "Nur Einzelwert-Strategietester", "Nein"],
                    ["Volatilitätsregime-Filter", "Integriert (Normal / Elevated / Stress)", "Manuell", "Nein"],
                ],
            },
            "sections": [
                {
                    "id": "stats-over-opinions",
                    "heading": "Statistik statt subjektiver Kursziele",
                    "paragraphs": [
                        "MEANX liefert reproduzierbare Kennzahlen statt Marktmeinungen: Engle-Granger p-Werte, "
                        "rollierende Z-Scores, Halbwertszeiten und ehrliche Netto-Backtests.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Ergänzt MEANX TradingView?", "a": "Ja — finden Sie kointegrierte Paare in 2 Minuten mit MEANX und nutzen Sie TradingView optional für die Orderausführung."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "eth"), ("stocks", "aapl"), ("stocks", "spy")],
        },
        {
            "slug": "cointegration-vs-correlation-pairs-trading",
            "title": "Kointegration vs Korrelation: Warum korrelierte Paare auseinanderlaufen",
            "meta_desc": "Mathematischer Unterschied zwischen Pearson-Korrelation und Engle-Granger-Kointegration, p <= 0.01 Kontrolle und Stabilitätsfenstern.",
            "kicker": "Methodik · Quant-Labor",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Zwei Assets können eine Korrelation von 0,92 aufweisen und dennoch monatelang auseinanderdriften. "
                "Statistische Arbitrage verlangt einen stationären Spread — genau das prüft Kointegration."
            ),
            "table": {
                "caption": "Pearson-Korrelation vs Engle-Granger-Kointegration",
                "headers": ["Eigenschaft", "Pearson-Korrelation", "Engle-Granger-Kointegration"],
                "rows": [
                    ["Messgröße", "Gleichlauf täglicher Renditen", "Stationarität des gehedgten Spreads"],
                    ["Garantiert Mean-Reversion?", "Nein — dauerhafter Drift möglich", "Statistisch via ADF-Test geprüft"],
                    ["Schutz vor Zufallstreffern", "Schwach bei großen Universen", "Striktes p <= 0,01 (Krypto) / 0,05 (Aktien)"],
                    ["Strukturbruch-Erkennung", "Verzögert", "Rollierende Prüfung über 60/120/252 Tage"],
                ],
            },
            "sections": [
                {
                    "id": "multiple-testing",
                    "heading": "Kontrolle multiplen Testens über 3.400+ Paare",
                    "paragraphs": [
                        "Bei 3.486 Krypto-Paaren erzeugt p <= 0,05 rund 175 Zufallstreffer. "
                        "MEANX setzt daher p <= 0,01 auf Krypto ein und prüft zusätzliche Zeitfenster.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Welche Halflife ist ideal?", "a": "Zwischen 5 und 60 Handelstagen — kurz genug gegen Funding-Kosten, lang genug gegen Slippage."},
            ],
            "related_assets": [("crypto", "sol"), ("crypto", "avax"), ("stocks", "msft"), ("stocks", "nvda")],
        },
        {
            "slug": "z-score-and-halflife-explained",
            "title": "Rollierender Z-Score & Halflife: Leitfaden für Mean-Reversion-Spreads",
            "meta_desc": "Wie 120-Tage-Z-Score-Schwellen (±2,0), der z_turning-Filter und die Halbwertszeit im MEANX-Terminal zusammenspielen.",
            "kicker": "Signale · Mean Reversion",
            "read_minutes": 4,
            "updated_at": "2026-12-10",
            "lead": (
                "Die Standardisierung eines Spreads in einen Z-Score bringt Krypto- und Aktienpaare auf eine "
                "einheitliche Skala für disziplinierte Ein- und Ausstiegsregeln."
            ),
            "table": {
                "caption": "Z-Score-Zonen & Quantitative Einordnung",
                "headers": ["Z-Score-Zone", "Statistischer Zustand", "Standard-Paaraktion"],
                "rows": [
                    ["Z >= +2,0", "Asset A überdehnt gegen B (>2σ)", "Short A / Long B (bei stabiler Kointegration)"],
                    ["Z <= -2,0", "Asset A unterbewertet gegen B (<-2σ)", "Long A / Short B (bei stabiler Kointegration)"],
                    ["-0,5 bis +0,5", "Spread im 120T-Gleichgewicht", "Gewinnmitnahme / Position schließen"],
                    ["|Z| > 3,5", "Extremereignis / möglicher Regimewechsel", "Risikoprüfung oder Stop-Loss"],
                ],
            },
            "sections": [
                {
                    "id": "rolling-window",
                    "heading": "Warum ein 120-Tage-Fenster besser reagiert",
                    "paragraphs": [
                        "Mehrjährige Durchschnittswerte veralten nach Regimewechseln. "
                        "Ein rollierendes 120-Tage-Fenster bleibt statistisch robust und bildet das aktuelle Gleichgewicht ab.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Wozu dient z_turning?", "a": "Wenn sich der Spread noch aktiv ausweitet, deckelt MEANX die Signalstärke als Warnung vor verfrühtem Einstieg."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "link"), ("stocks", "jpm"), ("stocks", "xom")],
        },
        {
            "slug": "out-of-sample-backtesting-fees-funding",
            "title": "Ehrliches Out-of-Sample-Backtesting: Gebühren & Funding korrekt modellieren",
            "meta_desc": "Warum naive Backtests täuschen und wie MEANX 70/30-Splits, 4× Taker-Gebühren und 0,01%/8h Funding abbildet.",
            "kicker": "Backtest · Risiko",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Naive Backtests ignorieren Handelskosten und testen auf denselben Daten, auf denen das Paar gewählt wurde. "
                "MEANX erzwingt strikte Out-of-Sample-Auswertung."
            ),
            "table": {
                "caption": "Naiver Backtest vs MEANX Out-of-Sample-Engine",
                "headers": ["Kriterium", "Naiver Backtest", "MEANX OOS-Engine"],
                "rows": [
                    ["Datenaufteilung", "100% In-Sample (Overfitting)", "70% Training / 30% ungesehener Out-of-Sample-Test"],
                    ["Gebühren", "0% oder nur ein Leg", "4× Taker-Gebühr (0,02% Ein- & Ausstieg je Leg)"],
                    ["Krypto-Funding", "Ignoriert", "0,01% pro 8-Stunden-Intervall eingerechnet"],
                    ["Illiquide Spikes", "Ungefiltert", "MEXC-Schlusskurse gegen Binance abgeglichen (>3%)"],
                ],
            },
            "sections": [
                {
                    "id": "reconciliation",
                    "heading": "Schutz vor Ausreißern auf dünnen Märkten",
                    "paragraphs": [
                        "Einzelne illiquide Schlusskurse erzeugen künstliche Z-Score-Signale. "
                        "MEANX gleicht jeden MEXC-Tagesschlusskurs gegen Binance Spot ab und korrigiert Abweichungen über 3%.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Was zeigt der OOS Netto-PnL?", "a": "Die durchschnittliche prozentuale Rendite pro Trade in der ungesehenen 30%-Testphase nach Abzug aller Gebühren und Funding-Kosten."},
            ],
            "related_assets": [("crypto", "eth"), ("crypto", "doge"), ("stocks", "qqq"), ("stocks", "gld")],
        },
    ],
    "fr": [
        {
            "slug": "meanx-vs-tradingview-yahoo-finance",
            "title": "MEANX vs TradingView et Yahoo Finance pour le Pairs Trading Quantitatif",
            "meta_desc": "Comparatif objectif de MEANX, TradingView et Yahoo Finance : cointégration, Z-score glissant 120j et backtesting out-of-sample net de frais.",
            "kicker": "Comparatif · BOFU",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Yahoo Finance et TradingView excellent pour les graphiques unitaires, pas pour l'arbitrage statistique. "
                "Surveiller 4 600+ paires par jour exige un moteur quantitatif dédié."
            ),
            "table": {
                "caption": "Tableau Comparatif : MEANX vs TradingView vs Yahoo Finance",
                "headers": ["Fonctionnalité", "MEANX Labo Quant", "TradingView", "Yahoo Finance"],
                "rows": [
                    ["Cointégration auto sur milliers de paires", "Oui (Engle-Granger quotidien sur 4 600+ paires)", "Non (ratios manuels uniquement)", "Non"],
                    ["Hedge ratio & Z-score glissant 120j", "Intégré avec prévision AR(1)", "Script Pine requis par paire", "Non"],
                    ["Halflife & stabilité (60/120/252j)", "Calculé automatiquement", "Non", "Non"],
                    ["Backtest 70/30 net de frais et funding", "Oui (4× 0,02% + 0,01%/8h funding)", "Mono-actif uniquement", "Non"],
                    ["Filtre de régime de volatilité", "Automatique (Normal / Elevated / Stress)", "Manuel", "Non"],
                ],
            },
            "sections": [
                {
                    "id": "stats-over-opinions",
                    "heading": "Des Statistiques Vérifiables Plutôt que des Prédictions",
                    "paragraphs": [
                        "MEANX remplace les opinions par des preuves statistiques : p-value d'Engle-Granger, "
                        "dispersion Z-score, demi-vie et PnL net hors échantillon.",
                    ],
                },
            ],
            "faqs": [
                {"q": "MEANX remplace-t-il TradingView ?", "a": "Il le complète : MEANX filtre des milliers de paires cointégrées en 2 minutes, puis vous exécutez sur votre courtier ou exchange habituel."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "eth"), ("stocks", "aapl"), ("stocks", "spy")],
        },
        {
            "slug": "cointegration-vs-correlation-pairs-trading",
            "title": "Cointégration vs Corrélation : Pourquoi les Paires Corrélées Divergent",
            "meta_desc": "Différence mathématique entre corrélation de Pearson et cointégration d'Engle-Granger, contrôle p <= 0,01 et fenêtres de stabilité.",
            "kicker": "Méthodologie · Labo Quant",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Deux actifs corrélés à 0,92 peuvent diverger durablement sans jamais converger. "
                "L'arbitrage statistique repose sur la stationnarité du spread, testée par la cointégration."
            ),
            "table": {
                "caption": "Corrélation de Pearson vs Cointégration d'Engle-Granger",
                "headers": ["Propriété", "Corrélation de Pearson", "Cointégration d'Engle-Granger"],
                "rows": [
                    ["Mesure", "Direction des rendements quotidiens", "Stationnarité du spread couvert"],
                    ["Garantit un retour à la moyenne ?", "Non — dérive infinie possible", "Testée statistiquement par ADF"],
                    ["Contrôle des faux positifs", "Faible sur grands univers", "Seuil strict p <= 0,01 (crypto) / 0,05 (actions)"],
                    ["Détection de rupture", "Tardive", "Vérifiée sur fenêtres 60/120/252 jours"],
                ],
            },
            "sections": [
                {
                    "id": "multiple-testing",
                    "heading": "Maîtriser le Biais de Tests Multiples",
                    "paragraphs": [
                        "Sur 3 486 paires crypto, un seuil p <= 0,05 produirait ~175 faux positifs par hasard. "
                        "MEANX impose p <= 0,01 en crypto et vérifie la stabilité sur sous-fenêtres.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Quel est un bon halflife ?", "a": "Entre 5 et 60 jours de bourse : suffisant pour couvrir les frais tout en limitant le coût de portage."},
            ],
            "related_assets": [("crypto", "sol"), ("crypto", "avax"), ("stocks", "msft"), ("stocks", "nvda")],
        },
        {
            "slug": "z-score-and-halflife-explained",
            "title": "Z-Score Glissant et Halflife : Guide Quantitatif du Retour à la Moyenne",
            "meta_desc": "Comment utiliser les seuils Z-score (±2,0) sur 120 jours, le filtre z_turning et le halflife dans MEANX.",
            "kicker": "Signaux · Mean Reversion",
            "read_minutes": 4,
            "updated_at": "2026-12-10",
            "lead": (
                "Standardiser un spread couvert en Z-score place chaque paire sur une échelle commune "
                "pour appliquer des règles rigoureuses d'entrée et de sortie."
            ),
            "table": {
                "caption": "Zones de Z-Score et Interprétation Quantitative",
                "headers": ["Zone Z-Score", "État Statistique", "Action Standard"],
                "rows": [
                    ["Z >= +2,0", "Actif A surévalué face à B (>2σ)", "Vente A / Achat B (si cointégration valide)"],
                    ["Z <= -2,0", "Actif A sous-évalué face à B (<-2σ)", "Achat A / Vente B (si cointégration valide)"],
                    ["-0,5 à +0,5", "Spread revenu à l'équilibre 120j", "Prise de profit / clôture"],
                    ["|Z| > 3,5", "Événement extrême / changement de régime", "Revue du risque ou stop-loss"],
                ],
            },
            "sections": [
                {
                    "id": "rolling-window",
                    "heading": "Pourquoi la Fenêtre Glissante de 120 Jours",
                    "paragraphs": [
                        "Une moyenne historique pluriannuelle devient obsolète après un changement de régime. "
                        "Le recalcul sur 120 jours suit l'équilibre actuel sans perdre en robustesse.",
                    ],
                },
            ],
            "faqs": [
                {"q": "À quoi sert z_turning ?", "a": "Si le spread continue de s'écarter contre le retour à la moyenne, MEANX plafonne la force du signal pour éviter une entrée trop précoce."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "link"), ("stocks", "jpm"), ("stocks", "xom")],
        },
        {
            "slug": "out-of-sample-backtesting-fees-funding",
            "title": "Backtest Out-of-Sample Honnête : Modéliser Frais et Funding",
            "meta_desc": "Pourquoi les backtests naïfs surestiment les gains et comment MEANX modélise le split 70/30, 4× frais taker et 0,01%/8h de funding.",
            "kicker": "Backtest · Risque",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Un backtest sans frais ni séparation hors échantillon masque le surapprentissage. "
                "MEANX intègre les frictions réelles sur chaque paire."
            ),
            "table": {
                "caption": "Backtest Naïf vs Moteur Out-of-Sample MEANX",
                "headers": ["Dimension", "Backtest Naïf", "Moteur OOS MEANX"],
                "rows": [
                    ["Découpage", "100% in-sample (surapprentissage)", "70% entraînement / 30% test hors échantillon"],
                    ["Frais d'exécution", "0% ou une seule jambe", "4× frais taker (0,02% entrée & sortie sur 2 jambes)"],
                    ["Funding crypto", "Ignoré", "0,01% par tranche de 8 heures"],
                    ["Mèches illiquides", "Non filtrées", "Clôtures MEXC vérifiées contre Binance (>3%)"],
                ],
            },
            "sections": [
                {
                    "id": "reconciliation",
                    "heading": "Fiabiliser les Données sur les Altcoins",
                    "paragraphs": [
                        "Les clôtures isolées sur carnets peu liquides faussent le Z-score. "
                        "MEANX compare chaque clôture MEXC au spot Binance et corrige tout écart supérieur à 3%.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Qu'est-ce que le PnL Net OOS ?", "a": "Le rendement moyen par trade sur la période test de 30% non vue, net de frais taker et de funding."},
            ],
            "related_assets": [("crypto", "eth"), ("crypto", "doge"), ("stocks", "qqq"), ("stocks", "gld")],
        },
    ],
    "pt-br": [
        {
            "slug": "meanx-vs-tradingview-yahoo-finance",
            "title": "MEANX vs TradingView e Yahoo Finance para Long & Short Quantitativo",
            "meta_desc": "Comparativo técnico entre MEANX, TradingView e Yahoo Finance em cointegração, Z-score móvel de 120 dias e backtest out-of-sample líquido de taxas.",
            "kicker": "Comparativo · BOFU",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Yahoo Finance e TradingView são ótimos para gráficos isolados, mas não foram feitos para arbitragem "
                "estatística. Testar mais de 4.600 pares por dia exige um laboratório quantitativo automatizado."
            ),
            "table": {
                "caption": "Comparativo Quantitativo: MEANX vs TradingView vs Yahoo Finance",
                "headers": ["Recurso", "MEANX Lab Quant", "TradingView", "Yahoo Finance"],
                "rows": [
                    ["Cointegração automática de milhares de pares", "Sim (Engle-Granger diário em 4.600+ pares)", "Não (apenas gráficos manuais)", "Não"],
                    ["Hedge ratio e Z-score móvel 120d", "Integrado com previsão AR(1)", "Exige Pine Script por par", "Não"],
                    ["Halflife e estabilidade (60/120/252d)", "Calculado automaticamente", "Não", "Não"],
                    ["Backtest 70/30 líquido de taxas e funding", "Sim (4× 0,02% + 0,01%/8h funding)", "Apenas ativo único", "Não"],
                    ["Filtro de regime de volatilidade", "Automático (Normal / Elevated / Stress)", "Manual", "Não"],
                ],
            },
            "sections": [
                {
                    "id": "stats-over-opinions",
                    "heading": "Estatística Verificável em Vez de Palpites",
                    "paragraphs": [
                        "O MEANX não publica recomendações subjetivas: entrega p-value de Engle-Granger, "
                        "dispersão Z-score, meia-vida e PnL líquido out-of-sample.",
                    ],
                },
            ],
            "faqs": [
                {"q": "O MEANX funciona junto com o TradingView?", "a": "Sim: use o MEANX para filtrar milhares de pares cointegrados em 2 minutos e execute na sua corretora ou exchange favorita."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "eth"), ("stocks", "aapl"), ("stocks", "spy")],
        },
        {
            "slug": "cointegration-vs-correlation-pairs-trading",
            "title": "Cointegração vs Correlação: Por Que Pares Correlacionados Falham no Long & Short",
            "meta_desc": "Diferença matemática entre correlação de Pearson e cointegração de Engle-Granger, controle de falsos positivos (p <= 0,01) e janelas móveis.",
            "kicker": "Metodologia · Lab Quant",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Dois ativos com correlação 0,92 podem abrir distância por meses sem retornar à média. "
                "O Long & Short quantitativo depende da estacionariedade do spread — validada pela cointegração."
            ),
            "table": {
                "caption": "Correlação de Pearson vs Cointegração de Engle-Granger",
                "headers": ["Propriedade", "Correlação de Pearson", "Cointegração de Engle-Granger"],
                "rows": [
                    ["O que mede", "Direção dos retornos diários", "Estacionariedade do spread hedgeado"],
                    ["Garante retorno à média?", "Não — spread pode divergir sem limite", "Testado estatisticamente via ADF"],
                    ["Controle de testes múltiplos", "Muitos falsos pares em grandes bases", "Rigidez p <= 0,01 (cripto) / 0,05 (ações)"],
                    ["Detecção de quebra", "Lenta", "Validada em janelas móveis 60/120/252d"],
                ],
            },
            "sections": [
                {
                    "id": "multiple-testing",
                    "heading": "Controle de Falsos Positivos em 3.400+ Pares",
                    "paragraphs": [
                        "Testar 3.486 pares cripto com p <= 0,05 geraria ~175 falsos positivos por acaso. "
                        "O MEANX exige p <= 0,01 em cripto e estabilidade em janelas deslizantes.",
                    ],
                },
            ],
            "faqs": [
                {"q": "Qual o halflife ideal?", "a": "Entre 5 e 60 pregões: evita que custos comam o lucro e não deixa o capital preso por meses."},
            ],
            "related_assets": [("crypto", "sol"), ("crypto", "avax"), ("stocks", "msft"), ("stocks", "nvda")],
        },
        {
            "slug": "z-score-and-halflife-explained",
            "title": "Z-Score Móvel e Halflife: Guia Quantitativo de Retorno à Média",
            "meta_desc": "Como funcionam os gatilhos Z-score (±2,0) em janela de 120 dias, o filtro z_turning e o cálculo de halflife no MEANX.",
            "kicker": "Sinais · Retorno à Média",
            "read_minutes": 4,
            "updated_at": "2026-12-10",
            "lead": (
                "Padronizar o spread em Z-score coloca qualquer par de cripto ou ações na mesma escala "
                "para decisões objetivas de entrada e saída."
            ),
            "table": {
                "caption": "Zonas de Z-Score e Interpretação Quantitativa",
                "headers": ["Zona Z-Score", "Estado Estatístico", "Ação Padrão"],
                "rows": [
                    ["Z >= +2,0", "Ativo A esticado acima de B (>2σ)", "Venda A / Compra B (com cointegração válida)"],
                    ["Z <= -2,0", "Ativo A descontado abaixo de B (<-2σ)", "Compra A / Venda B (com cointegração válida)"],
                    ["-0,5 a +0,5", "Spread de volta ao equilíbrio de 120d", "Realização de lucro / zeragem"],
                    ["|Z| > 3,5", "Evento extremo ou mudança de regime", "Revisão de risco ou stop-loss"],
                ],
            },
            "sections": [
                {
                    "id": "rolling-window",
                    "heading": "Por Que a Janela Móvel de 120 Dias",
                    "paragraphs": [
                        "Médias históricas longas ficam defasadas após mudanças de cenário. "
                        "Recalibrar hedge ratio e Z-score em 120 dias acompanha o regime atual com robustez.",
                    ],
                },
            ],
            "faqs": [
                {"q": "O que faz o filtro z_turning?", "a": "Quando o spread continua abrindo contra a reversão, o MEANX limita a força do sinal para evitar entradas prematuras."},
            ],
            "related_assets": [("crypto", "btc"), ("crypto", "link"), ("stocks", "jpm"), ("stocks", "xom")],
        },
        {
            "slug": "out-of-sample-backtesting-fees-funding",
            "title": "Backtest Out-of-Sample Honesto: Modelando Taxas e Funding",
            "meta_desc": "Por que backtests ingênuos inflam retornos e como o MEANX modela split 70/30, 4× taxas taker e funding de 0,01%/8h.",
            "kicker": "Backtest · Risco",
            "read_minutes": 5,
            "updated_at": "2026-12-10",
            "lead": (
                "Backtests sem custos reais e sem separação fora da amostra escondem overfitting. "
                "O MEANX aplica contabilidade out-of-sample rigorosa."
            ),
            "table": {
                "caption": "Backtest Ingênuo vs Motor Out-of-Sample MEANX",
                "headers": ["Dimensão", "Backtest Ingênuo", "Motor OOS MEANX"],
                "rows": [
                    ["Divisão de dados", "100% in-sample (overfitting)", "70% treino / 30% teste fora da amostra"],
                    ["Taxas", "0% ou apenas uma ponta", "4× taxa taker (0,02% entrada e saída nas duas pontas)"],
                    ["Funding cripto", "Ignorado", "0,01% a cada intervalo de 8 horas"],
                    ["Picos em livros finos", "Sem filtro", "Fechamentos MEXC conciliados com Binance (>3%)"],
                ],
            },
            "sections": [
                {
                    "id": "reconciliation",
                    "heading": "Proteção Contra Distorções de Liquidez",
                    "paragraphs": [
                        "Fechamentos anômalos em altcoins menos líquidas podem fabricar falsos Z-scores. "
                        "O MEANX cruza diariamente cada fechamento MEXC com a Binance e corrige desvios acima de 3%.",
                    ],
                },
            ],
            "faqs": [
                {"q": "O que é PnL Líquido OOS?", "a": "Retorno percentual médio por operação na janela de teste de 30% não vista, já descontando taxas taker e funding."},
            ],
            "related_assets": [("crypto", "eth"), ("crypto", "doge"), ("stocks", "qqq"), ("stocks", "gld")],
        },
    ],
}


def list_intl_guides(locale: str) -> list[dict[str, Any]]:
    return INTL_GUIDES.get(locale, INTL_GUIDES["en"])


def get_intl_guide(locale: str, slug: str) -> dict[str, Any] | None:
    for item in list_intl_guides(locale):
        if item["slug"] == slug:
            return item
    return None
