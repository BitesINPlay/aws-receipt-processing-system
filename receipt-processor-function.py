import json
import os
import uuid
from datetime import datetime
from decimal import Decimal

import boto3

textract = boto3.client("textract")
dynamodb = boto3.resource("dynamodb")
ses = boto3.client("ses")

TABLE_NAME = os.environ["TABLE_NAME"]
SENDER_EMAIL = os.environ["SENDER_EMAIL"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]

table = dynamodb.Table(TABLE_NAME)


def safe_decimal(value):
    try:
        return Decimal(str(value))
    except Exception:
        return None


def extract_summary(expense_response):
    result = {
        "merchant_name": None,
        "receipt_date": None,
        "total": None,
        "tax": None,
        "items": []
    }

    documents = expense_response.get("ExpenseDocuments", [])
    if not documents:
        return result

    doc = documents[0]

    for field in doc.get("SummaryFields", []):
        field_type = field.get("Type", {}).get("Text")
        value = field.get("ValueDetection", {}).get("Text")

        if field_type == "VENDOR_NAME":
            result["merchant_name"] = value
        elif field_type == "INVOICE_RECEIPT_DATE":
            result["receipt_date"] = value
        elif field_type == "TOTAL":
            result["total"] = value
        elif field_type == "TAX":
            result["tax"] = value

    for group in doc.get("LineItemGroups", []):
        for item in group.get("LineItems", []):
            parsed_item = {}
            for field in item.get("LineItemExpenseFields", []):
                field_type = field.get("Type", {}).get("Text")
                value = field.get("ValueDetection", {}).get("Text")

                if field_type == "ITEM":
                    parsed_item["name"] = value
                elif field_type == "PRICE":
                    parsed_item["price"] = value
                elif field_type == "QUANTITY":
                    parsed_item["quantity"] = value

            if parsed_item:
                result["items"].append(parsed_item)

    return result


def send_email(receipt_id, summary, bucket, key):
    subject = f"Receipt processed: {receipt_id}"
    body = f"""
Receipt processed successfully.

Receipt ID: {receipt_id}
S3 Bucket: {bucket}
S3 Key: {key}
Merchant: {summary.get('merchant_name')}
Date: {summary.get('receipt_date')}
Total: {summary.get('total')}
Tax: {summary.get('tax')}
Items count: {len(summary.get('items', []))}
"""

    ses.send_email(
        Source=SENDER_EMAIL,
        Destination={"ToAddresses": [RECIPIENT_EMAIL]},
        Message={
            "Subject": {"Data": subject},
            "Body": {"Text": {"Data": body}}
        }
    )


def lambda_handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]

        response = textract.analyze_expense(
            Document={
                "S3Object": {
                    "Bucket": bucket,
                    "Name": key
                }
            }
        )

        summary = extract_summary(response)

        receipt_id = str(uuid.uuid4())

        item = {
            "receipt_id": receipt_id,
            "uploaded_at": datetime.utcnow().isoformat() + "Z",
            "s3_bucket": bucket,
            "s3_key": key,
            "merchant_name": summary["merchant_name"],
            "receipt_date": summary["receipt_date"],
            "total": safe_decimal(summary["total"]) if summary["total"] else None,
            "tax": safe_decimal(summary["tax"]) if summary["tax"] else None,
            "items": summary["items"],
            "status": "PROCESSED"
        }

        table.put_item(Item=item)
        send_email(receipt_id, summary, bucket, key)

    return {
        "statusCode": 200,
        "body": json.dumps("Processed successfully")
    }
