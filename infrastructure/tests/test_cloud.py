"""AWS deployment tests use SDK models, stubs and mocks. No credentials or remote calls."""

import base64
import io
import json
import os
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, call, patch

import boto3
import cloud
import release
import yaml
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import ClientError
from botocore.stub import Stubber

ACCOUNT = "123456789012"
REGION = "ap-south-1"
BUCKET = "helios-unit-test"


def failure(message):
    return ClientError(
        {"Error": {"Code": "ValidationError", "Message": message}}, "Stub"
    )


class ObjectStore(unittest.TestCase):
    def setUp(self):
        self.s3 = boto3.client(
            "s3", region_name=REGION, config=Config(signature_version=UNSIGNED)
        )
        self.stub = self.enterContext(Stubber(self.s3))
        version, digest = release.dataset()
        self.target = {
            "Bucket": BUCKET,
            "Key": f"datasets/{version}/area.json.gz",
            "ExpectedBucketOwner": ACCOUNT,
        }
        self.sha = base64.b64encode(bytes.fromhex(digest)).decode()
        self.put = {
            **self.target,
            "Body": release.DOCUMENT.read_bytes(),
            "ChecksumSHA256": self.sha,
            "ContentType": "application/gzip",
            "ServerSideEncryption": "AES256",
            "IfNoneMatch": "*",
        }
        self.head = {**self.target, "ChecksumMode": "ENABLED"}

    def test_create_seed(self):
        self.stub.add_response("put_object", {}, self.put)
        self.stub.add_response(
            "head_object",
            {"ChecksumSHA256": self.sha, "ServerSideEncryption": "AES256"},
            self.head,
        )
        cloud.seed(self.s3, ACCOUNT, BUCKET)
        self.stub.assert_no_pending_responses()

    def test_repeated_seed_verify_before_reuse(self):
        for checksum in [self.sha, "changed"]:
            self.stub.add_client_error(
                "put_object",
                "PreconditionFailed",
                http_status_code=412,
                expected_params=self.put,
            )
            self.stub.add_response(
                "head_object",
                {"ChecksumSHA256": checksum, "ServerSideEncryption": "AES256"},
                self.head,
            )
            if checksum == self.sha:
                cloud.seed(self.s3, ACCOUNT, BUCKET)
            else:
                with self.assertRaises(SystemExit):
                    cloud.seed(self.s3, ACCOUNT, BUCKET)
        self.stub.assert_no_pending_responses()

    def test_permission_denied_is_fatal(self):
        self.stub.add_client_error(
            "put_object", "AccessDenied", http_status_code=403, expected_params=self.put
        )
        with self.assertRaises(ClientError):
            cloud.seed(self.s3, ACCOUNT, BUCKET)
        self.stub.assert_no_pending_responses()

    def test_inventory_and_delete_versions(self):
        args = {"Bucket": BUCKET, "ExpectedBucketOwner": ACCOUNT}
        dataset = {"Key": self.target["Key"], "VersionId": "one"}
        marker = {"Key": "packaging/release", "VersionId": "two"}
        self.stub.add_response(
            "list_object_versions",
            {"Versions": [dataset], "DeleteMarkers": [marker]},
            args,
        )
        self.stub.add_response(
            "delete_objects",
            {},
            {**args, "Delete": {"Objects": [dataset, marker], "Quiet": True}},
        )
        result = cloud.inventory(self.s3, ACCOUNT, BUCKET)
        cloud.purge(self.s3, ACCOUNT, BUCKET, result)
        self.stub.assert_no_pending_responses()

    def test_unknown_files_and_failed_delete_abort(self):
        self.stub.add_response(
            "list_object_versions",
            {"Versions": [{"Key": "unrelated", "VersionId": "one"}]},
        )
        with self.assertRaises(SystemExit):
            cloud.inventory(self.s3, ACCOUNT, BUCKET)
        self.stub.add_response("delete_objects", {"Errors": [{"Code": "AccessDenied"}]})
        with self.assertRaises(SystemExit):
            cloud.purge(
                self.s3,
                ACCOUNT,
                BUCKET,
                [{"Key": self.target["Key"], "VersionId": "one"}],
            )
        self.stub.assert_no_pending_responses()


class Deployment(unittest.TestCase):
    def setUp(self):
        self.session = self.enterContext(
            patch.object(cloud.boto3, "Session")
        ).return_value
        self.session.get_available_regions.return_value = [REGION]
        self.clients = {}

        def aws_client(name, region_name=REGION):
            return self.clients.setdefault((name, region_name), Mock())

        self.session.client.side_effect = aws_client
        self.sts = aws_client("sts")
        self.sts.get_caller_identity.return_value = {
            "Account": ACCOUNT,
            "Arn": f"arn:aws:iam::{ACCOUNT}:user/deployer",
        }
        self.target = cloud.Deployment(ACCOUNT, REGION, "demo")
        self.fn = aws_client("lambda")
        self.fn.get_account_settings.return_value = {
            "AccountLimit": {"UnreservedConcurrentExecutions": 104}
        }
        self.regional = aws_client("cloudformation")
        self.billing = aws_client("cloudformation", "us-east-1")
        self.args = Namespace(
            concurrency=4,
            dashboard=False,
            budget=10,
            existing_role=False,
            stage_image_only=False,
        )
        self.enterContext(
            patch.dict(os.environ, {"HELIOS_ALERT_EMAIL": "unit@example.invalid"})
        )
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_account_region_guard(self):
        for account, region, env in [
            ("invalid", REGION, "demo"),
            ("000000000000", REGION, "demo"),
            (ACCOUNT, "invalid", "demo"),
            (ACCOUNT, REGION, "demo && test"),
        ]:
            with self.assertRaises(SystemExit):
                cloud.Deployment(account, region, env)

    def test_root_identity_cannot_deploy(self):
        self.sts.get_caller_identity.return_value["Arn"] = (
            f"arn:aws:iam::{ACCOUNT}:root"
        )
        with self.assertRaisesRegex(SystemExit, "non-root"):
            cloud.Deployment(ACCOUNT, REGION, "demo")
        self.billing.create_stack.assert_not_called()
        self.regional.create_stack.assert_not_called()

    def test_explicit_operator_flags(self):
        for command in [
            ["deploy"],
            ["publish"],
            ["verify"],
            ["delete", "--destroy", "helios-other"],
            ["deploy", "--approve-charges", "--budget", "0"],
        ]:
            args = ["cloud.py", "--account", ACCOUNT, "--environment", "demo", *command]
            with (
                patch.object(sys, "argv", args),
                redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                cloud.main()
        self.sts.get_caller_identity.assert_called_once()

    def test_unknown_and_untagged_stack(self):
        fn = self.regional.describe_stacks
        fn.side_effect = failure("Stack does not exist")
        self.assertIsNone(self.target.stack(self.target.api))
        fn.side_effect = failure("Access denied")
        with self.assertRaises(ClientError):
            self.target.stack(self.target.api)
        fn.side_effect = None
        tags = [{"Key": k, "Value": v} for k, v in self.target.tags.items()]
        for state, actual in [("CREATE_COMPLETE", []), ("DELETE_IN_PROGRESS", tags)]:
            fn.return_value = {"Stacks": [{"Tags": actual, "StackStatus": state}]}
            with self.assertRaises(SystemExit):
                self.target.stack(self.target.api)
        fn.return_value = {
            "Stacks": [
                {
                    "Tags": tags,
                    "StackStatus": "UPDATE_COMPLETE",
                    "Outputs": [{"OutputKey": "LambdaName", "OutputValue": "api"}],
                }
            ]
        }
        self.assertEqual(self.target.outputs(self.target.api), {"LambdaName": "api"})

    def test_bootstrap_idempotent(self):
        with patch.object(self.target, "stack", return_value=None):
            self.target.apply(self.target.budget, "budget.yaml", LimitUSD="10")
        self.billing.create_stack.assert_called_once()
        self.billing.get_waiter.assert_called_once_with("stack_create_complete")
        with patch.object(self.target, "stack", return_value={"StackId": "test"}):
            self.target.apply(self.target.assets, "bootstrap.yaml", Environment="demo")
            self.regional.update_stack.side_effect = failure(
                "No updates are to be performed."
            )
            self.target.apply(self.target.assets, "bootstrap.yaml", Environment="demo")
        self.regional.get_waiter.assert_called_once_with("stack_update_complete")

    def test_concurrency_guard_precedes_all_writes(self):
        self.args.concurrency = 5
        with (
            patch.object(self.target, "stack", return_value=None),
            self.assertRaises(SystemExit),
        ):
            self.target.deploy(self.args)
        self.billing.create_stack.assert_not_called()
        self.regional.create_stack.assert_not_called()

    def test_deploy_order_and_scope(self):
        self.check_order("SharedCapacity=false", "MaxConcurrent=4")

    def test_small_account_requires_explicit_opt_in(self):
        self.fn.get_account_settings.return_value["AccountLimit"] = {
            "UnreservedConcurrentExecutions": 10,
            "ConcurrentExecutions": 10,
        }
        with (
            patch.object(self.target, "stack", return_value=None),
            self.assertRaises(SystemExit),
        ):
            self.target.deploy(self.args)
        self.args.concurrency = None
        self.args.existing_role = True
        self.check_order("SharedCapacity=true", "MaxConcurrent=10")

    def test_shared_mode_refuses_larger_or_reserved_accounts(self):
        self.args.concurrency = None
        for quota, free in [(11, 11), (10, 8), (0, 0)]:
            self.fn.get_account_settings.return_value["AccountLimit"] = {
                "UnreservedConcurrentExecutions": free,
                "ConcurrentExecutions": quota,
            }
            with (
                patch.object(self.target, "stack", return_value=None),
                self.assertRaises(SystemExit),
            ):
                self.target.deploy(self.args)
        self.billing.create_stack.assert_not_called()

    def test_deployment_checks_image_and_notification_recipient(self):
        fn = self.fn.get_function
        fn.return_value = {"Code": {"ResolvedImageUri": "repo@sha256:verified"}}
        billing = self.session.client("budgets", region_name="us-east-1")
        billing.describe_budget.return_value = {
            "Budget": {
                "BudgetLimit": {"Amount": "10", "Unit": "USD"},
                "TimeUnit": "MONTHLY",
            }
        }
        billing.describe_notifications_for_budget.return_value = {
            "Notifications": [{"Threshold": 50}]
        }
        address = {"SubscriptionType": "EMAIL", "Address": "unit@example.invalid"}
        billing.describe_subscribers_for_notification.return_value = {
            "Subscribers": [address]
        }
        args = [
            "cloud.py",
            "--account",
            ACCOUNT,
            "--environment",
            "demo",
            "verify",
            "--deployment-state",
            "--approve-test-traffic",
        ]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(release, "BUILD", Path(folder)),
            patch.object(cloud, "Deployment", return_value=self.target),
            patch.object(self.target, "outputs", return_value={"LambdaName": "demo"}),
            patch.object(sys, "argv", args),
            redirect_stdout(io.StringIO()),
        ):
            (Path(folder) / "registry-scan.json").write_text(
                json.dumps({"digest": "sha256:verified", "status": "COMPLETE"})
            )
            cloud.main()
            address["Address"] = "other@example.invalid"
            with self.assertRaisesRegex(SystemExit, "email"):
                cloud.main()
            fn.return_value["Code"]["ResolvedImageUri"] = "repo@sha256:other"
            with self.assertRaisesRegex(SystemExit, "image"):
                cloud.main()

    def test_stage_image_without_deploying_api(self):
        self.args.stage_image_only = True
        assets = {"DatasetBucket": BUCKET, "ImageRepository": "registry"}
        with (
            patch.object(self.target, "stack", return_value=None),
            patch.object(self.target, "apply") as apply,
            patch.object(
                self.target,
                "image_template",
                side_effect=[
                    Path("template.yaml"),
                    release.BUILD / "previous-image.yaml",
                ],
            ),
            patch.object(self.target, "outputs", return_value=assets),
            patch.object(cloud, "seed"),
            patch.object(release, "build"),
            patch.object(release, "invoke"),
            patch.object(release, "suite"),
            patch.object(release, "check"),
            patch.object(release, "run") as run,
        ):
            self.target.deploy(self.args)
        self.assertEqual(run.call_args.args[:2], ("sam", "package"))
        self.assertEqual(run.call_count, 1)
        self.assertEqual(apply.call_count, 2)

    def test_retry_omits_upload_mapping_for_verified_remote_image(self):
        self.check_order("SharedCapacity=false", "MaxConcurrent=4", reuse=True)

    def check_order(self, mode, limit, reuse=False):
        assets = {
            "DatasetBucket": BUCKET,
            "ImageRepository": "registry",
            "WebOrigin": "https://web.example",
        }
        api = {
            "ApiOrigin": "https://api.example",
            "ApiBaseUrl": "https://api.example/api/v1",
        }
        with (
            patch.object(self.target, "stack", return_value=None),
            patch.object(self.target, "apply") as apply,
            patch.object(
                self.target,
                "image_template",
                return_value=release.BUILD / "previous-image.yaml"
                if reuse
                else Path("template.yaml"),
            ),
            patch.object(self.target, "outputs", side_effect=[assets, api]),
            patch.object(cloud, "seed") as seed,
            patch.object(release, "build"),
            patch.object(release, "invoke"),
            patch.object(release, "suite"),
            patch.object(release, "check"),
            patch.object(release, "run") as run,
        ):
            self.target.deploy(self.args)
        self.assertEqual(
            [c.args[0] for c in apply.call_args_list],
            [self.target.budget, self.target.assets, self.target.assets],
        )
        self.assertEqual(apply.call_args.kwargs["ApiOrigin"], api["ApiOrigin"])
        self.assertEqual(seed.call_args.args[-1], BUCKET)
        self.assertIn("--confirm-changeset", run.call_args.args)
        self.assertEqual("--image-repositories" in run.call_args.args, not reuse)
        self.assertEqual("--image-repository" in run.call_args.args, reuse)
        if reuse:
            i = run.call_args.args.index("--image-repository")
            self.assertEqual(run.call_args.args[i + 1], "registry")
        self.assertEqual("ApiFunction=registry" in run.call_args.args, not reuse)
        self.assertIn("EnableDashboard=false", run.call_args.args)
        self.assertIn(mode, run.call_args.args)
        self.assertIn(
            f"UseExistingRole={str(self.args.existing_role).lower()}",
            run.call_args.args,
        )
        self.assertIn(limit, run.call_args.args)
        self.assertIn("WebOrigin=https://web.example", run.call_args.args)

    def test_ecr_reuse_only_when_digest_matches(self):
        registry = f"{ACCOUNT}.dkr.ecr.{REGION}.amazonaws.com/test"
        ecr = self.session.client("ecr")
        digest = "sha256:" + "a" * 64
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(release, "SAM_DIR", Path(temp)),
            patch.object(release, "BUILD", Path(temp)),
            patch.object(release, "run") as run,
        ):
            image = {"ImageUri": "apifunction:py312-amd64"}
            path = Path(temp) / "template.yaml"
            path.write_text(
                yaml.safe_dump({"Resources": {"ApiFunction": {"Properties": image}}})
            )
            run.return_value.stdout = digest + "\n"
            with self.assertRaises(SystemExit):
                self.target.image_template("unexpected-registry")
            ecr.batch_get_image.return_value = {
                "failures": [{"failureCode": "ImageNotFound"}]
            }
            self.assertEqual(self.target.image_template(registry), path)
            remote = {
                "imageManifest": json.dumps({"config": {"digest": "other"}}),
                "imageId": {"imageDigest": digest},
            }
            ecr.batch_get_image.return_value = {"images": [remote]}
            reused = self.target.image_template(registry)
            self.assertIn(
                registry + ":apifunction-aaaaaaaaaaaa-py312-amd64", reused.read_text()
            )
            self.assertNotIn(registry, path.read_text())
            remote["imageId"]["imageDigest"] = "different"
            with self.assertRaises(SystemExit):
                self.target.image_template(registry)

    def test_teardown_order_and_ownership(self):
        self.regional.list_stack_resources.return_value = {
            "StackResourceSummaries": [
                {
                    "LogicalResourceId": "Assets",
                    "PhysicalResourceId": BUCKET,
                    "ResourceStatus": "CREATE_COMPLETE",
                }
            ]
        }
        with (
            patch.object(
                self.target, "stack", side_effect=lambda name: {"StackId": name}
            ),
            patch.object(cloud, "inventory", return_value=[]),
            patch.object(cloud, "purge") as purge,
        ):
            self.target.delete()
        self.assertEqual(purge.call_args.args[1:], (ACCOUNT, BUCKET, []))
        self.assertEqual(
            self.regional.delete_stack.call_args_list,
            [call(StackName=self.target.api), call(StackName=self.target.assets)],
        )
        self.billing.delete_stack.assert_called_once_with(StackName=self.target.budget)


class Hosting(unittest.TestCase):
    def test_signed_url_constraints(self):
        service = Mock()
        service.create_deployment.return_value = {
            "jobId": "one",
            "zipUploadUrl": "https://unexpected.invalid/zip",
        }
        with self.assertRaises(SystemExit):
            cloud.upload(service, "app", "main", b"test")
        service.start_deployment.assert_not_called()

    def test_retry_only_identical_uploads(self):
        service = Mock()
        url = "https://hosting.s3.amazonaws.com/test?signature=private"
        service.create_deployment.return_value = {"jobId": "one", "zipUploadUrl": url}
        service.get_job.return_value = {"job": {"summary": {"status": "SUCCEED"}}}
        with (
            patch.object(cloud.requests, "Session") as session,
            patch.object(cloud.time, "sleep"),
        ):
            client = session.return_value.__enter__.return_value
            client.put.side_effect = [
                cloud.requests.Timeout(url),
                Mock(status_code=503),
                Mock(status_code=200),
            ]
            cloud.upload(service, "app", "main", b"package")
            self.assertEqual(
                client.put.call_args_list,
                [call(url, data=b"package", allow_redirects=False, timeout=(20, 120))]
                * 3,
            )
        service.create_deployment.assert_called_once()
        service.start_deployment.assert_called_once()

    def test_failure_is_bounded_and_does_not_disclose_upload_url(self):
        for failure, count in [
            (cloud.requests.Timeout("private"), 3),
            (cloud.requests.exceptions.SSLError("private"), 1),
            (Mock(status_code=403), 1),
        ]:
            service = Mock()
            service.create_deployment.return_value = {
                "jobId": "one",
                "zipUploadUrl": "https://hosting.s3.amazonaws.com/test?signature=private",
            }
            with (
                patch.object(cloud.requests, "Session") as session,
                patch.object(cloud.time, "sleep"),
            ):
                client = session.return_value.__enter__.return_value
                client.put.side_effect = [failure] * count
                with self.assertRaises(SystemExit) as error:
                    cloud.upload(service, "app", "main", b"package")
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(client.put.call_count, count)
                service.start_deployment.assert_not_called()

    def test_upload_and_wait(self):
        service = Mock()
        service.create_deployment.return_value = {
            "jobId": "one",
            "zipUploadUrl": "https://hosting.s3.amazonaws.com/test",
        }
        service.get_job.return_value = {"job": {"summary": {"status": "SUCCEED"}}}
        with patch.object(cloud.requests, "Session") as session:
            client = session.return_value.__enter__.return_value
            client.put.return_value.status_code = 200
            cloud.upload(service, "app", "main", b"test")
            self.assertFalse(client.put.call_args.kwargs["allow_redirects"])
        service.start_deployment.assert_called_once_with(
            appId="app", branchName="main", jobId="one"
        )
