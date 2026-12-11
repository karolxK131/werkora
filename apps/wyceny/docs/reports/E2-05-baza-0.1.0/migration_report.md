# Raport kopii SQLite → PostgreSQL

- Wynik: **ZGODNE**
- Przebieg: `1f8313a59a034d65800dfc14a9de0206`, 2026-12-05T16:01:44.779419+00:00 → 2026-12-05T16:01:45.549599+00:00
- Źródło: `baza-0.1.0-demo-kopia.db`, SHA-256 przed = po: **True**
- Kopia przed importem: `wyceny-20261205-160144-przed-kopia-pg.db`
- Cel: `postgresql+psycopg://wyceny:***@127.0.0.1:5432/staging_e205`, schemat `e2a1b3c4d5f6`
- Projekty przeliczone silnikiem: 1 (różne: 0); wersje: 0 (różne: 0)
- Oferty PDF porównane bajt po bajcie: 0 (różne: 0)
- Różnice po kwantyzacji kwot (H-09): 0

| Tabela | Wiersze SQLite | Wiersze PostgreSQL | Suma kontrolna zgodna |
|---|---:|---:|---|
| assemblies | 33 | 33 | tak |
| clients | 1 | 1 | tak |
| company_settings | 1 | 1 | tak |
| difficulty_factors | 9 | 9 | tak |
| labor_norms | 30 | 30 | tak |
| labor_trades | 8 | 8 | tak |
| manufacturers | 0 | 0 | tak |
| markets | 2 | 2 | tak |
| material_categories | 74 | 74 | tak |
| project_templates | 9 | 9 | tak |
| suppliers | 2 | 2 | tak |
| users | 1 | 1 | tak |
| assembly_equipment | 0 | 0 | tak |
| assembly_labor | 56 | 56 | tak |
| audit_log | 0 | 0 | tak |
| materials | 93 | 93 | tak |
| projects | 1 | 1 | tak |
| assembly_materials | 97 | 97 | tak |
| material_prices | 186 | 186 | tak |
| project_sections | 8 | 8 | tak |
| project_versions | 0 | 0 | tak |
| estimate_items | 16 | 16 | tak |
| offers | 0 | 0 | tak |
| item_components | 75 | 75 | tak |
