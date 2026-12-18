"""Offline assertions for IAM, routing, throttling, observability and billing."""

import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pricing
import release
import yaml


class CfnLoader(yaml.SafeLoader):
    pass


def expression(loader, tag, node):
    value = (
        loader.construct_sequence(node)
        if isinstance(node, yaml.SequenceNode)
        else loader.construct_scalar(node)
    )
    return {tag: value}


CfnLoader.add_multi_constructor("!", expression)


def template(name):
    return yaml.load(
        (release.HERE / name).read_text(encoding="utf-8"), Loader=CfnLoader
    )


API = template("template.yaml")
BOOT = template("bootstrap.yaml")
COST = template("budget.yaml")


def props(name, stack=API):
    return stack["Resources"][name]["Properties"]


class Contracts(unittest.TestCase):
    def test_public_price_list_rejects_wrong_service_and_changed_prices(self):
        rates = json.loads(pricing.SNAPSHOT.read_text(encoding="utf-8"))["rates"]
        price = rates["records"]
        term = {
            "priceDimensions": {
                "storage": {
                    "pricePerUnit": {"USD": price["usd"]},
                    "unit": price["unit"],
                    "beginRange": "25",
                }
            }
        }
        sku = price["sku"]
        offer = {
            "offerCode": "AmazonDynamoDB",
            "version": "sample",
            "publicationDate": price["published"],
            "products": {sku: {"attributes": {"usagetype": price["usage"]}}},
            "terms": {"OnDemand": {sku: {"term": term}}},
        }
        with (
            tempfile.TemporaryDirectory() as work,
            patch.object(pricing, "PLAN", {"records": pricing.PLAN["records"]}),
        ):
            source = Path(work) / "AmazonDynamoDB.json"
            source.write_text(json.dumps(offer))
            actual = pricing.snapshot(Path(work))["rates"]["records"]
            self.assertEqual(actual["usd"], price["usd"])
            self.assertEqual(actual["beginRange"], 25)
            self.assertTrue(actual["url"].endswith("/sample/ap-south-1/index.json"))
            term["priceDimensions"]["storage"]["pricePerUnit"]["USD"] = "0"
            source.write_text(json.dumps(offer))
            with self.assertRaises(ValueError):
                pricing.snapshot(Path(work))
            offer["offerCode"] = "unexpected"
            source.write_text(json.dumps(offer))
            with self.assertRaises(ValueError):
                pricing.snapshot(Path(work))

    def test_runtime_budget(self):
        fn = props("ApiFunction")
        event = fn["Events"]["Api"]["Properties"]
        self.assertEqual(fn["PackageType"], "Image")
        self.assertEqual(fn["Architectures"], ["x86_64"])
        self.assertEqual(fn["MemorySize"], 2048)
        self.assertEqual(API["Parameters"]["SharedCapacity"]["Default"], "false")
        self.assertEqual(
            fn["ReservedConcurrentExecutions"],
            {"If": ["SharedPool", {"Ref": "AWS::NoValue"}, {"Ref": "MaxConcurrent"}]},
        )
        self.assertEqual(API["Parameters"]["MaxConcurrent"]["Default"], 4)
        self.assertLess(fn["Timeout"] * 1000, event["TimeoutInMillis"])
        self.assertEqual(event["Path"], "/api/v1/{proxy+}")
        self.assertEqual(event["PayloadFormatVersion"], "2.0")
        variables = fn["Environment"]["Variables"]
        self.assertEqual(variables["HELIOS_MODE"], "aws")
        self.assertEqual(variables["HELIOS_DATA_SHA256"], {"Ref": "DatasetSha256"})
        self.assertFalse(any("SECRET" in key or "PASSWORD" in key for key in variables))

    def test_minimal_role(self):
        role = props("CalculationRole")
        condition, created, existing = props("ApiFunction")["Role"]["If"]
        self.assertEqual(condition, "CreateRole")
        self.assertEqual(created, {"GetAtt": "CalculationRole.Arn"})
        self.assertTrue(
            existing["Sub"].endswith(":role/helios-${Environment}-calculator")
        )
        self.assertEqual(API["Resources"]["CalculationRole"]["Condition"], condition)
        self.assertNotIn("ManagedPolicyArns", role)
        self.assertEqual(len(role["Policies"]), 1)
        statements = role["Policies"][0]["PolicyDocument"]["Statement"]
        self.assertEqual(len(statements), 3)
        s3, table, logs = statements
        for item in statements:
            self.assertNotIn("*", json.dumps([item["Resource"], item["Action"]]))
        self.assertEqual(
            s3["Condition"]["StringEquals"]["s3:ResourceAccount"],
            {"Ref": "AWS::AccountId"},
        )
        self.assertCountEqual(
            table["Condition"]["ForAllValues:StringLike"]["dynamodb:LeadingKeys"],
            ["SCENARIO#*", "SHARE#*"],
        )
        self.assertEqual(table["Condition"]["Null"]["dynamodb:LeadingKeys"], "false")
        self.assertEqual(s3["Action"], "s3:GetObject")
        self.assertTrue(
            s3["Resource"]["Sub"].endswith(
                "/"
                + props("ApiFunction")["Environment"]["Variables"]["HELIOS_DATA_KEY"][
                    "Sub"
                ]
            )
        )
        self.assertEqual(table["Resource"], {"GetAtt": "Snapshots.Arn"})
        self.assertCountEqual(
            table["Action"],
            [
                "dynamodb:GetItem",
                "dynamodb:PutItem",
                "dynamodb:DeleteItem",
                "dynamodb:ConditionCheckItem",
            ],
        )
        self.assertEqual(logs["Resource"], {"GetAtt": "CalculationLogs.Arn"})
        self.assertCountEqual(
            logs["Action"], ["logs:CreateLogStream", "logs:PutLogEvents"]
        )

    def test_private_versioned_data(self):
        bucket = props("Assets", BOOT)
        self.assertTrue(all(bucket["PublicAccessBlockConfiguration"].values()))
        self.assertEqual(len(bucket["PublicAccessBlockConfiguration"]), 4)
        self.assertEqual(bucket["VersioningConfiguration"]["Status"], "Enabled")
        rules = bucket["BucketEncryption"]["ServerSideEncryptionConfiguration"]
        self.assertEqual(
            rules[0]["ServerSideEncryptionByDefault"]["SSEAlgorithm"], "AES256"
        )
        tls = props("AssetsTls", BOOT)["PolicyDocument"]["Statement"][0]
        self.assertEqual(tls["Effect"], "Deny")
        self.assertEqual(tls["Condition"]["Bool"]["aws:SecureTransport"], "false")
        self.assertNotIn("CorsConfiguration", bucket)
        ecr = props("RuntimeImages", BOOT)
        self.assertTrue(ecr["ImageScanningConfiguration"]["ScanOnPush"])
        self.assertEqual(ecr["ImageTagMutability"], "IMMUTABLE")
        permission = ecr["RepositoryPolicyText"]["Statement"][0]
        self.assertEqual(permission["Principal"], {"Service": "lambda.amazonaws.com"})
        self.assertTrue(
            permission["Condition"]["ArnEquals"]["aws:SourceArn"]["Sub"].endswith(
                "function:" + props("ApiFunction")["FunctionName"]["Sub"]
            )
        )

    def test_table_contract(self):
        table = props("Snapshots")
        self.assertEqual(
            table["KeySchema"], [{"AttributeName": "pk", "KeyType": "HASH"}]
        )
        self.assertEqual(
            table["TimeToLiveSpecification"],
            {"AttributeName": "expiresAt", "Enabled": True},
        )
        self.assertEqual(table["BillingMode"], "PAY_PER_REQUEST")
        self.assertLessEqual(table["OnDemandThroughput"]["MaxWriteRequestUnits"], 1024)

    def test_origins_and_redaction(self):
        api = props("HttpApi")
        cors = api["CorsConfiguration"]
        self.assertEqual(cors["AllowOrigins"], [{"Ref": "WebOrigin"}])
        self.assertEqual(
            cors["AllowOrigins"][0],
            props("ApiFunction")["Environment"]["Variables"]["HELIOS_ORIGINS"],
        )
        self.assertIn("X-Calculation-ID", cors["ExposeHeaders"])
        self.assertCountEqual(cors["AllowHeaders"], ["Authorization", "Content-Type"])
        self.assertLessEqual(api["DefaultRouteSettings"]["ThrottlingRateLimit"], 5)
        access = json.loads(api["AccessLogSettings"]["Format"])
        self.assertCountEqual(
            access.values(),
            [
                "$context.requestId",
                "$context.integration.requestId",
                "$context.status",
                "$context.responseLatency",
                "$context.responseLength",
            ],
        )
        for group in ["GatewayLogs", "CalculationLogs"]:
            self.assertEqual(props(group)["RetentionInDays"], 7)

    def test_spa_app_links_and_csp(self):
        hosting = props("Hosting", BOOT)
        self.assertCountEqual(
            [rule["Source"] for rule in hosting["CustomRules"]],
            ["/explore", "/route", "/twin", "/lens", "/thermal", "/saved", "/share"],
        )
        for rule in hosting["CustomRules"]:
            self.assertEqual(rule["Target"], "/index.html")
            self.assertEqual(rule["Status"], "200")
        headers = yaml.safe_load(hosting["CustomHeaders"]["Sub"])["customHeaders"]
        main = {x["key"]: x["value"] for x in headers[0]["headers"]}
        self.assertIn(
            "connect-src 'self' " + "$" + "{ApiOrigin} blob:",
            main["Content-Security-Policy"],
        )
        self.assertIn("frame-ancestors 'none'", main["Content-Security-Policy"])
        self.assertEqual(main["Referrer-Policy"], "no-referrer")
        self.assertEqual(headers[1]["pattern"], "/.well-known/assetlinks.json")
        self.assertEqual(headers[1]["headers"][0]["value"], "application/json")
        self.assertEqual(headers[2]["pattern"], "/assets/*.mjs")
        self.assertEqual(headers[2]["headers"][0]["value"], "text/javascript")
        self.assertEqual(headers[3]["pattern"], "/sw.js")
        self.assertEqual(
            {x["key"]: x["value"] for x in headers[3]["headers"]},
            {"Content-Type": "application/javascript", "Cache-Control": "no-cache"},
        )
        self.assertEqual(headers[4]["pattern"], "/manifest.webmanifest")
        self.assertEqual(headers[4]["headers"][0]["value"], "application/manifest+json")
        spec = yaml.safe_load(hosting["BuildSpec"])
        self.assertEqual(spec["frontend"]["artifacts"]["baseDirectory"], "web/dist")
        self.assertFalse(props("MainBranch", BOOT)["EnableAutoBuild"])

    def test_cost_controls(self):
        self.assertTrue(COST["Parameters"]["Email"]["NoEcho"])
        notifications = props("Spending", COST)["NotificationsWithSubscribers"]
        self.assertEqual(
            [x["Notification"]["Threshold"] for x in notifications], [50, 80, 100]
        )
        self.assertEqual(API["Parameters"]["EnableDashboard"]["Default"], "false")
        body = props("Overview")["DashboardBody"]["Sub"].replace(
            "$" + "{MaxConcurrent}", "4"
        )
        self.assertEqual(len(json.loads(body)["widgets"]), 4)
        for name in ["ErrorAlarm", "ThrottleAlarm"]:
            self.assertEqual(props(name)["Period"], 300)
            self.assertEqual(props(name)["TreatMissingData"], "notBreaching")
        rates = json.loads(pricing.SNAPSHOT.read_text(encoding="utf-8"))["rates"]
        self.assertCountEqual(rates, pricing.PLAN)
        for key, price in rates.items():
            self.assertEqual(price["sku"], pricing.PLAN[key][1])
            self.assertTrue(price["url"].startswith(pricing.SOURCE + "/"))
            self.assertGreater(Decimal(price["usd"]), 0)
        scenario = pricing.estimate(rates)
        self.assertEqual(scenario["dashboard"], 0)
        self.assertEqual(
            scenario["compute"], Decimal(20000) * Decimal(rates["compute"]["usd"])
        )
