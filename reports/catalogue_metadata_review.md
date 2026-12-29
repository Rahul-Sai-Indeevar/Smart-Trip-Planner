# Catalogue Planning Metadata Coverage ? Review

**Status:** **Applied** to hosted Supabase on 2026-12-29. All 83 destinations now carry non-null `best_season`, `ideal_days`, `budget_tier` and `avg_food_cost_per_day` (30 `full` + 53 `standard`). The 53 `standard` profiles remain limited-details destinations: no hotels, activities, excursions, routes or schedules were added for them.

**Prepared:** 2026-12-29  
**Bundle:** `supabase/seed/catalogue_expansion/locations.jsonl` (58 rows: 5 unchanged pilot `full` rows + 53 updated `standard` rows)  
**Dry-run:** `ok: true`, 58/58 valid rows, 0 invalid, 58 update candidates, 0 insert candidates, 0 errors  
**Apply:** 1 chunk, 58 rows updated, 0 inserted, 0 errors.  
**Hosted verification:** 83/83 locations have complete planning metadata and coordinates; the 53 `standard` rows carry `last_verified_at: 2026-12-29`. A live coverage query over all 83 rows confirmed every destination has non-empty nearby and similar recommendation pools.

## Scope and methodology

- Every updated row keeps its English Wikipedia `source_url`, `CC BY-SA 4.0` licence metadata and sourced highlights; `last_verified_at` is `2026-12-29`.
- `best_season` values are conservative climate-based travel windows informed by the linked public climate/geography summaries (for example avoiding high monsoon or extreme summer/heat where practical; hill stations use spring and autumn windows). They are not weather guarantees.
- `ideal_days` is an editorial first-visit duration covering the city and its immediate highlights; `avg_food_cost_per_day` is a modest per-person food planning estimate in INR, and `budget_tier` reflects relative overall cost style. These are planning estimates, not live prices, hotel rates, transport fares or booking quotes.
- No hotel, activity, excursion, route, timetable, operator, train/flight number or OTA/aggregator inventory was added. `nearest_hub_slug` remains `null` on `standard` profiles; nearby recommendations use coordinates instead.
- `standard` profiles continue to show the limited-details notice, hide deep sections, and expose their licensed photos, sourced highlights and planning metadata.

**Tier mix (53 standard):** budget 28, midrange 25, premium 0.  
**Season windows (53 standard):** 7 distinct conservative windows.

## Updated standard profiles

| Slug | City | State | Region | Best season | Ideal days | Tier | Food/day (?) | Source |
|---|---|---|---|---|---:|---|---:|---|
| `ayodhya` | Ayodhya | Uttar Pradesh | North India | October–March | 2 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Ayodhya) |
| `chandigarh` | Chandigarh | Chandigarh | North India | October–March | 2 | `midrange` | 950 | [Wikipedia](https://en.wikipedia.org/wiki/Chandigarh) |
| `dehradun` | Dehradun | Uttarakhand | North India | October–March | 2 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Dehradun) |
| `dharamshala` | Dharamshala | Himachal Pradesh | North India | March–June, September–November | 3 | `midrange` | 900 | [Wikipedia](https://en.wikipedia.org/wiki/Dharamshala) |
| `haridwar` | Haridwar | Uttarakhand | North India | October–March | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Haridwar) |
| `jaisalmer` | Jaisalmer | Rajasthan | North India | October–March | 3 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Jaisalmer) |
| `leh` | Leh | Ladakh | North India | May–September | 4 | `midrange` | 1000 | [Wikipedia](https://en.wikipedia.org/wiki/Leh) |
| `lucknow` | Lucknow | Uttar Pradesh | North India | October–March | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Lucknow) |
| `manali` | Manali | Himachal Pradesh | North India | March–June, September–November | 3 | `midrange` | 950 | [Wikipedia](https://en.wikipedia.org/wiki/Manali,_Himachal_Pradesh) |
| `nainital` | Nainital | Uttarakhand | North India | March–June, September–November | 3 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Nainital) |
| `pushkar` | Pushkar | Rajasthan | North India | October–March | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Pushkar) |
| `shimla` | Shimla | Himachal Pradesh | North India | March–June, September–November | 3 | `midrange` | 950 | [Wikipedia](https://en.wikipedia.org/wiki/Shimla) |
| `srinagar` | Srinagar | Jammu and Kashmir | North India | April–October | 4 | `midrange` | 1000 | [Wikipedia](https://en.wikipedia.org/wiki/Srinagar) |
| `ahmedabad` | Ahmedabad | Gujarat | West India | October–March | 2 | `midrange` | 900 | [Wikipedia](https://en.wikipedia.org/wiki/Ahmedabad) |
| `aurangabad` | Aurangabad | Maharashtra | West India | October–February | 3 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Aurangabad) |
| `dwarka` | Dwarka | Gujarat | West India | October–March | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Dwarka) |
| `kolhapur` | Kolhapur | Maharashtra | West India | October–March | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Kolhapur) |
| `mahabaleshwar` | Mahabaleshwar | Maharashtra | West India | October–May | 3 | `midrange` | 950 | [Wikipedia](https://en.wikipedia.org/wiki/Mahabaleshwar) |
| `nashik` | Nashik | Maharashtra | West India | October–March | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Nashik) |
| `pune` | Pune | Maharashtra | West India | November–February | 2 | `midrange` | 950 | [Wikipedia](https://en.wikipedia.org/wiki/Pune) |
| `shirdi` | Shirdi | Maharashtra | West India | October–March | 1 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Shirdi) |
| `surat` | Surat | Gujarat | West India | November–February | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Surat) |
| `vadodara` | Vadodara | Gujarat | West India | November–February | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Vadodara) |
| `bhopal` | Bhopal | Madhya Pradesh | Central India | October–March | 2 | `midrange` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Bhopal) |
| `gwalior` | Gwalior | Madhya Pradesh | Central India | October–March | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Gwalior) |
| `indore` | Indore | Madhya Pradesh | Central India | October–March | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Indore) |
| `khajuraho` | Khajuraho | Madhya Pradesh | Central India | October–March | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Khajuraho) |
| `nagpur` | Nagpur | Maharashtra | Central India | October–March | 2 | `midrange` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Nagpur) |
| `raipur` | Raipur | Chhattisgarh | Central India | October–March | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Raipur) |
| `ujjain` | Ujjain | Madhya Pradesh | Central India | October–March | 2 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Ujjain) |
| `bodh-gaya` | Bodh Gaya | Bihar | East India | October–March | 2 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Bodh_Gaya) |
| `darjeeling` | Darjeeling | West Bengal | East India | March–June, September–November | 3 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Darjeeling) |
| `kolkata` | Kolkata | West Bengal | East India | October–February | 3 | `midrange` | 900 | [Wikipedia](https://en.wikipedia.org/wiki/Kolkata) |
| `konark` | Konark | Odisha | East India | October–March | 1 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Konark) |
| `patna` | Patna | Bihar | East India | October–March | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Patna) |
| `puri` | Puri | Odisha | East India | October–March | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Puri_(city)) |
| `ranchi` | Ranchi | Jharkhand | East India | October–March | 2 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Ranchi) |
| `gangtok` | Gangtok | Sikkim | Northeast India | March–June, September–November | 3 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Gangtok) |
| `imphal` | Imphal | Manipur | Northeast India | October–March | 2 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Imphal) |
| `shillong` | Shillong | Meghalaya | Northeast India | October–May | 3 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Shillong) |
| `alappuzha` | Alappuzha | Kerala | South India | October–March | 2 | `midrange` | 900 | [Wikipedia](https://en.wikipedia.org/wiki/Alappuzha) |
| `badami` | Badami | Karnataka | South India | October–March | 2 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Badami) |
| `gokarna` | Gokarna | Karnataka | South India | November–February | 3 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Gokarna,_Karnataka) |
| `kodaikanal` | Kodaikanal | Tamil Nadu | South India | March–June, September–November | 3 | `budget` | 800 | [Wikipedia](https://en.wikipedia.org/wiki/Kodaikanal) |
| `kozhikode` | Kozhikode | Kerala | South India | October–March | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Kozhikode) |
| `madikeri` | Madikeri | Karnataka | South India | October–March | 3 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Madikeri) |
| `mangaluru` | Mangaluru | Karnataka | South India | November–February | 2 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Mangaluru) |
| `thiruvananthapuram` | Thiruvananthapuram | Kerala | South India | October–March | 3 | `midrange` | 900 | [Wikipedia](https://en.wikipedia.org/wiki/Thiruvananthapuram) |
| `tiruchirappalli` | Tiruchirappalli | Tamil Nadu | South India | November–February | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Tiruchirappalli) |
| `tirupati` | Tirupati | Andhra Pradesh | South India | October–February | 2 | `budget` | 650 | [Wikipedia](https://en.wikipedia.org/wiki/Tirupati) |
| `udupi` | Udupi | Karnataka | South India | November–February | 2 | `budget` | 700 | [Wikipedia](https://en.wikipedia.org/wiki/Udupi) |
| `vijayawada` | Vijayawada | Andhra Pradesh | South India | November–February | 2 | `budget` | 750 | [Wikipedia](https://en.wikipedia.org/wiki/Vijayawada) |
| `visakhapatnam` | Visakhapatnam | Andhra Pradesh | South India | November–February | 3 | `midrange` | 850 | [Wikipedia](https://en.wikipedia.org/wiki/Visakhapatnam) |

## Follow-up boundary

These profiles remain `standard` until separately enriched with provenance-checked deep stay/activity/excursion rows and promoted to `full`. Any future metadata refresh should keep the same transparency: update `last_verified_at` only after reviewing the linked source and re-run the ingestion dry-run before applying.
