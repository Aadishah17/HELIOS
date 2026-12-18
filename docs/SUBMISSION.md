# HELIOS · A winter walk through time

## Why build this?

On a cold Delhi morning, two walks to the same park can feel very different. A shortest-path map tells you when you will arrive. A still shadow map tells you what is sunny now. A commuter needs to know which side streets will still be sunny **when they reach them**.

HELIOS asks how much extra sunlight a commuter could gain for at most three minutes of extra walking. For an 08:00 start at Rajiv Chowk Metro Gate No 3 on 17 December, our model finds **3 minutes 55 seconds more direct sun for 1 minute 27 seconds more walking** to Palika Park.

## How it works

A React and Three.js city view and a native Kotlin Android app use the same Python calculation service. Route samples streets at projected arrival times. Twin changes the clock and skyline. Thermal ranks mapped public seats and parks. Lens uses a measured shadow or a calibrated ground plane to recover plausible times. Pick a candidate on Android and share it back to see the same instant in the web city.

Winterverse runs three matched 24-hour experiments. Start with a clear 15 °C reference, then apply a 2 °C cold wave with fog, then add a 50-storey tower in the same weather. Less usable sunlight and colder air increase simulated heat demand. When electricity reaches its limit, unmet heat increases shelter requests in the following hour. Fog delays vehicle journeys and some arrivals. These outputs are illustrative simulations with no live utility, shelter or traffic feeds.

We expected a large building to make a large difference. It took about 25 seconds of sun from the original recommended path, but added only 1.13 kWh of heat demand across this simulated service area. Weather alone added over 13,000 kWh. Keeping the original walk and also showing the new recommendation helped separate the shadow effect from the choice to take a different street.

## AWS evidence

We used the AWS SAM CLI to invoke the packaged Lambda handler locally on Linux x86-64. The [local runtime report](evidence/aws/sam-local-runtime.txt) and [calculation](evidence/aws/sam-local.json) share an invocation ID. The image reproduced the 598-candidate comparison. A separate [isolated run](evidence/aws/image-suite.json) exercised all 23 API operations and returned 13 grid-constrained hours in the cold wave.

The repository includes an AWS deployment path with Amplify Hosting, API Gateway, a Lambda container, a private S3 map, DynamoDB snapshots and CloudWatch diagnostics. Deployment and real client-to-CloudWatch correlation remain pending. The demonstration must label the SAM Local execution accurately.

## What we built and learned

The original work includes the arrival-time exposure solver, the matched skyline comparison, calibrated Lens workflow, coupled winter simulation and cross-device snapshot protocol. The [independent audit](../contracts/acceptance-v1.json) uses a different solar implementation and wall intersection method. It matched every returned sample in the reference study. Map uncertainty matters more than numerical precision. Only one of 440 core footprints has a recorded height. Real walking access, optical capture, outdoor sensors and phone performance still need field checks.

**AI disclosure.** OpenAI Codex and its collaborating agents assisted with design, programming, debugging, data preparation, numerical review, testing, documentation and packaging. The calibrated example is a synthetic projected scene. The screenshots depict the running applications. [Credits and licences](CREDITS.md) identify the map, fonts and libraries. No real photograph or private movement history is needed for the example.

## Publication checklist for the entrant

Reviewed the [event page](https://www.wemakedevs.org/aws/winter) and [official rules](https://www.wemakedevs.org/aws/winter/rules) on 18 December 2026. The overview includes SAM CLI among locally usable AWS tools. Show its actual use on screen. The organiser makes the eligibility decision.

- [ ] Confirm each entrant is an eligible university student in India, at least 18, individually registered and checked in, with the required WeMakeDevs and verified AWS Builder Center student profile. One team per entrant, one to four people per team.
- [ ] Review authorship, event-window history, licensing, all claims and the AI disclosure. Confirm any additional tools and team contributions. The event runs 17–20 December 2026. The schedule states 08:00 IST Thursday through Sunday midnight. Verify the live form cutoff before relying on it.
- [ ] After approval, publish the reviewed repository and upload the [demo](DEMO_SCRIPT.md) to YouTube as public or unlisted, strictly under three minutes. Check both links signed out. Exclude credentials, private photos, QR secrets and personal locations.
- [ ] Submit the verified links and reviewed short write-up once on the event form before its cutoff. No submission, account verification or publication has been performed here.
