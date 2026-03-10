# Automated AWS Receipt Processing System


## Architecture

The system uses the following AWS services:

- Amazon S3
- AWS Lambda
- Amazon Textract
- Amazon DynamoDB
- Amazon SES

Workflow:

1. User uploads receipt to S3
2. S3 triggers Lambda
3. Lambda calls Textract to extract receipt data
4. Parsed data is stored in DynamoDB
5. SES sends an email notification
