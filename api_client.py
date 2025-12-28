import json
import logging
import os
import time
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class Config:
    SPRING_BOOT_URL = os.environ.get('SPRING_BOOT_URL', 'https://proscout-api-prod-1057209384551.us-central1.run.app')
    ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin').strip()
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin').strip()

config = Config()

# JWT Token management
jwt_token = None
token_expires_at = None
_shared_session = None
_session_token = None


def get_jwt_token():
    """Get or refresh JWT token"""
    global jwt_token, token_expires_at, _session_token
    
    # Check if current token is still valid (with 5 min buffer)
    if jwt_token and token_expires_at and time.time() < (token_expires_at - 300):
        logger.info(f"🔄 Using cached JWT token (expires in {int(token_expires_at - time.time())}s)")
        return jwt_token
    
    try:
        logger.info(f"🔐 Getting fresh JWT token from: {config.SPRING_BOOT_URL}/auth/login")
        
        auth_data = {
            "username": config.ADMIN_USERNAME,
            "password": config.ADMIN_PASSWORD
        }
        
        session = requests.Session()
        response = session.post(
            f"{config.SPRING_BOOT_URL}/auth/login",
            json=auth_data,
            headers={'Content-Type': 'application/json'},
            timeout=10
        )
        
        logger.info(f"🔐 Auth response status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            jwt_token = data.get('jwtToken')
            
            if jwt_token:
                token_expires_at = time.time() + 3600  # 1 hour
                _session_token = None  # Invalidate session so it gets recreated with new token
                logger.info("✅ JWT token refreshed successfully")
                return jwt_token
            else:
                logger.error(f"❌ No jwtToken in response: {list(data.keys())}")
                return None
        else:
            logger.error(f"❌ Auth failed: {response.status_code}")
            logger.error(f"📄 Auth response: {response.text}")
            return None
            
    except Exception as e:
        logger.error(f"❌ Auth error: {e}")
        return None


def get_authenticated_session():
    """Get or create a shared authenticated session with connection pooling"""
    global _shared_session, _session_token, jwt_token
    
    # Get current token
    token = get_jwt_token()
    if not token:
        raise Exception("Failed to authenticate with Spring Boot")
    
    # Create new session if we don't have one, or if token changed
    if _shared_session is None or _session_token != token:
        _shared_session = requests.Session()
        _session_token = token
        _shared_session.headers.update({
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token}'
        })
        logger.debug("🔄 Created new shared session with connection pooling")
    
    return _shared_session


def get_activities_from_last_day() -> List[Dict[str, Any]]:
    """
    Get all activities created in the last day from the activity table.
    
    Returns:
        List of activity dictionaries
    """
    try:
        session = get_authenticated_session()
        
        # Calculate date for yesterday
        yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
        today = datetime.now().date().isoformat()
        
        logger.info(f"📡 Fetching activities created between {yesterday} and {today}")
        
        # Try multiple possible endpoint patterns
        endpoints_to_try = [
            f"{config.SPRING_BOOT_URL}/activities/created-after/{yesterday}",
            f"{config.SPRING_BOOT_URL}/activities?createdAfter={yesterday}",
            f"{config.SPRING_BOOT_URL}/activities?startDate={yesterday}&endDate={today}",
        ]
        
        activities = []
        for endpoint in endpoints_to_try:
            try:
                response = session.get(endpoint, timeout=30)
                logger.info(f"📨 Response status for {endpoint}: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    # Handle both list and object responses
                    if isinstance(data, list):
                        activities = data
                    elif isinstance(data, dict) and 'content' in data:
                        activities = data['content']  # Paginated response
                    elif isinstance(data, dict):
                        activities = [data]
                    
                    # Filter by date client-side if needed
                    if activities:
                        filtered = []
                        for activity in activities:
                            created_at = activity.get('createdAt') or activity.get('created_at') or activity.get('date')
                            if created_at:
                                # Parse date and check if it's within last day
                                try:
                                    if isinstance(created_at, str):
                                        created_date = datetime.fromisoformat(created_at.replace('Z', '+00:00')).date()
                                    else:
                                        created_date = created_at
                                    
                                    if created_date >= datetime.strptime(yesterday, '%Y-%m-%d').date():
                                        filtered.append(activity)
                                except:
                                    pass  # Skip if date parsing fails
                        
                        if filtered:
                            activities = filtered
                            break
                    
                    if activities:
                        logger.info(f"✅ Found {len(activities)} activities from last day using {endpoint}")
                        return activities
            except Exception as e:
                logger.debug(f"Endpoint {endpoint} failed: {e}")
                continue
        
        # If no endpoint worked, return empty list
        logger.warning("No working endpoint found for getting activities. Returning empty list.")
        return []
            
    except Exception as e:
        logger.error(f"❌ Error getting activities: {e}")
        logger.exception(e)
        return []


def get_activity_by_id(activity_id: int) -> Optional[Dict[str, Any]]:
    """
    Get a single activity by ID.
    
    Args:
        activity_id: The activity ID
        
    Returns:
        Activity dictionary or None
    """
    try:
        session = get_authenticated_session()
        
        logger.info(f"📡 Fetching activity {activity_id}")
        
        response = session.get(
            f"{config.SPRING_BOOT_URL}/activities/{activity_id}",
            timeout=10
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            logger.error(f"❌ Failed to get activity {activity_id}: {response.status_code}")
            return None
            
    except Exception as e:
        logger.error(f"❌ Error getting activity {activity_id}: {e}")
        return None


def get_greenhouse_definition(greenhouse_id: int) -> Dict[str, Any]:
    """
    Load greenhouse definition by its ID.
    
    Args:
        greenhouse_id: The ID of the greenhouse
        
    Returns:
        Dictionary containing greenhouse definition details
    """
    try:
        session = get_authenticated_session()
        
        logger.info(f"📡 Getting greenhouse definition for greenhouse {greenhouse_id}")
        
        response = session.get(
            f"{config.SPRING_BOOT_URL}/geofences/account/0/greenhouses/{greenhouse_id}",
            timeout=10
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            logger.error(f"❌ Failed to get greenhouse {greenhouse_id}: {response.status_code}")
            return {"error": f"API request failed with status {response.status_code}"}
            
    except Exception as e:
        logger.error(f"❌ Error getting greenhouse {greenhouse_id}: {e}")
        return {"error": f"API connection error: {str(e)}"}


def update_activity_notes(activity_id: int, notes: str, account_id: int = None) -> bool:
    """
    Update the notes field of an activity using the summary endpoint.
    
    Args:
        activity_id: The activity ID
        notes: The notes text to set
        account_id: The account ID (will try to get from activity if not provided)
        
    Returns:
        True if successful, False otherwise
    """
    try:
        # Get account_id from activity if not provided
        if account_id is None:
            activity = get_activity_by_id(activity_id)
            if activity:
                account_id = activity.get('accountId') or activity.get('account_id')
        
        if account_id is None:
            logger.error(f"❌ Cannot update notes: account_id not found for activity {activity_id}")
            return False
        
        session = get_authenticated_session()
        
        logger.info(f"📡 Updating notes for activity {activity_id} (account {account_id})")
        
        # Prepare the update payload - use summary endpoint which accepts notes field
        update_data = {
            "notes": notes
        }
        
        # Use the summary endpoint to update notes (it accepts partial updates)
        response = session.post(
            f"{config.SPRING_BOOT_URL}/activities/{activity_id}/account/{account_id}/summary",
            json=update_data,
            timeout=30
        )
        
        logger.info(f"📨 Update response status: {response.status_code}")
        
        if response.status_code == 200:
            logger.info(f"✅ Successfully updated notes for activity {activity_id}")
            return True
        else:
            logger.error(f"❌ Failed to update notes: {response.status_code}")
            logger.error(f"📄 Response: {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error updating activity notes: {e}")
        logger.exception(e)
        return False

