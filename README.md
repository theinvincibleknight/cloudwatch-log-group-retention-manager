# CloudWatch Log Group Retention Policy Manager

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An AWS Lambda function that automatically sets retention policies for all CloudWatch Log Groups to a configurable number of days (default: 7 days), while allowing you to exclude specific log groups from modification.

## Features

- Automatically sets retention period for all CloudWatch Log Groups
- Configurable retention period via environment variable
- Exclude specific log groups from modification via environment variable
- Graceful error handling for SCP-protected log groups
- Detailed logging and summary of actions taken
- Pagination support for accounts with many log groups

## Prerequisites

- AWS Account with appropriate permissions
- Python 3.9+ Lambda runtime
- IAM role with the following permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "logs:DescribeLogGroups",
        "logs:PutRetentionPolicy"
      ],
      "Resource": "*"
    }
  ]
}
```

## Environment Variables

| Variable | Description | Default | Example |
|----------|-------------|---------|---------|
| `RETENTION_DAYS` | Number of days to retain logs | `7` | `14` |
| `EXCLUDED_LOG_GROUPS` | Comma-separated list of log group names to skip | *(empty)* | `/aws/lambda/critical-func,/ecs/prod-service` |

### Valid Retention Values

AWS CloudWatch supports the following retention values (in days):

`1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653`

## Deployment

### 1. Create the Lambda Function

1. Go to the AWS Lambda console
2. Click **Create function**
3. Choose **Author from scratch**
4. Set the runtime to **Python 3.9** (or later)
5. Copy the contents of `lambda_function.py` into the code editor
6. Set the handler to `lambda_function.lambda_handler`

### 2. Configure Environment Variables

In the Lambda function configuration, add the environment variables:

```
RETENTION_DAYS=7
EXCLUDED_LOG_GROUPS=/aws/lambda/aws-controltower-NotificationForwarder,/aws/lambda/other-protected-function
```

### 3. Set Up a Schedule (Optional)

Use Amazon EventBridge to trigger the Lambda on a schedule so newly created log groups are automatically configured:

1. Go to Amazon EventBridge → Rules
2. Create a new rule with a schedule expression:
   - Daily: `rate(1 day)`
   - Every 6 hours: `rate(6 hours)`
3. Set the target to your Lambda function

### 4. IAM Role

Ensure the Lambda execution role has the required `logs:DescribeLogGroups` and `logs:PutRetentionPolicy` permissions as shown in the Prerequisites section.

## Code Explanation

### How It Works

1. **Initialization**: The function reads configuration from environment variables (`EXCLUDED_LOG_GROUPS` and `RETENTION_DAYS`) at module load time for efficiency across warm invocations.

2. **Pagination**: Uses the AWS SDK paginator to iterate through all log groups in the account/region, handling accounts with hundreds or thousands of log groups.

3. **Exclusion Check**: Each log group name is checked against the exclusion list. If it matches, the log group is skipped entirely and its current retention is left unchanged.

4. **Retention Check**: Before making any API call, the function checks if the log group already has the desired retention set. This avoids unnecessary API calls and reduces execution time.

5. **Error Handling**: The `put_retention_policy` call is wrapped in a try/except block. This handles `AccessDeniedException` errors caused by Service Control Policies (SCPs) at the AWS Organizations level, which cannot be overridden by IAM policies. The function logs the failure and continues processing remaining log groups.

6. **Response**: Returns a structured summary with counts and lists of updated, skipped, and failed log groups for easy monitoring and debugging.

### Architecture Diagram

```
┌──────────────┐         ┌─────────────────────┐         ┌──────────────────┐
│  EventBridge │────────▶│   Lambda Function   │────────▶│ CloudWatch Logs  │
│  (Schedule)  │         │                     │         │  (Log Groups)    │
└──────────────┘         │  - Read env vars    │         └──────────────────┘
                         │  - Paginate groups  │
                         │  - Apply retention  │
                         │  - Skip exclusions  │
                         └─────────────────────┘
```

## Example Output

```
SKIPPED (excluded): /aws/lambda/aws-controltower-NotificationForwarder
UPDATED: /aws/lambda/my-api-handler (was None days -> 7 days)
UPDATED: /aws/lambda/data-processor (was 30 days -> 7 days)
ALREADY SET: /aws/lambda/another-function (7 days)
FAILED: /aws/lambda/org-protected-func - AccessDeniedException: ...

Summary: 2 updated, 1 excluded, 1 failed
```

```json
{
  "statusCode": 200,
  "updated_count": 2,
  "skipped_count": 1,
  "failed_count": 1,
  "updated": [
    "/aws/lambda/my-api-handler",
    "/aws/lambda/data-processor"
  ],
  "skipped": [
    "/aws/lambda/aws-controltower-NotificationForwarder"
  ],
  "failed": [
    {"logGroup": "/aws/lambda/org-protected-func", "error": "AccessDeniedException"}
  ]
}
```

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| `AccessDeniedException` | SCP blocking the action on specific log groups | Add those log groups to `EXCLUDED_LOG_GROUPS` |
| Lambda timeout | Too many log groups to process in default timeout | Increase Lambda timeout (up to 15 minutes) |
| `InvalidParameterException` | Invalid retention value | Use a valid retention value (see list above) |

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
