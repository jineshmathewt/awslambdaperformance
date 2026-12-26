"""Compare Init Duration and Duration in the CloudWatch REPORT logs.

Set TABLE_NAME, FUNCTION_TYPE and STUDENT_NAME. The DynamoDB table needs
a string partition key named id and the function needs GetItem and PutItem.
"""

import json
import os
import time
from datetime import datetime

import boto3

# How many of these imports do we actually use in the handler?
# I've left them here so you can remove them and compare cold starts.
import csv
import gzip
import sqlite3
import tarfile
import xml.etree.ElementTree as ET
import zipfile

# I'm using sleep to simulate five seconds of work before the handler starts.
# Check Init Duration when Lambda creates a new execution environment.
print("Starting the simulated initialization work")
time.sleep(5)
print("Finished the simulated initialization work")


def lambda_handler(event, context):
    function_type = os.environ["FUNCTION_TYPE"]
    student_name = os.environ["STUDENT_NAME"]
    print(f"Handler started for {function_type}")

    # What happens on a warm invocation? We skip the sleep above,
    # but we still create the DynamoDB resource each time.
    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(os.environ["TABLE_NAME"])
    key = {"id": f"stats_{function_type}"}

    try:
        # Invoke one request at a time for this demo. Concurrent requests
        # can read the same count before either writes the next value.
        response = table.get_item(Key=key)
        invocation_count = int(response.get("Item", {}).get("invocation_count", 0)) + 1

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
                    "Unused modules are imported during initialization.",
                    "The five-second delay runs once per environment initialization.",
                    "Each invocation creates a DynamoDB resource.",
                ],
            }),
        }

    except Exception as exc:
        print(f"Error: {exc}")
        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": str(exc),
                "message": "Function execution failed",
            }),
        }
