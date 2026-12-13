"""Check saved results against the dashboard, inputs and resource limits."""
from pathlib import Path
import json
import re
import numpy as np
import pandas as pd
import build_integrated_dashboard as app

HERE = Path(__file__).resolve().parent
DATA = HERE / 'results' / 'integrated_dashboard'
ENERGY = HERE.parent / 'Manhattan_Energy_Real_Data_Analysis' / 'results' / 'district_official_energy_score_for_map.csv'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def check():
    scores = app.shared.load_scores()
    catalog = app.shared.load_catalog()
    ids = [f'MN{i:02d}' for i in range(1, 13)]
    require(sorted(scores.District_ID) == ids, 'District IDs must be MN01–MN12, once each.')
    require(len(catalog) == catalog['Project ID'].nunique() == 10, 'Expected ten catalog projects.')
    energy = pd.read_csv(ENERGY).set_index('district_number').sort_index()
    require(energy.index.tolist() == list(range(1, 13)), 'Energy districts do not match.')
    np.testing.assert_allclose(energy.median_official_energy_star_score,
                               scores.set_index('District_ID').loc[ids].Energy_Score)
    np.testing.assert_allclose(100 * energy.official_score_records / energy.analysis_records,
                               energy.official_score_coverage_pct, atol=1e-5)
    result = app.score_sensitivity(scores)
    require((result.Baseline_rank != result.Option_2R_rank).sum() == 8, 'Unexpected sensitivity result.')
    mn10 = result.set_index('District_ID').loc['MN10']
    require(mn10[['Baseline_rank','Option_2_rank','Option_2R_rank']].tolist()==[11,7,6],
            'MN10 rank sequence changed.')
    pd.testing.assert_frame_equal(result,pd.read_csv(DATA/'score_sensitivity.csv'),check_dtype=False)
    runs, curve, summary, picks = app.build_payload(scores,catalog)
    require(list(runs) == [str(b) for b in range(25000,600001,25000)],'Expected 24 budgets.')
    require(all(sorted(case) == ids for case in runs.values()), 'Incomplete scenario.')
    for name, data in [('all_budget_district_results',summary), ('all_budget_selected_projects',picks),
                       ('budget_mean_curve',pd.DataFrame(curve)),
                       ('district_results_250000',summary.query('Budget == 250000')),
                       ('selected_projects_250000',picks.query('Budget == 250000'))]:
        pd.testing.assert_frame_equal(data.reset_index(drop=True), pd.read_csv(DATA/(name+'.csv')),
                                      check_dtype=False, rtol=0, atol=1e-7)
    keys = ['Budget','District_ID']
    groups = picks.groupby(keys)
    sm = summary.set_index(keys).sort_index()
    require(len(sm) == 288 and sm.index.is_unique,'Duplicate or missing budget-district row.')
    require(picks.groupby(keys+['Project_ID']).size().max() <= 3, 'Repeat cap exceeded.')
    np.testing.assert_array_equal(groups.size(),sm.Selected_Units)
    np.testing.assert_allclose(groups.Cost_Mid.sum(),sm.Money_Spent)
    np.testing.assert_allclose(sm.Money_Spent+sm.Budget_Remaining,sm.index.get_level_values(0))
    require((sm.Budget_Remaining>=0).all(), 'Budget exceeded.')
    for surface in ('Ground','Roof'):
        area = picks.loc[picks.Surface==surface].groupby(keys).SqFt_Used.sum().reindex(sm.index,fill_value=0)
        np.testing.assert_allclose(area,sm[surface+'_SqFt_Used'])
        require((area <= sm[surface+'_Cap_SqFt']).all(),surface+' capacity exceeded.')
    html = (HERE/'mce_eas_integrated_dashboard.html').read_text(encoding='utf-8')
    for key,value in [('SCENARIOS',runs),('SWEEP',curve)]:
        embedded = json.JSONDecoder().raw_decode(html.split(key+'=',1)[1])[0]
        require(embedded==value,key+' does not match the offline page.')
    require(sorted(re.findall(r'<path class="district" data-id="(MN\d+)"',html))==ids,
            'District paths do not match the data.')
    print(f'PASS: {len(runs)} budgets, {len(summary)} district results, {len(picks):,} selections.')
    print('Checked medians, coverage, sensitivity, spending, area, repeat counts, exports and embedded results.')


if __name__ == '__main__':
    check()

