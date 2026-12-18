"""Reproduce the illustrative 30-day Mumbai bill from public AWS price lists."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import requests

SOURCE = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws"
SNAPSHOT = Path(__file__).resolve().parents[1] / "docs/evidence/aws/prices.json"
# Service, first paid SKU, price dimension's start, assumed monthly billable quantity.
PLAN = {
    "api": ("AmazonApiGateway", "S2BWD3VP3K4M5Q9P", 0, "20000"),
    "apiEgress": ("AWSDataTransfer", "UKQ34C8EAAJUUK8Q", 0, "2"),
    "compute": ("AWSLambda", "PHDF9YNAFR3HDSR8", 0, "20000"),  # 20k x 2 GB x 0.5 s
    "invocations": ("AWSLambda", "VPGUBFQ4KNZKMKGJ", 0, "20000"),
    "writes": ("AmazonDynamoDB", "A5DP2X4YSZ84WEJA", 0, "150000"),
    "reads": ("AmazonDynamoDB", "HQZY4ZFUTRDPV7ZE", 0, "50000"),
    "records": ("AmazonDynamoDB", "8Q6HK3ASV67MN388", 25, "0.1"),
    "data": ("AmazonS3", "USGUTP2JY23N9GH2", 0, "0.1"),
    "seedAndList": ("AmazonS3", "UJ844B8DVMQUFJQP", 0, "100"),
    "objectReads": ("AmazonS3", "SF3QQQMZGA3PPF33", 0, "1000"),
    "registry": ("AmazonECR", "WRGBK4S2T45GRPMB", 0, "1"),
    "webEgress": ("AWSAmplify", "MPAB7MJJJR444DXH", 0, "5"),
    "webStorage": ("AWSAmplify", "HJDQXC3VHQPK5RFS", 0, "0.1"),
    "webBuild": ("AWSAmplify", "7EUDA8H6PUVBCZYN", 0, "0"),  # local ZIP upload
    "logs": ("AmazonCloudWatch", "JBQP6QEETS2BK5DQ", 0, "0.05"),
    "retention": ("AmazonCloudWatch", "M9PG5USRE2QBB6FU", 0, "0.012"),
    "alarms": ("AmazonCloudWatch", "MBFPHE42AKJWSCZH", 0, "2"),
    "dashboard": ("AmazonCloudWatch-global", "5P8PBB6MXV325TDC", 0, "0"),
}


def snapshot(cache: Path | None) -> dict:
    lists = {}
    prices = {}
    for name, (service, sku, start, _) in PLAN.items():
        code = service.removesuffix("-global")
        path = "index.json" if service.endswith("-global") else "ap-south-1/index.json"
        if service not in lists:
            if cache:
                data = json.loads(
                    (cache / f"{service}.json").read_text(encoding="utf-8")
                )
            else:
                response = requests.get(
                    f"{SOURCE}/{code}/current/{path}", timeout=(5, 60)
                )
                response.raise_for_status()
                data = response.json()
            if data["offerCode"] != code:
                raise ValueError("Unexpected AWS offer file.")
            lists[service] = data
        data = lists[service]
        dims = [
            x
            for term in data["terms"]["OnDemand"][sku].values()
            for x in term["priceDimensions"].values()
            if x["beginRange"] == str(start)
        ]
        if len(dims) != 1 or Decimal(dims[0]["pricePerUnit"]["USD"]) <= 0:
            raise ValueError(f"Check rate tiers for {sku} before estimating.")
        prices[name] = {
            "sku": sku,
            "usage": data["products"][sku]["attributes"]["usagetype"],
            "url": f"{SOURCE}/{code}/{data['version']}/{path}",
            "published": data["publicationDate"],
            "beginRange": start,
            "unit": dims[0]["unit"],
            "usd": dims[0]["pricePerUnit"]["USD"],
        }
    return {"retrieved": datetime.now(UTC).date().isoformat(), "rates": prices}


def estimate(rates: dict) -> dict[str, Decimal]:
    return {
        name: Decimal(quantity) * Decimal(rates[name]["usd"])
        for name, (_, _, _, quantity) in PLAN.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh", action="store_true", help="Fetch public USD rates, update evidence"
    )
    parser.add_argument(
        "--cache", type=Path, help="Directory of downloaded price lists for --refresh"
    )
    args = parser.parse_args()
    if args.refresh:
        data = snapshot(args.cache)
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    rates = data["rates"]
    monthly = estimate(rates)
    for name, cost in monthly.items():
        print(f"{name:14} {PLAN[name][-1]:>9} x {rates[name]['usd']} = {cost:.6f} USD")
    print(f"Mumbai illustrative month before credits, {sum(monthly.values()):.6f} USD")
    load = Decimal(4 * 2 * 86400 * 30) * Decimal(rates["compute"]["usd"])
    print(
        f"Four 2 GB invocations continually busy for 30 days, compute alone {load:.2f} USD"
    )
