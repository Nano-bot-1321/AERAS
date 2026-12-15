import math
import numpy as np


def calculate_distance(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)

    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return round(earth_radius * c, 2)


def calculate_distance_matrix(lats1, lons1, lats2, lons2) -> np.ndarray:
    """
    Vectorized NumPy Haversine formula computing the full (N, M) pairwise distance
    matrix in kilometers in sub-millisecond time for 100+ concurrent emergencies.
    """
    lat1 = np.radians(np.asarray(lats1, dtype=np.float64))[:, None]
    lon1 = np.radians(np.asarray(lons1, dtype=np.float64))[:, None]
    lat2 = np.radians(np.asarray(lats2, dtype=np.float64))[None, :]
    lon2 = np.radians(np.asarray(lons2, dtype=np.float64))[None, :]

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = np.sin(dlat * 0.5) ** 2 + np.cos(lat1) * np.cos(lat2) * (np.sin(dlon * 0.5) ** 2)
    c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(np.maximum(0.0, 1.0 - a)))
    return 6371.0 * c