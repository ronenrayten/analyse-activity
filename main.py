"""
Google Cloud Run service for analyzing activity coverage.
This service:
1. Reads activities created in the last day
2. For each activity, loads CSV files from GCS
3. Runs coverage analysis
4. Updates activity notes with results
"""
import logging
import os
from datetime import datetime
from flask import Flask, request, jsonify
import pandas as pd

from api_client import (
    get_activities_from_last_day,
    get_activity_by_id,
    get_greenhouse_definition,
    update_activity_notes
)
from gcs_client import load_all_csvs_for_activity
from coverage_analyzer import analyze_coverage_from_dataframe
from notes_formatter import format_coverage_notes

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
BUCKET_NAME = os.environ.get('GCS_BUCKET_NAME', 'beta-activity-tool-date-df')


def get_activity_greenhouse_id(activity: dict) -> int:
    """
    Extract greenhouse_id from activity data.
    Handles both camelCase and snake_case field names.
    """
    greenhouse_id = activity.get('greenhouseId') or activity.get('greenhouse_id')
    if greenhouse_id is None:
        raise ValueError("Activity does not have greenhouseId/greenhouse_id")
    return int(greenhouse_id)


def analyze_activity_coverage(activity_id: int) -> dict:
    """
    Analyze coverage for a single activity.
    
    Args:
        activity_id: The activity ID to analyze
        
    Returns:
        Dictionary with analysis results or error information
    """
    try:
        logger.info(f"\n{'='*80}")
        logger.info(f"Analyzing activity {activity_id}")
        logger.info(f"{'='*80}\n")
        
        # Step 1: Get activity details
        activity = get_activity_by_id(activity_id)
        if not activity:
            return {"error": f"Activity {activity_id} not found"}
        
        # Step 2: Get greenhouse ID
        try:
            greenhouse_id = get_activity_greenhouse_id(activity)
        except (ValueError, KeyError) as e:
            logger.error(f"Activity {activity_id} missing greenhouse ID: {e}")
            return {"error": f"Activity {activity_id} missing greenhouse ID"}
        
        # Step 3: Load all CSV files for this activity from GCS
        logger.info(f"Loading CSV files for activity {activity_id} from GCS...")
        data_df = load_all_csvs_for_activity(activity_id, BUCKET_NAME)
        
        if data_df.empty:
            logger.warning(f"No data found for activity {activity_id}")
            return {"error": f"No CSV data found for activity {activity_id}"}
        
        logger.info(f"Loaded {len(data_df)} data points for activity {activity_id}")
        
        # Step 4: Run coverage analysis
        logger.info(f"Running coverage analysis for activity {activity_id}...")
        coverage_result = analyze_coverage_from_dataframe(
            data_df,
            greenhouse_id,
            get_greenhouse_definition
        )
        
        if "error" in coverage_result:
            logger.error(f"Coverage analysis failed: {coverage_result['error']}")
            return coverage_result
        
        # Step 5: Format notes
        logger.info(f"Formatting notes for activity {activity_id}...")
        notes = format_coverage_notes(coverage_result, activity)
        
        # Step 6: Update activity notes
        logger.info(f"Updating activity {activity_id} notes...")
        account_id = activity.get('accountId') or activity.get('account_id')
        success = update_activity_notes(activity_id, notes, account_id)
        
        if success:
            logger.info(f"✅ Successfully analyzed and updated activity {activity_id}")
            return {
                "success": True,
                "activity_id": activity_id,
                "coverage": coverage_result
            }
        else:
            logger.error(f"Failed to update notes for activity {activity_id}")
            return {
                "error": f"Failed to update notes for activity {activity_id}",
                "coverage": coverage_result
            }
            
    except Exception as e:
        logger.error(f"❌ Error analyzing activity {activity_id}: {e}")
        logger.exception(e)
        return {"error": str(e)}


@app.route('/analyze', methods=['POST'])
def analyze_activities():
    """
    Analyze activities from the last day.
    Can optionally accept activity IDs in the request body.
    """
    try:
        data = request.get_json() or {}
        
        # Check if specific activity IDs are provided
        activity_ids = data.get('activity_ids', [])
        
        if activity_ids:
            logger.info(f"Analyzing specified activities: {activity_ids}")
            activities_to_analyze = [{"id": aid} for aid in activity_ids]
        else:
            # Get activities from last day
            logger.info("Fetching activities from last day...")
            activities_to_analyze = get_activities_from_last_day()
        
        if not activities_to_analyze:
            logger.info("No activities found to analyze")
            return jsonify({
                "message": "No activities found to analyze",
                "processed": 0
            }), 200
        
        logger.info(f"Found {len(activities_to_analyze)} activities to analyze")
        
        # Process each activity
        results = []
        for activity in activities_to_analyze:
            activity_id = activity.get('id') or activity.get('activityId') or activity.get('activity_id')
            if not activity_id:
                logger.warning(f"Skipping activity without ID: {activity}")
                continue
            
            result = analyze_activity_coverage(int(activity_id))
            results.append({
                "activity_id": activity_id,
                "result": result
            })
        
        return jsonify({
            "message": f"Processed {len(results)} activities",
            "processed": len(results),
            "results": results
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error in analyze_activities: {e}")
        logger.exception(e)
        return jsonify({"error": str(e)}), 500


@app.route('/analyze/<int:activity_id>', methods=['POST'])
def analyze_single_activity(activity_id: int):
    """
    Analyze a single activity by ID.
    """
    try:
        result = analyze_activity_coverage(activity_id)
        
        if "error" in result:
            return jsonify(result), 400
        
        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"❌ Error analyzing activity {activity_id}: {e}")
        logger.exception(e)
        return jsonify({"error": str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({"status": "healthy"}), 200


@app.route('/', methods=['GET'])
def root():
    """Root endpoint"""
    return jsonify({
        "service": "analyse-activity",
        "status": "running",
        "endpoints": {
            "/health": "Health check",
            "/analyze": "POST - Analyze activities from last day or specified activity_ids",
            "/analyze/<activity_id>": "POST - Analyze a specific activity"
        }
    }), 200


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    logger.info(f"Starting analyse-activity service on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False)

