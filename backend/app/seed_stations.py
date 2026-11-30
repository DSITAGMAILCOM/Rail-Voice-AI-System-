from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Station


SEED_STATIONS: list[dict] = [
    {
        "code": "PGW",
        "name": "Phagwara Junction",
        "aliases": [
            "Phagwara", "Phagwara Jn", "Phagwara Junction", "फगवाड़ा", "फगवाड़ा जंक्शन",
            "ਫਗਵਾੜਾ", "ਫਗਵਾੜਾ ਜੰਕਸ਼ਨ", "PGW", "Phagwara City", "LPU", "Jalandhar Cantt Near"
        ],
        "latitude": 31.2208,
        "longitude": 75.7706,
    },
    {
        "code": "NDLS",
        "name": "New Delhi",
        "aliases": [
            "New Delhi", "Delhi", "Dilli", "Nai Dilli", "दिल्ली", "नई दिल्ली",
            "ਨਵੀਂ ਦਿੱਲੀ", "दिल्ही", "नवी दिल्ली", "புது தில்லி", "নতুন দিল্লি", "NDLS", "Delhi Junction"
        ],
        "latitude": 28.6429,
        "longitude": 77.2191,
    },
    {
        "code": "DLI",
        "name": "Old Delhi Junction",
        "aliases": ["Old Delhi", "Purani Dilli", "पुरानी दिल्ली", "Delhi Jn", "DLI"],
        "latitude": 28.6619,
        "longitude": 77.2274,
    },
    {
        "code": "NZM",
        "name": "Hazrat Nizamuddin",
        "aliases": ["Nizamuddin", "Hazrat Nizamuddin", "निजामुद्दीन", "NZM"],
        "latitude": 28.5880,
        "longitude": 77.2535,
    },
    {
        "code": "ANVT",
        "name": "Anand Vihar Terminal",
        "aliases": ["Anand Vihar", "आनंद विहार", "ANVT"],
        "latitude": 28.6469,
        "longitude": 77.3160,
    },
    {
        "code": "BSB",
        "name": "Varanasi Junction",
        "aliases": [
            "Varanasi", "Banaras", "Benaras", "Kashi", "वाराणसी", "बनारस", "काशी",
            "বারাণসী", "வாரணாசி", "BSB", "Varanasi Cantt"
        ],
        "latitude": 25.3270,
        "longitude": 82.9866,
    },
    {
        "code": "CSMT",
        "name": "Chhatrapati Shivaji Maharaj Terminus",
        "aliases": [
            "Mumbai", "Bombay", "Mumbai CST", "CSMT", "VT", "मुंबई", "बंबई", "बॉम्बे",
            "मुंबई सीएसएमटी", "মুম্বাই", "மும்பை", "Bambai"
        ],
        "latitude": 18.9398,
        "longitude": 72.8355,
    },
    {
        "code": "MMCT",
        "name": "Mumbai Central",
        "aliases": ["Mumbai Central", "Bombay Central", "मुंबई सेंट्रल", "MMCT", "BCT"],
        "latitude": 18.9712,
        "longitude": 72.8195,
    },
    {
        "code": "LTT",
        "name": "Lokmanya Tilak Terminus",
        "aliases": ["LTT", "Kurla", "Lokmanya Tilak", "लोकमान्य तिलक", "कुर्ला"],
        "latitude": 19.0695,
        "longitude": 72.8919,
    },
    {
        "code": "LDH",
        "name": "Ludhiana Junction",
        "aliases": ["Ludhiana", "लुधियाना", "ਲੁਧਿਆਣਾ", "LDH", "Ludhiana Jn"],
        "latitude": 30.9120,
        "longitude": 75.8473,
    },
    {
        "code": "JUC",
        "name": "Jalandhar City",
        "aliases": ["Jalandhar", "Jallandhar", "जालंधर", "ਜਲੰਧਰ", "JUC", "Jalandhar City"],
        "latitude": 31.3260,
        "longitude": 75.5956,
    },
    {
        "code": "ASR",
        "name": "Amritsar Junction",
        "aliases": ["Amritsar", "Ambarsar", "अमृतसर", "ਅੰਮ੍ਰਿਤਸਰ", "ASR", "Golden Temple City"],
        "latitude": 31.6331,
        "longitude": 74.8667,
    },
    {
        "code": "CDG",
        "name": "Chandigarh Junction",
        "aliases": ["Chandigarh", "चंडीगढ़", "ਚੰਡੀਗੜ੍ਹ", "CDG"],
        "latitude": 30.7016,
        "longitude": 76.8214,
    },
    {
        "code": "UMB",
        "name": "Ambala Cantt Junction",
        "aliases": ["Ambala", "Ambala Cantt", "अंबाला", "ਅੰਬਾਲਾ", "UMB"],
        "latitude": 30.3381,
        "longitude": 76.8286,
    },
    {
        "code": "JAT",
        "name": "Jammu Tawi",
        "aliases": ["Jammu", "Jammu Tawi", "जम्मू", "जम्मू तवी", "ਜੰਮੂ", "JAT"],
        "latitude": 32.7073,
        "longitude": 74.8806,
    },
    {
        "code": "HWH",
        "name": "Howrah Junction",
        "aliases": [
            "Kolkata", "Calcutta", "Howrah", "कोलकाता", "कलकत्ता", "हावड़ा",
            "হাওড়া", "কলকাতা", "கொல்கத்தா", "HWH"
        ],
        "latitude": 22.5839,
        "longitude": 88.3426,
    },
    {
        "code": "SDAH",
        "name": "Sealdah",
        "aliases": ["Sealdah", "शियलदह", "শিয়ালদহ", "SDAH"],
        "latitude": 22.5673,
        "longitude": 88.3708,
    },
    {
        "code": "MAS",
        "name": "MGR Chennai Central",
        "aliases": [
            "Chennai", "Madras", "Chennai Central", "चेन्नई", "मद्रास",
            "சென்னை", "சென்னை சென்ட்ரல்", "চেন্নাই", "MAS"
        ],
        "latitude": 13.0827,
        "longitude": 80.2750,
    },
    {
        "code": "SBC",
        "name": "KSR Bengaluru City",
        "aliases": [
            "Bengaluru", "Bangalore", "Banglore", "बेंगलुरु", "बैंगलोर",
            "பெங்களூரு", "বেঙ্গালুরু", "SBC", "Majestic"
        ],
        "latitude": 12.9781,
        "longitude": 77.5697,
    },
    {
        "code": "YPR",
        "name": "Yesvantpur Junction",
        "aliases": ["Yesvantpur", "Yeshwanthpur", "यशवंतपुर", "YPR"],
        "latitude": 13.0238,
        "longitude": 77.5504,
    },
    {
        "code": "PUNE",
        "name": "Pune Junction",
        "aliases": ["Pune", "Poona", "पुणे", "पुना", "पूना", "PUNE"],
        "latitude": 18.5289,
        "longitude": 73.8744,
    },
    {
        "code": "SC",
        "name": "Secunderabad Junction",
        "aliases": ["Hyderabad", "Secunderabad", "हैदराबाद", "सिकंदराबाद", "SC", "HYB"],
        "latitude": 17.4344,
        "longitude": 78.5013,
    },
    {
        "code": "ADI",
        "name": "Ahmedabad Junction",
        "aliases": ["Ahmedabad", "Amdavad", "अहमदाबाद", "अमदावाद", "ADI", "Kalupur"],
        "latitude": 23.0265,
        "longitude": 72.6008,
    },
    {
        "code": "ST",
        "name": "Surat",
        "aliases": ["Surat", "सूरत", "ST"],
        "latitude": 21.2054,
        "longitude": 72.8407,
    },
    {
        "code": "BRC",
        "name": "Vadodara Junction",
        "aliases": ["Vadodara", "Baroda", "वडोदरा", "बड़ौदा", "BRC"],
        "latitude": 22.3106,
        "longitude": 73.1812,
    },
    {
        "code": "JP",
        "name": "Jaipur Junction",
        "aliases": ["Jaipur", "Pink City", "जयपुर", "जैनपुर", "JP"],
        "latitude": 26.9196,
        "longitude": 75.7880,
    },
    {
        "code": "LKO",
        "name": "Lucknow Charbagh",
        "aliases": ["Lucknow", "Charbagh", "लखनऊ", "चारबाग", "LKO", "LJN"],
        "latitude": 26.8317,
        "longitude": 80.9214,
    },
    {
        "code": "CNB",
        "name": "Kanpur Central",
        "aliases": ["Kanpur", "Cawnpore", "कानपुर", "CNB"],
        "latitude": 26.4539,
        "longitude": 80.3510,
    },
    {
        "code": "PNBE",
        "name": "Patna Junction",
        "aliases": ["Patna", "Patliputra", "पटना", "पाटलिपुत्र", "PNBE", "পাটনা"],
        "latitude": 25.6033,
        "longitude": 85.1370,
    },
    {
        "code": "PRYJ",
        "name": "Prayagraj Junction",
        "aliases": ["Prayagraj", "Allahabad", "प्रयागराज", "इलाहाबाद", "PRYJ", "ALD"],
        "latitude": 25.4468,
        "longitude": 81.8336,
    },
    {
        "code": "GKP",
        "name": "Gorakhpur Junction",
        "aliases": ["Gorakhpur", "गोरखपुर", "GKP"],
        "latitude": 26.7598,
        "longitude": 83.3812,
    },
    {
        "code": "AGC",
        "name": "Agra Cantt",
        "aliases": ["Agra", "Taj City", "आगरा", "आगरा कैंट", "AGC"],
        "latitude": 27.1586,
        "longitude": 77.9896,
    },
    {
        "code": "BPL",
        "name": "Bhopal Junction",
        "aliases": ["Bhopal", "भोपाल", "BPL", "RKMP"],
        "latitude": 23.2683,
        "longitude": 77.4136,
    },
    {
        "code": "NGP",
        "name": "Nagpur Junction",
        "aliases": ["Nagpur", "नागपुर", "NGP"],
        "latitude": 21.1520,
        "longitude": 79.0888,
    },
    {
        "code": "BZA",
        "name": "Vijayawada Junction",
        "aliases": ["Vijayawada", "विजयवाड़ा", "BZA"],
        "latitude": 16.5187,
        "longitude": 80.6199,
    },
    {
        "code": "VSKP",
        "name": "Visakhapatnam",
        "aliases": ["Visakhapatnam", "Vizag", "विशाखापत्तनम", "VSKP"],
        "latitude": 17.7219,
        "longitude": 83.2903,
    },
    {
        "code": "BBS",
        "name": "Bhubaneswar",
        "aliases": ["Bhubaneswar", "भुवनेश्वर", "ভুবনেশ্বর", "BBS"],
        "latitude": 20.2665,
        "longitude": 85.8436,
    },
    {
        "code": "GHY",
        "name": "Guwahati",
        "aliases": ["Guwahati", "Gauhati", "गुवाहाटी", "গুয়াহাটি", "GHY"],
        "latitude": 26.1820,
        "longitude": 91.7506,
    },
    {
        "code": "ERS",
        "name": "Ernakulam Junction",
        "aliases": ["Kochi", "Cochin", "Ernakulam", "कोच्चि", "एर्नाकुलम", "ERS"],
        "latitude": 9.9693,
        "longitude": 76.2913,
    },
    {
        "code": "TVC",
        "name": "Thiruvananthapuram Central",
        "aliases": ["Thiruvananthapuram", "Trivandrum", "तिरुवनंतपुरम", "TVC"],
        "latitude": 8.4875,
        "longitude": 76.9525,
    },
    {
        "code": "CBE",
        "name": "Coimbatore Junction",
        "aliases": ["Coimbatore", "कोयंबटूर", "கோயம்புத்தூர்", "CBE"],
        "latitude": 10.9968,
        "longitude": 76.9669,
    },
    {
        "code": "MDU",
        "name": "Madurai Junction",
        "aliases": ["Madurai", "मदुरै", "மதுரை", "MDU"],
        "latitude": 9.9195,
        "longitude": 78.1095,
    },
    {
        "code": "KOTA",
        "name": "Kota Junction",
        "aliases": ["Kota", "कोटा", "KOTA"],
        "latitude": 25.2238,
        "longitude": 75.8819,
    },
    {
        "code": "JU",
        "name": "Jodhpur Junction",
        "aliases": ["Jodhpur", "जोधपुर", "JU"],
        "latitude": 26.2838,
        "longitude": 73.0226,
    },
    {
        "code": "UDZ",
        "name": "Udaipur City",
        "aliases": ["Udaipur", "उदयपुर", "UDZ"],
        "latitude": 24.5687,
        "longitude": 73.7022,
    },
    {
        "code": "DDN",
        "name": "Dehradun",
        "aliases": ["Dehradun", "देहरादून", "DDN"],
        "latitude": 30.3144,
        "longitude": 78.0332,
    },
    {
        "code": "HW",
        "name": "Haridwar Junction",
        "aliases": ["Haridwar", "हरिद्वार", "ਹਰਿਦੁਆਰ", "HW"],
        "latitude": 29.9478,
        "longitude": 78.1558,
    },
    {
        "code": "RNC",
        "name": "Ranchi Junction",
        "aliases": ["Ranchi", "रांची", "রাঁচি", "RNC"],
        "latitude": 23.3519,
        "longitude": 85.3413,
    },
    {
        "code": "TATA",
        "name": "Tatanagar Junction",
        "aliases": ["Jamshedpur", "Tatanagar", "टाटानगर", "जमशेदपुर", "TATA"],
        "latitude": 22.7689,
        "longitude": 86.2007,
    },
    {
        "code": "INDB",
        "name": "Indore Junction",
        "aliases": ["Indore", "इंदौर", "INDB"],
        "latitude": 22.7176,
        "longitude": 75.8686,
    },
]


def seed_stations(db: Session) -> int:
    """Idempotently insert or update Indian Railways stations in Neon/PostgreSQL."""
    existing = {
        s.code: s for s in db.scalars(select(Station)).all()
    }
    count = 0
    for item in SEED_STATIONS:
        code = item["code"]
        if code in existing:
            st = existing[code]
            st.name = item["name"]
            st.aliases = item["aliases"]
            st.latitude = item["latitude"]
            st.longitude = item["longitude"]
        else:
            db.add(Station(**item))
            count += 1
    db.commit()
    return count
