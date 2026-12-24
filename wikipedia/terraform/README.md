# Terraform with Docker

The image includes Terraform; the configuration and Terraform state remain in
this directory on the host.

From PowerShell:

```powershell
Set-Location C:\path\to\zillizS3include\wikipedia\terraform
Copy-Item terraform.tfvars.example terraform.tfvars
docker build -t wikipedia-terraform .
```

Set `aws_region` in `terraform.tfvars` to the desired AWS region. To select the
AWS account, use a configured AWS CLI profile whose credentials can create the
resources in this configuration. Verify the selected account on the host:

```powershell
$env:AWS_PROFILE = "my-target-account"
aws sts get-caller-identity
$awsConfig = Join-Path $HOME ".aws"
```

Run Terraform commands with the project directory mounted into the container
and the AWS CLI configuration mounted read-only:

```powershell
docker run --rm -it -v "${PWD}:/workspace" -v "${awsConfig}:/root/.aws:ro" -e AWS_PROFILE wikipedia-terraform init
docker run --rm -it -v "${PWD}:/workspace" -v "${awsConfig}:/root/.aws:ro" -e AWS_PROFILE wikipedia-terraform plan
docker run --rm -it -v "${PWD}:/workspace" -v "${awsConfig}:/root/.aws:ro" -e AWS_PROFILE wikipedia-terraform apply
```

Review the plan and confirm the account ID before applying. Restrict
`allowed_ssh_cidr` in `terraform.tfvars` to your own IP before applying; the
example default permits SSH from any IP.

## Run the uploader on EC2

On first boot, the instance installs Python and the uploader's dependencies in
`/opt/wikipedia-uploader/venv` and copies `upload_to_s3.py` to
`/opt/wikipedia-uploader/upload_to_s3.py`. The script is not run automatically.

Connect to the instance with AWS Systems Manager Session Manager, then run:

```bash
/opt/wikipedia-uploader/venv/bin/python /opt/wikipedia-uploader/upload_to_s3.py
```

The instance profile grants access to the S3 bucket configured by
`s3_bucket_name`. The script's `BUCKET` setting in `../upload_to_s3.py` must
match that bucket. User-data setup runs on first boot; changing it does not
re-run setup on an already initialized instance.
