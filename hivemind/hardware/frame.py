"""Local NED frame — convert GPS ↔ hivemind Vector3."""

from __future__ import annotations

import math

from hivemind.core.types import GeoPoint, Vector3


class LocalFrame:
    """
    Local tangent plane centered on a GPS origin.
    X=north, Y=east, Z=down (NED) — matches MAVLink convention.
    """

    EARTH_RADIUS_M = 6_371_000.0

    def __init__(self, origin_lat: float, origin_lon: float, origin_alt_m: float = 0.0):
        self.origin_lat = origin_lat
        self.origin_lon = origin_lon
        self.origin_alt_m = origin_alt_m

    @classmethod
    def from_first_fix(cls, lat: float, lon: float, alt_m: float = 0.0) -> LocalFrame:
        return cls(lat, lon, alt_m)

    def gps_to_local(self, lat: float, lon: float, alt_m: float) -> Vector3:
        d_lat = math.radians(lat - self.origin_lat)
        d_lon = math.radians(lon - self.origin_lon)
        lat_rad = math.radians(self.origin_lat)

        north = d_lat * self.EARTH_RADIUS_M
        east = d_lon * self.EARTH_RADIUS_M * math.cos(lat_rad)
        down = self.origin_alt_m - alt_m  # NED: down positive
        return Vector3(x=north, y=east, z=down)

    def local_to_gps(self, pos: Vector3) -> GeoPoint:
        lat_rad = math.radians(self.origin_lat)
        d_lat = pos.x / self.EARTH_RADIUS_M
        d_lon = pos.y / (self.EARTH_RADIUS_M * math.cos(lat_rad))
        lat = self.origin_lat + math.degrees(d_lat)
        lon = self.origin_lon + math.degrees(d_lon)
        alt_m = self.origin_alt_m - pos.z
        return GeoPoint(lat=lat, lon=lon, alt_m=alt_m)

    def distance_m(self, a: Vector3, b: Vector3) -> float:
        return a.distance_to(b)
