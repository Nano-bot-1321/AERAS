import re
import requests
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

# Offline fallback locations database (used if network/Nominatim is unavailable)
OFFLINE_LOCATIONS = {
    "tambaram": {"name": "Tambaram, Chennai, Tamil Nadu, India", "latitude": 12.9250, "longitude": 80.1000},
    "chromepet": {"name": "Chromepet, Chennai, Tamil Nadu, India", "latitude": 12.9516, "longitude": 80.1462},
    "pallavaram": {"name": "Pallavaram, Chennai, Tamil Nadu, India", "latitude": 12.9675, "longitude": 80.1491},
    "mudichur": {"name": "Mudichur, Chennai, Tamil Nadu, India", "latitude": 12.9100, "longitude": 80.0800},
    "guindy": {"name": "Guindy, Chennai, Tamil Nadu, India", "latitude": 13.0067, "longitude": 80.2026},
    "velachery": {"name": "Velachery, Chennai, Tamil Nadu, India", "latitude": 12.9815, "longitude": 80.2180},
    "anna nagar": {"name": "Anna Nagar, Chennai, Tamil Nadu, India", "latitude": 13.0850, "longitude": 80.2101},
    "t nagar": {"name": "T. Nagar, Chennai, Tamil Nadu, India", "latitude": 13.0418, "longitude": 80.2341},
    "adyar": {"name": "Adyar, Chennai, Tamil Nadu, India", "latitude": 13.0012, "longitude": 80.2565},
    "chennai": {"name": "Chennai, Tamil Nadu, India", "latitude": 13.0827, "longitude": 80.2707},
    "coimbatore": {"name": "Coimbatore, Tamil Nadu, India", "latitude": 11.0168, "longitude": 76.9558},
    "madurai": {"name": "Madurai, Tamil Nadu, India", "latitude": 9.9252, "longitude": 78.1198},
    "trichy": {"name": "Tiruchirappalli, Tamil Nadu, India", "latitude": 10.7905, "longitude": 78.7047},
    "tiruchirappalli": {"name": "Tiruchirappalli, Tamil Nadu, India", "latitude": 10.7905, "longitude": 78.7047},
    "salem": {"name": "Salem, Tamil Nadu, India", "latitude": 11.6643, "longitude": 78.1460},
    "bengaluru": {"name": "Bengaluru, Karnataka, India", "latitude": 12.9716, "longitude": 77.5946},
    "bangalore": {"name": "Bengaluru, Karnataka, India", "latitude": 12.9716, "longitude": 77.5946},
    "mysuru": {"name": "Mysuru, Karnataka, India", "latitude": 12.2958, "longitude": 76.6394},
    "hyderabad": {"name": "Hyderabad, Telangana, India", "latitude": 17.3850, "longitude": 78.4867},
    "visakhapatnam": {"name": "Visakhapatnam, Andhra Pradesh, India", "latitude": 17.6868, "longitude": 83.2185},
    "kochi": {"name": "Kochi, Kerala, India", "latitude": 9.9312, "longitude": 76.2673},
    "thiruvananthapuram": {"name": "Thiruvananthapuram, Kerala, India", "latitude": 8.5241, "longitude": 76.9366},
    "mumbai": {"name": "Mumbai, Maharashtra, India", "latitude": 19.0760, "longitude": 72.8777},
    "pune": {"name": "Pune, Maharashtra, India", "latitude": 18.5204, "longitude": 73.8567},
    "nagpur": {"name": "Nagpur, Maharashtra, India", "latitude": 21.1458, "longitude": 79.0882},
    "ahmedabad": {"name": "Ahmedabad, Gujarat, India", "latitude": 23.0225, "longitude": 72.5714},
    "surat": {"name": "Surat, Gujarat, India", "latitude": 21.1702, "longitude": 72.8311},
    "goa": {"name": "Panaji, Goa, India", "latitude": 15.4909, "longitude": 73.8278},
    "delhi": {"name": "New Delhi, Delhi, India", "latitude": 28.6139, "longitude": 77.2090},
    "new delhi": {"name": "New Delhi, Delhi, India", "latitude": 28.6139, "longitude": 77.2090},
    "jaipur": {"name": "Jaipur, Rajasthan, India", "latitude": 26.9124, "longitude": 75.7873},
    "lucknow": {"name": "Lucknow, Uttar Pradesh, India", "latitude": 26.8467, "longitude": 80.9462},
    "kanpur": {"name": "Kanpur, Uttar Pradesh, India", "latitude": 26.4499, "longitude": 80.3319},
    "varanasi": {"name": "Varanasi, Uttar Pradesh, India", "latitude": 25.3176, "longitude": 82.9739},
    "chandigarh": {"name": "Chandigarh, India", "latitude": 30.7333, "longitude": 76.7794},
    "dehradun": {"name": "Dehradun, Uttarakhand, India", "latitude": 30.3165, "longitude": 78.0322},
    "srinagar": {"name": "Srinagar, Jammu & Kashmir, India", "latitude": 34.0837, "longitude": 74.7973},
    "bhopal": {"name": "Bhopal, Madhya Pradesh, India", "latitude": 23.2599, "longitude": 77.4126},
    "indore": {"name": "Indore, Madhya Pradesh, India", "latitude": 22.7196, "longitude": 75.8577},
    "raipur": {"name": "Raipur, Chhattisgarh, India", "latitude": 21.2514, "longitude": 81.6296},
    "patna": {"name": "Patna, Bihar, India", "latitude": 25.5941, "longitude": 85.1376},
    "ranchi": {"name": "Ranchi, Jharkhand, India", "latitude": 23.3441, "longitude": 85.3096},
    "kolkata": {"name": "Kolkata, West Bengal, India", "latitude": 22.5726, "longitude": 88.3639},
    "bhubaneswar": {"name": "Bhubaneswar, Odisha, India", "latitude": 20.2961, "longitude": 85.8245},
    "guwahati": {"name": "Guwahati, Assam, India", "latitude": 26.1445, "longitude": 91.7362},
    "dubai": {"name": "Dubai, United Arab Emirates", "latitude": 25.2048, "longitude": 55.2708},
    "london": {"name": "London, United Kingdom", "latitude": 51.5074, "longitude": -0.1278},
    "new york": {"name": "New York, NY, USA", "latitude": 40.7128, "longitude": -74.0060},
    "tokyo": {"name": "Tokyo, Japan", "latitude": 35.6762, "longitude": 139.6503},
    "singapore": {"name": "Singapore", "latitude": 1.3521, "longitude": 103.8198},
}

_GEOCODE_CACHE = {}
_REVERSE_CACHE = {}

_geolocator = Nominatim(user_agent="aeras_emergency_dispatch_system_v2", timeout=5)


def geocode_location(query: str) -> dict | None:
    """
    Detect coordinates and full address for ANY location query worldwide.
    Uses OpenStreetMap Nominatim with caching and offline fallback.
    """
    if not query or not str(query).strip():
        return None

    clean_query = str(query).strip()
    cache_key = clean_query.lower()

    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    # Try live Nominatim geocoder for exact global detection
    try:
        location = _geolocator.geocode(clean_query, addressdetails=True)
        if location:
            raw = location.raw or {}
            addr = raw.get("address", {})
            city = (
                addr.get("city")
                or addr.get("town")
                or addr.get("village")
                or addr.get("suburb")
                or addr.get("state_district")
                or addr.get("state")
                or ""
            )
            result = {
                "query": clean_query,
                "name": location.address,
                "short_name": clean_query if len(clean_query) > 2 else location.address.split(",")[0],
                "city": city,
                "country": addr.get("country", ""),
                "latitude": round(float(location.latitude), 6),
                "longitude": round(float(location.longitude), 6),
                "source": "Nominatim Live GIS"
            }
            _GEOCODE_CACHE[cache_key] = result
            return result
    except (GeocoderTimedOut, GeocoderServiceError, Exception):
        pass

    # Fallback to offline database if Nominatim fails or no match
    for key, data in OFFLINE_LOCATIONS.items():
        if key in cache_key or cache_key in key:
            result = {
                "query": clean_query,
                "name": data["name"],
                "short_name": data["name"].split(",")[0],
                "city": data["name"].split(",")[1].strip() if "," in data["name"] else "",
                "country": data["name"].split(",")[-1].strip(),
                "latitude": data["latitude"],
                "longitude": data["longitude"],
                "source": "Offline GIS Cache"
            }
            _GEOCODE_CACHE[cache_key] = result
            return result

    return None


def search_locations(query: str, limit: int = 5) -> list[dict]:
    """
    Return up to `limit` matching candidate locations worldwide for a search query.
    """
    if not query or not str(query).strip():
        return []

    clean_query = str(query).strip()
    results = []

    try:
        locations = _geolocator.geocode(clean_query, exactly_one=False, limit=limit, addressdetails=True)
        if locations:
            for loc in locations:
                raw = loc.raw or {}
                addr = raw.get("address", {})
                results.append({
                    "name": loc.address,
                    "short_name": loc.address.split(",")[0].strip(),
                    "latitude": round(float(loc.latitude), 6),
                    "longitude": round(float(loc.longitude), 6),
                    "type": raw.get("type", "place"),
                    "country": addr.get("country", ""),
                    "source": "Nominatim Live GIS"
                })
    except Exception:
        pass

    if not results:
        single = geocode_location(clean_query)
        if single:
            results.append(single)

    return results


def reverse_geocode(latitude: float, longitude: float) -> dict:
    """
    Convert any (latitude, longitude) pair into a readable street/city/country address.
    """
    key = (round(float(latitude), 4), round(float(longitude), 4))
    if key in _REVERSE_CACHE:
        return _REVERSE_CACHE[key]

    try:
        loc = _geolocator.reverse((latitude, longitude), exactly_one=True, language="en")
        if loc:
            raw = loc.raw or {}
            addr = raw.get("address", {})
            parts = [
                addr.get("road") or addr.get("neighbourhood") or addr.get("suburb"),
                addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district"),
                addr.get("state")
            ]
            short_parts = [p for p in parts if p]
            short_name = ", ".join(short_parts) if short_parts else loc.address.split(",")[0]
            result = {
                "address": loc.address,
                "short_name": short_name,
                "latitude": round(float(latitude), 6),
                "longitude": round(float(longitude), 6),
                "source": "Nominatim Reverse GIS"
            }
            _REVERSE_CACHE[key] = result
            return result
    except Exception:
        pass

    return {
        "address": f"Coordinates ({latitude:.4f}, {longitude:.4f})",
        "short_name": f"GPS ({latitude:.4f}, {longitude:.4f})",
        "latitude": round(float(latitude), 6),
        "longitude": round(float(longitude), 6),
        "source": "GPS Fallback"
    }


def detect_current_location() -> dict:
    """
    Auto-detect the user's current geographic location via IP geolocation.
    Falls back cleanly to default Tambaram coordinates if offline.
    """
    # Provider 1: ip-api.com
    try:
        resp = requests.get("http://ip-api.com/json/", timeout=4)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == "success" and data.get("lat") is not None:
                city = data.get("city", "")
                region = data.get("regionName", "")
                country = data.get("country", "")
                name_parts = [p for p in [city, region, country] if p]
                return {
                    "success": True,
                    "name": ", ".join(name_parts) or "Detected Current Location",
                    "short_name": f"{city}, {region}".strip(", ") or "Current Location",
                    "latitude": round(float(data["lat"]), 6),
                    "longitude": round(float(data["lon"]), 6),
                    "source": "Live IP Geolocation"
                }
    except Exception:
        pass

    # Provider 2: ipinfo.io
    try:
        resp = requests.get("https://ipinfo.io/json", timeout=4)
        if resp.status_code == 200:
            data = resp.json()
            loc_str = data.get("loc", "")
            if "," in loc_str:
                lat_s, lon_s = loc_str.split(",")
                city = data.get("city", "")
                region = data.get("region", "")
                country = data.get("country", "")
                name_parts = [p for p in [city, region, country] if p]
                return {
                    "success": True,
                    "name": ", ".join(name_parts) or "Detected Current Location",
                    "short_name": f"{city}, {region}".strip(", ") or "Current Location",
                    "latitude": round(float(lat_s), 6),
                    "longitude": round(float(lon_s), 6),
                    "source": "Live IP Geolocation (ipinfo)"
                }
    except Exception:
        pass

    return {
        "success": False,
        "name": "Tambaram, Chennai, Tamil Nadu, India",
        "short_name": "Tambaram, Chennai",
        "latitude": 12.9250,
        "longitude": 80.1000,
        "source": "Default Fallback"
    }


def extract_location_from_text(text: str) -> dict | None:
    """
    Detect and geocode a place name mentioned inside natural-language text
    (e.g., 'Fire near Anna Nagar, Chennai' or 'Flood in Madurai').
    """
    if not text:
        return None

    # First look for prepositional location patterns: "in/at/near/around/from <Place>"
    patterns = [
        r"\b(?:in|at|near|around|from|outside|inside)\s+([A-Z][a-zA-Z0-9\s,\.\-]{2,45})",
        r"\b(?:location|area|place|city|street|road)\s*[:\-]\s*([a-zA-Z0-9\s,\.\-]{2,45})"
    ]
    for pat in patterns:
        match = re.search(pat, text)
        if match:
            candidate = match.group(1).strip(" .,;!?")
            # Trim trailing common non-location phrases
            candidate = re.split(r"\b(?:with|where|having|victims|people|trapped|burning|injured|and|please)\b", candidate, flags=re.IGNORECASE)[0].strip(" .,;!?")
            if len(candidate) >= 3:
                geo = geocode_location(candidate)
                if geo:
                    return geo

    # Check known offline cities/landmarks anywhere in text (case-insensitive)
    lower_text = text.lower()
    for key in sorted(OFFLINE_LOCATIONS.keys(), key=len, reverse=True):
        if re.search(r"\b" + re.escape(key) + r"\b", lower_text):
            return geocode_location(key)

    return None
