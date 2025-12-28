"""
Format coverage analysis results into notes for the activity table.
"""
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


def get_status_emoji(passes: bool) -> str:
    """Get emoji based on whether a metric passes its threshold"""
    return "✅" if passes else "❌"


def get_warning_emoji(value: float, threshold: float) -> str:
    """Get emoji based on value relative to threshold"""
    if value >= threshold:
        return "✅"
    elif value >= threshold * 0.9:  # Within 90% of threshold
        return "⚠️"
    else:
        return "❌"


def format_coverage_notes(coverage_result: Dict[str, Any], activity: Dict[str, Any] = None) -> str:
    """
    Format coverage analysis results into markdown-style notes.
    
    Args:
        coverage_result: Dictionary from coverage analysis
        activity: Optional activity dictionary (for additional context like stops)
        
    Returns:
        Formatted notes string
    """
    notes_lines = []
    
    # Executive Summary
    notes_lines.append("📋 Executive Summary")
    notes_lines.append("| Metric | Value | Status |")
    notes_lines.append("|--------|-------|--------|")
    
    # Coverage
    coverage_pct = coverage_result.get("overall_coverage_percentage", 0)
    coverage_passes = coverage_result.get("passes_threshold", False)
    notes_lines.append(f"| Coverage | {coverage_pct}% | {get_status_emoji(coverage_passes)} |")
    
    # Perimeter Coverage
    perimeter_pct = coverage_result.get("perimeter_coverage_percentage", 0)
    perimeter_passes = coverage_result.get("perimeter_passes_threshold", False)
    notes_lines.append(f"| Perimeter Coverage | {perimeter_pct}% | {get_warning_emoji(perimeter_pct, 70)} |")
    
    # Total Stops (if available from activity)
    total_stops = 0
    if activity:
        # Try to get stops from timeline_sequence if available
        timeline_sequence = activity.get("timelineSequence") or activity.get("timeline_sequence")
        if timeline_sequence:
            if isinstance(timeline_sequence, str):
                import json
                try:
                    timeline_sequence = json.loads(timeline_sequence)
                except:
                    timeline_sequence = []
            if isinstance(timeline_sequence, list):
                total_stops = sum(1 for segment in timeline_sequence if segment.get("eventType") == "stop")
    
    notes_lines.append(f"| Total Stops | {total_stops} | {get_status_emoji(total_stops <= 1)} |")
    
    notes_lines.append("")
    
    # Critical Failures section
    failures = []
    
    # Check coverage threshold
    if not coverage_passes:
        failures.append(f"Coverage Analysis: Only {coverage_pct}% coverage (target: 80%+)")
    
    # Check perimeter coverage
    if not perimeter_passes:
        failures.append(f"Perimeter coverage: {perimeter_pct}% (target: 70%+)")
    
    # Check edge coverage
    poorly_covered_edges = coverage_result.get("poorly_covered_edges", [])
    if poorly_covered_edges:
        edge_names = ", ".join(poorly_covered_edges)
        failures.append(f"Poor edge coverage: {edge_names}")
    
    if failures:
        notes_lines.append("🚨 Critical Failures")
        for failure in failures:
            notes_lines.append(failure)
    else:
        notes_lines.append("✅ No critical failures detected")
    
    return "\n".join(notes_lines)

