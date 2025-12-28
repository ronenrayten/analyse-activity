import logging
import re
from typing import List
from google.cloud import storage
import pandas as pd
from io import BytesIO

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_csv_files_for_activity(activity_id: int, bucket_name: str = "beta-activity-tool-date-df") -> List[str]:
    """
    Get all CSV files from GCS bucket that relate to a specific activity ID.
    
    File format: df_{activity_id}_{tool_id}_{timestamp}.csv
    
    Args:
        activity_id: The activity ID to search for
        bucket_name: The GCS bucket name
        
    Returns:
        List of blob names (paths) matching the activity ID
    """
    try:
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        
        # List all blobs in the activities folder
        prefix = "activities/"
        blobs = bucket.list_blobs(prefix=prefix)
        
        matching_files = []
        # Pattern: df_{activity_id}_{tool_id}_{timestamp}.csv
        # Note: Actual format has an extra closing parenthesis: df_{activity_id})_{tool_id}_{timestamp}.csv
        # Escape the closing parenthesis in the regex pattern
        pattern = re.compile(rf"df_{activity_id}\)_\d+_\d+\.csv")
        
        for blob in blobs:
            # Extract just the filename from the full path
            filename = blob.name.split('/')[-1]
            if pattern.match(filename):
                matching_files.append(blob.name)
                logger.info(f"Found matching CSV: {blob.name}")
        
        logger.info(f"Found {len(matching_files)} CSV files for activity {activity_id}")
        return matching_files
        
    except Exception as e:
        logger.error(f"❌ Error getting CSV files for activity {activity_id}: {e}")
        logger.exception(e)
        return []


def load_csv_from_gcs(bucket_name: str, blob_name: str) -> pd.DataFrame:
    """
    Load a CSV file from GCS into a pandas DataFrame.
    
    Args:
        bucket_name: The GCS bucket name
        blob_name: The blob path/name in the bucket
        
    Returns:
        DataFrame with the CSV data
    """
    try:
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        
        logger.info(f"📥 Loading CSV: {blob_name}")
        
        # Download blob content to memory
        csv_content = blob.download_as_bytes()
        
        # Read CSV from bytes
        df = pd.read_csv(BytesIO(csv_content))
        
        logger.info(f"✅ Loaded {len(df)} rows from {blob_name}")
        return df
        
    except Exception as e:
        logger.error(f"❌ Error loading CSV {blob_name}: {e}")
        logger.exception(e)
        return pd.DataFrame()  # Return empty DataFrame on error


def load_all_csvs_for_activity(activity_id: int, bucket_name: str = "beta-activity-tool-date-df") -> pd.DataFrame:
    """
    Load and combine all CSV files for a specific activity into a single DataFrame.
    
    Args:
        activity_id: The activity ID
        bucket_name: The GCS bucket name
        
    Returns:
        Combined DataFrame with all data from all tools for this activity
    """
    csv_files = get_csv_files_for_activity(activity_id, bucket_name)
    
    if not csv_files:
        logger.warning(f"No CSV files found for activity {activity_id}")
        return pd.DataFrame()
    
    dataframes = []
    for csv_file in csv_files:
        df = load_csv_from_gcs(bucket_name, csv_file)
        if not df.empty:
            dataframes.append(df)
    
    if not dataframes:
        logger.warning(f"No valid data loaded for activity {activity_id}")
        return pd.DataFrame()
    
    # Combine all dataframes
    combined_df = pd.concat(dataframes, ignore_index=True)
    logger.info(f"✅ Combined {len(dataframes)} CSV files into {len(combined_df)} total rows for activity {activity_id}")
    
    return combined_df

