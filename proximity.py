"""Proximity-to-home factor, ready for the Streamlit website.

The visitor types a hometown ("Fayetteville, AR" / "Fayetteville AR") or a 5-digit ZIP code.
`locate()` turns that into a point using U.S. Census Bureau 2025 Gazetteer files (no web API, so
it works offline on Streamlit Community Cloud). `distances_miles()` gives the great-circle distance
from that point to every county's internal point. `home_map()` draws the point for the visitor to
confirm before it is used.

Direction of the factor: closer is better (a smaller distance scores higher).

Data files (built by FDA1housing/scripts/build_capstone_geo_lookup.py) live in ../data/:
  geo_places.csv, geo_zcta.csv, geo_county_points.csv
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
MPH = 65  # driving speed used to turn straight-line miles into hours
EARTH_RADIUS_MI = 3958.8

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
    "connecticut": "CT", "delaware": "DE", "district of columbia": "DC", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA",
    "michigan": "MI", "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT",
    "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "puerto rico": "PR", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}


@dataclass
class Place:
    label: str
    lat: float
    lon: float
    source: str  # "ZIP" or "place"


def _load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name, dtype={"zip": str, "fips": str, "place_geoid": str})


_places = _zcta = _counties = None


def _tables():
    global _places, _zcta, _counties
    if _places is None:
        _places, _zcta, _counties = _load("geo_places.csv"), _load("geo_zcta.csv"), _load("geo_county_points.csv")
    return _places, _zcta, _counties


def _norm(s: str) -> str:
    s = s.lower().replace("saint ", "st ").replace("st. ", "st ").replace("-", " ")
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s)).strip()


def _split_city_state(text: str) -> tuple[str, str | None]:
    t = text.strip()
    if "," in t:
        city, st = t.rsplit(",", 1)
    else:
        parts = t.split()
        city, st = (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else (t, "")
        # two-word state names typed without a comma, e.g. "Albany New York"
        for full in STATES:
            if t.lower().endswith(" " + full):
                city, st = t[: -len(full)].strip(), full
                break
    st = st.strip()
    code = st.upper() if len(st) == 2 and st.upper() in STATES.values() else STATES.get(st.lower())
    return city.strip(), code


def locate(text: str) -> list[Place]:
    """Return candidate points for what the visitor typed: one for a ZIP, one or more for a town.

    An empty list means nothing matched. Several entries mean the name is ambiguous in that state
    (the website should let the visitor pick one on the map).
    """
    places, zcta, _ = _tables()
    t = text.strip()
    if re.fullmatch(r"\d{5}", t):
        hit = zcta[zcta.zip == t]
        return [Place(f"ZIP {t}", float(r.lat), float(r.lon), "ZIP") for r in hit.itertuples()]
    city, st = _split_city_state(t)
    if not city or st is None:
        return []
    hit = places[(places.state == st) & (places.search == _norm(city))]
    if hit.empty:  # allow a prefix match, e.g. "Nashville" -> "Nashville-Davidson metropolitan government"
        hit = places[(places.state == st) & places.search.str.startswith(_norm(city) + " ")]
    hit = hit.sort_values("incorporated", ascending=False)  # cities/towns before CDPs
    return [Place(f"{r.name}, {r.state}", float(r.lat), float(r.lon), "place") for r in hit.itertuples()]


def distances_miles(lat: float, lon: float) -> pd.DataFrame:
    """Great-circle (haversine) distance in miles from the home point to every county's internal point."""
    _, _, c = _tables()
    la1, lo1 = np.radians(lat), np.radians(lon)
    la2, lo2 = np.radians(c.lat.to_numpy()), np.radians(c.lon.to_numpy())
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    out = c[["fips", "county", "state"]].copy()
    out["distance_mi"] = 2 * EARTH_RADIUS_MI * np.arcsin(np.sqrt(a))
    return out


def home_map(place: Place, zoom: int = 6):
    """A pydeck map with one point on the home location, for st.pydeck_chart()."""
    import pydeck as pdk

    pt = pd.DataFrame([{"label": place.label, "lat": place.lat, "lon": place.lon}])
    layer = pdk.Layer("ScatterplotLayer", pt, get_position="[lon, lat]", get_radius=6000,
                      get_fill_color=[220, 50, 50], pickable=True)
    view = pdk.ViewState(latitude=place.lat, longitude=place.lon, zoom=zoom)
    return pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "{label}"}, map_style=None,
                    views=[pdk.View(type="MapView", controller={"scrollZoom": False})])


if __name__ == "__main__":  # quick self-check
    for q in ["Fayetteville, AR", "fayetteville ar", "72701", "Nashville, Tennessee", "Springfield IL",
              "Albany New York", "St. Louis, MO", "Notatown, ZZ", "00000"]:
        hits = locate(q)
        print(f"{q!r:28} -> {len(hits)} match(es)" + (f"; first {hits[0]}" if hits else ""))
    home = locate("Fayetteville, AR")[0]
    d = distances_miles(home.lat, home.lon).sort_values("distance_mi")
    print("nearest counties to", home.label)
    print(d.head(4).round(1).to_string(index=False))
    print("farthest:", d.tail(1).round(1).to_string(index=False, header=False))
    deck = home_map(home)
    print("map layers:", len(deck.layers), "point at", round(home.lat, 4), round(home.lon, 4))
