# AWS and SAM setup

[Local evidence](evidence/aws/) and the [deployment runbook](DEPLOYMENT.md) cover different environments. The repository has a Lambda-compatible Python service, SAM template, Amplify package builder and cloud checks. A local request ID cannot demonstrate deployed Lambda execution. The approved account has a budget and assets stack. See the [registry scan](evidence/aws/ecr-verified.json), [patched SAM invocation](evidence/aws/buildkit-patched.json) and [image suite](evidence/aws/patched-suite.json). Live traces and client status are tracked in [release verification](TESTING.md).

## Verified locally on 18 December 2026

The portable run used model `1.1.1`, dataset `cp-20261217-22da7a62cc` and the portable OCI path below. The archive was loaded into Docker 29.10.2 in an offline Linux x86-64 QEMU guest. SAM CLI 1.175.0 invoked the packaged handler. All storage for this run stayed local.

| Evidence | Result |
| --- | --- |
| [Image contents and digests](evidence/aws/oci-report.json) | The 308,449,280-byte archive matched its SHA-256. Docker loaded the recorded image configuration. The report covers all 15 Python sources, the runtime lock, 29 installed distributions, the manifest and the processed area. The manifest used CRLF during packaging. The additional LF digest matches Git's normalized copy. |
| [SAM local response summary](evidence/aws/sam-local.json) and [matching runtime lines](evidence/aws/sam-local-runtime.txt) | At 06:02:35 UTC the public route returned HTTP 200. The same UUID appears in the application record and the runtime report. The solver considered 598 candidates and estimated 234.74 more seconds of direct sun for 86.83 additional walking seconds. Maximum absolute numeric deviation from the reference was 1.73 × 10⁻⁹. |
| [Isolated image suite](evidence/aws/image-suite.json) | 30 requests covered 23 operations. The first valid route took 316.61 ms, the cached repeat 1.51 ms and the cold-wave study 517.08 ms. Its 24 simulated hours included 13 with a binding grid limit. All 15 summary values matched the [fixture](../contracts/fixtures/cold-wave.json) within 10⁻⁶. |
| [Native Windows comparison](evidence/aws/windows-handler.json) | The same handler produced the same recommended route and equivalent Winterverse totals outside Docker. |
| [Local hosting package](evidence/aws/web-package.json) | A fresh npm install and production build produced 26 files in the ZIP with three app icons, third-party notices and a revisioned service worker. The reserved example origins and absent signing association make this a packaging check only. |

SAM Local reported 1,303.20 ms for the invocation, including 366.35 ms in the application. These are individual local timings. The emulator's billed duration and memory fields cannot establish AWS charges, cold-start latency or actual peak memory. The isolated suite uses a separate process. The guest reported that swap limits were unavailable. The 2 GiB memory setting remained in force.

The local tooling passed SAM validation, cfn-lint 1.58.0, 51 tests and the 80% coverage gate with 84% combined statement and branch coverage. [Static checks](evidence/aws/static.json) cover the templates, toolchain dependency audit and offline policy review. The [first SAM run](evidence/aws/sam-first-route.json) used model 1.0.0 and the [earlier Linux handler run](evidence/aws/linux-handler-1.1.0.json) used 1.1.0. Use the reports above for the current release.

Docker Desktop 29.6.2 also built the deployment image on Windows using SAM BuildKit. Its [local invocation and runtime log](evidence/aws/buildkit-local.json) returned HTTP 200 in 1,458.99 ms, with 392.46 ms in the application. The complete route digest matched the portable image. The [isolated container suite](evidence/aws/buildkit-suite.json) passed 30 requests. Live deployment, client traces, public hosting and verified Android links still require separate checks. Use the [deployment runbook](DEPLOYMENT.md) only with operator approval.

## Run the checks locally

Work from the repository root. Use Python 3.12, [uv](https://docs.astral.sh/uv/), Docker with Linux containers and BuildKit, and Node 22.12 or newer with npm. A Linux x86-64 Docker host is the canonical build target. The tooling lock includes SAM CLI, cfn-lint, test and deployment libraries in a separate virtual environment. The runtime has its [own lock](../backend/requirements.txt). Keep both outside any shared Python installation. The first build downloads public wheels and the digest-pinned Lambda base image. All geographic fixtures come from this checkout. No AWS account is needed for this section.

### Linux CI or macOS shell

```sh
uv venv --python 3.12 .local/sam
uv pip sync --python .local/sam/bin/python --require-hashes infrastructure/requirements.txt
. .local/sam/bin/activate
uv pip check --python .local/sam/bin/python
sam --version
docker version
python infrastructure/release.py check
python infrastructure/release.py build
python infrastructure/release.py invoke
python infrastructure/release.py suite
python infrastructure/release.py web --api-origin https://api.helios.example --web-origin https://helios.example
python infrastructure/pricing.py
```

### PowerShell on Windows

Start Docker Desktop in Linux container mode before `build`. Use short local paths on machines with path-length limitations. These environment changes apply to the current terminal only.

```powershell
$tooling = Join-Path $env:LOCALAPPDATA 'helios-work\sam'
uv venv --python 3.12 $tooling
uv pip sync --python "$tooling\Scripts\python.exe" --require-hashes infrastructure/requirements.txt
$env:PATH = "$tooling\Scripts;$env:PATH"
uv pip check --python "$tooling\Scripts\python.exe"
sam --version
docker version
python infrastructure/release.py check
python infrastructure/release.py build
python infrastructure/release.py invoke
python infrastructure/release.py suite
python infrastructure/release.py web --api-origin https://api.helios.example --web-origin https://helios.example
python infrastructure/pricing.py
```

Create the virtual environment once. For subsequent runs, activate it or restore its Scripts directory on `PATH`. Use a fresh, dedicated directory if another project already uses the path. The `.example` hosts are reserved local build inputs only. The ZIP is unsuitable for publication until rebuilt against the actual HTTPS origins. Every action exits nonzero on failure. Stop there and resolve the cause before advancing.

| Command | What it checks |
| --- | --- |
| `check` | SAM validation, SAM lint, both supporting CloudFormation templates, offline IAM and route assertions, SDK request models, error handling, smoke and archive tests |
| `prepare` | Verify dataset version and SHA-256, turn [the public walk](../contracts/walk.json) into a v2 HTTP event and write local overrides |
| `build` | Stage a private temporary context containing only the Dockerfile, runtime requirements, service Python sources, manifest and processed area. Run SAM BuildKit, remove host paths from the generated template |
| `invoke` | Send a real HTTP API v2 event through the packaged Mangum handler via SAM Local. Require HTTP 200, `source=local`, the configured area, a trace ID, at least two candidates and the demo's three-minute limit. Compare every route and segment with [the golden fixture](../contracts/fixtures/routes.json) at absolute tolerance 10⁻⁷ for numeric fields |
| `suite` | Run the same local x86-64 image as UID 10001 with no network, no Linux capabilities, a read-only root, 128 MiB writable `/tmp`, 2 GiB memory and one CPU. Check all 23 operations including warm reuse, exact same-image route digest, rejection and recovery, bounded responses, the synthetic Lens calibration, Winterverse's 24 hourly intervals, save, read-only resolve, revocation and owner deletion |
| `web` | Use an isolated copy of web sources and contracts, run `npm ci` and `npm run build`, package static files at the ZIP root, omit source maps and private files. Require third-party notices in the offline shell. Generate App Links metadata only with an explicit certificate fingerprint |
| `pricing.py` | Calculate the [illustrative bill](COSTS.md) from the checked-in public price sheet |

`infrastructure/.aws-sam/build/template.yaml` references a local Docker image. Generated event, environment, route report, isolated suite report and `hosting.zip` are under `infrastructure/build/`. Both directories are ignored. After source, lockfile or fixture changes repeat `build`, `invoke` and `suite` in that order. A previously built tag may still exist after an interrupted build. Do not use the prior image to attest newer code.

For a local HTTP smoke test after `build`, run the following in a separate terminal with the same tooling. Use the regular [backend setup](../README.md) for long-lived, shared local persistence. The image uses SQLite in temporary storage and can lose state between invocations.

```sh
sam local start-api -t infrastructure/.aws-sam/build/template.yaml --env-vars infrastructure/build/env.json --region ap-south-1 --host 127.0.0.1 --port 3000
```

Run a [branch-aware coverage report](../infrastructure/tests/) for local operator tooling with the activated SAM environment. The image-only script runs separately under Linux.

```sh
cd infrastructure
python -m coverage run --branch --source release,cloud,smoke,pricing,oci -m unittest discover -s tests
python -m coverage report --fail-under=80
cd ..
```

To refresh tools deliberately, edit `infrastructure/requirements.in` and then run `uv pip compile --python 3.12 --universal --generate-hashes infrastructure/requirements.in -o infrastructure/requirements.txt`. Recreate the isolated environment, rerun the checks and audit with `pip-audit -r infrastructure/requirements.txt --require-hashes --disable-pip` in the audit environment. The local scripts suppress SAM telemetry and keep the operator's AWS profile out of local Lambda and npm subprocesses.

## Why a container

The [1.1.1 image read-back](evidence/aws/oci-report.json) measured 319,607,900 bytes for the 29 installed Linux distributions before application or data files. That exceeds the [250 MiB extracted ZIP size limit](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html). The [Dockerfile](../infrastructure/Dockerfile) pins the architecture-specific [AWS Python 3.12 base](https://docs.aws.amazon.com/lambda/latest/dg/python-image.html), installs only hash-verified binary distributions and checks native imports at build time. The service imports OpenCV, NumPy, Shapely, pyproj and NetworkX in the same runtime as FastAPI and Mangum. One deployment preserves shared caches, model versions and request semantics. The production entrypoint is `helios.main.handler`.

To refresh the base digest after security updates, inspect `docker buildx imagetools inspect public.ecr.aws/lambda/python:3.12` and choose the Linux amd64 manifest. Rebuild and run the checks before changing the release. Keep single-architecture image output and disabled build provenance, as required by the [Lambda container instructions](https://docs.aws.amazon.com/lambda/latest/dg/python-image.html). Use [SAM's BuildKit path](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/serverless-sam-cli-using-build.html) in the locked CLI.

### Portable archive for a separate Linux host

The portable verification image does not apply the Amazon Linux update step in the deployment Dockerfile. Keep it for offline model comparison only. For deployment, use SAM BuildKit and review the registry scan for that exact image.

The optional [OCI packager](../infrastructure/oci.py) also works without a Docker daemon. It downloads the digest-pinned public Lambda base and uses [uv's target wheel installation](https://docs.astral.sh/uv/guides/integration/aws-lambda/) with the same hash lock, Python ABI and architecture as the Dockerfile. Host-specific CLI launchers are excluded. It derives runtime variables and the handler command from the Dockerfile, writes [OCI descriptors](https://specs.opencontainers.org/image-spec/image-layout/) plus a Docker load manifest, then verifies compressed and unpacked SHA-256 values by reading back the archive. This check uses no account or push. The archive and the BuildKit image contain different layer histories. Keep their verification reports separate.

Run from the repository root in the activated SAM environment. Use an empty output path for each new package. Allow approximately 1.5 GB of temporary local disk space. The checked-in archive report identifies one build, so compare your newly generated report with the actual file if moving it between machines.

```sh
python infrastructure/oci.py --cache .local/ecr-cache --output .local/helios-lambda.tar
sam validate --lint --region ap-south-1 -t infrastructure/build/oci-template.yaml
```

Copy the same source revision, archive, `infrastructure/build/oci-template.yaml` and `infrastructure/build/oci-report.json` to a Linux x86-64 machine running Docker. A local-only guest with no external network also works once the SAM tools are installed. Check that the destination's local `helios-local:py312-amd64` tag is available for this project before loading.

```sh
python -c "from pathlib import Path; import json,hashlib; p=Path('.local/helios-lambda.tar'); assert 'sha256:'+hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==json.loads(Path('infrastructure/build/oci-report.json').read_text())['archive']"
docker image load --input .local/helios-lambda.tar
python infrastructure/release.py invoke --oci
python infrastructure/release.py suite --oci
```

The same [SAM CLI local invocation](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-local-invoke.html) uses the archive-specific template and disables image pulls. The suite also rejects divergence in the frozen Winterverse study, model, route ID or totals compared with the [public cold-wave fixture](../contracts/fixtures/cold-wave.json). Normal `cloud.py deploy` always rebuilds and tests with SAM BuildKit.

## Region and deployment layout

The default is Mumbai, `ap-south-1`. The regional service directory checked on 17 December 2026 lists [Lambda](https://docs.aws.amazon.com/general/latest/gr/lambda-service.html), [HTTP API Gateway](https://docs.aws.amazon.com/general/latest/gr/apigateway.html), [DynamoDB](https://docs.aws.amazon.com/general/latest/gr/ddb.html), [S3](https://docs.aws.amazon.com/general/latest/gr/s3.html), [ECR](https://docs.aws.amazon.com/general/latest/gr/ecr.html), [Amplify](https://docs.aws.amazon.com/general/latest/gr/amplify.html), [CloudWatch](https://docs.aws.amazon.com/general/latest/gr/cw_region.html), [Logs](https://docs.aws.amazon.com/general/latest/gr/cwl_region.html) and [CloudFormation](https://docs.aws.amazon.com/general/latest/gr/cfn.html) endpoints there. The operator script checks SDK endpoint support for the selected commercial region and matches the STS account. Confirm account-specific quotas, permissions, [rates](COSTS.md) and alert recipient before any provisioning.

| Stack for environment `demo` | Region | Purpose |
| --- | --- | --- |
| `helios-demo-budget-ap-south-1` | us-east-1 | Account-wide monthly cost alert with direct email. No budget actions |
| `helios-demo-assets` | ap-south-1 | Dedicated private versioned S3 bucket, immutable ECR repository, Amplify web app and manual main branch |
| `helios-demo` | ap-south-1 | One HTTP API v2 proxy, Lambda image, single DynamoDB table, narrow execution role, log groups, two alarms and optional dashboard |

The names are environment-specific. The API stack's `WebOrigin` is a single approved HTTPS origin without a slash or wildcard. The bootstrap stack first obtains the Amplify origin. The API then receives it for CORS and generated links. The bootstrap stack receives `ApiOrigin` on its final update so the web CSP can restrict connections to this API. To target a custom domain, verify its ownership, HTTPS certificate, Amplify association and branch mapping first, then change the stack's origin parameter and rebuild both clients together. The operator workflow defaults to Amplify's generated domain.

## Runtime configuration and permissions

| Environment variables | Source and effect |
| --- | --- |
| `HELIOS_MODE` | SAM local override `local`, deployed template `aws`. A successful Lambda request with real runtime context is required for the cloud source marker |
| `HELIOS_BUCKET`, `HELIOS_DATA_KEY`, `HELIOS_DATA_SHA256` | Private bucket, `datasets/<datasetVersion>/area.json.gz` and digest of the compressed file from the [manifest](../data/manifest.json) |
| `HELIOS_TABLE` | Generated table name, string partition key `pk` and numeric TTL `expiresAt` |
| `HELIOS_ORIGINS`, `HELIOS_WEB_URL` | Exact Amplify origin in AWS. Explicit loopback origins and reserved example host in SAM |
| `HELIOS_DATA_PATH`, `HELIOS_DB_PATH` | Local adapters read the image's public fixture and use `/tmp/helios.sqlite`. Cloud adapters load S3 and DynamoDB |

The [runtime IAM policy](../infrastructure/template.yaml) grants `s3:GetObject` on one key with [same-account ownership](https://docs.aws.amazon.com/AmazonS3/latest/userguide/amazon-s3-policy-keys.html), `GetItem`, `PutItem`, `DeleteItem` and `ConditionCheckItem` on one table, plus `logs:CreateLogStream` and `logs:PutLogEvents` on its own log group. [DynamoDB transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html) use the underlying item permissions. [LeadingKeys conditions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/specifying-conditions.html) require a key and only permit `SCENARIO#` and `SHARE#` prefixes. The role cannot scan or query tables, write datasets, create log groups or deploy code. The ECR pull permission trusts the Lambda service for this account's specifically named function.

The [static review](evidence/aws/static.json) retained two high-severity read-action heuristics for `s3:GetObject` and `dynamodb:GetItem`. These are necessary for the dataset and immutable saves. Restricting object and key scope limits exposure. A compromised function could still read a known permitted key, so ownership and expiry checks remain mandatory. Recheck the effective role and bucket controls in the deployed account. The local check cannot evaluate resource inheritance, organization policies, principal boundaries or account-level settings.

S3 blocks public access, enforces TLS, uses bucket-owner-enforced ownership and SSE-S3, retains noncurrent versions for 30 days and ages out packaging templates. The server never accepts a photograph or a trace. DynamoDB uses default encryption, application-checked expiration and [asynchronous TTL cleanup](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html). Saves are disposable and do not enable point-in-time recovery. Log retention is seven days. Avoid capturing full client requests, share links or bearer material when troubleshooting.
