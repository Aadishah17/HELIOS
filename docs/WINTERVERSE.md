# Winterverse

**All energy, traffic and shelter values are simulated.** This is a 24-hour experiment for a hypothetical group of buildings and a hypothetical shelter. The footprints and paths come from [OpenStreetMap](DATA_SOURCES.md). Weather, load profiles, glazing, equipment, travel demand and shelter behaviour are assumptions. HELIOS has no live meter, occupancy, traffic or weather feed. The results cannot establish facility availability, building performance, heating needs or public safety in Delhi.

The Python implementation is [winterverse.py](../backend/helios/winterverse.py), model `winterverse-1.0.0`. The UI sends the shared walk, outdoor inspection point and [settings](../contracts/winter.json) to `POST /api/v1/simulation/winterverse`. The separate [request and response types](../contracts/WIRE.md) include names with units and a mandatory `simulated: true` on the result. Each client can read the same stored hourly report. An edit creates a new study.

## Reproduce the intervention

1. Launch the demo, then open Twin and Winterverse. Select the 15 °C reference. Leave the map unedited. All three series coincide.
2. Try 2 °C alone, then dense fog alone. Check the energy, journey and occupancy rows. A fog-only study changes arrival timing while leaving heat demand and geometric sunlight fixed.
3. Select Cold wave and the 50-storey study. The tower is 160 m tall at 3.2 m per storey. The 52 m demo is available separately on the same test parcel. Select hourly effects and inspect the first two hours, the recovery and totals.
4. Set shelter capacity to 120 with 76 initial occupants to see waiting. Restore defaults and try a 2,000 kW grid supply. Watch unmet heat and requests. Reopen the same study from a QR on Android, choose a measured Lens window and return to Twin. The new time moves the start of the entire experiment.
5. Reset the demo to return to the original 08:00 IST walk and its 12 °C weather. The 15 °C comparison is a distinct control.

The three runs share the date, location, local-hour schedule, equipment, initial occupancy, capacities and reporting horizon.

| Run | Weather | Buildings | Difference isolated |
|---|---|---|---|
| Reference | 15 °C by default, 1 m/s, 45% RH, clear | Mapped | Selected control |
| Weather only | Scenario followed by recovery | Mapped | Weather only minus reference |
| With edits | Identical scenario and recovery | Mapped plus edits | With edits minus weather only |

Heat and travel are totals for each one-hour interval. Occupancy, waiting and in-transit stocks are end-of-interval estimates. The timestamp labels the **start** of the interval. Peak occupancy includes the initial state. Daily sums exclude the period beyond hour 24, including late arrivals. A study started at 09:40 runs through 09:40 the next day.

## Inputs and time course

| Adjustable quantity | Default | Valid range |
|---|---:|---:|
| Reference air temperature | 15 °C | −20 to 60 °C |
| Indoor target | 20 °C | 10 to 28 °C |
| Event duration | 12 h | 1–24 whole hours |
| Base electric demand | 420 kW | 0–100,000 kW |
| Supply limit | 900 kW | 0–200,000 kW |
| Heat loss coefficient | 68 kW/K | 0–5,000 kW/K |
| Heating coefficient of performance | 2.2 | 1–6 |
| Shelter capacity | 180 places | 1–100,000 whole places |
| Initial occupants | 76 | 0 through capacity |
| Normal requests | 7 per hour | 0–10,000 per hour |
| Clear travel time | 22 minutes | 1–60 minutes |
| Travel demand | 600 trips per hour | 0–100,000 whole trips per hour |

The combined preset uses 2 °C, 4 m/s wind, 85% relative humidity, 65% cloud and fog intensity 90/100. The event starts at departure. For hour index `i = 0…23`, set `w = 1 − clamp((i + 1 − durationHours) / 3, 0, 1)`. Interpolate air temperature, wind, fog and cloud linearly from their reference value to the event value using weight `w`. After the event each subsequent hour carries two thirds, one third and then zero of the change. An event occupying the whole horizon has no visible recovery. Humidity affects outdoor comfort at the selected instant. There is no latent indoor heat model.

## Exterior light and park access

The service takes every above-grade exterior wall segment at least one metre long with a midpoint in the study area, moving the point 15 cm outward and excluding covered points. Each of **3,753** samples is 1.5 m above ground. At the midpoint of each hour the solar engine projects a ray from each sun-facing sample through the indexed building prisms. Only confirmed, unobstructed rays count. Length-weighting avoids giving extra influence to a long wall split into many short segments.

Let `Lⱼ` be wall length, `nⱼ` its outward horizontal unit normal, `s` the horizontal components of the three-dimensional solar unit vector and `Vⱼ` one for a confirmed lit wall and zero otherwise. The visible facade percentage is `100 Σ(Lⱼ Vⱼ) / ΣLⱼ`. The incidence factor is `Σ(Lⱼ Vⱼ max(0, nⱼ·s)) / ΣLⱼ`. Both are zero below the horizon.

The illustrative building stock has 1,200 m² of effective glazing, 0.50 transmission and a **chosen** clear direct-beam proxy of `0.85 × sin(elevation)^0.3` kW/m² in daylight. Multiply beam, incidence factor, area, transmission, `1 − cloudPct/100` and one hour to obtain hourly solar gain in kWh of heat. This is a sensitivity proxy. Glazing and indoor heat have never been surveyed. No diffuse, reflected, thermal-mass, internal, cooling or terrain terms are fitted. The virtual tower only casts shade. It adds no occupants, floor space or load to the compared stock. This isolates the effect on the *same* neighbouring receivers.

The park comparison uses the same 24 hours and five-minute midpoint samples on a 12 m lattice within mapped, accessible park polygons, omitting existing solid footprints. Each park's mean minutes per point is computed before and after. The overall figure weights parks equally. The 160 m study changes Palika Park from 463.64 to 451.79 minutes across 92 points and Rajiv Chowk Central Park from 552.88 to 551.62 across 290 points. These are outdoor geometric potentials. A single marker near an entrance can miss a shadow crossing the interior. Thermal's point timeline covers a **calendar day** with ten-minute bins, so its value can differ.

## Heating and electricity

The [EnergyPlus zone heat-balance reference](https://bigladdersoftware.com/epx/docs/26-2/engineering-reference/basis-for-the-zone-and-air-system-integration.html) describes heat exchange, gains, air flows and storage. HELIOS uses a reduced, steady one-hour balance with a single assumed loss coefficient. It does not run EnergyPlus. Heating efficiency follows the [NREL definition of heat pump COP](https://www.energy.gov/sites/default/files/2022-08/2-Tom-ASHP_web.pdf#page=5).

```text
gross heat loss = heatLossKwPerK × (1 + 0.025 × windMps) × max(0, setpointC − airC) × 1 h
heat demand = max(0, gross heat loss − solar gain)
base requested = basePowerKw × hourly factor × 1 h
base served = min(gridLimitKw × 1 h, base requested)
delivered heat = min(heat demand, (gridLimitKw × 1 h − base served) × COP)
heating electricity = delivered heat / COP
electricity consumed = base served + heating electricity
unmet heat = heat demand − delivered heat
electrical shortfall = base requested − base served + unmet heat / COP
```

The hourly factor is 1.15 for intervals beginning from 06:00 through 09:59 or 17:00 through 21:59 IST, 1.0 from 10:00 through 16:59, and 0.70 otherwise. Non-heating electricity takes priority. Peak demand served in kW is the maximum hourly electric energy divided by one hour. The constrained-hour counter uses a tolerance of 10⁻⁸ kWh. Wind sensitivity, schedule and constant COP are scenario choices. Unmet heat remains a deficit in that hour. The service does not estimate an indoor temperature or carry a building thermal debt forward.

## Shelter and travel

The [FHWA low-visibility overview](https://ops.fhwa.dot.gov/Weather/weather_events/low_visibility.htm) motivates a travel-time sensitivity to fog. The following speed curve is an explicit illustrative assumption. It has no calibration to Delhi traffic, distance, crashes or observed visibility.

```text
speed fraction = 1 − 0.5 × (fogPct / 100)²
journey minutes = clearTripMinutes / speed fraction
delay per vehicle = journey minutes − clearTripMinutes
vehicle-hours lost = tripsPerHour × delay per vehicle / 60
```

The speed fraction stays between 0.50 and 1. At 90% fog and 22 clear minutes, the illustrative journey takes 36.97 minutes. Fog does not change a pedestrian's entered speed. The traffic count scales aggregate delay only. Shelter applicants are a separate, hypothetical stream subject to the same travel-time multiplier.

Shelter demand follows an explicitly assumed response to cold and the **previous** hour's unmet heat fraction `u`. Initially and when heat demand is zero, `u = 0`. The 15 °C onset is fixed even when the reference temperature changes.

```text
requests = normalRequestsPerHour × (1 + 0.11 × max(0, 15 − airC) + 2 × u)
u for the next hour = unmet heat / heat demand when demand > 0
```

Use a deterministic arrival and departure balance, following the [cumulative queue accounting described in Fundamentals of Transportation](https://eng.libretexts.org/Bookshelves/Civil_Engineering/Fundamentals_of_Transportation/05%3A_Traffic/5.03%3A_Queueing_and_Traffic_Flow). Assume requests occur uniformly over an hour. If a journey takes `d + f` hours with whole hours `d` and fractional part `f`, assign share `1 − f` to arrival hour `i + d` and share `f` to `i + d + 1`. Already travelling applicants keep the duration at departure. Exit 10% of current occupants per hour, then admit up to the remaining capacity from waiting people and arrivals. Carry the rest as a queue. Fractional people express expected flow. No one disappears if a facility fills.

```text
initial occupants + cumulative requests =
    cumulative departures + occupants + waiting + in transit
```

This is a synthetic stock-flow model for comparing scenarios. It has no information about any real facility, service eligibility, vulnerable population or behavioural response. The response coefficient, occupancy, turnover and delays must never be interpreted as guidance for real-world planning.

## Interactions and validation

Lens supplies the selected time. Winterverse samples the very same skyline and walk as Twin and Thermal. The selected route's adjusted seconds equal its geometric seconds times the entered clear fraction. Relative comfort uses the [same score](ALGORITHMS.md) with each route's adjusted fraction or the inspected point's next 30 minutes. The solar path solver remains geometric. A new building can change which walk wins. A change of cloud cover can change relative comfort without moving a shadow.

The [14 matched cases](evidence/winter-sensitivity.json) use the 08:00 IST demo on 17 December 2026. Displayed quantities are rounded to make comparisons easy. Arithmetic uses full precision.

| Simulated study | Heat needed, kWh thermal | Electricity used, kWh | Heat unmet, kWh thermal | Peak occupants | Peak queue | Extra min per trip, maximum |
|---|---:|---:|---:|---:|---:|---:|
| Clear 15 °C | 7,714 | 13,145 | 0 | 76 | 0 | 0 |
| Only 2 °C | 19,494 | 17,379 | 2,465 | 160 | 0 | 0 |
| Only fog | 7,714 | 13,145 | 0 | 76 | 0 | 14.97 |
| Combined cold wave | 21,078 | 17,387 | 4,033 | 169 | 0 | 14.97 |
| Cold wave and 160 m tower | 21,079 | 17,387 | 4,034 | 169 | 0 | 14.97 |
| Same with 120 places | 21,079 | 17,387 | 4,034 | 120 | 70 | 14.97 |
| Same tower, 180 places and 2,000 kW | 21,079 | 19,220 | 0 | 144 | 0 | 14.97 |

At the same cold-wave weather, the tall tower increases simulated heat demand by **1.13 kWh**. Changing weather alone increases it by **13,363.57 kWh**. Most of the modelled change therefore comes from weather. At default capacity, some extra heat cannot be delivered. More supply serves that heat and lowers simulated shelter requests from about 341 to 298. There is no claim these numbers reproduce a real cold wave.

Run `python -m pytest backend/tests/test_winterverse.py -q` for the automated invariants. Run `python -m scripts.winter_sensitivity --check` to reproduce the separate scenario sweep. No expected result is read by the running application.
