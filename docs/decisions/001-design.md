# Product and operating assumptions

The demo serves a commuter in a single mapped neighbourhood. Both clients call the same Lambda-compatible Python module. The public app needs no account and no search indexing to work. Store immutable owner-protected snapshots, expiring public capabilities, no photo or movement history. Assume a small team, 20 reads or calculations per save, 5 peak requests/second during year one. Treat selected endpoints as potentially personal. Bound resource use to demo scale. The HELIOS maintainer owns the error budget and accessibility follow-up.

Aim for 99% monthly availability during an enabled deployment and route p50/p95/p99 below 1/3/5 seconds when warm. Target 24-hour recovery point for durable configuration and 4-hour recovery time from source and dataset. Temporary sharing is disposable. These are design targets, not measured guarantees.

For a laptop on broadband and a mobile 4G browser, target p75 LCP 2,500 ms, INP 200 ms and CLS 0.1. Budget 200 KiB gzip for initial UI, 80 KiB per feature, deferred map engines accounted separately. Aim for Lighthouse performance 85, accessibility 95 and WCAG 2.2 AA. Use a Vite single-page application with a deferred 3D engine, and native Compose for camera and sensors. REST and the versioned OpenAPI document are authoritative.

## Design direction

Build the screen around the neighbourhood and the angle of sunlight. Use the brief's palette of ink #070B14, panel #101827, raised #172235, sun #FFB547, shade #527BCE and paper #F8FAFC. Space Grotesk headings, Inter body and JetBrains Mono for measurements. Keep controls left aligned, metrics aligned by unit, use the whole map, and leave room for the solar timeline. The map, including the moving ground shadow, is the signature element. Avoid a separate marketing screen.

```text
[mark] [place search]                  [date/time] [status] [help]
[nav]  [walk settings]  [             neighbourhood       zoom   ]
       [comparison   ]  [     direct route and alternatives      ]
       [share        ]  [     solar path and timeline            ]
```

On a phone the map and route summary share the first screen, with further controls in a sheet. Avoid covering a marker. Replace a dashboard of repeated tiles with one legible trip comparison and an unobstructed map.
