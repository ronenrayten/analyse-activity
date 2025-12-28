"""
Coverage analysis module for greenhouse spraying activities.
Adapted from process_raw_device_data/notes/issue_detection.py
"""
import math
import logging
import pandas as pd
from shapely.geometry import Polygon, Point
from typing import List, Tuple, Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def calculate_coverage_with_grid(
    spray_points: List[Tuple[float, float]],
    boundary_coords: List[Tuple[float, float]],
    greenhouse_polygon: Polygon,
    grid_size: int = 50,
    spray_width_meters: float = 4.0
) -> Dict[str, Any]:
    """
    Calculate coverage percentage using a grid that respects the actual greenhouse boundary.
    
    Args:
        spray_points: List of (lat, lon) tuples of spray points
        boundary_coords: List of (lat, lon) tuples defining greenhouse boundary
        greenhouse_polygon: Shapely Polygon of the greenhouse
        grid_size: Number of grid divisions (e.g., 50 = 50x50 grid)
        spray_width_meters: Actual width of sprayer in meters (default 4.0)
        
    Returns:
        Dictionary with coverage metrics
    """
    
    # Get bounding box
    lats = [coord[0] for coord in boundary_coords]
    lons = [coord[1] for coord in boundary_coords]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    
    avg_lat = (min_lat + max_lat) / 2
    
    lat_step = (max_lat - min_lat) / grid_size
    lon_step = (max_lon - min_lon) / grid_size
    
    # Convert meters to degrees (more accurate formula)
    meters_per_degree_lat = 111320  # meters per degree latitude (constant)
    meters_per_degree_lon = 111320 * math.cos(math.radians(avg_lat))  # varies by latitude
    
    # Spray radius in degrees (half of spray width, since it sprays to both sides)
    spray_radius_lat = (spray_width_meters / 2) / meters_per_degree_lat
    spray_radius_lon = (spray_width_meters / 2) / meters_per_degree_lon
    
    logger.info(f"Spray width: {spray_width_meters}m")
    logger.info(f"Spray radius in degrees: lat={spray_radius_lat:.8f}, lon={spray_radius_lon:.8f}")
    
    total_cells_in_greenhouse = 0
    covered_cells = 0
    perimeter_cells_total = 0
    perimeter_cells_covered = 0
    
    # Track edge coverage
    edge_cells = {"north": [], "south": [], "east": [], "west": []}
    edge_covered = {"north": 0, "south": 0, "east": 0, "west": 0}
    
    for i in range(grid_size):
        for j in range(grid_size):
            # Cell center point
            cell_lat = min_lat + (i + 0.5) * lat_step
            cell_lon = min_lon + (j + 0.5) * lon_step
            cell_point = Point(cell_lat, cell_lon)
            
            # Only count cells INSIDE the actual greenhouse polygon
            if not greenhouse_polygon.contains(cell_point):
                continue
            
            total_cells_in_greenhouse += 1
            
            # Determine if this is a perimeter cell (edge of grid that's inside greenhouse)
            is_edge = {"north": False, "south": False, "east": False, "west": False}
            
            if i >= grid_size - 2:  # Top 2 rows
                is_edge["north"] = True
                edge_cells["north"].append((i, j))
            if i <= 1:  # Bottom 2 rows
                is_edge["south"] = True
                edge_cells["south"].append((i, j))
            if j >= grid_size - 2:  # Right 2 columns
                is_edge["east"] = True
                edge_cells["east"].append((i, j))
            if j <= 1:  # Left 2 columns
                is_edge["west"] = True
                edge_cells["west"].append((i, j))
            
            is_perimeter = any(is_edge.values())
            if is_perimeter:
                perimeter_cells_total += 1
            
            # Check if any spray point covers this cell
            is_covered = False
            
            for point in spray_points:
                spray_lat = point[0]
                spray_lon = point[1]
                lat_diff = abs(spray_lat - cell_lat)
                lon_diff = abs(spray_lon - cell_lon)
                
                # Check if within spray radius (elliptical coverage)
                if lat_diff <= spray_radius_lat and lon_diff <= spray_radius_lon:
                    is_covered = True
                    break
            
            if is_covered:
                covered_cells += 1
                if is_perimeter:
                    perimeter_cells_covered += 1
                
                # Track edge coverage
                for edge_name, is_this_edge in is_edge.items():
                    if is_this_edge:
                        edge_covered[edge_name] += 1
    
    # Calculate percentages
    overall_coverage = (covered_cells / total_cells_in_greenhouse * 100) if total_cells_in_greenhouse > 0 else 0
    perimeter_coverage = (perimeter_cells_covered / perimeter_cells_total * 100) if perimeter_cells_total > 0 else 0
    
    # Calculate edge-specific coverage
    edge_coverage = {}
    for edge_name in ["north", "south", "east", "west"]:
        total_edge_cells = len(edge_cells[edge_name])
        if total_edge_cells > 0:
            edge_coverage[edge_name] = (edge_covered[edge_name] / total_edge_cells * 100)
        else:
            edge_coverage[edge_name] = 0
    
    # Determine status
    coverage_status = "excellent" if overall_coverage >= 90 else \
                     "good" if overall_coverage >= 80 else \
                     "fair" if overall_coverage >= 70 else \
                     "poor"
    
    poorly_covered_edges = [name for name, pct in edge_coverage.items() if pct < 70]
    
    logger.info(f"Covered {covered_cells}/{total_cells_in_greenhouse} cells ({overall_coverage:.1f}%)")
    logger.info(f"Perimeter coverage: {perimeter_cells_covered}/{perimeter_cells_total} cells ({perimeter_coverage:.1f}%)")
    logger.info(f"Edge coverage: {', '.join([f'{k}: {v:.1f}%' for k,v in edge_coverage.items()])}")
    
    return {
        "overall_coverage_percentage": round(overall_coverage, 1),
        "perimeter_coverage_percentage": round(perimeter_coverage, 1),
        "coverage_status": coverage_status,
        "total_area_cells": total_cells_in_greenhouse,
        "covered_cells": covered_cells,
        "uncovered_cells": total_cells_in_greenhouse - covered_cells,
        "gaps_detected": (total_cells_in_greenhouse - covered_cells) > 0,
        "edge_coverage": {k: round(v, 1) for k, v in edge_coverage.items()},
        "poorly_covered_edges": poorly_covered_edges,
        "passes_threshold": overall_coverage >= 80,
        "perimeter_passes_threshold": perimeter_coverage >= 70
    }


def analyze_coverage_from_dataframe(
    data_points: pd.DataFrame,
    greenhouse_id: int,
    get_greenhouse_definition_fn
) -> Dict[str, Any]:
    """
    Analyze coverage from a DataFrame of activity data points.
    
    Args:
        data_points: DataFrame with activity data (must have latitude, longitude, flow_meter_counter, geofence_type, geofence_id)
        greenhouse_id: The greenhouse ID
        get_greenhouse_definition_fn: Function to get greenhouse definition (greenhouse_id) -> dict
        
    Returns:
        Dictionary with coverage analysis results
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"ANALYZE_COVERAGE_FROM_DATAFRAME")
    logger.info(f"{'='*80}\n")
    
    # Filter greenhouse points, ensuring we have valid data
    greenhouse_points = []
    for _, row in data_points.iterrows():
        if row.get("geofence_type") == "greenhouse":
            # Check if geofence_id is valid
            geofence_id_val = row.get("geofence_id")
            if geofence_id_val is not None and not pd.isna(geofence_id_val):
                greenhouse_points.append(row)
    
    if not greenhouse_points:
        return {"error": "No greenhouse data found"}
    
    logger.info(f"Analyzing coverage for greenhouse: {greenhouse_id}")
    
    # Load greenhouse definition
    greenhouse_data = get_greenhouse_definition_fn(greenhouse_id)
    
    if "error" in greenhouse_data:
        return {"error": f"Could not load greenhouse definition: {greenhouse_data['error']}"}
    
    # Extract coordinates from the response
    boundary_coords_raw = greenhouse_data.get("geofence_coordinates", [])
    
    if not boundary_coords_raw or len(boundary_coords_raw) < 3:
        return {"error": f"Invalid or missing geofence_coordinates for greenhouse {greenhouse_id}"}
    
    # Convert to list of tuples (lat, lon)
    boundary_coords = [
        (coord["latitude"], coord["longitude"]) 
        for coord in boundary_coords_raw
    ]
    
    logger.info(f"Greenhouse '{greenhouse_data.get('name')}' has {len(boundary_coords)} boundary points")
    logger.info(f"Greenhouse area: {greenhouse_data.get('area_size')} m²")
    
    # Create polygon from boundary
    greenhouse_polygon = Polygon(boundary_coords)
    
    # Get spray points (where flow > 0)
    spray_points = [
        (p["latitude"], p["longitude"])
        for p in greenhouse_points 
        if p.get("flow_meter_counter", 0) > 0
    ]
    
    if not spray_points:
        return {"error": "No spray data found in greenhouse"}
    
    logger.info(f"Found {len(spray_points)} spray points")
    
    # Calculate coverage using grid-based approach
    coverage_result = calculate_coverage_with_grid(
        spray_points,
        boundary_coords,
        greenhouse_polygon,
        grid_size=50  # 50x50 grid for better resolution
    )
    
    # Add metadata
    coverage_result["greenhouse_id"] = greenhouse_id
    coverage_result["greenhouse_name"] = greenhouse_data.get("name", "Unknown")
    coverage_result["greenhouse_area_m2"] = greenhouse_data.get("area_size", 0)
    coverage_result["total_spray_points"] = len(spray_points)
    
    logger.info(f"Coverage analysis complete: {coverage_result['overall_coverage_percentage']:.1f}%")
    
    return coverage_result

