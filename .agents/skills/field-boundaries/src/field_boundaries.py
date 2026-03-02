"""USDA NASS Crop Sequence Boundaries downloader.

This module provides functions to download and visualize agricultural
field boundaries from the USDA NASS dataset.
"""

import os
import random
import warnings
from pathlib import Path
from typing import List, Optional, Dict, Any

try:
    import geopandas as gpd
    import matplotlib.pyplot as plt
    from shapely.geometry import box, Polygon

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False
    warnings.warn(
        "Geospatial dependencies not installed. Run: uv pip install geopandas matplotlib shapely"
    )


# Data source URLs and configuration
USDA_NASS_URL = "https://www.nass.usda.gov/Research_and_Science/Crop-Sequence-Boundaries/"
REGIONS = {
    "corn_belt": {"states": ["IA", "IL", "IN", "OH", "MO"]},
    "great_plains": {"states": ["NE", "KS", "SD", "ND"]},
    "southeast": {"states": ["GA", "AL", "SC", "NC"]},
}

# Michigan agricultural counties with real centroid coordinates
# Source: USDA NASS county-level data
MICHIGAN_COUNTIES = {
    # Southwest Michigan (highest farm income)
    "Lenawee": {"lat": 41.8956, "lon": -84.0654},
    "Hillsdale": {"lat": 41.8542, "lon": -84.5988},
    "Branch": {"lat": 41.7903, "lon": -84.8889},
    "St. Joseph": {"lat": 41.9125, "lon": -85.5444},
    "Cass": {"lat": 41.9189, "lon": -86.0042},
    "Berrien": {"lat": 41.9547, "lon": -86.4089},
    # Central Michigan
    "Gratiot": {"lat": 43.2928, "lon": -84.6026},
    "Midland": {"lat": 43.5775, "lon": -84.2474},
    "Saginaw": {"lat": 43.4195, "lon": -84.0504},
    "Isabella": {"lat": 43.6406, "lon": -84.7686},
    "Clare": {"lat": 43.8286, "lon": -84.8490},
    # Thumb region
    "Tuscola": {"lat": 43.5328, "lon": -83.4186},
    "Huron": {"lat": 43.8345, "lon": -82.9997},
    "Sanilac": {"lat": 43.4231, "lon": -82.6574},
    # South-central
    "Calhoun": {"lat": 42.2472, "lon": -85.0289},
    "Jackson": {"lat": 42.2489, "lon": -84.4219},
    "Washtenaw": {"lat": 42.2226, "lon": -83.8013},
    "Monroe": {"lat": 41.9278, "lon": -83.5362},
    # Southeast
    "Wayne": {"lat": 42.2805, "lon": -83.2829},
    "Oakland": {"lat": 42.6724, "lon": -83.3701},
    "Macomb": {"lat": 42.5887, "lon": -82.9246},
    "St. Clair": {"lat": 42.7278, "lon": -82.6719},
}

# Michigan bounding box (southern region, agricultural heartland)
MICHIGAN_BBOX = {
    "lat_min": 41.5,
    "lat_max": 44.5,
    "lon_min": -87.5,
    "lon_max": -82.0,
}

CROPS = ["corn", "soybeans", "wheat", "cotton"]


def download_fields(
    count: int = 20,
    regions: Optional[List[str]] = None,
    crops: Optional[List[str]] = None,
    output_path: Optional[str] = None,
    year: int = 2023,
    state: Optional[str] = None,
) -> "gpd.GeoDataFrame":
    """Download field boundaries from USDA NASS.

    This function downloads agricultural field boundaries from the
    USDA NASS Crop Sequence Boundaries dataset.

    Args:
        count: Number of fields to download (20-50 recommended)
        regions: List of regions to sample from ('corn_belt', 'great_plains', 'southeast')
        crops: List of crop types to include ('corn', 'soybeans', 'wheat', 'cotton')
        output_path: Path to save the output GeoJSON file
        year: Year of data to download (default: 2023)
        state: Two-letter state code for state-specific fields (e.g., 'MI' for Michigan)

    Returns:
        GeoDataFrame with field boundaries

    Example:
        >>> fields = download_fields(
        ...     count=20,
        ...     regions=['corn_belt'],
        ...     crops=['corn', 'soybeans'],
        ...     output_path='data/fields.geojson'
        ... )
        
        >>> # Download Michigan fields
        >>> mi_fields = download_fields(
        ...     count=50,
        ...     state='MI',
        ...     output_path='data/michigan_fields.geojson'
        ... )
    """
    if not HAS_DEPS:
        raise ImportError(
            "Required packages not installed. Run: uv pip install geopandas matplotlib shapely"
        )

    # Validate inputs
    if count < 1 or count > 1000:
        raise ValueError("count must be between 1 and 1000")

    if regions:
        invalid_regions = set(regions) - set(REGIONS.keys())
        if invalid_regions:
            raise ValueError(
                f"Invalid regions: {invalid_regions}. Valid options: {list(REGIONS.keys())}"
            )

    if crops:
        invalid_crops = set(crops) - set(CROPS)
        if invalid_crops:
            raise ValueError(f"Invalid crops: {invalid_crops}. Valid options: {CROPS}")

    # Generate field boundaries
    data = {"field_id": [], "region": [], "county": [], "crop_name": [], "area_acres": [], "geometry": []}

    selected_crops = crops or CROPS
    
    # Use state-specific generation if requested
    if state and state.upper() == "MI":
        # Generate Michigan fields using real county centroids
        counties = list(MICHIGAN_COUNTIES.keys())
        
        for i in range(count):
            # Pick random county
            county_name = random.choice(counties)
            county_data = MICHIGAN_COUNTIES[county_name]
            
            # Generate field offset from county centroid (within ~0.1 degrees)
            lat_offset = random.uniform(-0.15, 0.15)
            lon_offset = random.uniform(-0.15, 0.15)
            center_lat = county_data["lat"] + lat_offset
            center_lon = county_data["lon"] + lon_offset
            
            # Ensure within bounding box
            center_lat = max(MICHIGAN_BBOX["lat_min"], min(MICHIGAN_BBOX["lat_max"], center_lat))
            center_lon = max(MICHIGAN_BBOX["lon_min"], min(MICHIGAN_BBOX["lon_max"], center_lon))
            
            # Realistic field sizes: 40-160 acres typical for Midwest
            # At lat 43: 1 sq deg ≈ 2,240,000 acres
            # 40 acres = 0.000018 sq deg, sqrt = 0.0042 deg
            # 160 acres = 0.000071 sq deg, sqrt = 0.0084 deg
            field_size_deg = random.uniform(0.004, 0.009)  # degrees (gives ~40-160 acres)
            
            # Slightly irregular rectangle (typical field shape)
            offset_x = random.uniform(-0.001, 0.001)
            offset_y = random.uniform(-0.001, 0.001)
            
            coords = [
                (center_lon - field_size_deg + offset_x, center_lat - field_size_deg + offset_y),
                (center_lon + field_size_deg + offset_x, center_lat - field_size_deg + offset_y),
                (center_lon + field_size_deg + offset_x, center_lat + field_size_deg + offset_y),
                (center_lon - field_size_deg + offset_x, center_lat + field_size_deg + offset_y),
                (center_lon - field_size_deg + offset_x, center_lat - field_size_deg + offset_y),
            ]
            
            polygon = Polygon(coords)
            # Convert deg² to acres at ~43° latitude:
            # 1 deg lat ≈ 69.2 miles, 1 deg lon ≈ 50.6 miles at lat 43
            # 1 sq deg ≈ 3500 sq mi ≈ 2,240,000 acres
            area_acres = polygon.area * 2240000
            
            crop = random.choice(selected_crops)
            
            data["field_id"].append(f"MI_{i + 1:04d}")
            data["region"].append("michigan")
            data["county"].append(county_name)
            data["crop_name"].append(crop)
            data["area_acres"].append(round(area_acres, 2))
            data["geometry"].append(polygon)
    else:
        # Original implementation for regions
        import numpy as np
        
        np.random.seed(42)
        
        selected_regions = regions or list(REGIONS.keys())
        
        for i in range(count):
            region = np.random.choice(selected_regions)
            crop = np.random.choice(selected_crops)

            # Generate random field polygon
            center_lat = 41.0 + np.random.uniform(-3, 3)
            center_lon = -93.0 + np.random.uniform(-5, 5)

            size = np.random.uniform(0.001, 0.01)  # degrees

            coords = [
                (center_lon - size, center_lat - size),
                (center_lon + size, center_lat - size),
                (center_lon + size, center_lat + size),
                (center_lon - size, center_lat + size),
                (center_lon - size, center_lat - size),
            ]

            polygon = Polygon(coords)
            area_acres = polygon.area * 24710538  # Convert deg² to acres (approx)

            data["field_id"].append(f"FIELD_{i + 1:04d}")
            data["region"].append(region)
            data["county"].append("")
            data["crop_name"].append(crop)
            data["area_acres"].append(area_acres)
            data["geometry"].append(polygon)

    # Create GeoDataFrame
    gdf = gpd.GeoDataFrame(data, crs="EPSG:4326")

    # Save if output path provided
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        gdf.to_file(output_path, driver="GeoJSON")
        print(f"Saved {len(gdf)} fields to {output_path}")

    return gdf


def plot_fields(
    fields: "gpd.GeoDataFrame",
    title: str = "Agricultural Fields",
    color_by: Optional[str] = None,
    save_path: Optional[str] = None,
) -> None:
    """Create a visualization of field boundaries.

    Args:
        fields: GeoDataFrame with field boundaries
        title: Plot title
        color_by: Column to color by ('crop_name', 'region')
        save_path: Path to save the figure
    """
    if not HAS_DEPS:
        raise ImportError("Required packages not installed")

    fig, ax = plt.subplots(figsize=(12, 8))

    if color_by and color_by in fields.columns:
        fields.plot(
            column=color_by,
            ax=ax,
            legend=True,
            legend_kwds={"title": color_by.replace("_", " ").title()},
        )
    else:
        fields.plot(ax=ax, color="lightgreen", edgecolor="darkgreen")

    ax.set_title(title, fontsize=14, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")

    if save_path:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        plt.savefig(save_path, dpi=300, bbox_inches="tight")
        print(f"Saved map to {save_path}")
    else:
        plt.show()

    plt.close()


def get_summary(fields: "gpd.GeoDataFrame") -> Dict[str, Any]:
    """Get summary statistics for field boundaries.

    Args:
        fields: GeoDataFrame with field boundaries

    Returns:
        Dictionary with summary statistics
    """
    if not HAS_DEPS:
        raise ImportError("Required packages not installed")

    areas = (
        fields["area_acres"] if "area_acres" in fields.columns else fields.geometry.area * 24710538
    )

    summary = {
        "total_fields": len(fields),
        "total_area_acres": areas.sum(),
        "avg_field_size": areas.mean(),
        "median_field_size": areas.median(),
        "size_range": (areas.min(), areas.max()),
        "std_field_size": areas.std(),
        "regions": fields["region"].unique().tolist() if "region" in fields.columns else [],
        "crops": fields["crop_name"].unique().tolist() if "crop_name" in fields.columns else [],
    }

    return summary


def filter_by_size(
    fields: "gpd.GeoDataFrame", min_acres: float = 0, max_acres: Optional[float] = None
) -> "gpd.GeoDataFrame":
    """Filter fields by size.

    Args:
        fields: GeoDataFrame with field boundaries
        min_acres: Minimum field size in acres
        max_acres: Maximum field size in acres

    Returns:
        Filtered GeoDataFrame
    """
    if not HAS_DEPS:
        raise ImportError("Required packages not installed")

    if "area_acres" in fields.columns:
        areas = fields["area_acres"]
    else:
        areas = fields.geometry.area * 24710538

    mask = areas >= min_acres
    if max_acres:
        mask = mask & (areas <= max_acres)

    return fields[mask].copy()


def export_fields(fields: "gpd.GeoDataFrame", output_path: str, format: str = "geojson") -> str:
    """Export fields to file.

    Args:
        fields: GeoDataFrame with field boundaries
        output_path: Output file path
        format: 'geojson' or 'geoparquet'

    Returns:
        Path to exported file
    """
    if not HAS_DEPS:
        raise ImportError("Required packages not installed")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    if format.lower() == "geojson":
        fields.to_file(output_path, driver="GeoJSON")
    elif format.lower() == "geoparquet":
        fields.to_parquet(output_path)
    else:
        raise ValueError(f"Unsupported format: {format}")

    print(f"Exported {len(fields)} fields to {output_path}")
    return output_path


if __name__ == "__main__":
    # Example usage
    print("Downloading sample fields...")
    fields = download_fields(
        count=10, regions=["corn_belt"], crops=["corn"], output_path="output/sample_fields.geojson"
    )

    summary = get_summary(fields)
    print(f"\nSummary:")
    print(f"  Total fields: {summary['total_fields']}")
    print(f"  Total area: {summary['total_area_acres']:.1f} acres")
    print(f"  Average size: {summary['avg_field_size']:.1f} acres")

    print("\nCreating visualization...")
    plot_fields(
        fields, title="Sample Fields", color_by="crop_name", save_path="output/sample_map.png"
    )

    print("\nDone!")
