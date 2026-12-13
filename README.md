# MCE-EAS | Manhattan Green Score and intervention dashboard

Hunter College • CSCI 49900-03 • Jason Lu and Jovanny Guzman

The dashboard compares Manhattan’s 12 Community Districts and shows which projects a simple selection rule chooses under a budget and two space limits. The outcomes are estimates from a planning prototype.

## Open the map

Download [the offline HTML file](manhattan-map/mce_eas_integrated_dashboard.html) with GitHub’s **Download raw file** button and open it in a browser. No notebook, server or network connection is needed to view it.

![Preview of estimated gain and budget curve](manhattan-map/results/integrated_dashboard/dashboard_preview.png)

Choose a district on the map or in the table. Use the budget slider or number field to compare 24 saved scenarios, from $25,000 through $600,000 in $25,000 increments **per district**. The initial setting is $250,000. Six map views show the current score, estimated score, gain, spending, number of units, and ground area used.

## Rebuild and check

Use a clean Python 3.12 environment in the repository root. The runtime dependencies below are for the integrated dashboard, not for the older street-network notebook.

~~~sh
python -m pip install -r manhattan-map/requirements-dashboard.txt
python manhattan-map/build_integrated_dashboard.py
python manhattan-map/check_dashboard.py
~~~

The builder reads the prepared inputs in this repository. It does not download the raw city data. The check compares saved files and embedded page data with a fresh computation, verifies district and project counts, enforces the resource limits, and compares the fixed energy medians against the district summary.

Expected for this input snapshot: **288 district results and 3,073 individual project selections** across the 24 independent runs. At $250,000, MN10 selects ten units, spends $90,390 and gains an estimated 4.823 points. Across the twelve districts the mean modeled gain reaches 5.921 points at $200,000 and stays at that level among the higher tiers tested.

## What the model does

- The baseline equally weights heat vulnerability (2023), canopy (2021), annual PM2.5 (2024) and the district median of available ENERGY STAR scores (2024 LL84). A blank property score is not a zero. Coverage describes the reporting sample.
- The selector repeatedly picks the available project with the largest estimated next gain per midpoint dollar. It checks cost, ground or roof capacity, and the three-unit cap for each project type. A repeat has 85% of the preceding unit’s gain. Ten percent of a project's raw gain counts toward the district score.
- The 50/50 sensitivity scenarios are a [separate analysis](manhattan-map/results/integrated_dashboard/score_sensitivity.csv). The dashboard uses the baseline, with no weighting switch. The CSV files are build outputs.
- The original proposal discussed integer programming and an equity constraint. The integrated prototype uses a greedy rule. It does not solve an exact optimization problem, redistribute money across districts or demonstrate real-world benefits.

## Files and evidence

| Component | Where to look |
| --- | --- |
| Final map, model settings, sources and outputs | [Dashboard guide](manhattan-map/README.md) |
| Property screening and district summaries | [Energy methods](Manhattan_Energy_Real_Data_Analysis/ENERGY_SCORE_METHOD.md) |
| Environmental inputs | [Twelve district rows](green_score_prototype/Manhattan_Community_Districts_Environmental_Data%20%281%29.csv) |
| Catalog | [Project workbook](manhattan-green-project-catalog/Manhattan_Green_Project_Catalog.xlsx) |
| Intervention experiments | [Greenscore Equation (6)](manhattan-green-project-catalog/Greenscore%20Equation%20%286%29.ipynb) |
| Results used for the report | [Budget scenarios, sensitivity and project selections](manhattan-map/results/integrated_dashboard/) |

Earlier experiments remain in the repository for context. Files labeled 2020 HVI or 2025 PM2.5 and synthetic test data are not the environmental input to the final dashboard.
