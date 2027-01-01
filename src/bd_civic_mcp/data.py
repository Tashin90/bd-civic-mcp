"""Curated Bangladesh datasets used by the BD Civic MCP tools.

Accuracy notes (also surfaced to end users via tool disclaimers):

* District population figures are rounded approximations based on the
  2022 Population & Housing Census; areas are rounded km2. Treat both as
  indicative, not official statistics.
* Dhaka area coordinates are approximate centroids.
* Bus routes and market prices are curated/sample data, NOT live feeds.
* Emergency numbers are widely published government hotlines; users are
  told to verify before relying on them.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Cities with known coordinates (avoids a geocoding round-trip)
# ---------------------------------------------------------------------------

CITY_COORDS: dict[str, tuple[float, float]] = {
    "dhaka": (23.8103, 90.4125),
    "chattogram": (22.3569, 91.7832),
    "khulna": (22.8456, 89.5403),
    "rajshahi": (24.3745, 88.6042),
    "sylhet": (24.9045, 91.8699),
    "barishal": (22.7010, 90.3535),
    "rangpur": (25.7439, 89.2752),
    "mymensingh": (24.7471, 90.4203),
    "cumilla": (23.4607, 91.1809),
    "narayanganj": (23.6238, 90.5000),
    "gazipur": (23.9999, 90.4203),
    "cox's bazar": (21.4272, 92.0058),
    "bogura": (24.8465, 89.3776),
    "dinajpur": (25.6279, 88.6332),
    "jashore": (23.1634, 89.2182),
    "pabna": (24.0064, 89.2372),
    "tangail": (24.2513, 89.9167),
    "kishoreganj": (24.4449, 90.7766),
    "faridpur": (23.6070, 89.8429),
    "kushtia": (23.9013, 89.1205),
    "sirajganj": (24.4533, 89.7007),
    "jamalpur": (24.9375, 89.9378),
    "noakhali": (22.8696, 91.0995),
    "feni": (23.0159, 91.3976),
    "brahmanbaria": (23.9571, 91.1119),
    "sunamganj": (25.0658, 91.3950),
    "habiganj": (24.3745, 91.4155),
    "kurigram": (25.8054, 89.6362),
    "gaibandha": (25.3288, 89.5281),
    "netrokona": (24.8700, 90.7273),
    "bhola": (22.6859, 90.6482),
    "patuakhali": (22.3596, 90.3299),
    "satkhira": (22.7185, 89.0705),
    "bagerhat": (22.6602, 89.7895),
    "bandarban": (22.1953, 92.2184),
    "rangamati": (22.7324, 92.2985),
    "khagrachhari": (23.1193, 91.9847),
    "thakurgaon": (26.0337, 88.4617),
    "panchagarh": (26.3411, 88.5542),
    "nilphamari": (25.9318, 88.8560),
    "lalmonirhat": (25.9923, 89.2847),
    "sherpur": (25.0205, 90.0153),
    "moulvibazar": (24.4829, 91.7774),
    "chapai nawabganj": (24.5965, 88.2775),
    "naogaon": (24.8236, 88.9410),
    "natore": (24.4206, 89.0003),
    "joypurhat": (25.0968, 89.0227),
    "chuadanga": (23.6401, 88.8418),
    "jhenaidah": (23.5450, 89.1726),
    "magura": (23.4873, 89.4198),
    "meherpur": (23.7623, 88.6318),
    "narail": (23.1725, 89.5126),
    "barguna": (22.0953, 90.1121),
    "jhalokathi": (22.6406, 90.1987),
    "pirojpur": (22.5841, 89.9720),
    "chandpur": (23.2333, 90.6667),
    "lakshmipur": (22.9447, 90.8412),
    "gopalganj": (23.0050, 89.8266),
    "madaripur": (23.1641, 90.1897),
    "manikganj": (23.8617, 90.0003),
    "munshiganj": (23.5422, 90.5305),
    "narsingdi": (23.9322, 90.7151),
    "rajbari": (23.7574, 89.6444),
    "shariatpur": (23.2423, 90.4348),
}

CITY_ALIASES: dict[str, str] = {
    "chittagong": "chattogram",
    "barisal": "barishal",
    "comilla": "cumilla",
    "jessore": "jashore",
    "bogra": "bogura",
    "cox bazar": "cox's bazar",
    "coxs bazar": "cox's bazar",
    "chapainawabganj": "chapai nawabganj",
    "nawabganj": "chapai nawabganj",
}

# Division capitals, used as coordinate fallback for districts.
DIVISION_COORDS: dict[str, tuple[float, float]] = {
    "Dhaka": CITY_COORDS["dhaka"],
    "Chattogram": CITY_COORDS["chattogram"],
    "Rajshahi": CITY_COORDS["rajshahi"],
    "Khulna": CITY_COORDS["khulna"],
    "Barishal": CITY_COORDS["barishal"],
    "Sylhet": CITY_COORDS["sylhet"],
    "Rangpur": CITY_COORDS["rangpur"],
    "Mymensingh": CITY_COORDS["mymensingh"],
}

# ---------------------------------------------------------------------------
# 64 districts: (name, division, population approx 2022, area km2, known_for)
# ---------------------------------------------------------------------------

_DISTRICT_ROWS: list[tuple[str, str, int, float, str]] = [
    # Dhaka Division (13)
    ("Dhaka", "Dhaka", 14734000, 1464, "Capital city, Buriganga river, old Dhaka heritage"),
    ("Faridpur", "Dhaka", 2162000, 2073, "Padma river chars, jute and agriculture"),
    ("Gazipur", "Dhaka", 5263000, 1807, "Garment factories, Bhawal forest, Safari Park"),
    ("Gopalganj", "Dhaka", 1298000, 1490, "Birthplace of Bangabandhu (Tungipara)"),
    ("Kishoreganj", "Dhaka", 3273000, 2689, "Haor wetlands, Nikli haor, Sholakia Eidgah"),
    ("Madaripur", "Dhaka", 1293000, 1145, "Padma bridge approach, dates (khejur gur)"),
    ("Manikganj", "Dhaka", 1561000, 1379, "Baliati Zamindar Palace, Padma-Jamuna confluence area"),
    ("Munshiganj", "Dhaka", 1626000, 1004, "Bikrampur heritage, Padma river, potato farming"),
    ("Narayanganj", "Dhaka", 3913000, 759, "Knitwear industry, Shitalakshya river port"),
    ("Narsingdi", "Dhaka", 2584000, 1141, "Textile mills, Wari-Bateshwar archaeological site"),
    ("Rajbari", "Dhaka", 1190000, 1093, "Goalanda Ghat, Padma river crossing"),
    ("Shariatpur", "Dhaka", 1289000, 1182, "Padma chars, river erosion-prone area"),
    ("Tangail", "Dhaka", 4041000, 3414, "Tangail saree weaving, Madhupur forest"),
    # Chattogram Division (11)
    ("Bandarban", "Chattogram", 481000, 4479, "Hill district, Nilgiri, Boga Lake, tribal culture"),
    ("Brahmanbaria", "Chattogram", 3310000, 1927, "Titas river, gas fields, cultural heritage"),
    ("Chandpur", "Chattogram", 2636000, 1704, "Padma-Meghna confluence, hilsa fish"),
    ("Chattogram", "Chattogram", 9170000, 5283, "Main seaport, Patenga beach, hill tracts gateway"),
    ("Cox's Bazar", "Chattogram", 2917000, 2492, "Longest sea beach, Saint Martin's Island"),
    ("Cumilla", "Chattogram", 6212000, 3085, "Mainamati archaeological site, roshmalai sweets"),
    ("Feni", "Chattogram", 1654000, 928, "Muhuri river, border trade with India"),
    ("Khagrachhari", "Chattogram", 715000, 2699, "Hill district, Alutila cave, Sajek valley route"),
    ("Lakshmipur", "Chattogram", 1943000, 1456, "Meghna estuary, betel leaf and coconut"),
    ("Noakhali", "Chattogram", 3625000, 4202, "Nijhum Dwip, Meghna delta chars"),
    ("Rangamati", "Chattogram", 648000, 6116, "Kaptai Lake, largest district by area"),
    # Rajshahi Division (8)
    ("Bogura", "Rajshahi", 3734000, 2898, "Mahasthangarh ancient city, curd (doi)"),
    ("Joypurhat", "Rajshahi", 959000, 965, "Rice and potato farming, limestone mining"),
    ("Naogaon", "Rajshahi", 2782000, 3436, "Paharpur Buddhist monastery (Somapura Mahavihara)"),
    ("Natore", "Rajshahi", 1858000, 1900, "Chalan Beel wetland, Rani Bhabani palace"),
    ("Chapai Nawabganj", "Rajshahi", 1846000, 1703, "Mango capital, Sonamasjid land port"),
    ("Pabna", "Rajshahi", 2909000, 2372, "Rooppur nuclear plant, Pabna saree"),
    ("Rajshahi", "Rajshahi", 2920000, 2425, "Silk city, Padma river, Rajshahi University, mango"),
    ("Sirajganj", "Rajshahi", 3358000, 2498, "Bangabandhu Bridge, handloom weaving"),
    # Khulna Division (10)
    ("Bagerhat", "Khulna", 1613000, 3959, "Sixty Dome Mosque (UNESCO), Sundarbans gateway"),
    ("Chuadanga", "Khulna", 1247000, 1174, "Darshana border, sugar mills, extreme temperatures"),
    ("Jashore", "Khulna", 3082000, 2607, "Benapole land port, date palm jaggery, flower farming"),
    ("Jhenaidah", "Khulna", 1986000, 1965, "Agriculture, banana and betel leaf"),
    ("Khulna", "Khulna", 2614000, 4395, "Sundarbans gateway, Mongla port nearby, shrimp industry"),
    ("Kushtia", "Khulna", 2150000, 1609, "Lalon Shah shrine, Rabindranath's Shilaidaha Kuthibari"),
    ("Magura", "Khulna", 1039000, 1039, "Agriculture, Nabaganga river"),
    ("Meherpur", "Khulna", 705000, 716, "Mujibnagar (1971 govt); smallest district"),
    ("Narail", "Khulna", 788000, 968, "Chitra river, artist SM Sultan's hometown"),
    ("Satkhira", "Khulna", 2200000, 3818, "Sundarbans, shrimp farming, cyclone-prone coast"),
    # Barishal Division (6)
    ("Barguna", "Barishal", 1010000, 1831, "Coastal district, Kuakata nearby, cyclone-prone"),
    ("Barishal", "Barishal", 2571000, 2791, "River port city, floating guava market, rice bowl"),
    ("Bhola", "Barishal", 1932000, 3737, "Largest island district, Meghna estuary, hilsa"),
    ("Jhalokathi", "Barishal", 661000, 749, "Floating guava market, Sugandha river"),
    ("Patuakhali", "Barishal", 1727000, 3221, "Kuakata sea beach, Payra port"),
    ("Pirojpur", "Barishal", 1200000, 1278, "Floating markets, guava and hog plum orchards"),
    # Sylhet Division (4)
    ("Habiganj", "Sylhet", 2359000, 2637, "Tea gardens, gas fields, haor wetlands"),
    ("Moulvibazar", "Sylhet", 2276000, 2799, "Sreemangal tea gardens, Lawachara rainforest"),
    ("Sunamganj", "Sylhet", 2695000, 3747, "Tanguar Haor, haor basin, flash-flood prone"),
    ("Sylhet", "Sylhet", 3857000, 3490, "Tea gardens, Hazrat Shahjalal shrine"),
    # Rangpur Division (8)
    ("Dinajpur", "Rangpur", 3316000, 3438, "Kantajew Temple, rice and litchi"),
    ("Gaibandha", "Rangpur", 2562000, 2179, "Brahmaputra/Jamuna chars, flood-prone"),
    ("Kurigram", "Rangpur", 2329000, 2296, "Brahmaputra chars, severe flood and erosion prone"),
    ("Lalmonirhat", "Rangpur", 1428000, 1247, "Teesta river, Burimari land port"),
    ("Nilphamari", "Rangpur", 2098000, 1643, "Uttara EPZ, Saidpur airport/railway workshop"),
    ("Panchagarh", "Rangpur", 1179000, 1405, "Northernmost district, tea gardens"),
    ("Rangpur", "Rangpur", 3169000, 2358, "Northern regional hub, Tajhat Palace, tobacco/rice"),
    ("Thakurgaon", "Rangpur", 1652000, 1782, "Rice and wheat, Tangon river"),
    # Mymensingh Division (4)
    ("Jamalpur", "Mymensingh", 2500000, 2115, "Jamuna river, flood-prone, handloom"),
    ("Mymensingh", "Mymensingh", 5899000, 4363, "Brahmaputra river, Agricultural University"),
    ("Netrokona", "Mymensingh", 2354000, 2794, "Haor wetlands, Someshwari river, Birishiri"),
    ("Sherpur", "Mymensingh", 1501000, 1364, "Garo hills foothills, Madhutila eco-park"),
]

DISTRICTS: list[dict] = [
    {
        "name": name,
        "division": division,
        "population_approx": population,
        "area_km2_approx": area,
        "known_for": known_for,
    }
    for name, division, population, area, known_for in _DISTRICT_ROWS
]

# Historical flood proneness: high / medium / low (qualitative, curated).
FLOOD_PRONENESS: dict[str, str] = {
    "sunamganj": "high", "sylhet": "high", "kurigram": "high", "gaibandha": "high",
    "jamalpur": "high", "netrokona": "high", "kishoreganj": "high", "habiganj": "high",
    "sirajganj": "high", "bhola": "high", "barguna": "high", "patuakhali": "high",
    "satkhira": "high", "bagerhat": "high", "noakhali": "high", "chandpur": "high",
    "lalmonirhat": "high", "shariatpur": "high", "moulvibazar": "medium",
    "mymensingh": "medium", "tangail": "medium", "faridpur": "medium",
    "barishal": "medium", "khulna": "medium", "rangpur": "medium", "dinajpur": "medium",
    "bogura": "medium", "pabna": "medium", "rajbari": "medium", "madaripur": "medium",
    "lakshmipur": "medium", "feni": "medium", "brahmanbaria": "medium",
    "cox's bazar": "medium", "chattogram": "medium", "sherpur": "medium",
    "thakurgaon": "medium", "nilphamari": "medium", "dhaka": "medium",
}

# ---------------------------------------------------------------------------
# Dhaka traffic areas (32) with approximate centroids and a road graph
# ---------------------------------------------------------------------------

# name -> (lat, lng, base_congestion 0..1 at off-peak)
DHAKA_AREAS: dict[str, tuple[float, float, float]] = {
    "Shahbagh": (23.7380, 90.3956, 0.55),
    "Farmgate": (23.7561, 90.3872, 0.60),
    "Karwan Bazar": (23.7509, 90.3935, 0.58),
    "Tejgaon": (23.7639, 90.3920, 0.50),
    "Motijheel": (23.7330, 90.4172, 0.62),
    "Gulistan": (23.7255, 90.4122, 0.65),
    "Paltan": (23.7324, 90.4070, 0.58),
    "Uttara": (23.8759, 90.3795, 0.45),
    "Airport": (23.8513, 90.4003, 0.48),
    "Banani": (23.7937, 90.4066, 0.50),
    "Gulshan": (23.7806, 90.4193, 0.48),
    "Mohakhali": (23.7802, 90.4057, 0.58),
    "Bashundhara": (23.8191, 90.4523, 0.40),
    "Badda": (23.7806, 90.4266, 0.55),
    "Dhanmondi": (23.7461, 90.3742, 0.50),
    "Mohammadpur": (23.7657, 90.3587, 0.50),
    "Mirpur-1": (23.7956, 90.3537, 0.55),
    "Mirpur-10": (23.8069, 90.3687, 0.58),
    "Pallabi": (23.8242, 90.3654, 0.42),
    "Shyamoli": (23.7730, 90.3653, 0.48),
    "Gabtoli": (23.7833, 90.3444, 0.52),
    "Rampura": (23.7619, 90.4213, 0.55),
    "Khilgaon": (23.7509, 90.4290, 0.50),
    "Malibagh": (23.7488, 90.4143, 0.58),
    "Jatrabari": (23.7104, 90.4347, 0.55),
    "Demra": (23.7210, 90.4840, 0.38),
    "Lalbagh": (23.7189, 90.3880, 0.52),
    "Kamrangirchar": (23.7233, 90.3722, 0.48),
    "Keraniganj": (23.6880, 90.3850, 0.40),
    "Sadarghat": (23.7099, 90.4072, 0.60),
    "Wari": (23.7194, 90.4186, 0.50),
    "Gendaria": (23.7050, 90.4220, 0.45),
}

# Undirected road links between areas (approximate major-road adjacency).
DHAKA_EDGES: list[tuple[str, str]] = [
    ("Uttara", "Airport"), ("Airport", "Banani"), ("Airport", "Bashundhara"),
    ("Banani", "Gulshan"), ("Banani", "Mohakhali"), ("Gulshan", "Badda"),
    ("Gulshan", "Mohakhali"), ("Mohakhali", "Tejgaon"), ("Mohakhali", "Badda"),
    ("Badda", "Rampura"), ("Badda", "Bashundhara"), ("Rampura", "Malibagh"),
    ("Rampura", "Khilgaon"), ("Khilgaon", "Malibagh"), ("Khilgaon", "Jatrabari"),
    ("Malibagh", "Motijheel"), ("Tejgaon", "Farmgate"), ("Tejgaon", "Karwan Bazar"),
    ("Farmgate", "Karwan Bazar"), ("Farmgate", "Shyamoli"), ("Karwan Bazar", "Shahbagh"),
    ("Shahbagh", "Paltan"), ("Shahbagh", "Dhanmondi"), ("Paltan", "Gulistan"),
    ("Paltan", "Motijheel"), ("Gulistan", "Motijheel"), ("Gulistan", "Wari"),
    ("Motijheel", "Wari"), ("Wari", "Gendaria"), ("Wari", "Jatrabari"),
    ("Gendaria", "Sadarghat"), ("Gendaria", "Jatrabari"), ("Sadarghat", "Lalbagh"),
    ("Sadarghat", "Keraniganj"), ("Lalbagh", "Kamrangirchar"), ("Lalbagh", "Dhanmondi"),
    ("Kamrangirchar", "Keraniganj"), ("Kamrangirchar", "Mohammadpur"),
    ("Dhanmondi", "Mohammadpur"), ("Dhanmondi", "Shyamoli"), ("Mohammadpur", "Shyamoli"),
    ("Shyamoli", "Gabtoli"), ("Shyamoli", "Mirpur-1"), ("Gabtoli", "Mirpur-1"),
    ("Mirpur-1", "Mirpur-10"), ("Mirpur-10", "Pallabi"), ("Mirpur-10", "Airport"),
    ("Pallabi", "Uttara"), ("Jatrabari", "Demra"), ("Demra", "Khilgaon"),
    ("Farmgate", "Dhanmondi"), ("Motijheel", "Khilgaon"),
    ("Mohakhali", "Farmgate"), ("Farmgate", "Shahbagh"), ("Airport", "Mohakhali"),
    ("Gulshan", "Rampura"), ("Tejgaon", "Malibagh"), ("Karwan Bazar", "Malibagh"),
]

# ---------------------------------------------------------------------------
# Emergency numbers (widely published government hotlines; verify before use)
# ---------------------------------------------------------------------------

EMERGENCY_NUMBERS: list[dict] = [
    {"number": "999", "name": "National Emergency Service (police/fire/ambulance)",
     "categories": ["police", "fire", "medical", "emergency"], "hours": "24/7, toll-free"},
    {"number": "16163", "name": "Fire Service & Civil Defence hotline",
     "categories": ["fire"], "hours": "24/7"},
    {"number": "16263", "name": "Shastho Batayon (DGHS health information)",
     "categories": ["medical", "health"], "hours": "24/7"},
    {"number": "333", "name": "Government information & services helpline",
     "categories": ["govt", "government", "info"], "hours": "24/7"},
    {"number": "109", "name": "National helpline for violence against women & children",
     "categories": ["women", "child"], "hours": "24/7, toll-free"},
    {"number": "1098", "name": "Child helpline",
     "categories": ["child"], "hours": "24/7, toll-free"},
    {"number": "106", "name": "Anti-Corruption Commission (ACC) hotline",
     "categories": ["govt", "government", "corruption"], "hours": "office hours"},
]

# ---------------------------------------------------------------------------
# Curated Dhaka bus routes (sample data - routes change; verify locally)
# ---------------------------------------------------------------------------

BUS_ROUTES: list[dict] = [
    {"route": "Raida", "from": "Uttara", "to": "Motijheel",
     "via": ["Airport", "Banani", "Mohakhali", "Farmgate", "Shahbagh", "Gulistan"]},
    {"route": "Anabil", "from": "Uttara", "to": "Motijheel",
     "via": ["Airport", "Farmgate", "Karwan Bazar", "Shahbagh", "Paltan"]},
    {"route": "Turag", "from": "Tongi", "to": "Motijheel",
     "via": ["Uttara", "Airport", "Banani", "Mohakhali", "Farmgate", "Shahbagh"]},
    {"route": "Victor Classic", "from": "Sadarghat", "to": "Gabtoli",
     "via": ["Gulistan", "Paltan", "Shahbagh", "Farmgate", "Shyamoli"]},
    {"route": "Trans Silva", "from": "Mirpur-1", "to": "Motijheel",
     "via": ["Shyamoli", "Farmgate", "Shahbagh", "Gulistan"]},
    {"route": "Shikhar", "from": "Mirpur-10", "to": "Gulistan",
     "via": ["Mirpur-1", "Shyamoli", "Farmgate", "Shahbagh"]},
    {"route": "BRTC (double decker)", "from": "Uttara", "to": "Motijheel",
     "via": ["Airport", "Banani", "Mohakhali", "Farmgate", "Shahbagh", "Paltan"]},
    {"route": "Green Dhaka", "from": "Mirpur-10", "to": "Motijheel",
     "via": ["Pallabi", "Airport", "Banani", "Mohakhali", "Farmgate"]},
    {"route": "Supravat", "from": "Uttara", "to": "Sadarghat",
     "via": ["Airport", "Farmgate", "Shahbagh", "Gulistan"]},
    {"route": "Balaka", "from": "Sayedabad", "to": "Airport",
     "via": ["Jatrabari", "Gulistan", "Shahbagh", "Farmgate", "Banani"]},
    {"route": "Dishari", "from": "Mirpur-10", "to": "Jatrabari",
     "via": ["Farmgate", "Shahbagh", "Gulistan", "Wari"]},
    {"route": "Rajdhani", "from": "Mohammadpur", "to": "Motijheel",
     "via": ["Dhanmondi", "Shahbagh", "Paltan", "Gulistan"]},
    {"route": "Midline", "from": "Mohammadpur", "to": "Gulistan",
     "via": ["Dhanmondi", "Shahbagh", "Paltan"]},
    {"route": "Alif", "from": "Mirpur-10", "to": "Badda",
     "via": ["Pallabi", "Airport", "Banani", "Gulshan"]},
    {"route": "Akash", "from": "Keraniganj", "to": "Uttara",
     "via": ["Sadarghat", "Gulistan", "Shahbagh", "Farmgate", "Airport"]},
    {"route": "Salsabil", "from": "Bashundhara", "to": "Motijheel",
     "via": ["Badda", "Rampura", "Malibagh", "Khilgaon"]},
]

# ---------------------------------------------------------------------------
# Sample essential-commodity prices (BDT) - NOT a live feed
# ---------------------------------------------------------------------------

MARKET_PRICES: list[dict] = [
    {"item": "rice (coarse)", "aliases": ["rice", "chal", "চাল"], "unit": "kg",
     "price_bdt_min": 52, "price_bdt_max": 62, "typical_bdt": 57},
    {"item": "rice (miniket)", "aliases": ["miniket"], "unit": "kg",
     "price_bdt_min": 72, "price_bdt_max": 86, "typical_bdt": 79},
    {"item": "egg", "aliases": ["eggs", "dim", "ডিম"], "unit": "piece (dozen ~12x)",
     "price_bdt_min": 11, "price_bdt_max": 14, "typical_bdt": 12},
    {"item": "onion", "aliases": ["peyaj", "পেঁয়াজ"], "unit": "kg",
     "price_bdt_min": 55, "price_bdt_max": 85, "typical_bdt": 70},
    {"item": "potato", "aliases": ["alu", "আলু"], "unit": "kg",
     "price_bdt_min": 35, "price_bdt_max": 55, "typical_bdt": 45},
    {"item": "soybean oil", "aliases": ["oil", "tel", "তেল", "soybean"], "unit": "litre",
     "price_bdt_min": 165, "price_bdt_max": 195, "typical_bdt": 180},
    {"item": "sugar", "aliases": ["chini", "চিনি"], "unit": "kg",
     "price_bdt_min": 115, "price_bdt_max": 140, "typical_bdt": 128},
    {"item": "flour (atta)", "aliases": ["flour", "atta", "আটা", "maida"], "unit": "kg",
     "price_bdt_min": 48, "price_bdt_max": 65, "typical_bdt": 56},
    {"item": "broiler chicken", "aliases": ["chicken", "murgi", "মুরগি"], "unit": "kg",
     "price_bdt_min": 170, "price_bdt_max": 230, "typical_bdt": 200},
    {"item": "beef", "aliases": ["gorur mangsho", "গরুর মাংস"], "unit": "kg",
     "price_bdt_min": 680, "price_bdt_max": 820, "typical_bdt": 750},
    {"item": "milk", "aliases": ["dudh", "দুধ"], "unit": "litre",
     "price_bdt_min": 80, "price_bdt_max": 105, "typical_bdt": 92},
    {"item": "lentil (masoor dal)", "aliases": ["lentil", "dal", "ডাল"], "unit": "kg",
     "price_bdt_min": 120, "price_bdt_max": 165, "typical_bdt": 142},
    {"item": "garlic", "aliases": ["roshun", "রসুন"], "unit": "kg",
     "price_bdt_min": 170, "price_bdt_max": 250, "typical_bdt": 210},
    {"item": "green chili", "aliases": ["chili", "morich", "মরিচ", "chilli"], "unit": "kg",
     "price_bdt_min": 70, "price_bdt_max": 180, "typical_bdt": 120},
]

# ---------------------------------------------------------------------------
# Public exam guidance (generic; official boards are the source of truth)
# ---------------------------------------------------------------------------

EXAM_INFO: dict[str, dict] = {
    "SSC": {
        "full_name": "Secondary School Certificate (class 10)",
        "typical_exam_months": "Usually February-April (routine varies by year)",
        "subjects": ["Bangla", "English", "Mathematics", "Science / group subjects",
                     "Bangladesh & Global Studies", "Religion", "ICT"],
        "tips": ["Solve previous years' board questions with a timer",
                 "Revise CQ (creative) + MCQ separately; MCQ needs speed practice",
                 "Follow your own board's routine and admit-card instructions"],
        "official_sources": ["https://www.educationboard.gov.bd",
                             "Your education board's official website"],
    },
    "HSC": {
        "full_name": "Higher Secondary Certificate (class 12)",
        "typical_exam_months": "Usually April-August (routine varies by year)",
        "subjects": ["Bangla", "English", "ICT",
                     "Group subjects (Science/Commerce/Humanities)"],
        "tips": ["Prioritise group subjects - they drive university admission",
                 "Practice CQ writing within exam time limits",
                 "Check practical exam dates separately with your college"],
        "official_sources": ["https://www.educationboard.gov.bd",
                             "Your education board's official website"],
    },
    "JSC": {
        "full_name": "Junior School Certificate (class 8) - legacy exam",
        "typical_exam_months": "Historically November; JSC/JDC public exams were "
                             "discontinued under curriculum reforms - confirm current status",
        "subjects": ["Bangla", "English", "Mathematics", "Science", "Religion", "ICT"],
        "tips": ["Confirm with your school whether any class-8 public exam applies now",
                 "Focus on school-based continuous assessment if no public exam"],
        "official_sources": ["https://www.educationboard.gov.bd",
                             "https://dshe.gov.bd (Directorate of Secondary & Higher Education)"],
    },
    "PSC": {
        "full_name": "Primary School Certificate / PECE (class 5) - legacy exam",
        "typical_exam_months": "Historically November-December; PECE was discontinued - "
                             "confirm current status with the school",
        "subjects": ["Bangla", "English", "Mathematics", "Science",
                     "Bangladesh & Global Studies", "Religion"],
        "tips": ["Confirm current class-5 assessment rules with the school",
                 "Build reading, writing and basic maths fluency daily"],
        "official_sources": ["https://www.dpe.gov.bd (Directorate of Primary Education)",
                             "https://mopme.gov.bd (Ministry of Primary & Mass Education)"],
    },
}
