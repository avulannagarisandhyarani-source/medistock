# MediStock

MediStock is a Flask pharmacy inventory system with an AWS deployment that uses Amazon EC2, DynamoDB, an EC2 IAM instance profile, and Amazon SNS low-stock email notifications. It tracks medicine batch numbers, quantities, expiry dates, and reorder thresholds. Both deployments use the same responsive Bootstrap pages for medicines, categories, suppliers, purchases, sales, invoices, and daily/monthly reports.

- `app.py` is the local-development backend. It uses SQLite by default and can use MySQL through `DATABASE_URL`.
- `aws_app.py` is the AWS backend. It stores users, catalogue records, stock, purchases, and sales in one DynamoDB table and publishes low-stock alerts to an SNS topic. On EC2 it uses the instance role credentials provided by AWS; no access keys belong in the application or `.env`.

## Local development (Windows / VS Code)

Requirements: Python 3.10+ and VS Code. MySQL is optional; the local app defaults to SQLite.

1. Open this folder in VS Code. In the PowerShell terminal:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

2. Edit `.env`: set a long random `SECRET_KEY` and a unique `ADMIN_PASSWORD` of at least 12 characters. Leave `DATABASE_URL=sqlite:///medistock.db` for SQLite, or provide a MySQL URL if using MySQL. Keep `.env` private and untracked.
3. Create the local database and administrator, then start the app:

   ```powershell
   flask --app app init-db
   python seed_data.py   # Optional: populate 12 categories, 10 suppliers, 500 medicines, purchases, and sales
   flask --app app run
   ```

4. Open http://127.0.0.1:5000 and sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD`.

## AWS deployment (EC2 + DynamoDB + IAM + SNS)

The CloudFormation template in `infrastructure/medistock-ec2.yaml` provisions:

- An on-demand DynamoDB table (`MediStock`) with a GSI and point-in-time recovery.
- An SNS topic and email subscription for low-stock notifications. Confirm the subscription from the email AWS sends.
- An EC2 instance profile with least-privilege access to this table, this topic, the deployment ZIP in S3, and Systems Manager Session Manager. The application uses the instance profile instead of static AWS keys.
- An EC2 instance running Gunicorn behind Nginx.

You need an AWS account, an existing S3 bucket for the application package, a VPC public subnet with outbound internet access, and an email address for notifications. The AWS CLI must be configured locally with permission to deploy CloudFormation, upload to S3, and create IAM resources.

1. Package the AWS app from this directory and upload it to your existing artifact bucket:

   ```powershell
   Compress-Archive -Path aws_app.py,templates,static,requirements.txt -DestinationPath medistock.zip -Force
   aws s3 cp .\medistock.zip s3://YOUR_ARTIFACT_BUCKET/medistock.zip
   ```

2. Deploy the stack. Supply your VPC and a **public** subnet ID. Restrict `AllowedHttpCidr` to your own network during setup:

   ```powershell
   aws cloudformation deploy `
     --template-file .\infrastructure\medistock-ec2.yaml `
     --stack-name MediStock `
     --capabilities CAPABILITY_NAMED_IAM `
     --parameter-overrides ArtifactBucket=YOUR_ARTIFACT_BUCKET ArtifactKey=medistock.zip NotificationEmail=you@example.com VpcId=vpc-xxxxxxxx SubnetId=subnet-xxxxxxxx AllowedHttpCidr=YOUR_PUBLIC_IP/32
   ```

3. Wait for the instance to appear as online in Systems Manager. Use Session Manager to connect, then create the initial admin (you will be prompted for a password):

   ```bash
   cd /opt/medistock
   sudo -u ec2-user /opt/medistock/.venv/bin/flask --app aws_app init-admin
   ```

4. Confirm the SNS email subscription, then open the stack's `ApplicationUrl` output. The template exposes HTTP for initial setup only. Before exposing real health-inventory data, put the instance behind HTTPS, restrict network access, set `SESSION_COOKIE_SECURE=true` in `/opt/medistock/.env`, and restart `medistock`.

The first low-stock threshold crossing sends an email through SNS. If notification delivery fails, the inventory transaction remains saved and the UI reports that the email could not be sent. Sales use DynamoDB transactions with conditional stock checks to prevent overselling.

## Tests

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The local workflow tests use isolated SQLite. AWS deployment requires the configured AWS resources and instance role; no cloud resources are created by the local tests.
