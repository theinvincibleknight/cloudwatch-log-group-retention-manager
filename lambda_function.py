"""
AWS Lambda function to automatically set CloudWatch Log Group retention policies.

Sets retention to a configurable number of days (default: 7) for all log groups,
while excluding specified log groups from modification. Handles AccessDeniedException
gracefully for log groups protected by Service Control Policies (SCPs).
"""

import boto3
import os

logs_client = boto3.client('logs')

# Comma-separated list of log group names to exclude, set via environment variable
EXCLUDED_LOG_GROUPS = [
    name.strip()
    for name in os.environ.get('EXCLUDED_LOG_GROUPS', '').split(',')
    if name.strip()
]

# Retention period in days, configurable via environment variable
RETENTION_DAYS = int(os.environ.get('RETENTION_DAYS', '7'))


def lambda_handler(event, context):
    """
    Main Lambda handler that iterates through all CloudWatch Log Groups
    and sets the retention policy to the configured number of days.

    Excludes log groups specified in the EXCLUDED_LOG_GROUPS environment variable
    and gracefully handles errors for SCP-protected log groups.

    Args:
        event: Lambda event payload (not used)
        context: Lambda context object (not used)

    Returns:
        dict: Summary of updated, skipped, and failed log groups
    """
    paginator = logs_client.get_paginator('describe_log_groups')
    updated = []
    skipped = []
    failed = []

    for page in paginator.paginate():
        for log_group in page['logGroups']:
            log_group_name = log_group['logGroupName']

            # Skip excluded log groups
            if log_group_name in EXCLUDED_LOG_GROUPS:
                skipped.append(log_group_name)
                print(f"SKIPPED (excluded): {log_group_name}")
                continue

            current_retention = log_group.get('retentionInDays')

            # Only update if retention is not already set to the desired value
            if current_retention != RETENTION_DAYS:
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
                except logs_client.exceptions.ClientError as e:
                    error_code = e.response['Error']['Code']
                    error_msg = e.response['Error']['Message']
                    failed.append({'logGroup': log_group_name, 'error': error_code})
                    print(f"FAILED: {log_group_name} - {error_code}: {error_msg}")
            else:
                print(f"ALREADY SET: {log_group_name} ({RETENTION_DAYS} days)")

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
