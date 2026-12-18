# Cost model and shutdown plan

The [Mumbai demonstration workload](../infrastructure/pricing.py) costs about **USD 1.81 per 30 days** at published rates before credits. No HELIOS AWS bill has been observed. The approved deployment provisioned billing alerts and the assets stack. Registry and object storage can accrue charges even while the API is offline. The monthly estimate assumes normal traffic in `ap-south-1` and omits tax, support plans, exchange fees and any unrelated account resources. An abuse spike or a large audience can cost much more.

## Reproduce the estimate

The [stored rate sheet](evidence/aws/prices.json) records AWS offer URLs, publication dates, SKU, usage type, unit and price tier. Rates were refreshed on 18 December 2026 through the [AWS Price List Bulk API](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/using-the-aws-price-list-bulk-api-fetching-price-list-files-manually.html). These are first paid on-demand tiers. The calculation assumes any shared free allowances have been consumed, including DynamoDB's first 25 GB-months, dashboard allowances and internet transfer allowances.

After the [tooling setup](AWS_SETUP.md), run `python infrastructure/pricing.py` for the offline calculation. Before provisioning, run `python infrastructure/pricing.py --refresh` to fetch the current public rate cards without account credentials. This replaces the local rate sheet. Review differences, service availability and the [AWS Pricing Calculator](https://calculator.aws/) for the target account and region. The script checks selected SKUs and fails on an unexpected tier or missing paid rate. A region change requires a matching rate sheet and SKU selection.

## Workload assumptions

Assume 1,000 visitors each producing 20 small HTTP calls, including preflight traffic. To allow for extra calculations, count all 20,000 as Lambda invocations. Average billed duration is assumed to be 0.5 s including starts, with 2 GB configured. No production latency measurements exist. The assumed response averages 100 kB compressed. The [API pricing model](https://aws.amazon.com/api-gateway/pricing/) charges HTTP requests in 512 KB increments. HELIOS rejects input above 64 KiB at its application boundary. Assume 1,000 saves at 150 write units and 50 read units per workflow, allowing for [record size and transactional operations](https://aws.amazon.com/dynamodb/pricing/on-demand/). The two CloudWatch log groups together generate about 2.5 kB per call. Seven days of retained logs use about 0.012 GB-month.

| Item | Usage multiplied by USD rate | USD / month |
| --- | --- | ---: |
| [API Gateway HTTP API](https://aws.amazon.com/api-gateway/pricing/) | 20,000 × 1.05 per million | 0.021000 |
| Internet delivery by API | 2 GB × 0.1093 | 0.218600 |
| [Lambda compute](https://aws.amazon.com/lambda/pricing/) | 20,000 × 2 GB × 0.5 s × 0.0000166667 | 0.333334 |
| Lambda requests | 20,000 × 0.20 per million | 0.004000 |
| [DynamoDB on demand](https://aws.amazon.com/dynamodb/pricing/on-demand/) | 150,000 WRU × 0.71 and 50,000 RRU × 0.1425 per million | 0.113625 |
| DynamoDB standard table | 0.1 GB-month × 0.285 | 0.028500 |
| [S3 Standard](https://aws.amazon.com/s3/pricing/) | 0.1 GB-month × 0.025, 100 PUT or LIST × 0.005 per thousand, 1,000 GET × 0.004 per ten thousand | 0.003400 |
| [Private ECR](https://aws.amazon.com/ecr/pricing/) | 1 GB-month × 0.10 for retained layers | 0.100000 |
| [Amplify static hosting](https://aws.amazon.com/amplify/pricing/) | 5 GB delivery × 0.15, 0.1 GB storage × 0.023, 0 remote build minutes × 0.01 | 0.752300 |
| [CloudWatch Logs](https://aws.amazon.com/cloudwatch/pricing/) | 0.05 GB × 0.67 ingested, 0.012 GB-month × 0.03 stored | 0.033860 |
| Two standard alarms | 2 × 0.10 | 0.200000 |
| Optional CloudWatch dashboard | Disabled by default. Add up to 3.00 for one full month | 0.000000 |
| [Budget notifications](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/) | Direct email alerts, no automated budget actions or scheduled reports | 0.000000 |
| **Total** | Calculated before rounding | **1.808619** |

No custom domain, NAT gateway, hosted database server, API cache, provisioned concurrency, photo upload storage, backups, WAF or paid dashboard sharing is assumed. The packaged web archive is built locally. Standard ECR scanning is requested. Check registry settings because account-level enhanced scanning can incur [Inspector charges](https://aws.amazon.com/inspector/pricing/). Existing CloudTrail, Config or security tools can also add account-specific costs. Each additional GB-month in ECR adds USD 0.10. Each additional GB sent by Amplify adds USD 0.15. Reprice after measuring actual compressed transfer and CloudWatch `Duration` under load.

The [local SAM invocation](evidence/aws/sam-local-runtime.txt) exercised one route. The [isolated image suite](evidence/aws/image-suite.json) included cache hits, 24-hour simulations and rejected requests. Neither run estimates the production traffic mix. At the same request volume and rates, increasing the assumed mean billed duration from 0.5 s to 1.5 s would add USD 0.67 per month. Keep the duration assumption separate from measured cloud usage.

## Keep the exposure bounded

The [budget template](../infrastructure/budget.yaml) deploys first in `us-east-1` with one approved email recipient. Its default USD 10 monthly limit covers account costs including other projects. Credits and refunds are excluded. Notifications trigger when actual spend exceeds 50%, 80% and 100%. The recipient must monitor delivery. [Billing data and notifications can lag](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html). **No automatic cutoff is configured.**

Shared capacity has no dedicated per-function cap. At ten continuously busy 2 GB executions, the same 30-day stress case would reach about USD 864 in compute charges alone. An increased account quota could raise that exposure further. The monthly alert cannot enforce a spending ceiling.

At the default concurrency of four, four 2 GB calculations busy continuously for 30 days would cost about **USD 345.60 for compute alone**. This omits API calls, requests, storage, transfer and logs. Gateway throttling at 5 requests per second with a burst of 12 is a [best-effort control](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html). It cannot guarantee a monthly cap or limit static hosting traffic. A public endpoint remains callable outside a browser. CORS only controls browser access to responses.

1. At the first alert, check Billing and Cost Management by service and region, Lambda calls, concurrency and duration, API traffic and transfer, and Amplify delivery. Compare the trend with expected visitor counts.
2. For unexpected traffic, immediately apply the [pause procedure](DEPLOYMENT.md#pause-and-recover). Check the API and hosting separately. Lambda concurrency zero prevents execution while other resources can continue billing.
3. When the demo ends, use the [teardown procedure](DEPLOYMENT.md#remove-the-demo). Verify deletion of both regional stacks, all object versions, the image repository and the global budget. Review the next billing update for late charges. Retain only sanitized evidence and authorized configuration.
