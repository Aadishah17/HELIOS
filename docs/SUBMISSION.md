# HELIOS · A winter walk through time

**Solo entry by [Aadi Shah](https://github.com/Aadishah17) for AWS Winter Hacks.** [Try HELIOS](https://main.d1c4je2njhvj3c.amplifyapp.com/route) · [Watch the demo](https://www.youtube.com/watch?v=qiZ3b0tULs0) · [Source](https://github.com/Aadishah17/HELIOS) · [Script](DEMO_SCRIPT.md)

## Why build this?

On a cold Delhi morning, two walks to the same park can feel very different. A shortest-path map tells you when you will arrive. A still shadow map tells you what is sunny now. A commuter needs to know which side streets will still be sunny **when they reach them**.

HELIOS asks how much extra sunlight a commuter could gain for at most three minutes of extra walking. For an 08:00 start at Rajiv Chowk Metro Gate No 3 on 17 December, our model finds **3 minutes 55 seconds more direct sun for 1 minute 27 seconds more walking** to Palika Park.

## How it works

A React and Three.js city view and a native Kotlin Android app use the same Python calculation service. Route samples streets at projected arrival times. Twin changes the clock and skyline. Thermal ranks mapped public seats and parks. Lens uses a measured shadow or a calibrated ground plane to recover plausible times. Pick a candidate on Android and share it back to see the same instant in the web city.

Winterverse runs three matched 24-hour experiments. Start with a clear 15 °C reference, then apply a 2 °C cold wave with fog, then add a 50-storey tower in the same weather. Less usable sunlight and colder air increase simulated heat demand. When electricity reaches its limit, unmet heat increases shelter requests in the following hour. Fog delays vehicle journeys and some arrivals. These outputs are illustrative simulations with no live utility, shelter or traffic feeds.

I expected a large building to make a large difference. It took about 25 seconds of sun from the original recommended path, but added only 1.13 kWh of heat demand across this simulated service area. Weather alone added over 13,000 kWh. Keeping the original walk and also showing the new recommendation helped separate the shadow effect from the choice to take a different street.

## Explore the wider city

The hosted site and video follow the Connaught Place walk. The [source release](../README.md#explore-delhi-locally) also lets you search 3,268 places across Delhi, open a local sunlight study or preview a longer walk. For example, the [Khan Market to Lodhi Gardens preview](evidence/web/delhi-walk.png) estimates 1.30 km and marks the gaps between the pins and the mapped path. Sunlight comparisons stay within a neighbourhood. Both the web client and Android app have been tested against the local service.

## AWS evidence

I used the AWS SAM CLI to invoke the packaged Lambda handler locally on Linux x86-64. The [local runtime report](evidence/aws/sam-local-runtime.txt) and [calculation](evidence/aws/sam-local.json) share an invocation ID. The image reproduced the 598-candidate comparison. A separate [isolated run](evidence/aws/image-suite.json) exercised all 23 API operations and returned 13 grid-constrained hours in the cold wave.

The [live HELIOS site](https://main.d1c4je2njhvj3c.amplifyapp.com/route) uses Amplify Hosting, API Gateway, a Lambda container, a private S3 map, DynamoDB snapshots and CloudWatch diagnostics. The browser and Android emulator each returned the same sunny route. I matched their distinct request IDs to [successful Lambda reports](evidence/aws/live-verification.json). A separate uncached verification request took 388.32 ms in the application.

## What I built and learned

The original work includes the arrival-time exposure solver, the matched skyline comparison, calibrated Lens workflow, coupled winter simulation and cross-device snapshot protocol. The [independent audit](../contracts/acceptance-v1.json) uses a different solar implementation and wall intersection method. It matched every returned sample in the reference study. Map uncertainty matters more than numerical precision. Only one of 440 core footprints has a recorded height. Real walking access, optical capture, outdoor sensors and phone performance still need field checks.

**AI disclosure.** OpenAI Codex assisted with design, development, data preparation, testing, documentation and packaging.

**Demo notes.** The calibrated example is a synthetic projected scene. The screenshots depict the running applications. The 165-second demo uses Microsoft Zira synthetic narration, browser playback, web and emulator captures and summaries of local and deployed tests. The QR handoff was tested by importing an image into the emulator. The final AWS segment shows live browser and emulator results matched to Lambda logs. [Credits and licences](CREDITS.md) identify the map, fonts and libraries. No real photograph or private movement history is needed for the example.
