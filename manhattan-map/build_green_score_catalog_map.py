"""Inputs, baseline scoring and SVG geometry shared by the dashboard."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
MAP_DIR = ROOT / "manhattan-map"
ENV_PATH = ROOT / "green_score_prototype" / "Manhattan_Community_Districts_Environmental_Data (1).csv"
CATALOG_PATH = ROOT / "manhattan-green-project-catalog" / "Manhattan_Green_Project_Catalog.xlsx"
GEOJSON_PATH = MAP_DIR / "data" / "manhattan_community_districts.geojson"


ENERGY = {
    "MN01": 65.0, "MN02": 66.0, "MN03": 59.0, "MN04": 71.0,
    "MN05": 72.0, "MN06": 70.0, "MN07": 78.0, "MN08": 70.0,
    "MN09": 72.0, "MN10": 69.0, "MN11": 66.0, "MN12": 65.0,
}

SQFT = {
    "PROJ-001": 500.0, "PROJ-002": 1000.0, "PROJ-003": 400.0,
    "PROJ-004": 1000.0, "PROJ-005": 1000.0, "PROJ-006": 1000.0,
    "PROJ-007": 300.0, "PROJ-008": 200.0, "PROJ-009": 1500.0,
    "PROJ-010": 2500.0,
}

SURFACE = {
    "PROJ-001": "Ground", "PROJ-002": "Ground", "PROJ-003": "Ground",
    "PROJ-004": "Ground", "PROJ-005": "Roof", "PROJ-006": "Roof",
    "PROJ-007": "Ground", "PROJ-008": "Ground", "PROJ-009": "Ground",
    "PROJ-010": "Ground",
}

RAW_GAIN = {
    "PROJ-001": 4.5, "PROJ-002": 6.0, "PROJ-003": 7.5,
    "PROJ-004": 5.0, "PROJ-005": 8.5, "PROJ-006": 9.5,
    "PROJ-007": 4.0, "PROJ-008": 3.0, "PROJ-009": 5.5,
    "PROJ-010": 12.0,
}

AREA_SQMI = {
    "MN01": 1.50, "MN02": 1.39, "MN03": 1.77, "MN04": 1.92,
    "MN05": 1.67, "MN06": 1.37, "MN07": 2.11, "MN08": 1.98,
    "MN09": 1.53, "MN10": 1.41, "MN11": 2.36, "MN12": 2.80,
}

PARK_SHARE = {
    "MN01": .11, "MN02": .05, "MN03": .12, "MN04": .08,
    "MN05": .03, "MN06": .06, "MN07": .22, "MN08": .12,
    "MN09": .20, "MN10": .10, "MN11": .21, "MN12": .35,
}

BUILDING_SHARE = {
    "MN01": .44, "MN02": .47, "MN03": .40, "MN04": .42,
    "MN05": .53, "MN06": .46, "MN07": .36, "MN08": .44,
    "MN09": .35, "MN10": .42, "MN11": .33, "MN12": .28,
}


def parse_weeks(label: object) -> tuple[float, float]:
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*[-\u2012\u2013\u2014]\s*(\d+(?:\.\d+)?)\s*weeks?",
        str(label), re.IGNORECASE,
    )
    return (float(match.group(1)), float(match.group(2))) if match else (math.nan, math.nan)


def load_scores() -> pd.DataFrame:
    df = pd.read_csv(ENV_PATH)
    df["District_Name"] = df["Community_District_Area"]
    df["HVI"] = df["HVI_Score_2023"].astype(float)
    df["Canopy_Pct"] = df["Tree_Canopy_Coverage_2021"].str.rstrip("%").astype(float)
    df["PM25"] = df["PM2.5_Annual_Mean_ug_m3_2024"].astype(float)
    df["Energy_Score"] = df["District_ID"].map(ENERGY)
    df["Heat_Score"] = (1 - (df["HVI"] - 1) / 4) * 100
    df["Canopy_Score"] = (df["Canopy_Pct"] / 50 * 100).clip(upper=100)
    pm_min, pm_max = df["PM25"].min(), df["PM25"].max()
    df["Air_Score"] = (1 - (df["PM25"] - pm_min) / (pm_max - pm_min)) * 100
    df["Green_Score"] = df[["Heat_Score", "Canopy_Score", "Air_Score", "Energy_Score"]].mean(axis=1)
    return df


def load_catalog() -> pd.DataFrame:
    cat = pd.read_excel(CATALOG_PATH, sheet_name="Projects Catalog", header=6, usecols="B:I")
    cat = cat.dropna(subset=["Project ID"]).copy()
    cat["Required_SqFt"] = cat["Project ID"].map(SQFT)
    cat["Surface_Type"] = cat["Project ID"].map(SURFACE)
    cat["Raw_Score_Gain"] = cat["Project ID"].map(RAW_GAIN)
    cat["Low_Cost_Num"] = pd.to_numeric(cat["Low cost ($)"], errors="coerce")
    cat["High_Cost_Num"] = pd.to_numeric(cat["High cost ($)"], errors="coerce")
    cat["Mid_Cost"] = (cat["Low_Cost_Num"] + cat["High_Cost_Num"]) / 2
    weeks = cat["Estimated construction time"].apply(parse_weeks)
    cat["Min_Weeks"] = [x[0] for x in weeks]
    cat["Max_Weeks"] = [x[1] for x in weeks]
    return cat


def load_manhattan_geojson() -> dict:
    data = json.loads(GEOJSON_PATH.read_text(encoding='utf-8'))
    features = [f for f in data["features"] if 101 <= int(f["properties"]["boro_cd"]) <= 112]
    for feature in features:
        cd = int(feature["properties"]["boro_cd"]) - 100
        feature["properties"] = {"District_ID": f"MN{cd:02d}", "BoroCD": 100 + cd}
    return {"type": "FeatureCollection", "features": features}


def rings(geometry: dict):
    coords = geometry["coordinates"]
    polygons = coords if geometry["type"] == "MultiPolygon" else [coords]
    for polygon in polygons:
        for ring in polygon:
            yield ring


def build_svg_paths(geojson: dict) -> tuple[list[dict], tuple[float, float, float, float]]:
    all_points = [point for f in geojson["features"] for ring in rings(f["geometry"]) for point in ring]
    min_lon = min(p[0] for p in all_points)
    max_lon = max(p[0] for p in all_points)
    min_lat = min(p[1] for p in all_points)
    max_lat = max(p[1] for p in all_points)
    width, height, pad = 620, 780, 30
    lon_scale = (width - 2 * pad) / (max_lon - min_lon)
    lat_scale = (height - 2 * pad) / (max_lat - min_lat)
    scale = min(lon_scale, lat_scale)
    x_offset = (width - (max_lon - min_lon) * scale) / 2
    y_offset = (height - (max_lat - min_lat) * scale) / 2

    def xy(point):
        lon, lat = point
        return x_offset + (lon - min_lon) * scale, height - (y_offset + (lat - min_lat) * scale)

    paths = []
    for feature in geojson["features"]:
        commands = []
        for ring in rings(feature["geometry"]):
            pts = [xy(p) for p in ring]
            commands.append("M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z")
        paths.append({"id": feature["properties"]["District_ID"], "d": " ".join(commands)})
    return paths, (0, 0, width, height)
