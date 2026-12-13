# Manhattan dashboard

Open [mce_eas_integrated_dashboard.html](mce_eas_integrated_dashboard.html) locally in a browser. The map and scenario results are embedded in this one file. Select a district, then compare budgets with the slider or number field. Each budget applies independently to each district. The controls switch between saved runs; they do not run Python in the browser.

## Reproduce the dashboard

Keep the repository folders together. From the repository root in a Python 3.12 environment:

~~~sh
python -m pip install -r manhattan-map/requirements-dashboard.txt
python manhattan-map/build_integrated_dashboard.py
python manhattan-map/check_dashboard.py
~~~

The builder replaces the HTML and six CSVs. The preview image is a static screenshot, not a build output. The check reads the district energy summary, verifies the saved data against a new run, and checks budget, space and repeat limits. It checks software consistency, not environmental validity.

## Inputs and assumptions

- [District data](../green_score_prototype/Manhattan_Community_Districts_Environmental_Data%20%281%29.csv): 2023 HVI, 2021 canopy, 2024 annual PM2.5. These observations do not represent one common year.
- [Energy summary](../Manhattan_Energy_Real_Data_Analysis/results/district_official_energy_score_for_map.csv): the checker compares the fixed medians in [the shared module](build_green_score_catalog_map.py) to this prepared 2024 LL84 file. The builder does not recompute the medians from individual properties. Update both when changing the sample.
- [Project workbook](../manhattan-green-project-catalog/Manhattan_Green_Project_Catalog.xlsx): Projects Catalog sheet, columns B–I, headers in row 7. Cost is the midpoint of each range. The shared module assigns surface, footprint and illustrative gain by project ID.
- [Boundary data](data/manhattan_community_districts.geojson): local geometry for Manhattan Community Districts 101–112. Source: [NYC Department of City Planning, Community Districts](https://data.cityofnewyork.us/d/5crt-au7u). The district area and land shares used for capacity are separate model inputs, not parcel measurements from the map.

## Scoring and project selection

The interactive map uses the equal-weight baseline. Heat decreases from 100 to 0 across HVI categories 1 through 5. Canopy reaches 100 at 50% cover. Air decreases from 100 to 0 as PM2.5 increases from the sample minimum to maximum (6.6 to 10.5 µg/m³ here). Energy uses the median available ENERGY STAR score directly.

The [sensitivity table](results/integrated_dashboard/score_sensitivity.csv) is a separate comparison. The model ranks districts before rounding the scores. These ranges are test settings, not regulatory thresholds.

| Scenario | Heat | Canopy | Air | Energy | Canopy at full points | PM2.5 endpoints (µg/m³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 25% | 25% | 25% | 25% | 50% | 6.6–10.5 |
| Option 1 | 1/6 | 1/6 | 1/6 | 50% | 50% | 6.6–10.5 |
| Option 2 | 10% | 20% | 20% | 50% | 50% | 6.6–10.5 |
| Option 2R | 10% | 20% | 20% | 50% | 30% | 5.5–14 |

The [builder](build_integrated_dashboard.py) assigns 0.0003 of the estimated non-park, non-building area to ground projects and 0.0002 of the estimated building footprint to roof projects. These two areas cannot substitute for each other. For every district and budget, the algorithm starts with fresh limits, skips projects that do not fit, and picks the largest next estimated gain per dollar. Each project type can appear at most three times. The first unit adds 0.10 times the raw gain; each repeat contributes 85% of the previous unit. Selection stops when nothing else fits. The rule does not guarantee the best possible combination. Capacity factors and point gains still require evidence before planning use.

## Results

[Output folder](results/integrated_dashboard/)

- all_budget_district_results.csv — 12 districts × 24 budgets from $25,000 to $600,000, in $25,000 steps.
- all_budget_selected_projects.csv — each unit selected, including repeats.
- budget_mean_curve.csv — mean values across the 12 districts at each budget.
- district_results_250000.csv and selected_projects_250000.csv — default-budget extracts.
- score_sensitivity.csv — four scoring scenarios before interventions.

The [earlier street-network guide](legacy-street-guide.md) and requirements.txt cover a separate experiment. Neither is required for this dashboard.
