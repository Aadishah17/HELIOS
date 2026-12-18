"""Operator-only AWS actions. Read docs/DEPLOYMENT.md before authorising any command."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import boto3
import release
import requests
import yaml
from botocore.exceptions import ClientError

# Keep teardown away from unrelated stacks, buckets and unexpected user files.
ENVIRONMENT = re.compile(r"[a-z][a-z0-9-]{1,13}")
SEED = re.compile(r"datasets/[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}/area\.json\.gz")


def seed(s3: Any, account: str, bucket: str) -> None:
    version, digest = release.dataset()
    target = {
        "Bucket": bucket,
        "Key": f"datasets/{version}/area.json.gz",
        "ExpectedBucketOwner": account,
    }
    checksum = base64.b64encode(bytes.fromhex(digest)).decode("ascii")
    try:
        s3.put_object(
            **target,
            Body=release.DOCUMENT.read_bytes(),
            ChecksumSHA256=checksum,
            ContentType="application/gzip",
            ServerSideEncryption="AES256",
            IfNoneMatch="*",
        )
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
            raise
        # A repeated release may reuse exactly the same object, never silently replace it.
    head = s3.head_object(**target, ChecksumMode="ENABLED")
    if (
        head.get("ChecksumSHA256") != checksum
        or head.get("ServerSideEncryption") != "AES256"
    ):
        raise SystemExit(
            "Object verification failed. Investigate the dataset and issue a new version."
        )


def inventory(s3: Any, account: str, bucket: str) -> list[dict[str, str]]:
    result = []
    pages = s3.get_paginator("list_object_versions").paginate(
        Bucket=bucket, ExpectedBucketOwner=account
    )
    for page in pages:
        for category in ("Versions", "DeleteMarkers"):
            for entry in page.get(category, []):
                key = entry["Key"]
                if not SEED.fullmatch(key) and not key.startswith("packaging/"):
                    raise SystemExit(
                        "Unexpected object in the HELIOS bucket. No resources deleted."
                    )
                result.append({"Key": key, "VersionId": entry["VersionId"]})
    return result


def purge(s3: Any, account: str, bucket: str, objects: list[dict[str, str]]) -> None:
    for offset in range(0, len(objects), 1000):
        result = s3.delete_objects(
            Bucket=bucket,
            ExpectedBucketOwner=account,
            Delete={"Objects": objects[offset : offset + 1000], "Quiet": True},
        )
        if result.get("Errors"):
            raise SystemExit(
                "Failed to remove all HELIOS object versions. Keep the budget and retry."
            )


def upload(amplify: Any, app: str, branch: str, package: bytes) -> None:
    deployment = amplify.create_deployment(appId=app, branchName=branch)
    url = deployment["zipUploadUrl"]
    parts = urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(".amazonaws.com"):
        raise SystemExit("Unexpected hosting upload endpoint.")
    # Signed URLs are temporary credentials. Never print request objects or exception strings.
    try:
        with requests.Session() as session:
            session.trust_env = False
            # The same signed PUT and bytes are safe to retry. Never replay
            # create_deployment or start_deployment on an ambiguous response.
            for attempt in range(3):
                try:
                    response = session.put(
                        url, data=package, allow_redirects=False, timeout=(20, 120)
                    )
                except requests.exceptions.SSLError:
                    raise
                except (requests.Timeout, requests.ConnectionError):
                    if attempt == 2:
                        raise
                else:
                    if (
                        response.status_code not in (429, 500, 502, 503, 504)
                        or attempt == 2
                    ):
                        break
                time.sleep(2**attempt)
    except requests.RequestException as exc:
        raise SystemExit(
            f"Amplify archive upload failed ({type(exc).__name__})."
        ) from None
    if response.status_code != 200:
        raise SystemExit(f"Amplify rejected the archive (HTTP {response.status_code}).")
    job = {"appId": app, "branchName": branch, "jobId": deployment["jobId"]}
    amplify.start_deployment(**job)
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        status = amplify.get_job(**job)["job"]["summary"]["status"]
        if status == "SUCCEED":
            return
        if status in {"FAILED", "CANCELLED"}:
            raise SystemExit(
                f"Deployment {status.lower()}. Inspect the Amplify console."
            )
        time.sleep(5)
    raise SystemExit(
        "Deployment status pending. Inspect the Amplify console before retrying."
    )


class Deployment:
    """Target one caller, one environment, one region, and its us-east-1 budget."""

    def __init__(self, account: str, region: str, env: str):
        if not re.fullmatch(r"\d{12}", account) or not ENVIRONMENT.fullmatch(env):
            raise SystemExit(
                "Use a 12-digit AWS account and a short lowercase environment name."
            )
        self.session = boto3.Session(region_name=region)
        for service in (
            "lambda",
            "amplify",
            "cloudformation",
            "dynamodb",
            "s3",
            "ecr",
            "logs",
            "cloudwatch",
            "apigatewayv2",
        ):
            if region not in self.session.get_available_regions(service):
                raise SystemExit(
                    f"SDK has no endpoint for {service} in this commercial region."
                )
        identity = self.session.client("sts").get_caller_identity()
        if identity["Account"] != account:
            raise SystemExit(
                "Aborted. Your active AWS account differs from the requested account."
            )
        if identity["Arn"].endswith(":root"):
            raise SystemExit("Use a non-root AWS deployment profile for HELIOS.")
        self.account, self.region, self.env = account, region, env
        self.api = f"helios-{env}"
        self.assets = f"{self.api}-assets"
        self.budget = f"{self.api}-budget-{region}"
        self.tags = {"Project": "HELIOS", "Environment": env}
        self.regional = self.session.client("cloudformation")
        self.billing = self.session.client("cloudformation", region_name="us-east-1")

    def cfn(self, name: str) -> Any:
        return self.billing if name == self.budget else self.regional

    def image_template(self, repository: str) -> Path:
        """Allow identical releases without weakening immutable ECR tags."""
        from samcli.lib.package.image_utils import tag_translation

        prefix = f"{self.account}.dkr.ecr.{self.region}.amazonaws.com/"
        if not repository.startswith(prefix):
            raise SystemExit("Unexpected ECR account or region.")
        path = release.SAM_DIR / "template.yaml"
        template = yaml.safe_load(path.read_text(encoding="utf-8"))
        properties = template["Resources"]["ApiFunction"]["Properties"]
        image = properties["ImageUri"]
        local_id = release.run(
            "docker",
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            image,
            stdout=subprocess.PIPE,
        ).stdout.strip()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", local_id):
            raise SystemExit("Unable to verify the local image ID.")
        # Use the installed SAM version's translation to locate its tag on a retry.
        tag = tag_translation(image, docker_image_id=local_id)
        response = self.session.client("ecr").batch_get_image(
            registryId=self.account,
            repositoryName=repository.removeprefix(prefix),
            imageIds=[{"imageTag": tag}],
        )
        if response.get("failures"):
            if response["failures"][0]["failureCode"] == "ImageNotFound":
                return path
            raise SystemExit("ECR could not verify this image.")
        existing = response["images"][0]
        manifest = json.loads(existing["imageManifest"])
        # Containerd reports a manifest digest. Classic Docker reports the config digest.
        if local_id not in {
            existing["imageId"]["imageDigest"],
            manifest["config"]["digest"],
        }:
            raise SystemExit(
                "Existing immutable image tag has a different digest. Investigate before deploying."
            )
        properties["ImageUri"] = f"{repository}:{tag}"
        existing_path = release.BUILD / "previous-image.yaml"
        release.write_template(existing_path, template)
        return existing_path

    def stack(self, name: str) -> dict[str, Any] | None:
        try:
            stack = self.cfn(name).describe_stacks(StackName=name)["Stacks"][0]
        except ClientError as error:
            detail = error.response["Error"]
            if (
                detail["Code"] == "ValidationError"
                and "does not exist" in detail["Message"]
            ):
                return None
            raise
        tags = {pair["Key"]: pair["Value"] for pair in stack.get("Tags", [])}
        if not self.tags.items() <= tags.items():
            raise SystemExit(
                f"{name} lacks the expected HELIOS environment tags. Aborting."
            )
        if stack["StackStatus"].endswith("_IN_PROGRESS"):
            raise SystemExit(f"{name} has a pending operation. Wait before retrying.")
        return stack

    def outputs(self, name: str) -> dict[str, str]:
        stack = self.stack(name)
        if not stack or stack["StackStatus"] not in {
            "CREATE_COMPLETE",
            "UPDATE_COMPLETE",
            "UPDATE_ROLLBACK_COMPLETE",
        }:
            raise SystemExit(
                f"No ready stack named {name}. Inspect CloudFormation events."
            )
        return {pair["OutputKey"]: pair["OutputValue"] for pair in stack["Outputs"]}

    def apply(self, name: str, template: str, **values: str) -> None:
        client = self.cfn(name)
        args = {
            "StackName": name,
            "TemplateBody": (release.HERE / template).read_text(encoding="utf-8"),
            "Tags": [{"Key": k, "Value": v} for k, v in self.tags.items()],
            "Parameters": [
                {"ParameterKey": k, "ParameterValue": v} for k, v in values.items()
            ],
        }
        if self.stack(name):
            try:
                client.update_stack(**args)
            except ClientError as error:
                if (
                    error.response["Error"]["Message"]
                    == "No updates are to be performed."
                ):
                    return
                raise
            waiter = "stack_update_complete"
        else:
            client.create_stack(**args)
            waiter = "stack_create_complete"
        client.get_waiter(waiter).wait(StackName=name)

    def deploy(self, args: argparse.Namespace) -> None:
        email = os.environ.get("HELIOS_ALERT_EMAIL")
        if not email:
            raise SystemExit(
                "Set HELIOS_ALERT_EMAIL to an approved billing alert recipient."
            )
        version, digest = release.dataset()
        previous = self.outputs(self.api) if self.stack(self.api) else {}
        self.stack(self.assets)
        compute = self.session.client("lambda")
        limits = compute.get_account_settings()["AccountLimit"]
        available = limits["UnreservedConcurrentExecutions"]
        existing = 0
        if previous:
            current = compute.get_function_concurrency(
                FunctionName=previous["LambdaName"]
            )
            existing = current.get("ReservedConcurrentExecutions", 0)
        shared = args.concurrency is None
        if shared:
            if (
                existing
                or args.dashboard
                or not 1 <= available == limits["ConcurrentExecutions"] <= 10
            ):
                raise SystemExit(
                    "Shared capacity requires a regional quota of 1 to 10, no reserved "
                    "functions and no reserved-cap dashboard."
                )
            print("Shared regional Lambda pool, no dedicated reservation:", available)
        elif args.concurrency > available - 100 + existing:
            raise SystemExit(
                "Insufficient Lambda concurrency. Check quotas before deploying."
            )
        # Check the packaged image locally before creating any resources.
        release.check(self.region)
        release.build(self.region)
        release.invoke(self.region)
        release.suite()
        self.apply(self.budget, "budget.yaml", Email=email, LimitUSD=str(args.budget))
        self.apply(
            self.assets,
            "bootstrap.yaml",
            Environment=self.env,
            ApiOrigin=previous.get("ApiOrigin", ""),
        )
        assets = self.outputs(self.assets)
        seed(self.session.client("s3"), self.account, assets["DatasetBucket"])
        template = self.image_template(assets["ImageRepository"])
        # Remote ImageUri has no local logical ID to map, but SAM deploy still
        # requires a repository option when the template contains an image.
        mapping = (
            []
            if template == release.BUILD / "previous-image.yaml"
            else ["--image-repositories", f"ApiFunction={assets['ImageRepository']}"]
        )
        if args.stage_image_only:
            if mapping:
                release.run(
                    "sam",
                    "package",
                    "--region",
                    self.region,
                    "--template-file",
                    str(template),
                    *mapping,
                    "--s3-bucket",
                    assets["DatasetBucket"],
                    "--s3-prefix",
                    "packaging",
                    "--output-template-file",
                    str(release.BUILD / "packaged.yaml"),
                    timeout=1800,
                )
                if (
                    self.image_template(assets["ImageRepository"])
                    != release.BUILD / "previous-image.yaml"
                ):
                    raise SystemExit("ECR did not confirm the staged image digest.")
            print("Image verified in ECR. API stack unchanged.")
            return
        release.run(
            "sam",
            "deploy",
            "--stack-name",
            self.api,
            "--region",
            self.region,
            "--template-file",
            str(template),
            *(mapping or ["--image-repository", assets["ImageRepository"]]),
            "--s3-bucket",
            assets["DatasetBucket"],
            "--s3-prefix",
            "packaging",
            "--capabilities",
            "CAPABILITY_IAM",
            "--no-fail-on-empty-changeset",
            "--confirm-changeset",
            "--tags",
            "Project=HELIOS",
            f"Environment={self.env}",
            "--parameter-overrides",
            f"Environment={self.env}",
            f"WebOrigin={assets['WebOrigin']}",
            f"DatasetBucket={assets['DatasetBucket']}",
            f"DatasetVersion={version}",
            f"DatasetSha256={digest}",
            f"SharedCapacity={str(shared).lower()}",
            f"UseExistingRole={str(args.existing_role).lower()}",
            f"MaxConcurrent={available if shared else args.concurrency}",
            f"EnableDashboard={str(args.dashboard).lower()}",
            timeout=3600,
        )
        api = self.outputs(self.api)
        self.apply(
            self.assets,
            "bootstrap.yaml",
            Environment=self.env,
            ApiOrigin=api["ApiOrigin"],
        )
        print("API", api["ApiBaseUrl"])
        print("Hosting target", assets["WebOrigin"])

    def publish(self, fingerprints: list[str]) -> None:
        assets, api = self.outputs(self.assets), self.outputs(self.api)
        target = release.web(api["ApiOrigin"], assets["WebOrigin"], fingerprints)
        upload(
            self.session.client("amplify"),
            assets["HostingAppId"],
            assets["HostingBranch"],
            target.read_bytes(),
        )
        print("Hosting deployment completed", assets["WebOrigin"])

    def delete(self) -> None:
        assets = self.stack(self.assets)
        api = self.stack(self.api)
        budget = self.stack(self.budget)
        s3 = self.session.client("s3")
        bucket = ""
        objects = []
        if assets:
            # A partially rolled back bootstrap can lack outputs. Resolve by logical ID.
            resources = self.regional.list_stack_resources(StackName=assets["StackId"])
            for resource in resources["StackResourceSummaries"]:
                if resource["LogicalResourceId"] == "Assets" and resource[
                    "ResourceStatus"
                ] not in {"DELETE_COMPLETE", "CREATE_FAILED"}:
                    bucket = resource["PhysicalResourceId"]
                    objects = inventory(s3, self.account, bucket)
        for name, stack in [
            (self.api, api),
            (self.assets, assets),
            (self.budget, budget),
        ]:
            if not stack:
                continue
            if name == self.assets and bucket:
                purge(s3, self.account, bucket, objects)
            client = self.cfn(name)
            client.delete_stack(StackName=stack["StackId"])
            client.get_waiter("stack_delete_complete").wait(StackName=stack["StackId"])
            print("Deleted", name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--region", default=release.DEFAULT_REGION)
    actions = parser.add_subparsers(dest="action", required=True)
    deploy = actions.add_parser("deploy")
    deploy.add_argument("--approve-charges", action="store_true", required=True)
    deploy.add_argument("--budget", type=int, default=10)
    deploy.add_argument(
        "--stage-image-only",
        action="store_true",
        help="Prepare budget and assets, then stop after the image upload for review.",
    )
    deploy.add_argument(
        "--existing-role",
        action="store_true",
        help="Pass a pre-provisioned HELIOS calculation role to Lambda.",
    )
    capacity = deploy.add_mutually_exclusive_group()
    capacity.add_argument("--concurrency", type=int, choices=range(11), default=4)
    capacity.add_argument(
        "--shared-capacity",
        dest="concurrency",
        action="store_const",
        const=None,
        help="Opt in to the shared Lambda pool on small demo accounts (quota <= 10).",
    )
    deploy.add_argument("--dashboard", action="store_true")
    publish = actions.add_parser("publish")
    publish.add_argument("--approve-publication", action="store_true", required=True)
    publish.add_argument("--fingerprint", action="append", default=[])
    verify = actions.add_parser("verify")
    verify.add_argument("--approve-test-traffic", action="store_true", required=True)
    verify.add_argument("--hosting", action="store_true")
    verify.add_argument(
        "--trace",
        action="append",
        default=[],
        help="Lambda request UUID from a real client, repeat per client",
    )
    verify.add_argument("--fingerprint", action="append", default=[])
    verify.add_argument("--image-scan-only", action="store_true")
    verify.add_argument(
        "--deployment-state",
        action="store_true",
        help="Compare deployed Lambda digest and billing notifications with the approved deployment.",
    )
    delete = actions.add_parser("delete")
    delete.add_argument(
        "--destroy", required=True, help="Exact API stack name to tear down"
    )
    args = parser.parse_args()
    if args.action == "delete" and args.destroy != f"helios-{args.environment}":
        parser.error("Destruction confirmation differs from target stack.")
    if args.action == "deploy" and not 1 <= args.budget <= 1000:
        parser.error("Budget must be 1 to 1000 whole US dollars.")
    target = Deployment(args.account, args.region, args.environment)
    if args.action == "deploy":
        target.deploy(args)
    elif args.action == "publish":
        target.publish(args.fingerprint)
    elif args.action == "verify":
        if args.deployment_state:
            function = target.outputs(target.api)["LambdaName"]
            deployed = target.session.client("lambda").get_function(
                FunctionName=function
            )
            digest = deployed["Code"]["ResolvedImageUri"].split("@")[-1]
            scan = json.loads(
                (release.BUILD / "registry-scan.json").read_text(encoding="utf-8")
            )
            if scan["digest"] != digest or scan["status"] != "COMPLETE":
                raise SystemExit(
                    "Deployed image differs from the completed local scan report."
                )
            print("Verified Lambda digest", digest)
            budget = target.session.client("budgets", region_name="us-east-1")
            params = {"AccountId": target.account, "BudgetName": target.budget}
            result = budget.describe_budget(**params)["Budget"]
            alerts = budget.describe_notifications_for_budget(**params)["Notifications"]
            for alert in alerts:
                recipients = budget.describe_subscribers_for_notification(
                    **params, Notification=alert
                )["Subscribers"]
                if not any(
                    x["SubscriptionType"] == "EMAIL"
                    and x["Address"] == os.environ.get("HELIOS_ALERT_EMAIL")
                    for x in recipients
                ):
                    raise SystemExit("Budget email does not match approved recipient.")
            if not alerts:
                raise SystemExit("No budget alerts configured.")
            print(
                "Verified alert recipient",
                result["TimeUnit"],
                result["BudgetLimit"],
                sorted(n["Threshold"] for n in alerts),
            )
            return
        if args.image_scan_only:
            repo = target.outputs(target.assets)["ImageRepository"].split("/")[-1]
            ecr = target.session.client("ecr")
            images = ecr.describe_images(repositoryName=repo)["imageDetails"]
            image = max(images, key=lambda item: item["imagePushedAt"])
            findings = ecr.describe_image_scan_findings(
                repositoryName=repo, imageId={"imageDigest": image["imageDigest"]}
            )
            report = {
                "digest": image["imageDigest"],
                "status": findings["imageScanStatus"]["status"],
                "counts": findings["imageScanFindings"].get(
                    "findingSeverityCounts", {}
                ),
                "packages": [
                    {
                        "name": item["name"],
                        "severity": item["severity"],
                        **{
                            a["key"]: a["value"]
                            for a in item["attributes"]
                            if a["key"] in ("package_name", "package_version")
                        },
                    }
                    for item in findings["imageScanFindings"].get("findings", [])
                ],
            }
            (release.BUILD / "registry-scan.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            print(report["status"], report["counts"])
            return
        import smoke

        smoke.verify(target, args)
    else:
        target.delete()


if __name__ == "__main__":
    main()
