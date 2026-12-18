# Deploy, verify and remove a HELIOS demo

**Operator runbook.** Follow the [local setup](AWS_SETUP.md), read the [cost model](COSTS.md) and obtain explicit authorization for the target account, billing alert recipient, public API and site. These commands make real external changes. The account guard checks identity and stack tags. It cannot grant authorization or prevent all charges.

The approved Mumbai deployment succeeded after a stage-tagging rollback and an image upload retry. See [live verification](TESTING.md#live-aws-verification). The budget, assets and API stacks are active. The separately managed runtime role and deployment identity require their own cleanup during authorized teardown.

The latest [local verification](AWS_SETUP.md#verified-locally-on-18-december-2026) covered both SAM BuildKit and the portable OCI archive. Deployment builds a new image with SAM BuildKit and reruns local checks. Record the resulting image digest and reviewed revision alongside deployment evidence. Do not use the packaged example ZIP or the guest's local UUID for the public release.

## Prepare an approved account

Use an isolated AWS demo account and a temporary federated session. Use the AWS CLI v2 and the activated SAM tools from [AWS setup](AWS_SETUP.md). Keep long-lived secrets, owner keys, share fragments, signed URLs and signing material out of the repository, shell history and screenshots. Do not use a root user. Do not enable request-body tracing, verbose network logs or shell command tracing for these procedures.

1. Confirm the account and region, approved monthly limit and billing email out of band. Pass the expected account ID independently of the current identity. Review the [regional and quota checks](AWS_SETUP.md#region-and-deployment-layout). Four reserved Lambda executions require at least 104 available unreserved executions for a new function under the [100-unit reserve rule](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html). If the dedicated demo account has a regional quota of ten or fewer and no reservations, the shared option below is available. Otherwise resolve the quota with the account administrator before retrying.
2. Review the [budget](../infrastructure/budget.yaml), [bootstrap](../infrastructure/bootstrap.yaml) and [SAM API](../infrastructure/template.yaml). The first two are applied directly by CloudFormation. SAM prompts for the API change set **after** the budget, storage, registry, Amplify app and application artifacts can already exist. Declining the change set leaves those resources in place.
3. Select a deployment role with CloudFormation stack and change-set permissions for the three HELIOS stacks, permission to create and pass the generated Lambda role to `lambda.amazonaws.com`, management access to the named Lambda function, HTTP API, log groups and alarms, and management of the stack-owned DynamoDB table, S3 bucket, ECR repository and Amplify app. Scope the budget permissions to its unique name. ECR upload needs registry authorization and repository-scoped upload permissions. The verifier needs stack outputs, S3 block and object metadata, and read access to this Lambda log group. Teardown needs version listing and deletion as well as deletion of the stack resources. The [execution role](AWS_SETUP.md#runtime-configuration-and-permissions) has none of these deployment privileges.
4. Confirm [API Gateway log delivery](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging.html) is permitted, inspect the ECR registry's existing scan settings, and run `python infrastructure/pricing.py --refresh`. Check that the current account supports the intended permissions, budget and service quotas. A template lint pass cannot validate these account-level constraints.

The following PowerShell commands run from the repository root. Supply `AWS_PROFILE`, `HELIOS_DEPLOY_ACCOUNT` and `HELIOS_ALERT_EMAIL` through your approved session. The email is a private operator input and is passed only to the NoEcho budget parameter. The demo environment name must be 2–14 lowercase letters, digits or hyphens, starting with a letter. Keep the same name for upgrades, reversions and teardown.

```powershell
$region = 'ap-south-1'
$environment = 'demo'
$account = $env:HELIOS_DEPLOY_ACCOUNT
if ($account -notmatch '^[0-9]{12}$') { throw 'Set the approved AWS account ID first.' }
$active = aws sts get-caller-identity --query Account --output text --region $region
if ($LASTEXITCODE -ne 0 -or $active -ne $account) { throw 'Unexpected AWS account.' }
$target = @('--account', $account, '--environment', $environment, '--region', $region)
$stack = "helios-$environment"
```

### Small-account deployment

The operator rejects root credentials. A separate administrator can pre-create the Lambda execution role named `helios-demo-calculator` with the template's Lambda trust, dataset, scenario and log permissions. In that case the deployer needs permission to pass this role to Lambda. It does not need IAM user or role administration. Limit the runtime permissions to the dataset key, demo bucket and table, and calculation log group. The role is managed outside the API stack. Remove it separately after teardown.

For a small dedicated demo account with that role, run the following command instead of the default deploy command. Use the same options for updates.

```powershell
python infrastructure/cloud.py @target deploy --approve-charges --budget 10 --shared-capacity --existing-role
```

This omits Lambda reserved concurrency. The deployment checks that all regional capacity is unreserved and the current quota is between one and ten. The public gateway retains its rate and burst limits. Other functions can contend for capacity, and a subsequent AWS quota increase can raise the maximum concurrent workload. Monitor quotas and the billing alert. The optional reserved-cap dashboard is unavailable in this mode. The hosting upload needs Amplify deployment and job permissions on the resulting application and main branch. Grant those after reviewing the bootstrap outputs.

### Inspect a private image before publishing

To review the registry scan first, append `--stage-image-only` to your deployment command. This provisions or updates the budget and supporting assets, then checks the ECR digest. It stops before applying the API stack. Run the following command after scanning finishes.

```powershell
python infrastructure/cloud.py @target verify --approve-test-traffic --image-scan-only
```

Compare the reported digest for the newest image to the staged image. Review the findings in `infrastructure/build/registry-scan.json`. On an unchanged build, repeating the deployment without the staging option reuses the verified immutable tag. A changed build requires a fresh review. After deployment, review function and hosting access, and remove temporary deployment permissions when operational access is no longer needed.

## Provision the API and its dependencies

```powershell
python infrastructure/cloud.py @target deploy --approve-charges --budget 10 --concurrency 4
if ($LASTEXITCODE -ne 0) { throw 'Review CloudFormation events before continuing.' }
```

The [operator script](../infrastructure/cloud.py) runs lint, tests, the local image build, SAM invocation and isolated suite before creating resources. It creates or updates the account budget in `us-east-1`, then provisions the regional bootstrap stack. It verifies the local manifest and seeds a single [conditional S3 PUT](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) with a SHA-256 checksum. A repeated seed accepts the existing object only if its SSE-S3 setting and checksum match. Use a new dataset version for any change. Never overwrite a previously published version.

SAM packages the image for the private ECR repository, using the dedicated bucket's `packaging/` prefix if a template upload is needed. Review the [SAM change set](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html) for deletes, replacements and IAM changes. Cancel unexpected changes. After deployment the bootstrap stack is updated with the API origin so Amplify can enforce the correct CSP. The optional `--dashboard` flag adds the CloudWatch dashboard and can add cost.

On a retry, the script checks the existing [immutable tag](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html) with [ECR BatchGetImage](https://docs.aws.amazon.com/AmazonECR/latest/APIReference/API_BatchGetImage.html). It reuses only a matching manifest or Docker configuration digest. A differing digest aborts the deployment. Keep the previous reviewed release available for rollback. The repository prunes untagged images after seven days. Review tagged images and their storage charges before a longer-running deployment.

Before sharing a URL, inspect [ECR scan results](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-scanning.html), verify the budget's approved recipient and confirm the API stack is healthy. On a clean machine, rebuild and invoke the exact revision locally first so cloud verification has its comparison report.

```powershell
function Get-HeliosOutput([string]$Name, [string]$Key) {
    $value = aws cloudformation describe-stacks --region $region --stack-name $Name --query "Stacks[0].Outputs[?OutputKey=='$Key'].OutputValue | [0]" --output text
    if ($LASTEXITCODE -ne 0 -or -not $value -or $value -eq 'None') { throw "Missing output $Key" }
    return $value
}
$apiOrigin = Get-HeliosOutput $stack 'ApiOrigin'
$webOrigin = Get-HeliosOutput "$stack-assets" 'WebOrigin'
$functionName = Get-HeliosOutput $stack 'LambdaName'
$logs = Get-HeliosOutput $stack 'CalculationLogGroup'
python infrastructure/cloud.py @target verify --approve-test-traffic
if ($LASTEXITCODE -ne 0) { throw 'API verification failed.' }
```

The API stack also outputs `ApiBaseUrl`, `TableName`, `DatasetKey`, `AccessLogGroup`, `GatewayErrorAlarm` and `ComputeThrottleAlarm`. The bootstrap stack outputs `DatasetBucket`, `ImageRepository`, `HostingAppId` and `HostingBranch`. Keep these resource identifiers in the operating account.

[Verification](../infrastructure/smoke.py) checks the bucket's public access block and object checksum, approved and unapproved CORS preflights, controlled rejection of an invalid route then recovery on the public walk, `source=aws`, trace header equality, the same dataset, model and golden routes, and the cold-wave totals. It creates a temporary demonstration snapshot with the Winterverse study, rejects an unauthenticated owner read, verifies the stored result and read-only transfer, revokes the share, deletes the save and confirms it is unavailable. A `finally` block attempts deletion on failure. If a cancellation prevents cleanup, the share expires within five minutes and the snapshot within seven days. A failed request can still incur cost.

## Publish the web build and authorize App Links

[Manual Amplify deployment](https://docs.aws.amazon.com/amplify/latest/userguide/manual-deploys.html) builds and uploads a static ZIP from a local checkout. There is no repository connection or automatic publication. `VITE_API_BASE_URL` is the API origin plus `/api/v1`, and `VITE_WEB_URL` is the HTTPS web origin without a trailing slash. The build validates both before upload. The transient signed upload URL remains in process memory. The web origin is public after publication.

Build Android with `HELIOS_API_ORIGIN=$apiOrigin`, `HELIOS_DEBUG_ORIGIN=$apiOrigin` for an explicitly configured cloud debug build and `HELIOS_WEB_ORIGIN=$webOrigin`. These are **origins**, without the API path. The installed package and [Android manifest](../android/app/src/main/AndroidManifest.xml) must match the domain and exact `/share` path. See [Android setup](ANDROID.md) for local release and signing steps.

Use the actual installed signer. For Play App Signing, use the **app signing** certificate from Play Console. For privately signed distribution, inspect the signed APK with `apksigner verify --print-certs` or a locally exported public certificate with `keytool -printcert -file <public-certificate>`. Supply the colon-separated SHA-256 digest. Never publish a placeholder or a development signer on a production domain. Repeat `--fingerprint` once for each explicitly authorized certificate during rotation.

```powershell
$signer = $env:HELIOS_CERT_SHA256
if (-not $signer) { throw 'Set the approved app signing certificate fingerprint.' }
python infrastructure/cloud.py @target publish --approve-publication --fingerprint $signer
if ($LASTEXITCODE -ne 0) { throw 'Hosting deployment failed.' }
python infrastructure/cloud.py @target verify --approve-test-traffic --hosting --fingerprint $signer
```

For a deliberately unsigned **browser-only** demo, omit `--fingerprint $signer` in both commands. The ZIP then has no `assetlinks.json`. Native users can enter the share code manually. Never republish a verified domain without its approved fingerprints.

Exact rewrites serve `/explore`, `/route`, `/twin`, `/lens`, `/thermal`, `/saved` and `/share` from `index.html`. Winterverse is inside Twin. Missing assets stay outside these rules. The host must serve [the association file](https://developer.android.com/training/app-links/configure-assetlinks) directly at `/.well-known/assetlinks.json` over HTTPS as JSON, without authentication or redirection.

The verifier checks `/sw.js` for JavaScript MIME and `Cache-Control: no-cache`, the web manifest for icon entries and `/NOTICES.txt` for plain text with map and dependency credits. Test the browser in a clean profile. Confirm the map worker loads as JavaScript, fonts come from the same origin and blocked origins fail. Follow [Android's domain verification procedure](https://developer.android.com/training/app-links/verify-applinks) on the signed, installed app with network access. On Android 12 or later, request verification and wait for results.

```powershell
adb shell pm verify-app-links --re-verify dev.helios.walk
adb shell pm get-app-links dev.helios.walk
```

Require the actual domain to show `verified`. Scan a newly created link using public demonstration points. Confirm the same saved ID, date, route ID, geometry, exposure totals, selected layer and frozen Winterverse report. Revoke the link and retry. Use a fresh Lens share in the opposite direction. Fragments, owner keys, QR images and private coordinates must stay out of evidence.

## Match a real calculation to Lambda

Run the unchanged public walk from each client in online mode. Open diagnostics, verify `aws` and a fresh timestamp, and record each calculation UUID privately. A cached display or an old snapshot is insufficient. Use both IDs within 30 minutes.

```powershell
python infrastructure/cloud.py @target verify --approve-test-traffic --hosting --fingerprint $signer --trace $webCalculationId --trace $androidCalculationId
```

The verifier checks for distinct IDs and matches each to a successful `/api/v1/routes/compare` application log and a Lambda runtime `REPORT` in the log group, waiting up to two minutes per ID. The generated `infrastructure/build/aws-verification.json` separately identifies its own probe. The probe cannot establish that a person used either client. Preserve the paired client diagnostics, matching route summaries and the sanitized report separately. Without the two client traces, mark cross-client cloud execution pending. Never publish a raw event or remote session log.

## Monitor and diagnose

| Signal | Action |
| --- | --- |
| At least two HTTP 5xx responses within five minutes | Correlate gateway `integrationId` with Lambda request IDs. Look at duration, status and cache flag. Check pinned object digest, runtime import errors and DynamoDB permission failures |
| At least five Lambda throttles within five minutes | Inspect concurrency, repeated requests and client cancellation. Keep the concurrency cap until traffic and cost implications are understood |
| Slow comparisons | Inspect p95 Gateway latency and Lambda duration, first-load versus warm timings and response sizes. Check the 22 s application, 25 s Lambda and 29 s integration limits |
| Missing snapshots | Confirm current model and dataset versions, ownership and application expiry. Avoid logging or requesting owner credentials. Never bypass expiry to restore a share |
| Broken map or links | Check branch origins, CSP, `.mjs` content type, JSON content type, domain and signing certificate. Keep the browser and manual-code fallbacks available |

Both alarms are visible in CloudWatch. No alarm action or external notification integration is configured for them. Budget emails are separate. The optional dashboard shows three hours of gateway and compute metrics in five-minute intervals. The [HTTP API access format](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging-variables.html) records only request and integration IDs, status, latency and response size. The service emits route templates, calculation ID, source, elapsed time, cache state and status. Use the seven-day log groups for limited diagnosis.

## Pause and recover

To stop computation immediately, recheck the current AWS account and the outputs above, then set the confirmed function's reserved concurrency to zero. This direct change causes CloudFormation drift until reversed. Static hosting, API requests, log ingestion, alarms, retained images and storage can still cost money.

```powershell
aws lambda put-function-concurrency --region $region --function-name $functionName --reserved-concurrent-executions 0
```

1. Record the incident time, sanitized request ID, last successful revision, selected dataset and configured concurrency. Diagnose without changing the private bucket to public. If the API is unavailable, clients can use their labelled local/offline view.
2. For bad code, rebuild the reviewed previous source revision with its pinned lock and dataset. For a missing dataset, check the versioned object's prior checksum against the corresponding manifest. Restore the exact verified bytes under controlled authorization or publish a new dataset version. Keep the old manifest for previously saved scenarios. Never silently recalculate immutable saves.
3. If the stack is rolling back, wait for completion. For `UPDATE_ROLLBACK_FAILED` inspect the first resource failure, restore required permissions and use CloudFormation's continue-update-rollback action. For a failed initial create, inspect retained resources and use the scoped cleanup below before a fresh deployment. Do not delete a healthy existing environment to clear a build error.
4. With authorization, restore the prior concurrency using the same command with the recorded value. Redeploy the reviewed revision, rebuild the web ZIP if its origins or source changed, repeat the live verifier, and confirm error rates and client diagnostics. A new account or replacement host also requires new App Links verification. Historical saves are intentionally disposable. The [design goals](decisions/001-design.md) are a 24-hour recovery point for durable configuration and four hours to recover from source and dataset. These have not been timed in AWS.

## Remove the demo

This deletes the API, shares and saves, log groups, alarms, optional dashboard, bucket versions, dedicated repository images, web app and budget. Obtain explicit approval for permanent deletion. Preserve approved sanitized evidence first. Recheck the identity and region in a fresh session, ensure the stacks are tagged `Project=HELIOS` and `Environment=demo`, and verify this environment is no longer serving users.

```powershell
python infrastructure/cloud.py @target delete --destroy $stack
if ($LASTEXITCODE -ne 0) { throw 'Cleanup incomplete. Inspect stack events before retrying.' }
```

The operator checks all three stacks and inventories every object version and delete marker before deleting the API stack. An unfamiliar key outside HELIOS's dataset format and dedicated packaging prefix stops cleanup. It removes only inventoried versions from the account-owned bucket, deletes the assets stack including the dedicated ECR repository, then removes its budget. It waits for each stack deletion. If interrupted, inspect failed resources and retry the same scoped command. Do not empty unrelated buckets or remove another application's budget.

Check CloudFormation in both regions for `DELETE_COMPLETE`. Verify the named Lambda function, gateway, log groups, table, Amplify app, ECR repository, S3 bucket and budget are absent. Check billing again after cost reporting catches up. Old client builds and cached local data are independent of AWS teardown. Clear device data only with consent.
