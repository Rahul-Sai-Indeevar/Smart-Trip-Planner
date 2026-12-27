# Catalogue Enrichment Pilot — Review

**Status:** **Applied** to hosted Supabase on 2026-12-27 after approval. The hosted catalogue now has 30 `full` and 53 `standard` destinations (83 total). The 5 pilot cities below were promoted to `full` with their curated stays, activities, excursions and route links; the other 53 `standard` destinations keep their highlights, licensed photos and limited-details notice.

**Prepared:** 2026-12-27
**Bundle:** `supabase/seed/catalogue_pilot/`
**Dry-run result:** `ok: true`, 67/67 valid rows, 0 invalid, 5 location update candidates and 62 insert candidates.
**Apply result:** 5 chunks, 67 rows applied (5 location updates, 62 inserts: 10 stay categories, 20 activities, 22 directed route rows and 10 nearby excursions), 5 nearest hubs linked, 0 errors.

## Scope

This pilot promoted five `standard` cities to `full` after approval. Every deep row is linked to a specific English Wikipedia article (CC BY-SA 4.0, `https://creativecommons.org/licenses/by-sa/4.0/`) and carries `last_verified_at: 2026-12-27`. Descriptions paraphrase the linked pages; no OTA, aggregator, live timetable or booking inventory was copied.

Stay rows are generic categories, not specific bookable properties. Activity and stay costs, route costs/times, excursion distances/travel times and visit durations are **indicative planning estimates**; fees left as `Not stated` are intentionally unclaimed until confirmed.

| City | Change | Best season | Ideal days | Tier | Food/day | Hub | Stays | Activities | Excursions | Routes |
|---|---|---|---:|---|---:|---|---:|---:|---:|---:|
| `amritsar` | `standard` → `full` | October–March | 2 | `midrange` | ₹850 | `delhi` | 2 | 4 | 2 | 6 |
| `varanasi` | `standard` → `full` | October–March | 3 | `budget` | ₹750 | `orchha` | 2 | 4 | 2 | 4 |
| `udaipur` | `standard` → `full` | September–March | 3 | `midrange` | ₹950 | `jaipur` | 2 | 4 | 2 | 4 |
| `jodhpur` | `standard` → `full` | October–March | 2 | `midrange` | ₹900 | `jaipur` | 2 | 4 | 2 | 4 |
| `rishikesh` | `standard` → `full` | September–March | 2 | `budget` | ₹750 | `delhi` | 2 | 4 | 2 | 4 |

**Totals:** 5 location updates, 10 stay categories, 20 activities, 22 directed route rows (11 bidirectional route/mode pairs), and 10 nearby excursions. No `service_patterns` are added: the 102 existing indicative patterns remain unchanged, and the new routes are cost/time estimates only, not schedules.

## Spot-check notes recorded before apply

1. **Rishikesh bridge access:** Wikipedia states Lakshman Jhula has been closed to traffic since 2020 and Ram Jhula was completely closed as of 2025. The applied pilot does not use either bridge as a crossing activity, adds access caveats to both existing Rishikesh highlights, and only suggests viewing Lakshman Jhula from the riverfront. Revisit the wording if access changes.
2. **Seasonal windows:** October–March for Amritsar, Varanasi and Jodhpur; September–March for Udaipur and Rishikesh; Harike Wetland uses November–March for migratory birds. These are conservative windows derived from climate and site summaries, not guarantees of weather or wildlife sightings.
3. **Indicative estimates:** the stay rates, food/day figures, ticket/duration assumptions and route costs/times are editorial planning estimates. In particular, note Varanasi–Orchha rail/road durations (Jhansi is the railhead for Orchha) and that Orchha is the chosen network hub for Varanasi rather than Delhi.
4. **Unstated fees:** activity costs are left `Not stated` where a current entry fee was not verified; booking notes direct travellers to confirm official tickets, hours and rules. No opening hours, operators, train/flight numbers or prices for named properties are asserted.
5. **Hosted coverage after apply:** only these five cities changed tier; the other 53 `standard` cities keep their highlights, licensed photos and limited-details notice until separately enriched.

## City details

### Amritsar (Punjab) (`amritsar`)

**Profile:** `full` · October–March · 2 ideal days · budget tier `midrange` · food estimate ₹850/day · nearest existing hub `delhi` · source [Amritsar](https://en.wikipedia.org/wiki/Amritsar)

**Stay categories** (generic, not specific bookable properties)

| Category | Type | Area | Indicative ₹/night | Booking note | Source |
|---|---|---|---:|---|---|
| Amritsar Budget Guest House | Budget | Near Golden Temple / Hall Bazaar | 800 | Demo budget-category stay, not a specific bookable property. Confirm room type, bathroom arrangement, taxes and house rules before booking. | [Amritsar](https://en.wikipedia.org/wiki/Amritsar) |
| Amritsar Heritage Hotel | Mid-range | Heritage Street / old city | 2,500 | Demo mid-range stay category around the old city, not a specific bookable property. Confirm amenities, breakfast, taxes and cancellation terms before booking. | [Amritsar](https://en.wikipedia.org/wiki/Amritsar) |

**Activities**

| Activity | Category | Duration | Cost | Description and booking note | Source |
|---|---|---:|---|---|---|
| Golden Temple | `pilgrimage` | 2.5 h | Free / no ticket claimed | A landmark Sikh gurdwara and the spiritual heart of Amritsar, set beside the Amrit Sarovar and marble walkways. Booking: Open to all visitors; cover your head, remove shoes before entering, and follow queue guidance. | [Golden Temple](https://en.wikipedia.org/wiki/Golden_Temple) |
| Jallianwala Bagh | `memorial` | 1.5 h | Free / no ticket claimed | A historic public garden and memorial preserving the site of the 1919 Jallianwala Bagh massacre, with a memorial gallery and flame. Booking: Allow time for security checks; confirm current opening hours before visiting. | [Jallianwala Bagh](https://en.wikipedia.org/wiki/Jallianwala_Bagh) |
| Partition Museum | `museum` | 2 h | Not stated | A museum in Amritsar's old town hall interpreting the 1947 Partition through personal stories, photographs, archives and art. Booking: Confirm current entry fees and opening hours on official museum channels before visiting. | [Partition Museum](https://en.wikipedia.org/wiki/Partition_Museum) |
| Attari–Wagah Border Ceremony | `ceremony` | 3 h | Free / no ticket claimed | Watch the evening retreat ceremony at the Attari–Wagah border crossing near Amritsar, with seated viewing and security formalities. Booking: Carry photo ID, arrive well before the ceremony for security checks, and confirm current timings and access rules. | [Attari–Wagah border ceremony](https://en.wikipedia.org/wiki/Attari%E2%80%93Wagah_border_ceremony) |

**Nearby excursions**

| Excursion | Distance / travel | Ideal duration | Best season | Description | Source |
|---|---|---:|---|---|---|
| Tarn Taran Sahib | 25 km / 45 min | 3 h | October–March | Visit the prominent Sikh shrine of Gurdwara Sri Tarn Taran Sahib in Tarn Taran, south of Amritsar, established in the time of Guru Arjan Dev. | [Tarn Taran Sahib](https://en.wikipedia.org/wiki/Tarn_Taran_Sahib) |
| Harike Wetland | 60 km / 90 min | 4 h | November–March | Explore Harike Wetland, a Ramsar-listed wetland created below the confluence of the Beas and Sutlej rivers and known for migratory waterfowl and freshwater wildlife. | [Harike Wetland](https://en.wikipedia.org/wiki/Harike_Wetland) |

**Route links to existing hubs**

| Pair | Mode | Direction | Cost | Time | Service note | Source |
|---|---|---|---:|---:|---|---|
| `amritsar` ↔ `delhi` | FLIGHT | outbound | ₹4,800 | 80 min | Indicative short-haul flight between Amritsar and Delhi; allow roughly 1 hour airborne plus airport transfers, and confirm current schedules and fares before booking. | [Delhi](https://en.wikipedia.org/wiki/Delhi) |
| `amritsar` ↔ `delhi` | FLIGHT | return | ₹4,800 | 80 min | Indicative short-haul flight between Delhi and Amritsar; allow roughly 1 hour airborne plus airport transfers, and confirm current schedules and fares before booking. | [Amritsar](https://en.wikipedia.org/wiki/Amritsar) |
| `amritsar` ↔ `delhi` | TRAIN | outbound | ₹800 | 360 min | Indicative rail option on the Amritsar–Delhi corridor; allow around 6 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Delhi](https://en.wikipedia.org/wiki/Delhi) |
| `amritsar` ↔ `delhi` | TRAIN | return | ₹800 | 360 min | Indicative rail option on the Delhi–Amritsar corridor; allow around 6 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Amritsar](https://en.wikipedia.org/wiki/Amritsar) |
| `amritsar` ↔ `delhi` | ROAD | outbound | ₹1,000 | 480 min | Indicative road option between Amritsar and Delhi; allow around 8 hours and confirm current highway conditions, stops and tolls before travelling. | [Delhi](https://en.wikipedia.org/wiki/Delhi) |
| `amritsar` ↔ `delhi` | ROAD | return | ₹1,000 | 480 min | Indicative road option between Delhi and Amritsar; allow around 8 hours and confirm current highway conditions, stops and tolls before travelling. | [Amritsar](https://en.wikipedia.org/wiki/Amritsar) |

### Varanasi (Uttar Pradesh) (`varanasi`)

**Profile:** `full` · October–March · 3 ideal days · budget tier `budget` · food estimate ₹750/day · nearest existing hub `orchha` · source [Varanasi](https://en.wikipedia.org/wiki/Varanasi)

**Stay categories** (generic, not specific bookable properties)

| Category | Type | Area | Indicative ₹/night | Booking note | Source |
|---|---|---|---:|---|---|
| Varanasi Ghat-side Guest House | Budget | Near Dashashwamedh Ghat / Godowlia | 800 | Demo budget-category stay near the riverfront, not a specific bookable property. Expect narrow lanes and possible noise; confirm room type, hot water, taxes and house rules before booking. | [Varanasi](https://en.wikipedia.org/wiki/Varanasi) |
| Varanasi Cantonment Hotel | Mid-range | Cantonment / near Varanasi Junction | 2,400 | Demo mid-range stay category in the Cantonment area, not a specific bookable property. Confirm amenities, breakfast, taxes and cancellation terms before booking. | [Varanasi](https://en.wikipedia.org/wiki/Varanasi) |

**Activities**

| Activity | Category | Duration | Cost | Description and booking note | Source |
|---|---|---:|---|---|---|
| Kashi Vishwanath Temple | `temple` | 2 h | Free / no ticket claimed | One of the twelve Jyotirlinga shrines of Shiva and the focal point of Varanasi's old city, set amid a busy complex near the Ganga. Booking: Security checks apply and mobile phones or electronics may be restricted; confirm darshan timings and rules before visiting. | [Kashi Vishwanath Temple](https://en.wikipedia.org/wiki/Kashi_Vishwanath_Temple) |
| Dashashwamedh Ghat | `ghat` | 1.5 h | Free / no ticket claimed | Varanasi's main riverside ghat, a focal point for the evening Ganga aarti and a lively promenade along the old city's waterfront. Booking: Arrive early for a good riverside view; expect crowds and follow local crowd and boat-safety guidance. | [Dashashwamedh Ghat](https://en.wikipedia.org/wiki/Dashashwamedh_Ghat) |
| Sarnath | `heritage` | 3 h | Not stated | The Deer Park area where the Buddha is traditionally said to have given his first sermon, now home to stupas, monastic ruins and an archaeological museum. Booking: Confirm museum opening days and archaeological-site tickets locally or via official ASI channels. | [Sarnath](https://en.wikipedia.org/wiki/Sarnath) |
| Assi Ghat | `ghat` | 1.5 h | Free / no ticket claimed | The southernmost of Varanasi's main ghats, a quieter riverfront strip associated with morning rituals, yoga groups and old lanes leading inland. Booking: Ghats are active places of worship and ritual; dress modestly, ask before photographing people and follow local guidance. | [Assi Ghat](https://en.wikipedia.org/wiki/Assi_Ghat) |

**Nearby excursions**

| Excursion | Distance / travel | Ideal duration | Best season | Description | Source |
|---|---|---:|---|---|---|
| Chunar Fort | 40 km / 75 min | 3 h | October–March | Visit the historic Chunar Fort above the Ganga near Mirzapur, a riverside stronghold with layered history from early dynasties through the Mughal and colonial periods. | [Chunar Fort](https://en.wikipedia.org/wiki/Chunar_Fort) |
| Vindhyachal | 65 km / 105 min | 5 h | October–March | Travel to Vindhyachal, a pilgrimage town in Mirzapur district home to the Vindhyavasini Devi temple and linked shrines along the Ganga. | [Vindhyachal](https://en.wikipedia.org/wiki/Vindhyachal) |

**Route links to existing hubs**

| Pair | Mode | Direction | Cost | Time | Service note | Source |
|---|---|---|---:|---:|---|---|
| `varanasi` ↔ `orchha` | TRAIN | outbound | ₹800 | 540 min | Indicative rail option from Varanasi toward Jhansi, the railhead for Orchha, plus a short road transfer; allow around 9–10 hours and confirm current trains and timings on IRCTC or official railway channels. | [Orchha](https://en.wikipedia.org/wiki/Orchha) |
| `varanasi` ↔ `orchha` | TRAIN | return | ₹800 | 540 min | Indicative rail option from Jhansi toward Varanasi, with a short road transfer from Orchha; allow around 9–10 hours and confirm current trains and timings on IRCTC or official railway channels. | [Varanasi](https://en.wikipedia.org/wiki/Varanasi) |
| `varanasi` ↔ `orchha` | ROAD | outbound | ₹1,100 | 570 min | Indicative long-distance road option between Varanasi and Orchha; allow around 9–10 hours and confirm road conditions, driver arrangements and current tolls before travelling. | [Orchha](https://en.wikipedia.org/wiki/Orchha) |
| `varanasi` ↔ `orchha` | ROAD | return | ₹1,100 | 570 min | Indicative long-distance road option between Orchha and Varanasi; allow around 9–10 hours and confirm road conditions, driver arrangements and current tolls before travelling. | [Varanasi](https://en.wikipedia.org/wiki/Varanasi) |

### Udaipur (Rajasthan) (`udaipur`)

**Profile:** `full` · September–March · 3 ideal days · budget tier `midrange` · food estimate ₹950/day · nearest existing hub `jaipur` · source [Udaipur](https://en.wikipedia.org/wiki/Udaipur)

**Stay categories** (generic, not specific bookable properties)

| Category | Type | Area | Indicative ₹/night | Booking note | Source |
|---|---|---|---:|---|---|
| Udaipur Lake-view Guest House | Budget | Lal Ghat / Lake Pichola | 1,000 | Demo budget-category stay near the lake, not a specific bookable property. Confirm whether the room actually has a lake view, plus bathroom arrangement, taxes and house rules before booking. | [Lake Pichola](https://en.wikipedia.org/wiki/Lake_Pichola) |
| Udaipur Haveli Hotel | Mid-range | Old City / Lake Pichola | 3,200 | Demo mid-range haveli-style stay category in the old city, not a specific bookable property. Confirm amenities, breakfast, taxes and cancellation terms before booking. | [Udaipur](https://en.wikipedia.org/wiki/Udaipur) |

**Activities**

| Activity | Category | Duration | Cost | Description and booking note | Source |
|---|---|---:|---|---|---|
| City Palace, Udaipur | `palace` | 3 h | Not stated | Udaipur's sprawling royal palace complex above Lake Pichola, with courtyards, pavilions, gardens and museums built over several centuries. Booking: Confirm current tickets, museum entry, camera fees and opening hours at official counters. | [City Palace, Udaipur](https://en.wikipedia.org/wiki/City_Palace,_Udaipur) |
| Lake Pichola Boat Ride | `boat-ride` | 1.5 h | Not stated | Take to Lake Pichola for views of Udaipur's palaces, ghats and island pavilions, including Jag Mandir and the City Palace waterfront. Booking: Boat services and jetty timings can vary with water levels and weather; confirm locally before planning a ride. | [Lake Pichola](https://en.wikipedia.org/wiki/Lake_Pichola) |
| Jagdish Temple | `temple` | 1 h | Free / no ticket claimed | An ornate 17th-century Vishnu temple just outside Udaipur's royal palace complex, known for its hand-carved stone exterior and painted interior. Booking: Active place of worship; dress modestly and follow local rules on photography and footwear. | [Jagdish Temple, Udaipur](https://en.wikipedia.org/wiki/Jagdish_Temple,_Udaipur) |
| Bagore Ki Haveli | `museum` | 1.5 h | Not stated | An 18th-century haveli on the Lake Pichola waterfront at Gangori Ghat, visited for its rooms, courtyards and displays of local culture. Booking: Confirm current opening hours and any separate tickets for museum rooms or evening cultural programmes. | [Bagore Ki Haveli](https://en.wikipedia.org/wiki/Bagore_Ki_Haveli) |

**Nearby excursions**

| Excursion | Distance / travel | Ideal duration | Best season | Description | Source |
|---|---|---:|---|---|---|
| Kumbhalgarh | 84 km / 120 min | 6 h | September–March | Visit Kumbhalgarh, the hilltop fort and UNESCO World Heritage site northwest of Udaipur, known for its long defensive walls, palace ruins and Aravalli views. | [Kumbhalgarh](https://en.wikipedia.org/wiki/Kumbhalgarh) |
| Chittor Fort | 115 km / 150 min | 7 h | September–March | Explore Chittor Fort, a vast UNESCO-listed hill fort and former Mewar capital east of Udaipur, with palaces, temples, stepwells and long defensive walls. | [Chittor Fort](https://en.wikipedia.org/wiki/Chittor_Fort) |

**Route links to existing hubs**

| Pair | Mode | Direction | Cost | Time | Service note | Source |
|---|---|---|---:|---:|---|---|
| `udaipur` ↔ `jaipur` | ROAD | outbound | ₹900 | 420 min | Indicative road option between Udaipur and Jaipur; allow around 7 hours and confirm current highway conditions, stops and tolls before travelling. | [Jaipur](https://en.wikipedia.org/wiki/Jaipur) |
| `udaipur` ↔ `jaipur` | ROAD | return | ₹900 | 420 min | Indicative road option between Jaipur and Udaipur; allow around 7 hours and confirm current highway conditions, stops and tolls before travelling. | [Udaipur](https://en.wikipedia.org/wiki/Udaipur) |
| `udaipur` ↔ `jaipur` | TRAIN | outbound | ₹800 | 420 min | Indicative rail option between Udaipur and Jaipur; allow around 7 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Jaipur](https://en.wikipedia.org/wiki/Jaipur) |
| `udaipur` ↔ `jaipur` | TRAIN | return | ₹800 | 420 min | Indicative rail option between Jaipur and Udaipur; allow around 7 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Udaipur](https://en.wikipedia.org/wiki/Udaipur) |

### Jodhpur (Rajasthan) (`jodhpur`)

**Profile:** `full` · October–March · 2 ideal days · budget tier `midrange` · food estimate ₹900/day · nearest existing hub `jaipur` · source [Jodhpur](https://en.wikipedia.org/wiki/Jodhpur)

**Stay categories** (generic, not specific bookable properties)

| Category | Type | Area | Indicative ₹/night | Booking note | Source |
|---|---|---|---:|---|---|
| Jodhpur Blue City Guest House | Budget | Old City / near Toorji Ka Jhalra | 850 | Demo budget-category stay in the old city, not a specific bookable property. Confirm room type, bathroom arrangement, taxes and house rules before booking. | [Toorji Ka Jhalra](https://en.wikipedia.org/wiki/Toorji_Ka_Jhalra) |
| Jodhpur Fort-view Hotel | Mid-range | Old City / Mehrangarh area | 2,800 | Demo mid-range stay category near Mehrangarh, not a specific bookable property. Confirm whether a fort view is guaranteed, plus amenities, taxes and cancellation terms before booking. | [Mehrangarh](https://en.wikipedia.org/wiki/Mehrangarh) |

**Activities**

| Activity | Category | Duration | Cost | Description and booking note | Source |
|---|---|---:|---|---|---|
| Mehrangarh | `fort` | 3 h | Not stated | A hilltop fort above Jodhpur's old city, with palaces, courtyards, museum galleries and panoramic views over the blue rooftops. Booking: Allow time for the ascent to the fort; confirm current tickets, lift access and gallery hours locally. | [Mehrangarh](https://en.wikipedia.org/wiki/Mehrangarh) |
| Jaswant Thada | `cenotaph` | 1 h | Not stated | A white marble cenotaph complex built in memory of Maharaja Jaswant Singh II, set close to Mehrangarh and known for its carved domes. Booking: Confirm current entry fees and opening hours; combine with Mehrangarh if visiting both. | [Jaswant Thada](https://en.wikipedia.org/wiki/Jaswant_Thada) |
| Umaid Bhawan Palace | `palace` | 1.5 h | Not stated | A monumental 20th-century palace in Jodhpur, part royal residence and part heritage hotel, with a museum section open to visitors. Booking: Only the museum and permitted areas are open to visitors; confirm current museum hours and photography rules. | [Umaid Bhawan Palace](https://en.wikipedia.org/wiki/Umaid_Bhawan_Palace) |
| Toorji Ka Jhalra | `stepwell` | 0.75 h | Free / no ticket claimed | An 18th-century sandstone stepwell in Jodhpur's old town, traditionally attributed to Rani Tanwarji and surrounded by narrow old-city lanes. Booking: Public heritage site; be mindful of steps, slippery stone and local visitors. | [Toorji Ka Jhalra](https://en.wikipedia.org/wiki/Toorji_Ka_Jhalra) |

**Nearby excursions**

| Excursion | Distance / travel | Ideal duration | Best season | Description | Source |
|---|---|---:|---|---|---|
| Mandore | 9 km / 30 min | 2.5 h | October–March | Explore Mandore, the historic former capital of Marwar just north of Jodhpur, known for its royal cenotaphs, gardens and old fort site. | [Mandore](https://en.wikipedia.org/wiki/Mandore) |
| Osian | 69 km / 90 min | 4.5 h | October–March | Visit Osian, an ancient oasis town north of Jodhpur in the Thar Desert, known for its cluster of ruined Hindu and Jain temples dating from the 8th to 12th centuries. | [Osian, Rajasthan](https://en.wikipedia.org/wiki/Osian,_Rajasthan) |

**Route links to existing hubs**

| Pair | Mode | Direction | Cost | Time | Service note | Source |
|---|---|---|---:|---:|---|---|
| `jodhpur` ↔ `jaipur` | ROAD | outbound | ₹800 | 360 min | Indicative road option between Jodhpur and Jaipur; allow around 6 hours and confirm current highway conditions, stops and tolls before travelling. | [Jaipur](https://en.wikipedia.org/wiki/Jaipur) |
| `jodhpur` ↔ `jaipur` | ROAD | return | ₹800 | 360 min | Indicative road option between Jaipur and Jodhpur; allow around 6 hours and confirm current highway conditions, stops and tolls before travelling. | [Jodhpur](https://en.wikipedia.org/wiki/Jodhpur) |
| `jodhpur` ↔ `jaipur` | TRAIN | outbound | ₹700 | 360 min | Indicative rail option between Jodhpur and Jaipur; allow around 6 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Jaipur](https://en.wikipedia.org/wiki/Jaipur) |
| `jodhpur` ↔ `jaipur` | TRAIN | return | ₹700 | 360 min | Indicative rail option between Jaipur and Jodhpur; allow around 6 hours and confirm current trains, classes and timings on IRCTC or official railway channels. | [Jodhpur](https://en.wikipedia.org/wiki/Jodhpur) |

### Rishikesh (Uttarakhand) (`rishikesh`)

**Profile:** `full` · September–March · 2 ideal days · budget tier `budget` · food estimate ₹750/day · nearest existing hub `delhi` · source [Rishikesh](https://en.wikipedia.org/wiki/Rishikesh)

**Stay categories** (generic, not specific bookable properties)

| Category | Type | Area | Indicative ₹/night | Booking note | Source |
|---|---|---|---:|---|---|
| Rishikesh Tapovan Guest House | Budget | Tapovan / near Lakshman Jhula | 800 | Demo budget-category stay, not a specific bookable property. Rishikesh is vegetarian and alcohol-free; confirm room rules, bathroom arrangement, taxes and house rules before booking. | [Rishikesh](https://en.wikipedia.org/wiki/Rishikesh) |
| Rishikesh Riverside Ashram Stay | Mid-range | Swargashram / Ram Jhula area | 2,200 | Demo riverside or ashram-style stay category, not a specific bookable property. Rishikesh is vegetarian and alcohol-free; confirm ashram rules, meals, quiet hours, taxes and cancellation terms before booking. | [Rishikesh](https://en.wikipedia.org/wiki/Rishikesh) |

**Activities**

| Activity | Category | Duration | Cost | Description and booking note | Source |
|---|---|---:|---|---|---|
| Lakshman Jhula | `landmark` | 1 h | Free / no ticket claimed | View the landmark suspension footbridge over the Ganga near Tapovan, surrounded by ashrams, shops and riverside viewpoints. Booking: The bridge has faced access restrictions for safety; check local access before planning to cross or use a nearby alternative. | [Lakshman Jhula](https://en.wikipedia.org/wiki/Lakshman_Jhula) |
| Triveni Ghat | `ghat` | 1.5 h | Free / no ticket claimed | Rishikesh's prominent riverside ghat, where daily rituals and the evening Ganga aarti draw crowds to the steps beside the river. Booking: Arrive before dusk for the evening aarti; expect crowds and follow local river-safety guidance. | [Triveni Ghat](https://en.wikipedia.org/wiki/Triveni_Ghat) |
| Beatles Ashram | `ashram` | 2 h | Not stated | The former Chaurasi Kutia meditation academy, associated with Maharishi Mahesh Yogi and the Beatles' 1968 stay, now visited for its forested grounds and murals. Booking: Confirm current entry fees, opening hours and photography rules; carry water and expect uneven paths. | [Beatles Ashram](https://en.wikipedia.org/wiki/Beatles_Ashram) |
| Parmarth Niketan | `ashram` | 1.5 h | Not stated | A large riverside ashram in Rishikesh's Swargashram area, part of the town's concentration of yoga, meditation and spiritual centres along the Ganga. Booking: Active ashram; check whether day visits, yoga sessions or aarti attendance are open to visitors and follow ashram rules. | [Parmarth Niketan](https://en.wikipedia.org/wiki/Parmarth_Niketan) |

**Nearby excursions**

| Excursion | Distance / travel | Ideal duration | Best season | Description | Source |
|---|---|---:|---|---|---|
| Nilkanth Mahadev | 32 km / 75 min | 4 h | September–March | Visit the hill temple of Nilkanth Mahadev, about 32 km from Rishikesh in the Pauri Garhwal hills, set amid forested slopes and linked by winding mountain roads. | [Nilkanth Mahadev](https://en.wikipedia.org/wiki/Nilkanth_Mahadev) |
| Devprayag | 70 km / 120 min | 5 h | September–March | Travel upstream to Devprayag, the Panch Prayag town where the Alaknanda and Bhagirathi rivers meet to form the Ganga, set among steep Himalayan valleys. | [Devprayag](https://en.wikipedia.org/wiki/Devprayag) |

**Route links to existing hubs**

| Pair | Mode | Direction | Cost | Time | Service note | Source |
|---|---|---|---:|---:|---|---|
| `rishikesh` ↔ `delhi` | ROAD | outbound | ₹600 | 330 min | Indicative road option between Rishikesh and Delhi; allow around 5–6 hours and confirm current highway conditions, stops and tolls before travelling. | [Delhi](https://en.wikipedia.org/wiki/Delhi) |
| `rishikesh` ↔ `delhi` | ROAD | return | ₹600 | 330 min | Indicative road option between Delhi and Rishikesh; allow around 5–6 hours and confirm current highway conditions, stops and tolls before travelling. | [Rishikesh](https://en.wikipedia.org/wiki/Rishikesh) |
| `rishikesh` ↔ `delhi` | TRAIN | outbound | ₹450 | 360 min | Indicative rail option between Rishikesh and Delhi, often routed via Haridwar; allow around 6 hours and confirm current trains, changes and timings on IRCTC or official railway channels. | [Delhi](https://en.wikipedia.org/wiki/Delhi) |
| `rishikesh` ↔ `delhi` | TRAIN | return | ₹450 | 360 min | Indicative rail option between Delhi and Rishikesh, often routed via Haridwar; allow around 6 hours and confirm current trains, changes and timings on IRCTC or official railway channels. | [Rishikesh](https://en.wikipedia.org/wiki/Rishikesh) |

## Validation and apply result

The bundle passed the ingestion validator in read-only dry-run mode against the hosted catalogue: 5 location update candidates, 10 hotel inserts, 20 activity inserts, 22 route inserts and 10 excursion inserts. `--offline` was not used for the full directory because routes and nearest-hub links reference existing hubs outside this bundle (`delhi`, `jaipur`, `orchha`).

```powershell
# Read-only validation (default dry-run)
.\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input supabase\seed\catalogue_pilot

# Applied after approval
.\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input supabase\seed\catalogue_pilot --apply
```

The five pilot rows were reconciled into `supabase/seed/catalogue_expansion/locations.jsonl` before applying, so re-importing the canonical expansion seed will not downgrade them back to `standard`. The deep rows remain in `supabase/seed/catalogue_pilot/` for the applied pilot bundle. Post-apply verification confirmed all five cities return `full` details with metadata, food/day estimates, highlights, stays, activities, excursions and route links; the remaining 53 `standard` cities still return `details_limited: true` with no deep payloads.

## Files

- `supabase/seed/catalogue_pilot/locations.jsonl` — 5 full profiles (updates)
- `supabase/seed/catalogue_pilot/hotels.jsonl` — 10 generic stay categories
- `supabase/seed/catalogue_pilot/activities.jsonl` — 20 sourced activities
- `supabase/seed/catalogue_pilot/nearby_excursions.jsonl` — 10 nearby excursions
- `supabase/seed/catalogue_pilot/routes.jsonl` — 22 directed hub route links
- `tests/test_catalogue_pilot.py` — bundle, provenance, route graph and dry-run tests
- `reports/catalogue_pilot_review.md` — this review sheet

