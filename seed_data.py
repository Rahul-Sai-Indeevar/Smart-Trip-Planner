"""Validated, India-first demo catalogue for the Smart Trip Planner.

Prices are indicative INR planning estimates reviewed on PRICE_ESTIMATE_DATE.
They are not live operator quotes. Accommodation names describe demo booking
categories rather than specific bookable properties.
"""

from __future__ import annotations

import json
import re
from collections import deque
from pathlib import Path
from typing import Any

from planner.content import PRICE_ESTIMATE_DATE, PRICING_NOTE
from planner.domain import Activity, Hotel, Location, PlanningData, TravelEdge, TransportMode
from planner.schemas import URL_SAFE_SLUG_PATTERN

URL_SAFE_SLUG_RE = re.compile(URL_SAFE_SLUG_PATTERN)

ALLOWED_PREFERENCES = ("any", "adventure", "scenery", "historical", "relaxation", "food")
ALLOWED_MODES = tuple(mode.value for mode in TransportMode)
SEED_IMAGES_PATH = Path(__file__).resolve().parent / "supabase" / "seed" / "location_images.json"

LOCATIONS: list[dict[str, Any]] = [
    {
        "name": "Hyderabad",
        "slug": "hyderabad",
        "state": "Telangana",
        "lat": 17.385,
        "lon": 78.486,
        "food_cost": 900,
        "description": (
            "Hyderabad blends Deccan heritage with a modern tech-city skyline. "
            "Explore Charminar and the old bazaars, then cross Hussain Sagar for "
            "museums and lakeside walks. It is also a practical rail and flight "
            "gateway for south India."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Hyderabad",
    },
    {
        "name": "Chennai",
        "slug": "chennai",
        "state": "Tamil Nadu",
        "lat": 13.083,
        "lon": 80.270,
        "food_cost": 800,
        "description": (
            "Chennai pairs Bay of Bengal beaches with Dravidian temple architecture "
            "and a lively Carnatic culture. Use it as a gateway for Tamil Nadu circuits, "
            "with trains heading south and flights or ferries to the Andamans."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Chennai",
    },
    {
        "name": "Rameshwaram",
        "slug": "rameshwaram",
        "state": "Tamil Nadu",
        "lat": 9.288,
        "lon": 79.313,
        "food_cost": 650,
        "description": (
            "Rameshwaram is a pilgrimage town on Pamban Island, linked to the mainland "
            "by the Pamban road and rail bridges. The Ramanathaswamy Temple and Agni "
            "Theertham draw visitors, while the eastern shore offers quiet sunrise views."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Rameswaram",
    },
    {
        "name": "Madurai",
        "slug": "madurai",
        "state": "Tamil Nadu",
        "lat": 9.925,
        "lon": 78.120,
        "food_cost": 750,
        "description": (
            "Madurai is one of India's oldest continuously inhabited cities, centred on "
            "the Meenakshi Amman Temple. Its bustling markets, Thirumalai Nayakkar Mahal "
            "and street food make it a rewarding stop on a Tamil Nadu circuit."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Madurai",
    },
    {
        "name": "Thanjavur",
        "slug": "thanjavur",
        "state": "Tamil Nadu",
        "lat": 10.787,
        "lon": 79.138,
        "food_cost": 700,
        "description": (
            "Thanjavur was the capital of the Chola empire and is home to the "
            "UNESCO-listed Brihadisvara Temple. The city is also known for bronze "
            "casting, classical music and its royal palace collections."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Thanjavur",
    },
    {
        "name": "Kanyakumari",
        "slug": "kanyakumari",
        "state": "Tamil Nadu",
        "lat": 8.088,
        "lon": 77.539,
        "food_cost": 750,
        "description": (
            "Kanyakumari sits at the southern tip of mainland India, where the Bay of "
            "Bengal, Arabian Sea and Indian Ocean meet. Sunrise and sunset views, the "
            "Vivekananda Rock Memorial and the Thiruvalluvar Statue are the highlights."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Kanyakumari",
    },
    {
        "name": "Ooty",
        "slug": "ooty",
        "state": "Tamil Nadu",
        "lat": 11.410,
        "lon": 76.695,
        "food_cost": 700,
        "description": (
            "Ooty is a cool hill station in the Nilgiri Hills, surrounded by tea gardens "
            "and eucalyptus forests. Ride the Nilgiri Mountain Railway, wander the "
            "botanical gardens and take a boat out on Ooty Lake."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Ooty",
    },
    {
        "name": "Coimbatore",
        "slug": "coimbatore",
        "state": "Tamil Nadu",
        "lat": 11.017,
        "lon": 76.956,
        "food_cost": 800,
        "description": (
            "Coimbatore is an industrial and educational hub at the foot of the Western "
            "Ghats, known as the Manchester of South India. It is a convenient gateway "
            "to Ooty and the Nilgiris, with temples, museums and easy rail links."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Coimbatore",
    },
    {
        "name": "Puducherry",
        "slug": "puducherry",
        "state": "Puducherry",
        "lat": 11.934,
        "lon": 79.829,
        "food_cost": 900,
        "description": (
            "Puducherry's French-quarter streets, seaside promenade and cafes give it a "
            "distinct coastal character. Rock Beach and the Sri Aurobindo Ashram sit "
            "beside temples, and Auroville's Matrimandir is a short drive away."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Pondicherry",
    },
    {
        "name": "Bengaluru",
        "slug": "bengaluru",
        "state": "Karnataka",
        "lat": 12.972,
        "lon": 77.595,
        "food_cost": 1100,
        "description": (
            "Bengaluru is a cosmopolitan garden city and technology hub with a mild "
            "year-round climate. Historic palaces and temples sit alongside craft "
            "breweries, cafes and leafy parks, making it a lively southern base."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Bengaluru",
    },
    {
        "name": "Mysuru",
        "slug": "mysuru",
        "state": "Karnataka",
        "lat": 12.308,
        "lon": 76.653,
        "food_cost": 850,
        "description": (
            "Mysuru is famous for the illuminated Mysore Palace, its Dasara "
            "celebrations and rich royal heritage. The city also offers sandalwood and "
            "silk shopping, Chamundeshwari Temple and easy access to nearby wildlife areas."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Mysore",
    },
    {
        "name": "Kochi",
        "slug": "kochi",
        "state": "Kerala",
        "lat": 9.931,
        "lon": 76.267,
        "food_cost": 1000,
        "description": (
            "Kochi is a port city where Kerala's backwaters meet a layered colonial "
            "history. Explore Fort Kochi's Chinese fishing nets, colonial churches and "
            "art cafes, then take a ferry or backwater cruise from the harbour."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Kochi",
    },
    {
        "name": "Munnar",
        "slug": "munnar",
        "state": "Kerala",
        "lat": 10.089,
        "lon": 77.060,
        "food_cost": 850,
        "description": (
            "Munnar is a misty hill town in Kerala's Western Ghats, wrapped in tea "
            "estates, waterfalls and montane forest. It is a base for Eravikulam "
            "National Park and the highest peaks of the Anaimalai range."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Munnar",
    },
    {
        "name": "Goa",
        "slug": "goa",
        "state": "Goa",
        "lat": 15.500,
        "lon": 73.830,
        "food_cost": 1300,
        "description": (
            "Goa is a coastal state of beaches, Portuguese-era churches and spice farms, "
            "with a relaxed culture shaped by the sea. North Goa is livelier while the "
            "south is quieter, and the Western Ghats offer waterfalls and wildlife."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Goa",
    },
    {
        "name": "Port Blair",
        "slug": "port-blair",
        "state": "Andaman and Nicobar Islands",
        "lat": 11.623,
        "lon": 92.727,
        "food_cost": 1100,
        "description": (
            "Port Blair is the main gateway to the Andaman and Nicobar Islands, set "
            "around a sheltered harbour. Visit the Cellular Jail and the city's museums, "
            "then catch a ferry to the beaches and reefs of Havelock Island."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Port_Blair",
    },
    {
        "name": "Havelock Island",
        "slug": "havelock-island",
        "state": "Andaman and Nicobar Islands",
        "lat": 11.960,
        "lon": 93.000,
        "food_cost": 1200,
        "description": (
            "Havelock Island (Swaraj Dweep) is known for Radhanagar Beach, clear water "
            "and coral reefs. It is a base for scuba diving and snorkelling around "
            "Elephant Beach, with a slower pace than Port Blair."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Havelock_Island",
    },
    {
        "name": "Delhi",
        "slug": "delhi",
        "state": "Delhi",
        "lat": 28.614,
        "lon": 77.209,
        "food_cost": 1100,
        "description": (
            "Delhi is India's capital, where Mughal monuments, colonial-era boulevards "
            "and modern districts sit side by side. Use it as a base for the Golden "
            "Triangle, with India Gate, Rashtrapati Bhavan and Old Delhi's bazaars nearby."
        ),
        "source_url": "https://en.wikipedia.org/wiki/New_Delhi",
    },
    {
        "name": "Agra",
        "slug": "agra",
        "state": "Uttar Pradesh",
        "lat": 27.177,
        "lon": 78.008,
        "food_cost": 900,
        "description": (
            "Agra is home to the Taj Mahal, the white-marble mausoleum built by Shah "
            "Jahan. The city's Mughal legacy also includes Agra Fort and the tomb of "
            "Itimad-ud-Daulah, all a short train ride from Delhi."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Agra",
    },
    {
        "name": "Jaipur",
        "slug": "jaipur",
        "state": "Rajasthan",
        "lat": 26.912,
        "lon": 75.787,
        "food_cost": 950,
        "description": (
            "Jaipur, the Pink City, is the capital of Rajasthan and a showcase of Rajput "
            "architecture. Explore the Hawa Mahal, the City Palace and Amer Fort, and "
            "sample Rajasthani crafts and food in its bazaars."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Jaipur",
    },
    {
        "name": "Mumbai",
        "slug": "mumbai",
        "state": "Maharashtra",
        "lat": 19.076,
        "lon": 72.878,
        "food_cost": 1300,
        "description": (
            "Mumbai is India's financial capital and a coastal metropolis of grand "
            "colonial buildings, bustling markets and film culture. Walk the Gateway of "
            "India and Marine Drive, then use its airports and rail terminals to travel "
            "across India."
        ),
        "source_url": "https://en.wikipedia.org/wiki/Mumbai",
    },
]

# Pairs are seeded in both directions. All values are indicative planning estimates.
ROUTES: list[tuple[str, str, str, int, int]] = [
    ("Hyderabad", "Chennai", "FLIGHT", 4500, 90),
    ("Hyderabad", "Chennai", "TRAIN", 1200, 840),
    ("Hyderabad", "Chennai", "BUS", 1800, 780),
    ("Hyderabad", "Bengaluru", "FLIGHT", 3200, 80),
    ("Hyderabad", "Bengaluru", "TRAIN", 1400, 660),
    ("Hyderabad", "Bengaluru", "BUS", 1600, 600),
    ("Hyderabad", "Mumbai", "FLIGHT", 3800, 100),
    ("Hyderabad", "Mumbai", "TRAIN", 1500, 850),
    ("Hyderabad", "Delhi", "FLIGHT", 5200, 130),
    ("Hyderabad", "Delhi", "TRAIN", 2200, 1500),
    ("Hyderabad", "Goa", "FLIGHT", 4200, 100),
    ("Hyderabad", "Goa", "TRAIN", 1600, 840),
    ("Hyderabad", "Goa", "BUS", 2000, 720),
    ("Hyderabad", "Coimbatore", "FLIGHT", 3800, 100),
    ("Hyderabad", "Coimbatore", "TRAIN", 1500, 900),
    ("Hyderabad", "Jaipur", "FLIGHT", 4800, 150),
    ("Hyderabad", "Jaipur", "TRAIN", 1700, 1380),
    ("Hyderabad", "Kochi", "FLIGHT", 4500, 110),
    ("Chennai", "Bengaluru", "TRAIN", 800, 360),
    ("Chennai", "Bengaluru", "FLIGHT", 2800, 70),
    ("Chennai", "Bengaluru", "BUS", 900, 360),
    ("Chennai", "Puducherry", "BUS", 350, 180),
    ("Chennai", "Thanjavur", "TRAIN", 450, 330),
    ("Chennai", "Thanjavur", "BUS", 450, 360),
    ("Chennai", "Madurai", "FLIGHT", 3200, 80),
    ("Chennai", "Madurai", "TRAIN", 600, 480),
    ("Chennai", "Madurai", "BUS", 800, 480),
    ("Chennai", "Rameshwaram", "TRAIN", 500, 420),
    ("Chennai", "Rameshwaram", "BUS", 650, 480),
    ("Chennai", "Kanyakumari", "TRAIN", 800, 720),
    ("Chennai", "Coimbatore", "FLIGHT", 3000, 70),
    ("Chennai", "Coimbatore", "TRAIN", 700, 480),
    ("Chennai", "Coimbatore", "BUS", 900, 540),
    ("Chennai", "Ooty", "BUS", 800, 600),
    ("Chennai", "Ooty", "TRAIN", 650, 720),
    ("Chennai", "Port Blair", "FLIGHT", 7000, 150),
    ("Chennai", "Port Blair", "FERRY", 4000, 3600),
    ("Chennai", "Delhi", "FLIGHT", 5500, 160),
    ("Chennai", "Delhi", "TRAIN", 2400, 1800),
    ("Chennai", "Mumbai", "FLIGHT", 4500, 120),
    ("Chennai", "Mumbai", "TRAIN", 1700, 1200),
    ("Chennai", "Kochi", "FLIGHT", 3500, 80),
    ("Chennai", "Kochi", "TRAIN", 900, 720),
    ("Thanjavur", "Madurai", "TRAIN", 300, 180),
    ("Thanjavur", "Madurai", "BUS", 350, 240),
    ("Madurai", "Rameshwaram", "TRAIN", 250, 180),
    ("Madurai", "Rameshwaram", "BUS", 300, 210),
    ("Madurai", "Kanyakumari", "TRAIN", 280, 210),
    ("Madurai", "Kanyakumari", "BUS", 300, 240),
    ("Madurai", "Kanyakumari", "ROAD", 280, 210),
    ("Madurai", "Coimbatore", "TRAIN", 500, 300),
    ("Madurai", "Coimbatore", "BUS", 550, 330),
    ("Madurai", "Kochi", "TRAIN", 550, 360),
    ("Madurai", "Kochi", "BUS", 600, 360),
    ("Madurai", "Puducherry", "BUS", 450, 360),
    ("Coimbatore", "Ooty", "ROAD", 250, 180),
    ("Coimbatore", "Ooty", "TRAIN", 350, 300),
    ("Coimbatore", "Kochi", "TRAIN", 400, 240),
    ("Coimbatore", "Kochi", "BUS", 450, 270),
    ("Coimbatore", "Bengaluru", "TRAIN", 500, 420),
    ("Coimbatore", "Bengaluru", "BUS", 650, 420),
    ("Kanyakumari", "Kochi", "TRAIN", 350, 300),
    ("Kanyakumari", "Kochi", "BUS", 450, 360),
    ("Kanyakumari", "Kochi", "ROAD", 400, 300),
    ("Kanyakumari", "Rameshwaram", "BUS", 500, 420),
    ("Puducherry", "Bengaluru", "BUS", 700, 420),
    ("Ooty", "Mysuru", "BUS", 600, 480),
    ("Bengaluru", "Mysuru", "TRAIN", 250, 180),
    ("Bengaluru", "Mysuru", "BUS", 300, 180),
    ("Bengaluru", "Mysuru", "ROAD", 280, 170),
    ("Bengaluru", "Kochi", "FLIGHT", 3500, 80),
    ("Bengaluru", "Kochi", "TRAIN", 700, 660),
    ("Bengaluru", "Kochi", "BUS", 900, 600),
    ("Bengaluru", "Munnar", "BUS", 1000, 600),
    ("Bengaluru", "Goa", "FLIGHT", 4200, 80),
    ("Bengaluru", "Goa", "TRAIN", 1000, 720),
    ("Bengaluru", "Goa", "BUS", 1200, 480),
    ("Bengaluru", "Port Blair", "FLIGHT", 6500, 140),
    ("Bengaluru", "Delhi", "FLIGHT", 5500, 170),
    ("Mysuru", "Kochi", "BUS", 800, 450),
    ("Kochi", "Munnar", "BUS", 300, 240),
    ("Kochi", "Munnar", "ROAD", 320, 240),
    ("Kochi", "Mumbai", "FLIGHT", 4500, 120),
    ("Goa", "Mumbai", "FLIGHT", 3200, 70),
    ("Goa", "Mumbai", "TRAIN", 800, 480),
    ("Goa", "Mumbai", "BUS", 1000, 600),
    ("Goa", "Kochi", "FLIGHT", 3800, 90),
    ("Port Blair", "Havelock Island", "FERRY", 1200, 120),
    ("Delhi", "Agra", "TRAIN", 500, 120),
    ("Delhi", "Agra", "BUS", 500, 240),
    ("Delhi", "Agra", "ROAD", 400, 210),
    ("Delhi", "Jaipur", "TRAIN", 500, 300),
    ("Delhi", "Jaipur", "BUS", 600, 330),
    ("Delhi", "Jaipur", "ROAD", 500, 300),
    ("Agra", "Jaipur", "TRAIN", 400, 240),
    ("Agra", "Jaipur", "BUS", 600, 240),
    ("Agra", "Jaipur", "ROAD", 500, 240),
    ("Delhi", "Mumbai", "FLIGHT", 4800, 120),
    ("Delhi", "Mumbai", "TRAIN", 1800, 1000),
    ("Jaipur", "Mumbai", "FLIGHT", 4800, 120),
    ("Jaipur", "Mumbai", "TRAIN", 1500, 900),
]

HOTELS: list[tuple[str, str, str, int]] = [
    ("Hyderabad", "Deccan Budget Rooms", "Budget", 900),
    ("Hyderabad", "Charminar Heritage Stay", "Mid-range", 2400),
    ("Chennai", "Chennai Budget Stay", "Budget", 900),
    ("Chennai", "Marina View Hotel", "Mid-range", 2600),
    ("Rameshwaram", "Pilgrim Rest House", "Budget", 650),
    ("Rameshwaram", "Pamban Sea View Lodge", "Mid-range", 1800),
    ("Madurai", "Madurai Temple Inn", "Budget", 750),
    ("Madurai", "Vaigai Comfort Hotel", "Mid-range", 2100),
    ("Thanjavur", "Thanjavur Budget Stay", "Budget", 700),
    ("Thanjavur", "Chola Heritage Hotel", "Mid-range", 1900),
    ("Kanyakumari", "Cape Budget Inn", "Budget", 750),
    ("Kanyakumari", "Sunset Point Hotel", "Mid-range", 2000),
    ("Ooty", "Backpacker Hostel Ooty", "Budget", 600),
    ("Ooty", "Tea Estate Resort", "Mid-range", 3200),
    ("Coimbatore", "Coimbatore Budget Rooms", "Budget", 800),
    ("Coimbatore", "Kovai Comfort Hotel", "Mid-range", 2200),
    ("Puducherry", "White Town Guest House", "Budget", 900),
    ("Puducherry", "French Quarter Hotel", "Mid-range", 2800),
    ("Bengaluru", "Bengaluru Budget Stay", "Budget", 1100),
    ("Bengaluru", "Garden City Hotel", "Mid-range", 3000),
    ("Mysuru", "Mysuru Budget Inn", "Budget", 850),
    ("Mysuru", "Palace View Hotel", "Mid-range", 2400),
    ("Kochi", "Fort Kochi Hostel", "Budget", 900),
    ("Kochi", "Harbour View Hotel", "Mid-range", 2700),
    ("Munnar", "Munnar Tea Hostel", "Budget", 850),
    ("Munnar", "Valley View Resort", "Mid-range", 2800),
    ("Goa", "Goa Beach Hostel", "Budget", 1200),
    ("Goa", "Mandovi Retreat", "Mid-range", 3500),
    ("Port Blair", "Islander Guest House", "Budget", 1200),
    ("Port Blair", "SeaShell Resort", "Mid-range", 4500),
    ("Havelock Island", "Havelock Dive Hostel", "Budget", 1100),
    ("Havelock Island", "Radhanagar Beach Resort", "Mid-range", 5200),
    ("Delhi", "Delhi Backpackers Inn", "Budget", 1000),
    ("Delhi", "Connaught Place Hotel", "Mid-range", 3000),
    ("Agra", "Taj Budget Guest House", "Budget", 800),
    ("Agra", "Mughal View Hotel", "Mid-range", 2600),
    ("Jaipur", "Pink City Hostel", "Budget", 850),
    ("Jaipur", "Hawa Mahal Heritage Hotel", "Mid-range", 2700),
    ("Mumbai", "Mumbai Budget Rooms", "Budget", 1200),
    ("Mumbai", "Marine Drive Hotel", "Mid-range", 3800),
]

ACTIVITIES: list[tuple[str, str, int, tuple[str, ...], float]] = [
    ("Hyderabad", "Charminar Heritage Walk", 200, ("historical", "culture"), 2),
    ("Hyderabad", "Golconda Fort and Qutb Shahi Tombs", 500, ("historical", "scenery"), 4),
    ("Hyderabad", "Hussain Sagar Lake Walk", 0, ("scenery", "relaxation"), 2),
    ("Hyderabad", "Hyderabadi Biryani Food Trail", 700, ("food", "culture"), 2),
    ("Chennai", "Kapaleeshwarar Temple and Mylapore Walk", 0, ("historical", "culture"), 2),
    ("Chennai", "Marina Beach Walk", 0, ("relaxation", "scenery"), 2),
    ("Chennai", "Surfing at Covelong", 1500, ("adventure", "water"), 3),
    ("Chennai", "Government Museum and Art Gallery", 250, ("culture", "historical"), 2),
    ("Rameshwaram", "Ramanathaswamy Temple Darshan", 100, ("historical", "culture"), 2),
    ("Rameshwaram", "Pamban Bridge Viewpoint", 0, ("scenery", "historical"), 1.5),
    ("Rameshwaram", "Agni Theertham Sunrise Walk", 0, ("relaxation", "scenery"), 1.5),
    ("Rameshwaram", "Dhanushkodi Day Trip", 1200, ("adventure", "scenery"), 5),
    ("Madurai", "Meenakshi Amman Temple Visit", 100, ("historical", "culture"), 2),
    ("Madurai", "Thirumalai Nayakkar Mahal", 50, ("historical", "culture"), 1.5),
    ("Madurai", "Madurai Street Food Walk", 600, ("food", "culture"), 2),
    ("Madurai", "Vaigai River Evening Walk", 0, ("relaxation", "scenery"), 1.5),
    ("Thanjavur", "Brihadisvara Temple (UNESCO)", 100, ("historical", "culture"), 2),
    (
        "Thanjavur",
        "Royal Palace and Saraswathi Mahal Library",
        200,
        ("historical", "culture"),
        2.5,
    ),
    ("Thanjavur", "Bronze Artisan Workshop Visit", 400, ("culture", "art"), 2),
    ("Thanjavur", "Paddy Fields Cycle Ride", 300, ("scenery", "nature"), 2),
    ("Kanyakumari", "Vivekananda Rock Memorial and Ferry", 200, ("historical", "scenery"), 2),
    ("Kanyakumari", "Kanyakumari Sunrise Viewpoint", 0, ("relaxation", "scenery"), 1.5),
    ("Kanyakumari", "Bhagavathy Amman Temple", 0, ("historical", "culture"), 1.5),
    ("Kanyakumari", "Padmanabhapuram Palace Day Trip", 500, ("historical", "culture"), 4),
    ("Ooty", "Nilgiri Mountain Railway Toy Train", 300, ("scenery", "historical"), 4),
    ("Ooty", "Government Botanical Garden", 100, ("nature", "scenery"), 2),
    ("Ooty", "Ooty Lake Boating", 250, ("relaxation", "scenery"), 1.5),
    ("Ooty", "Tea Garden Walk", 300, ("nature", "scenery"), 2),
    ("Coimbatore", "Marudhamalai Temple Visit", 0, ("historical", "culture"), 2),
    ("Coimbatore", "Perur Pateeswarar Temple", 0, ("historical", "culture"), 1.5),
    ("Coimbatore", "Western Ghats Viewpoint Drive", 1200, ("scenery", "nature"), 4),
    ("Coimbatore", "Kovai Street Food Walk", 500, ("food", "culture"), 2),
    ("Puducherry", "Rock Beach Promenade Walk", 0, ("relaxation", "scenery"), 2),
    (
        "Puducherry",
        "Sri Aurobindo Ashram and French Quarter Walk",
        0,
        ("historical", "culture"),
        2,
    ),
    ("Puducherry", "Auroville Matrimandir Visit", 100, ("relaxation", "nature"), 3),
    ("Puducherry", "Paradise Beach Kayaking", 900, ("adventure", "water"), 3),
    ("Bengaluru", "Bangalore Palace Tour", 250, ("historical", "culture"), 2),
    ("Bengaluru", "Lalbagh Botanical Garden", 100, ("nature", "scenery"), 2),
    ("Bengaluru", "Food and Craft Brewery Trail", 1200, ("food", "culture"), 3),
    ("Bengaluru", "Cubbon Park Walk", 0, ("relaxation", "scenery"), 2),
    ("Mysuru", "Mysore Palace Tour", 200, ("historical", "culture"), 2.5),
    ("Mysuru", "Chamundeshwari Temple", 0, ("historical", "scenery"), 2),
    ("Mysuru", "Devaraja Market Walk", 200, ("food", "culture"), 2),
    ("Mysuru", "Brindavan Gardens Musical Fountains", 300, ("relaxation", "scenery"), 3),
    ("Kochi", "Fort Kochi Heritage Walk", 0, ("historical", "culture"), 2),
    ("Kochi", "Chinese Fishing Nets and Harbour Cruise", 600, ("relaxation", "scenery"), 2),
    ("Kochi", "Santa Cruz Basilica and Jewish Synagogue", 150, ("historical", "culture"), 2),
    ("Kochi", "Kerala Backwater Day Cruise", 1800, ("nature", "scenery"), 5),
    ("Munnar", "Tea Plantation Walk", 250, ("nature", "scenery"), 2),
    ("Munnar", "Eravikulam National Park", 200, ("nature", "adventure"), 3),
    ("Munnar", "Attukal Waterfalls and Mattupetty Dam", 600, ("scenery", "nature"), 4),
    ("Munnar", "Top Station Sunrise Viewpoint", 500, ("scenery", "relaxation"), 3),
    ("Goa", "North Goa Beach Hop", 900, ("relaxation", "scenery"), 4),
    ("Goa", "Old Goa Churches Tour", 300, ("historical", "culture"), 3),
    ("Goa", "Scuba Diving at Grande Island", 3800, ("adventure", "water"), 4),
    ("Goa", "Spice Farm and Dudhsagar Jeep Tour", 2500, ("nature", "adventure"), 6),
    ("Port Blair", "Cellular Jail Tour", 50, ("historical", "culture"), 2),
    ("Port Blair", "Ross Island Ferry and Ruins", 500, ("historical", "scenery"), 3),
    ("Port Blair", "North Bay Snorkelling", 1800, ("adventure", "water"), 3),
    ("Port Blair", "Corbyn's Cove Beach Walk", 0, ("relaxation", "scenery"), 2),
    ("Havelock Island", "Radhanagar Beach Sunset", 0, ("relaxation", "scenery"), 2),
    ("Havelock Island", "Scuba Diving at Havelock", 3500, ("adventure", "water"), 3),
    ("Havelock Island", "Elephant Beach Snorkelling Trip", 1500, ("adventure", "water"), 3),
    ("Havelock Island", "Kalapathar Beach Sunrise", 0, ("scenery", "relaxation"), 1.5),
    ("Delhi", "India Gate and Rajpath Walk", 0, ("historical", "culture"), 2),
    ("Delhi", "Rashtrapati Bhavan Forecourt", 100, ("historical", "culture"), 1.5),
    ("Delhi", "Old Delhi Food Walk", 800, ("food", "culture"), 3),
    ("Delhi", "Qutub Minar and Mehrauli", 350, ("historical", "scenery"), 2.5),
    ("Agra", "Taj Mahal Guided Visit", 1000, ("historical", "culture"), 3),
    ("Agra", "Agra Fort Tour", 650, ("historical", "culture"), 2.5),
    ("Agra", "Mehtab Bagh Sunset View", 300, ("relaxation", "scenery"), 2),
    ("Agra", "Marble Inlay Craft Visit", 500, ("culture", "art"), 2),
    ("Jaipur", "Hawa Mahal and Pink City Walk", 200, ("historical", "culture"), 2),
    ("Jaipur", "Amer Fort and Sheesh Mahal", 500, ("historical", "culture"), 3),
    ("Jaipur", "Nahargarh Sunset Point", 200, ("scenery", "relaxation"), 2.5),
    ("Jaipur", "Rajasthani Food and Bazaar Walk", 900, ("food", "culture"), 3),
    ("Mumbai", "Gateway of India and Colaba Walk", 0, ("historical", "culture"), 2),
    ("Mumbai", "Marine Drive Sunset Walk", 0, ("relaxation", "scenery"), 2),
    ("Mumbai", "Elephanta Caves Ferry Trip", 600, ("historical", "adventure"), 4),
    ("Mumbai", "Mumbai Street Food Tour", 900, ("food", "culture"), 3),
]

# Editorial demonstration trips. Real user trips must only be published with consent.
PUBLIC_TRIPS: list[dict[str, Any]] = [
    {
        "slug": "tamil-nadu-temples-and-nilgiri-hills",
        "title": "Tamil Nadu temples and Nilgiri hills",
        "author_name": "Demo traveller: Priya",
        "summary": (
            "A rail-and-road loop through Tamil Nadu's temple towns, Rameshwaram's "
            "island shore and the cool Nilgiri hills."
        ),
        "days": 8,
        "budget_inr": 42000,
        "travel_modes": ("TRAIN", "BUS", "ROAD"),
        "stops": (
            ("Chennai", 1, ("Kapaleeshwarar Temple", "Marina Beach")),
            ("Thanjavur", 1, ("Brihadisvara Temple", "Royal Palace")),
            ("Madurai", 1, ("Meenakshi Amman Temple", "Street food walk")),
            ("Rameshwaram", 2, ("Ramanathaswamy Temple", "Pamban Bridge", "Dhanushkodi")),
            ("Coimbatore", 1, ("Marudhamalai Temple", "Western Ghats viewpoint")),
            ("Ooty", 2, ("Nilgiri Mountain Railway", "Botanical Garden", "Ooty Lake")),
        ),
    },
    {
        "slug": "andaman-air-and-sea-escape",
        "title": "Andaman air-and-sea escape",
        "author_name": "Demo traveller: Arjun",
        "summary": (
            "Compare flying to Port Blair with the long sea crossing, then slow down "
            "on Havelock's beaches and reefs."
        ),
        "days": 6,
        "budget_inr": 45000,
        "travel_modes": ("FLIGHT", "FERRY"),
        "stops": (
            ("Chennai", 1, ("Marina Beach", "Mylapore")),
            ("Port Blair", 2, ("Cellular Jail", "Ross Island", "North Bay")),
            ("Havelock Island", 3, ("Radhanagar Beach", "Scuba diving", "Elephant Beach")),
        ),
    },
    {
        "slug": "western-ghats-and-malabar-coast",
        "title": "Western Ghats and Malabar coast",
        "author_name": "Demo traveller: Meera",
        "summary": (
            "Palaces, toy trains and tea hills followed by Kochi's harbour and "
            "backwaters."
        ),
        "days": 8,
        "budget_inr": 48000,
        "travel_modes": ("TRAIN", "BUS", "ROAD"),
        "stops": (
            ("Bengaluru", 2, ("Bangalore Palace", "Lalbagh Botanical Garden")),
            ("Mysuru", 2, ("Mysore Palace", "Chamundeshwari Temple")),
            ("Ooty", 2, ("Nilgiri Mountain Railway", "Tea gardens")),
            ("Kochi", 2, ("Fort Kochi", "Backwater cruise")),
        ),
    },
    {
        "slug": "golden-triangle-first-timer",
        "title": "Golden Triangle first-timer",
        "author_name": "Demo traveller: Rohan",
        "summary": (
            "A compact first visit linking Delhi's monuments, the Taj Mahal at Agra "
            "and Jaipur's Rajput architecture."
        ),
        "days": 6,
        "budget_inr": 32000,
        "travel_modes": ("TRAIN", "BUS", "ROAD"),
        "stops": (
            ("Delhi", 2, ("India Gate", "Old Delhi food walk")),
            ("Agra", 2, ("Taj Mahal", "Agra Fort")),
            ("Jaipur", 2, ("Amer Fort", "Hawa Mahal")),
        ),
    },
    {
        "slug": "deccan-to-goa-coast",
        "title": "Deccan to Goa coast",
        "author_name": "Demo traveller: Sneha",
        "summary": (
            "Start with Hyderabad's old-city monuments and unwind on Goa's beaches, "
            "with rail and flight options for the long hop."
        ),
        "days": 5,
        "budget_inr": 30000,
        "travel_modes": ("FLIGHT", "TRAIN", "BUS"),
        "stops": (
            ("Hyderabad", 2, ("Charminar", "Golconda Fort")),
            ("Goa", 3, ("Old Goa churches", "North Goa beaches", "Spice farm")),
        ),
    },
    {
        "slug": "kerala-hills-and-coast",
        "title": "Kerala hills and coast",
        "author_name": "Demo traveller: Kavya",
        "summary": (
            "Sunrise at Kanyakumari, Kochi's harbour heritage and misty tea estates "
            "around Munnar."
        ),
        "days": 6,
        "budget_inr": 34000,
        "travel_modes": ("TRAIN", "BUS", "ROAD"),
        "stops": (
            ("Kanyakumari", 1, ("Vivekananda Rock Memorial", "Sunrise viewpoint")),
            ("Kochi", 2, ("Fort Kochi", "Backwater cruise")),
            ("Munnar", 3, ("Eravikulam National Park", "Tea plantations", "Top Station")),
        ),
    },
]


def load_seed_images(path: Path = SEED_IMAGES_PATH) -> list[dict[str, Any]]:
    """Load the cached Wikimedia Commons image metadata used by the seed."""
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    images = payload.get("images", [])
    if not isinstance(images, list):
        raise ValueError("location_images.json must contain an images list")
    return images


def validate_catalogue_data(
    locations: list[dict[str, Any]] | None = None,
    routes: list[tuple] | None = None,
    hotels: list[tuple] | None = None,
    activities: list[tuple] | None = None,
    public_trips: list[dict[str, Any]] | None = None,
    images: list[dict[str, Any]] | None = None,
) -> None:
    """Raise ValueError if the seed catalogue breaks a Phase 2 quality rule."""
    locations = LOCATIONS if locations is None else locations
    routes = ROUTES if routes is None else routes
    hotels = HOTELS if hotels is None else hotels
    activities = ACTIVITIES if activities is None else activities
    public_trips = PUBLIC_TRIPS if public_trips is None else public_trips
    images = load_seed_images() if images is None else images

    names = [location["name"] for location in locations]
    slugs = [location["slug"] for location in locations]
    if len(set(names)) != len(names) or len(set(slugs)) != len(slugs):
        raise ValueError("Location names and slugs must be unique")
    location_names = set(names)

    for location in locations:
        required_text = ("name", "slug", "state", "description", "source_url")
        for field in required_text:
            if not str(location.get(field, "")).strip():
                raise ValueError(f"{location.get('name', '?')} is missing {field}")
        slug = str(location["slug"])
        if len(slug) > 80 or not URL_SAFE_SLUG_RE.fullmatch(slug):
            raise ValueError(f"{location['name']} has an unsafe URL slug")
        if len(location["description"]) < 80:
            raise ValueError(f"{location['name']} needs a fuller description")
        lat, lon = location.get("lat"), location.get("lon")
        if lat is None or lon is None or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
            raise ValueError(f"{location['name']} has invalid coordinates")
        if not isinstance(location.get("food_cost"), int) or location["food_cost"] < 0:
            raise ValueError(f"{location['name']} has invalid food cost")

    hotels_by_city: dict[str, list[tuple]] = {}
    for hotel in hotels:
        city, _name, _type, cost = hotel
        if city not in location_names:
            raise ValueError(f"Hotel references unknown city {city}")
        if not isinstance(cost, int) or cost < 0:
            raise ValueError(f"Hotel in {city} has invalid cost")
        hotels_by_city.setdefault(city, []).append(hotel)
    for city in names:
        if not hotels_by_city.get(city):
            raise ValueError(f"{city} needs at least one hotel")

    activities_by_city: dict[str, list[tuple]] = {}
    for city, name, cost, tags, duration in activities:
        if city not in location_names or not name or not tags:
            raise ValueError(f"Invalid activity {name!r}")
        if not isinstance(cost, int) or cost < 0 or duration <= 0 or duration > 8:
            raise ValueError(f"Invalid activity values for {name}")
        activities_by_city.setdefault(city, []).append((city, name, cost, tags, duration))
    for city in names:
        city_activities = activities_by_city.get(city, [])
        if len(city_activities) < 3:
            raise ValueError(f"{city} needs at least three activities")
        covered = {
            tag
            for _city, _name, _cost, tags, _duration in city_activities
            for tag in tags
        }
        if len(covered) < 3:
            raise ValueError(f"{city} activities need at least three interest tags")

    adjacency: dict[str, set[str]] = {name: set() for name in names}
    seen_routes: set[tuple] = set()
    for from_city, to_city, mode, cost, time_mins in routes:
        if from_city not in location_names or to_city not in location_names:
            raise ValueError(f"Route references unknown city: {from_city} -> {to_city}")
        if from_city == to_city:
            raise ValueError("Route cannot start and end at the same city")
        if mode not in ALLOWED_MODES:
            raise ValueError(f"Unsupported route mode {mode}")
        if not isinstance(cost, int) or cost < 0 or not isinstance(time_mins, int) or time_mins <= 0:
            raise ValueError(f"Invalid route values for {from_city} -> {to_city}")
        key = (from_city, to_city, mode)
        if key in seen_routes:
            raise ValueError(f"Duplicate route {key}")
        seen_routes.add(key)
        adjacency[from_city].add(to_city)
        adjacency[to_city].add(from_city)

    if {route[2] for route in routes} != set(ALLOWED_MODES):
        raise ValueError("Routes must cover every supported transport mode")
    visited: set[str] = set()
    queue = deque([names[0]])
    while queue:
        city = queue.popleft()
        if city in visited:
            continue
        visited.add(city)
        queue.extend(sorted(adjacency[city] - visited))
    if visited != location_names:
        raise ValueError(f"Disconnected catalogue cities: {sorted(location_names - visited)}")

    images_by_city: dict[str, list[dict[str, Any]]] = {}
    for image in images:
        city = image.get("location")
        if city not in location_names:
            raise ValueError(f"Image references unknown city {city}")
        for field in (
            "file_title",
            "url",
            "alt_text",
            "author",
            "license_name",
            "source_page_url",
        ):
            if not str(image.get(field, "")).strip():
                raise ValueError(f"Image for {city} is missing {field}")
        license_name = str(image["license_name"]).lower()
        license_url = str(image.get("license_url") or "")
        free_license = (
            "cc0" in license_name
            or "public domain" in license_name
            or "cc by" in license_name
            or "creativecommons.org/" in license_url
            or "artlibre.org" in license_url
        )
        if not free_license:
            raise ValueError(f"Image {image['file_title']} has unsupported licence")
        images_by_city.setdefault(city, []).append(image)
    for city in names:
        city_images = images_by_city.get(city, [])
        if len(city_images) < 2:
            raise ValueError(f"{city} needs at least two attributed images")
        if sum(1 for image in city_images if image.get("is_primary")) != 1:
            raise ValueError(f"{city} must have exactly one primary image")

    trip_slugs: set[str] = set()
    for trip in public_trips:
        slug = trip.get("slug")
        if not slug or slug in trip_slugs or len(slug) > 80 or not URL_SAFE_SLUG_RE.fullmatch(slug):
            raise ValueError(f"Invalid or duplicate public trip slug {slug!r}")
        trip_slugs.add(slug)
        stops = trip.get("stops", ())
        if not stops or sum(stop[1] for stop in stops) != trip.get("days"):
            raise ValueError(f"Public trip {slug} days do not match its stops")
        if any(stop[0] not in location_names for stop in stops):
            raise ValueError(f"Public trip {slug} references an unknown stop")
        for (from_city, _days, _highlights), (to_city, _days2, _highlights2) in zip(
            stops, stops[1:]
        ):
            # Stops only need a path in the graph, not a single direct edge.
            if not _has_path(adjacency, from_city, to_city):
                raise ValueError(f"Public trip {slug} has disconnected stops {from_city}->{to_city}")


def _has_path(adjacency: dict[str, set[str]], start: str, goal: str) -> bool:
    queue = deque([start])
    seen = {start}
    while queue:
        city = queue.popleft()
        if city == goal:
            return True
        for neighbor in adjacency[city]:
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return False


def build_planning_data_from_seed() -> PlanningData:
    """Build an in-memory planning snapshot from the validated seed catalogue."""
    locations: dict[str, Location] = {}
    for location in LOCATIONS:
        locations[location["name"]] = Location(
            name=location["name"],
            lat=location["lat"],
            lon=location["lon"],
            avg_food_cost_per_day=location["food_cost"],
            hotels=tuple(
                Hotel(name=name, type=hotel_type, cost_per_night=cost)
                for city, name, hotel_type, cost in HOTELS
                if city == location["name"]
            ),
            activities=tuple(
                Activity(
                    name=name,
                    cost=cost,
                    tags=tuple(tags),
                    duration_hours=duration,
                )
                for city, name, cost, tags, duration in ACTIVITIES
                if city == location["name"]
            ),
        )

    adjacency: dict[str, list[TravelEdge]] = {name: [] for name in locations}
    for from_city, to_city, mode, cost, time_mins in ROUTES:
        transport_mode = TransportMode(mode)
        adjacency[from_city].append(
            TravelEdge(to=to_city, mode=transport_mode, cost=cost, time_mins=time_mins)
        )
        adjacency[to_city].append(
            TravelEdge(to=from_city, mode=transport_mode, cost=cost, time_mins=time_mins)
        )

    return PlanningData(
        locations=locations,
        adjacency={city: tuple(edges) for city, edges in adjacency.items()},
    )
