"""
Optimized Lambda function to compare cold and warm invocation performance.

Set TABLE_NAME, FUNCTION_TYPE and STUDENT_NAME.
The DynamoDB table requires a string partition key named id.
"""

# Import only the libraries required by the application
import json
import os
from datetime import datetime

import boto3


# Initialize the DynamoDB resource outside the handler.
# This adds to the INIT duration but allows subsequent warm
# invocations to reuse the resource instead of recreating it.
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])


def lambda_handler(event, context):
    function_type = os.environ["FUNCTION_TYPE"]
    student_name = os.environ["STUDENT_NAME"]

    print(f"Handler started for {function_type}")

    # Identify whether the execution environment was initialized
    # on demand or through Provisioned Concurrency.
    print(f"Initialization type: {os.environ.get('AWS_LAMBDA_INITIALIZATION_TYPE')}")

    key = {"id": f"stats_{function_type}"}

    try:
        # Retrieve the current invocation count
        response = table.get_item(Key=key)

        invocation_count = int(
            response.get("Item", {}).get("invocation_count", 0)
        ) + 1

        # Update the invocation count and timestamp
        table.put_item(
            Item={
                **key,
                "invocation_count": invocation_count,
                "last_invocation": datetime.now().isoformat(),
                "student_name": student_name,
                "function_type": function_type,
            }
        )

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": f"{function_type} Function Executed",
                "function_type": function_type,
                "student_name": student_name,
                "invocation_count": invocation_count,
                "performance_notes": [
                    "Removed unnecessary library imports.",
                    "Removed unnecessary initialization delay.",
                    "Initialized DynamoDB resource in global scope.",
                    "Reused DynamoDB resource across warm invocations."
                ]
            }),
        }

    except Exception as exc:
        print(f"Error: {exc}")

        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": str(exc),
                "message": "Function execution failed"
            }),
        }