# Code Explanation

A detailed line-by-line explanation of the `lambda_function.py` script.

---

## Imports and Client Initialization

```python
import boto3
import os

logs_client = boto3.client('logs')
```

- **`boto3`**: The AWS SDK for Python. Used to interact with AWS services programmatically.
- **`os`**: Standard Python module to read environment variables.
- **`logs_client`**: Creates a CloudWatch Logs client instance. This is defined outside the handler so it persists across warm Lambda invocations, avoiding repeated initialization overhead.

---

## Configuration from Environment Variables

```python
EXCLUDED_LOG_GROUPS = [
    name.strip()
    for name in os.environ.get('EXCLUDED_LOG_GROUPS', '').split(',')
    if name.strip()
]

RETENTION_DAYS = int(os.environ.get('RETENTION_DAYS', '7'))
```

### EXCLUDED_LOG_GROUPS

- Reads the `EXCLUDED_LOG_GROUPS` environment variable (defaults to an empty string if not set).
- Splits the value by commas to create a list of log group names.
- `.strip()` removes any leading/trailing whitespace from each name.
- The `if name.strip()` filter ensures empty strings (from trailing commas or empty env var) are excluded from the list.
- **Result**: A Python list like `['/aws/lambda/func-a', '/aws/lambda/func-b']`

### RETENTION_DAYS

- Reads the `RETENTION_DAYS` environment variable (defaults to `'7'` if not set).
- Converts to an integer for use in the AWS API call.
- AWS accepts specific values: 1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653.

---

## Lambda Handler Function

```python
def lambda_handler(event, context):
```

- The entry point that AWS Lambda invokes when the function is triggered.
- `event`: Contains data about the triggering event (not used in this function since it runs on a schedule).
- `context`: Provides runtime information about the Lambda execution (not used here).

---

## Pagination Setup

```python
paginator = logs_client.get_paginator('describe_log_groups')
updated = []
skipped = []
failed = []
```

- **Paginator**: AWS API responses are paginated (max 50 log groups per response by default). The paginator automatically handles fetching all pages, so the function works regardless of how many log groups exist in the account.
- **Tracking lists**: Three lists to categorize results for the final summary.

---

## Main Loop — Iterating Through Log Groups

```python
for page in paginator.paginate():
    for log_group in page['logGroups']:
        log_group_name = log_group['logGroupName']
```

- Outer loop: Iterates through each page of results from the `describe_log_groups` API.
- Inner loop: Iterates through each log group object within a page.
- Extracts the log group name for processing.

---

## Exclusion Check

```python
if log_group_name in EXCLUDED_LOG_GROUPS:
    skipped.append(log_group_name)
    print(f"SKIPPED (excluded): {log_group_name}")
    continue
```

- Checks if the current log group is in the exclusion list.
- If yes, adds it to the `skipped` list, logs a message, and moves to the next log group using `continue`.
- The existing retention policy for excluded log groups is left completely untouched.

---

## Current Retention Check

```python
current_retention = log_group.get('retentionInDays')

if current_retention != RETENTION_DAYS:
```

- **`log_group.get('retentionInDays')`**: Retrieves the current retention setting. Returns `None` if no retention policy is set (meaning logs are retained indefinitely — "Never Expire").
- **Comparison**: Only proceeds with the update if the current retention differs from the target. This avoids unnecessary API calls for log groups that already have the correct setting.

---

## Applying the Retention Policy

```python
try:
    logs_client.put_retention_policy(
        logGroupName=log_group_name,
        retentionInDays=RETENTION_DAYS
    )
    updated.append(log_group_name)
    print(
        f"UPDATED: {log_group_name} "
        f"(was {current_retention} days -> {RETENTION_DAYS} days)"
    )
```

- **`put_retention_policy`**: AWS API call that sets the retention policy for a specific log group.
- On success, the log group name is added to the `updated` list and a message is logged showing the old and new retention values.

---

## Error Handling

```python
except logs_client.exceptions.ClientError as e:
    error_code = e.response['Error']['Code']
    error_msg = e.response['Error']['Message']
    failed.append({'logGroup': log_group_name, 'error': error_code})
    print(f"FAILED: {log_group_name} - {error_code}: {error_msg}")
```

- Catches `ClientError` exceptions from the AWS SDK (covers all AWS API errors).
- **Common error**: `AccessDeniedException` — occurs when a Service Control Policy (SCP) at the AWS Organizations level explicitly denies the action on certain log groups (e.g., Control Tower log groups).
- Extracts the error code and message for logging.
- Adds the failure details to the `failed` list.
- **The function continues processing** remaining log groups instead of crashing entirely.

---

## Already Set — No Action Needed

```python
else:
    print(f"ALREADY SET: {log_group_name} ({RETENTION_DAYS} days)")
```

- If the log group already has the target retention, simply log it and move on.
- No API call is made, saving execution time and API quota.

---

## Summary and Response

```python
print(f"\nSummary: {len(updated)} updated, {len(skipped)} excluded, {len(failed)} failed")

return {
    'statusCode': 200,
    'updated_count': len(updated),
    'skipped_count': len(skipped),
    'failed_count': len(failed),
    'updated': updated,
    'skipped': skipped,
    'failed': failed
}
```

- Prints a final summary line to CloudWatch Logs.
- Returns a structured dictionary with:
  - **statusCode**: HTTP-style status code (always 200 since partial failures are expected).
  - **Counts**: Quick overview of how many log groups were updated, skipped, or failed.
  - **Lists**: Detailed names/errors for each category, useful for debugging and monitoring.

---

## Execution Flow Diagram

```
Lambda Triggered (EventBridge Schedule)
         │
         ▼
Read Environment Variables
(EXCLUDED_LOG_GROUPS, RETENTION_DAYS)
         │
         ▼
Paginate through all Log Groups
         │
         ▼
┌─────────────────────────────┐
│   For each Log Group:       │
│                             │
│   1. Is it excluded?        │──── YES ──▶ SKIP (log & continue)
│      │                      │
│      NO                     │
│      ▼                      │
│   2. Already correct?       │──── YES ──▶ NO ACTION (log & continue)
│      │                      │
│      NO                     │
│      ▼                      │
│   3. Put retention policy   │
│      │                      │
│      ├── Success ──▶ ADD TO updated list
│      └── Error ────▶ ADD TO failed list (continue)
│                             │
└─────────────────────────────┘
         │
         ▼
Return Summary (updated, skipped, failed)
```

---

## Key Design Decisions

| Decision | Reasoning |
|----------|-----------|
| Client initialized outside handler | Reused across warm invocations for performance |
| Config read from environment variables | Allows changes without code redeployment |
| Exclusion list as comma-separated string | Simple to configure in Lambda console |
| Try/except around API call | Prevents one SCP-protected group from stopping the entire run |
| Check current retention before updating | Reduces unnecessary API calls and execution time |
| Paginator instead of single API call | Handles accounts with any number of log groups |
| Return structured response | Easy to integrate with monitoring/alerting |
