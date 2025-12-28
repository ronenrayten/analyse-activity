# Analyse Activity Service

Google Cloud Run service for analyzing greenhouse spraying activity coverage.

## Overview

This service analyzes activities and updates the notes field in the activity table with coverage analysis results. The service:

1. Reads activities created in the last day from the activity table (Spring Boot API)
2. For each activity ID, retrieves all related CSV files from Google Cloud Storage bucket `gs://beta-activity-tool-date-df/activities/`
3. Loads and combines CSV files into dataframes
4. Runs coverage analysis using grid-based approach (adapted from `process_raw_device_data/notes/issue_detection.py`)
5. Aggregates coverage across all tools for the same activity
6. Updates the activity notes field via Spring Boot API

## CSV File Format

CSV files are stored in GCS with the pattern:
```
df_{activity_id}_{tool_id}_{timestamp}.csv
```

Note: The actual format includes an extra closing parenthesis: `df_{activity_id})_{tool_id}_{timestamp}.csv`

## API Endpoints

- `GET /` - Service information
- `GET /health` - Health check
- `POST /analyze` - Analyze activities from last day (or specify activity_ids in body)
- `POST /analyze/<activity_id>` - Analyze a specific activity

## Environment Variables

- `SPRING_BOOT_URL` - Spring Boot API base URL (default: production URL)
- `ADMIN_USERNAME` - Admin username for Spring Boot authentication
- `ADMIN_PASSWORD` - Admin password for Spring Boot authentication
- `GCS_BUCKET_NAME` - Google Cloud Storage bucket name (default: `beta-activity-tool-date-df`)
- `PORT` - Port to run the service on (default: 8080)

## Notes Format

The notes field will be formatted as markdown-style text:

```
📋 Executive Summary
| Metric | Value | Status |
|--------|-------|--------|
| Coverage | 60.4% | ❌ |
| Perimeter Coverage | 63.6% | ⚠️ |
| Total Stops | 1 | ✅ |

🚨 Critical Failures
Coverage Analysis: Only 60.4% coverage (target: 80%+)
Perimeter coverage: 63.6% (target: 70%+)
Poor edge coverage: north, east, west
```

## Deployment

Build and deploy to Google Cloud Run:

```bash
gcloud builds submit --tag gcr.io/[PROJECT-ID]/analyse-activity
gcloud run deploy analyse-activity \
  --image gcr.io/[PROJECT-ID]/analyse-activity \
  --platform managed \
  --region us-central1 \
  --set-env-vars SPRING_BOOT_URL=[URL],ADMIN_USERNAME=[USER],ADMIN_PASSWORD=[PASS] \
  --service-account [SERVICE-ACCOUNT] \
  --allow-unauthenticated
```

## Dependencies

See `requirements.txt` for Python dependencies.

## Local Development

```bash
pip install -r requirements.txt
export SPRING_BOOT_URL=[URL]
export ADMIN_USERNAME=[USER]
export ADMIN_PASSWORD=[PASS]
python main.py
```

