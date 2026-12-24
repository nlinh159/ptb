# distance.py
from math import radians, sin, cos, sqrt, atan2
import requests, time

ORS_API_KEY = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6IjhmZjFiMWI2ZTI0MjQxNTE4MGZlMDEzYmRjYTkxYzQxIiwiaCI6Im11cm11cjY0In0="

def haversine(lat1, lon1, lat2, lon2):
    R = 6371  # km
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c


def driving_distance(lat1, lon1, lat2, lon2):
    url = "https://api.heigit.org/openrouteservice/v2/directions/driving-car"
    headers = {
        "Authorization": ORS_API_KEY,
        "Content-Type": "application/json"
    }
    body = {
        "coordinates": [
            [lon1, lat1],
            [lon2, lat2]
        ]
    }

    res = requests.post(url, json=body, headers=headers)
    data = res.json()

    if "routes" not in data:
        raise Exception(f"ORS error: {data}")
    
    time.sleep(2) # tránh rate limit
    
    route = data["routes"][0]
    distance_km = route["summary"]["distance"] / 1000
    duration_s = route["summary"]["duration"]

    return distance_km, duration_s


def driving_matrix(lat, lon, destinations):
    """Đường đi từ (lat, lon) tới mọi điểm trong destinations bằng 1 request.

    destinations: danh sách (lat, lon).
    Trả về danh sách (km, giây) cùng thứ tự; (None, None) nếu không có đường đi.
    """
    res = requests.post(
        "https://api.heigit.org/openrouteservice/v2/matrix/driving-car",
        json={
            "locations": [[lon, lat]] + [[d_lon, d_lat] for d_lat, d_lon in destinations],
            "sources": [0],
            "destinations": list(range(1, len(destinations) + 1)),
            "metrics": ["distance", "duration"],
        },
        headers={"Authorization": ORS_API_KEY},
        timeout=15,
    )
    res.raise_for_status()
    data = res.json()

    return [
        (None, None) if m is None or s is None else (m / 1000, s)
        for m, s in zip(data["distances"][0], data["durations"][0])
    ]


def geocode(query):
    """Tìm địa chỉ quanh Hà Nội (Photon / OpenStreetMap) -> [(nhãn, lat, lon)]."""
    res = requests.get(
        "https://photon.komoot.io/api/",
        params={"q": query, "limit": 5, "bbox": "105.2,20.5,106.1,21.4"},
        headers={"User-Agent": "photobooth-finder"},
        timeout=10,
    )
    res.raise_for_status()

    places = []
    for f in res.json()["features"]:
        p = f["properties"]
        street = " ".join(filter(None, [p.get("housenumber"), p.get("street")]))
        parts = [p.get("name"), street, p.get("district"), p.get("city")]
        label = ", ".join(dict.fromkeys(filter(None, parts)))
        lon, lat = f["geometry"]["coordinates"]
        places.append((label, lat, lon))
    return places


def format_time(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m} phút {s} giây"