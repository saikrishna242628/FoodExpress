# Ubuntu EC2 deployment guide\n\nFor the existing private server use [public HTTPS without a domain](deployment/ec2/PUBLIC_IP.md).

Use the [FoodExpress EC2 runbook](deployment/ec2/README.md) for the current deployment. It covers packaging from Windows, first installation, SSH-tunneled HTTPS, public HTTPS, verification, updates, rollback and operations. Deployment and live verification remain pending until the server commands are executed.

From PowerShell in the FoodExpress project root, build the reviewed archive with the following command.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deployment\package_ec2.ps1
```

Upload only `FoodExpress-EC2.zip`. The production entry point is `app:app` from `/opt/foodexpress/backend`. Nginx proxies HTTPS to Gunicorn on `127.0.0.1:8000`. The earlier `deployment/scripts/install.sh`, `deployment/nginx/` and `deployment/systemd/` examples target a different setup. They are excluded from the archive. Do not combine them with the EC2 runbook.

The existing `FoodExpress-EC2-Role` must supply temporary credentials. Reuse FoodItems, Users, Orders and UserOrdersIndex in `ap-south-2` and the existing administrator email topic. The [IAM example](deployment/iam/application.json) contains placeholders and is for review only. The optional DescribeTable checks may warn without metadata access. Customer SMS stays off. There is no need to upload seed data, run migrations, create a new administrator or change the Windows launchers.

Before making public infrastructure decisions, check the account plan and [AWS pricing calculator](https://calculator.aws/) for actual instance, storage, traffic, IPv4, DNS, DynamoDB and notification charges. Confirm limits, backups and retention with the account owner. The deployment scripts do not change billing or IAM.
