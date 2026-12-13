"""Build the integrated MCE-EAS map and GreenScore intervention dashboard.

This ports the budget sweep, fixed-space catalog selection, and visual
comparisons from ``Greenscore Equation (6).ipynb`` into a standalone HTML
page.  The page does not require Jupyter or ipywidgets at presentation time.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import numpy as np
import pandas as pd

import build_green_score_catalog_map as shared


HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results" / "integrated_dashboard"
BUDGETS = list(range(25_000, 600_001, 25_000))
GROUND_FACTOR = 0.0003
ROOF_FACTOR = 0.0002


def district_capacity(district_id: str) -> tuple[float, float]:
    total = shared.AREA_SQMI[district_id] * 5280**2
    ground_base = total * (
        1 - shared.PARK_SHARE[district_id] - shared.BUILDING_SHARE[district_id]
    )
    return (
        ground_base * GROUND_FACTOR,
        total * shared.BUILDING_SHARE[district_id] * ROOF_FACTOR,
    )


def run_selection(
    scored: pd.DataFrame,
    catalog: pd.DataFrame,
    budget: float,
    max_units: int = 3,
    diminishing_return: float = 0.85,
    realism_scale: float = 0.10,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    picks: list[dict] = []
    summaries: list[dict] = []

    for _, district in scored.iterrows():
        district_id = district["District_ID"]
        ground_cap, roof_cap = district_capacity(district_id)
        rem_budget = float(budget)
        rem_ground = ground_cap
        rem_roof = roof_cap
        counts = {pid: 0 for pid in catalog["Project ID"]}
        district_picks: list[dict] = []

        while True:
            candidates = []
            for _, project in catalog.iterrows():
                pid = project["Project ID"]
                cost = float(project["Mid_Cost"])
                sqft = float(project["Required_SqFt"])
                surface = project["Surface_Type"]
                if counts[pid] >= max_units or cost <= 0 or cost > rem_budget:
                    continue
                if surface == "Ground" and sqft > rem_ground:
                    continue
                if surface == "Roof" and sqft > rem_roof:
                    continue
                gain = (
                    float(project["Raw_Score_Gain"])
                    * diminishing_return ** counts[pid]
                    * realism_scale
                )
                candidates.append((gain / cost, gain, cost, sqft, surface, project))

            if not candidates:
                break

            _, gain, cost, sqft, surface, project = max(candidates, key=lambda x: x[0])
            pid = project["Project ID"]
            counts[pid] += 1
            rem_budget -= cost
            if surface == "Ground":
                rem_ground -= sqft
            else:
                rem_roof -= sqft
            record = {
                "Budget": int(budget),
                "District_ID": district_id,
                "Project_ID": pid,
                "Project": project["Project / Intervention"],
                "Surface": surface,
                "Unit_Number": counts[pid],
                "Cost_Mid": round(cost, 2),
                "SqFt_Used": sqft,
                "Estimated_Score_Gain": round(gain, 4),
            }
            picks.append(record)
            district_picks.append(record)

        p = pd.DataFrame(district_picks)
        gain = float(p["Estimated_Score_Gain"].sum()) if not p.empty else 0.0
        ground_used = float(p.loc[p["Surface"] == "Ground", "SqFt_Used"].sum()) if not p.empty else 0.0
        roof_used = float(p.loc[p["Surface"] == "Roof", "SqFt_Used"].sum()) if not p.empty else 0.0
        spent = float(p["Cost_Mid"].sum()) if not p.empty else 0.0
        baseline = float(district["Green_Score"])
        hvi = int(district["HVI"])
        district_type = (
            "High Heat Vulnerability" if hvi >= 4
            else "Moderate Heat Vulnerability" if hvi == 3
            else "Lower Heat Vulnerability"
        )
        summaries.append({
            "Budget": int(budget),
            "District_ID": district_id,
            "District_Name": district["District_Name"],
            "District_Type": district_type,
            "HVI": hvi,
            "Canopy_Pct": round(float(district["Canopy_Pct"]), 2),
            "PM25": round(float(district["PM25"]), 2),
            "Energy_Score": round(float(district["Energy_Score"]), 2),
            "Baseline_Green_Score": round(baseline, 2),
            "Estimated_Gain": round(gain, 3),
            "Estimated_Resulting_Score": round(min(100.0, baseline + gain), 2),
            "Money_Spent": round(spent, 2),
            "Budget_Remaining": round(budget - spent, 2),
            "Selected_Units": int(len(p)),
            "Ground_Cap_SqFt": round(ground_cap, 1),
            "Ground_SqFt_Used": round(ground_used, 1),
            "Roof_Cap_SqFt": round(roof_cap, 1),
            "Roof_SqFt_Used": round(roof_used, 1),
        })

    return pd.DataFrame(picks), pd.DataFrame(summaries)


def grouped_projects(picks: pd.DataFrame) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for district_id, group in picks.groupby("District_ID"):
        grouped = (
            group.groupby(["Project_ID", "Project", "Surface"], as_index=False)
            .agg(
                Units=("Project_ID", "size"),
                Cost=("Cost_Mid", "sum"),
                SqFt=("SqFt_Used", "sum"),
                Gain=("Estimated_Score_Gain", "sum"),
            )
        )
        out[district_id] = grouped.round({"Cost": 2, "SqFt": 1, "Gain": 3}).to_dict("records")
    return out


def build_payload(scored: pd.DataFrame, catalog: pd.DataFrame):
    scenarios: dict[str, dict] = {}
    sweep_rows = []
    all_picks = []
    all_summaries = []
    for budget in BUDGETS:
        picks, summary = run_selection(scored, catalog, budget)
        project_map = grouped_projects(picks)
        scenario = {}
        for row in summary.to_dict("records"):
            district_id = row["District_ID"]
            row["projects"] = project_map.get(district_id, [])
            scenario[district_id] = row
        scenarios[str(budget)] = scenario
        sweep_rows.append({
            "Budget": budget,
            "Mean_Gain": round(float(summary["Estimated_Gain"].mean()), 4),
            "Mean_Spent": round(float(summary["Money_Spent"].mean()), 2),
            "Mean_Ground_Used": round(float(summary["Ground_SqFt_Used"].mean()), 2),
        })
        all_picks.append(picks)
        all_summaries.append(summary)

    return scenarios, sweep_rows, pd.concat(all_summaries), pd.concat(all_picks)


def render_html(
    scenarios: dict,
    sweep: list[dict],
    catalog: pd.DataFrame,
    paths: list[dict],
    viewbox: tuple[float, float, float, float],
) -> str:
    path_markup = "\n".join(
        f'<path class="district" data-id="{p["id"]}" d="{p["d"]}"><title>{p["id"]}</title></path>'
        for p in paths
    )
    catalog_payload = []
    for _, p in catalog.iterrows():
        catalog_payload.append({
            "id": p["Project ID"],
            "name": p["Project / Intervention"],
            "cost": round(float(p["Mid_Cost"]), 2),
            "gain": round(float(p["Raw_Score_Gain"]), 2),
            "sqft": round(float(p["Required_SqFt"]), 1),
            "surface": p["Surface_Type"],
        })
    min_x, min_y, width, height = viewbox
    template = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MCE-EAS Integrated GreenScore Dashboard</title>
<style>
:root{--ink:#15211a;--muted:#647168;--line:#d7ded9;--paper:#fff;--panel:#f4f7f5;--green:#176a49;--blue:#3d6f9f;--orange:#c46828}
*{box-sizing:border-box}body{margin:0;background:#edf1ee;color:var(--ink);font:15px/1.4 Arial,Helvetica,sans-serif}header{padding:18px 26px;background:#fff;border-bottom:1px solid var(--line)}h1{margin:0;font-size:25px}header p{margin:3px 0 0;color:var(--muted)}
.warning{margin:14px 20px 0;padding:10px 13px;background:#fff6dc;border:1px solid #e4ca76;border-radius:9px;font-size:13px}.controls{margin:14px 20px;background:#fff;border:1px solid var(--line);border-radius:11px;padding:14px 16px;display:grid;grid-template-columns:1fr 190px 250px;gap:16px;align-items:end}.controls label{display:block;font-size:12px;font-weight:bold;color:var(--muted);margin-bottom:4px}input[type=range]{width:100%;accent-color:var(--green)}input[type=number],select{width:100%;padding:8px 9px;border:1px solid #aeb9b2;border-radius:7px;font:inherit;background:#fff}.budget-readout{font-size:25px;font-weight:bold;color:var(--green)}
.main{display:grid;grid-template-columns:minmax(480px,1.1fr) minmax(360px,.9fr);gap:15px;padding:0 20px}.card{background:#fff;border:1px solid var(--line);border-radius:11px;box-shadow:0 2px 5px #1a2a2008}.map-card{padding:14px}#map{width:100%;height:610px;background:#fafbfa;border:1px solid var(--line);border-radius:8px}.district{stroke:#26352d;stroke-width:1.2;vector-effect:non-scaling-stroke;cursor:pointer}.district:hover,.district.active{stroke:#000;stroke-width:3}.legend{display:flex;align-items:center;gap:8px;margin-top:9px;color:var(--muted);font-size:12px}.ramp{height:10px;flex:1;max-width:260px;border-radius:6px;background:linear-gradient(90deg,#f1f5f2,#91c5ad,#176a49)}
.detail{padding:18px}.detail h2{font-size:23px;margin:0}.sub{color:var(--muted);margin:2px 0 14px}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.stat{background:var(--panel);border-radius:8px;padding:10px}.stat small{display:block;color:var(--muted);font-weight:bold;text-transform:uppercase;font-size:10px}.stat b{display:block;font-size:20px;margin-top:2px}.kv{display:grid;grid-template-columns:1fr auto;gap:6px 12px;border-top:1px solid var(--line);padding-top:10px}.kv div:nth-child(even){font-weight:bold;text-align:right}.detail h3{font-size:15px;margin:18px 0 8px}.projects{max-height:255px;overflow:auto;border:1px solid var(--line);border-radius:8px}.project{padding:8px 10px;border-bottom:1px solid var(--line)}.project:last-child{border:0}.project strong{display:block}.project small{color:var(--muted)}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:15px;padding:15px 20px}.chart{padding:15px}.chart h2{font-size:17px;margin:0 0 2px}.chart p{font-size:12px;color:var(--muted);margin:0 0 8px}.chart svg{width:100%;height:330px;border-top:1px solid #eef1ef}.table-card{margin:0 20px 22px;padding:14px;overflow:auto}.table-card h2{font-size:18px;margin:0 0 8px}table{width:100%;border-collapse:collapse;min-width:900px}th,td{padding:8px 9px;border-bottom:1px solid var(--line);text-align:right}th{font-size:11px;background:var(--panel)}th:nth-child(-n+2),td:nth-child(-n+2){text-align:left}tbody tr{cursor:pointer}tbody tr:hover{background:#f2f7f4}footer{padding:0 22px 24px;color:var(--muted);font-size:12px}
.axis{stroke:#718078;stroke-width:1}.grid{stroke:#e5ebe7;stroke-width:1}.line{fill:none;stroke:var(--green);stroke-width:3}.dot{fill:var(--green)}.current{stroke:var(--orange);stroke-width:2;stroke-dasharray:4 4}.label{font-size:10px;fill:#657269}.lift-base{fill:#7890a5}.lift-result{fill:#1b9e77}.lift-link{stroke:#c9d2cc;stroke-width:3}
@media(max-width:950px){.controls{grid-template-columns:1fr 150px}.controls>div:first-child{grid-column:1/-1}.main,.charts{grid-template-columns:1fr}#map{height:520px}}
</style></head><body>
<header><h1>MCE-EAS Manhattan GreenScore Dashboard</h1><p>Map, fixed-space budget test, Green Catalog intervention selection, and visual comparisons</p></header>
<div class="warning"><strong>Planning prototype:</strong> Costs, score gains, usable-space estimates, and selected projects are test assumptions. They are not validated forecasts or final recommendations.</div>
<section class="controls">
 <div><label for="budget-slider">District budget</label><input id="budget-slider" type="range" min="25000" max="600000" step="25000" value="250000"><div class="budget-readout" id="budget-readout">$250,000</div></div>
 <div><label for="budget-input">Budget input ($)</label><input id="budget-input" type="number" min="25000" max="600000" step="25000" value="250000"></div>
 <div><label for="metric">Map value</label><select id="metric"><option value="Baseline_Green_Score">Current Green Score</option><option value="Estimated_Resulting_Score">Estimated post-intervention score</option><option value="Estimated_Gain">Estimated score gain</option><option value="Money_Spent">Money spent</option><option value="Selected_Units">Selected project units</option><option value="Ground_SqFt_Used">Ground space used</option></select></div>
</section>
<main class="main"><section class="card map-card"><svg id="map" viewBox="VIEWBOX">PATHS</svg><div class="legend"><span id="lmin">0</span><div class="ramp"></div><span id="lmax">100</span><span id="llabel">Current Green Score</span></div></section>
<aside class="card detail"><h2 id="title">MN10 · Harlem</h2><div class="sub" id="dtype"></div><div class="stats"><div class="stat"><small>Current</small><b id="baseline">—</b></div><div class="stat"><small>Estimated gain</small><b id="gain">—</b></div><div class="stat"><small>Estimated result</small><b id="result">—</b></div></div>
<h3>Selection summary</h3><div class="kv"><div>Selected project units</div><div id="units">—</div><div>Money spent / budget</div><div id="money">—</div><div>Ground used / cap</div><div id="ground">—</div><div>Roof used / cap</div><div id="roof">—</div></div><h3>Selected projects</h3><div class="projects" id="projects"></div></aside></main>
<section class="charts"><div class="card chart"><h2>Mean estimated gain across budgets</h2><p>All 12 districts, with fixed ground and roof capacity.</p><svg id="budget-chart" viewBox="0 0 640 330"></svg></div><div class="card chart"><h2>Current vs. estimated score</h2><p>District comparison at the selected budget.</p><svg id="lift-chart" viewBox="0 0 640 330"></svg></div></section>
<section class="card table-card"><h2>District results at <span id="table-budget">$250,000</span></h2><table><thead><tr><th>District</th><th>Name</th><th>Current</th><th>Gain</th><th>Estimated result</th><th>Units</th><th>Spent</th><th>Ground used</th><th>Roof used</th></tr></thead><tbody id="tbody"></tbody></table></section>
<footer>Model settings from the latest notebook: ground retrofit factor 0.0003, roof factor 0.0002, maximum three units per project, diminishing return 0.85, score-gain scale 0.10, and greedy selection by estimated gain per midpoint dollar. Inputs combine canopy 2021, HVI 2023, PM2.5 2024, and 2024 district median ENERGY STAR scores.</footer>
<script>
const SCENARIOS=SCENARIO_JSON,SWEEP=SWEEP_JSON,CATALOG=CATALOG_JSON;
const slider=document.getElementById('budget-slider'),input=document.getElementById('budget-input'),metric=document.getElementById('metric');let budget=250000,selected='MN10';
const labels={Baseline_Green_Score:'Current Green Score',Estimated_Resulting_Score:'Estimated post-intervention score',Estimated_Gain:'Estimated score gain',Money_Spent:'Money spent ($)',Selected_Units:'Selected project units',Ground_SqFt_Used:'Ground space used (sq ft)'};
const fmt=(n,d=0)=>Number(n).toLocaleString(undefined,{minimumFractionDigits:d,maximumFractionDigits:d});const data=()=>SCENARIOS[String(budget)];
function clampBudget(v){v=Math.max(25000,Math.min(600000,Number(v)||250000));return Math.round(v/25000)*25000}
function color(v,min,max){const t=max===min?.55:Math.max(0,Math.min(1,(v-min)/(max-min))),a=[241,245,242],b=[23,106,73];return `rgb(${a.map((x,i)=>Math.round(x+(b[i]-x)*t)).join(',')})`}
function update(){slider.value=budget;input.value=budget;document.getElementById('budget-readout').textContent='$'+fmt(budget);document.getElementById('table-budget').textContent='$'+fmt(budget);updateMap();updateDetail();updateTable();drawBudgetChart();drawLiftChart()}
function updateMap(){const key=metric.value,ds=data(),vals=Object.values(ds).map(d=>Number(d[key])),min=Math.min(...vals),max=Math.max(...vals);document.getElementById('lmin').textContent=fmt(min,key.includes('Score')||key==='Estimated_Gain'?1:0);document.getElementById('lmax').textContent=fmt(max,key.includes('Score')||key==='Estimated_Gain'?1:0);document.getElementById('llabel').textContent=labels[key];document.querySelectorAll('.district').forEach(p=>{const id=p.dataset.id,v=Number(ds[id][key]);p.style.fill=color(v,min,max);p.classList.toggle('active',id===selected);p.querySelector('title').textContent=`${id}: ${labels[key]} ${fmt(v,key.includes('Score')||key==='Estimated_Gain'?2:0)}`})}
function updateDetail(){const d=data()[selected];document.getElementById('title').textContent=`${selected} · ${d.District_Name}`;document.getElementById('dtype').textContent=`${d.District_Type} · HVI ${d.HVI}`;document.getElementById('baseline').textContent=fmt(d.Baseline_Green_Score,2);document.getElementById('gain').textContent='+'+fmt(d.Estimated_Gain,3);document.getElementById('result').textContent=fmt(d.Estimated_Resulting_Score,2);document.getElementById('units').textContent=d.Selected_Units;document.getElementById('money').textContent=`$${fmt(d.Money_Spent)} / $${fmt(d.Budget)}`;document.getElementById('ground').textContent=`${fmt(d.Ground_SqFt_Used)} / ${fmt(d.Ground_Cap_SqFt)} sq ft`;document.getElementById('roof').textContent=`${fmt(d.Roof_SqFt_Used)} / ${fmt(d.Roof_Cap_SqFt)} sq ft`;document.getElementById('projects').innerHTML=d.projects.length?d.projects.map(p=>`<div class="project"><strong>${p.Project_ID} · ${p.Project}</strong><small>${p.Units} unit${p.Units===1?'':'s'} · ${p.Surface} · ${fmt(p.SqFt)} sq ft · $${fmt(p.Cost)} · estimated gain +${fmt(p.Gain,3)}</small></div>`).join(''):'<div class="project">No project fits this budget and the current space limits.</div>'}
function updateTable(){const ds=data();document.getElementById('tbody').innerHTML=Object.keys(ds).sort().map(id=>{const d=ds[id];return `<tr data-id="${id}"><td><strong>${id}</strong></td><td>${d.District_Name}</td><td>${fmt(d.Baseline_Green_Score,2)}</td><td>+${fmt(d.Estimated_Gain,3)}</td><td>${fmt(d.Estimated_Resulting_Score,2)}</td><td>${d.Selected_Units}</td><td>$${fmt(d.Money_Spent)}</td><td>${fmt(d.Ground_SqFt_Used)} sq ft</td><td>${fmt(d.Roof_SqFt_Used)} sq ft</td></tr>`}).join('');document.querySelectorAll('#tbody tr').forEach(r=>r.onclick=()=>{selected=r.dataset.id;updateMap();updateDetail()})}
function el(name,attrs={}){const e=document.createElementNS('http://www.w3.org/2000/svg',name);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,v);return e}
function text(svg,x,y,s,cls='label',anchor='start'){const t=el('text',{x,y,class:cls,'text-anchor':anchor});t.textContent=s;svg.appendChild(t)}
function drawBudgetChart(){const svg=document.getElementById('budget-chart');svg.innerHTML='';const W=640,H=330,L=55,R=18,T=18,B=42,maxY=Math.max(...SWEEP.map(x=>x.Mean_Gain))*1.08,x=b=>L+(b-25000)/(600000-25000)*(W-L-R),y=v=>H-B-v/maxY*(H-T-B);for(let i=0;i<=4;i++){const yy=T+i*(H-T-B)/4;svg.appendChild(el('line',{x1:L,y1:yy,x2:W-R,y2:yy,class:'grid'}));text(svg,L-7,yy+3,fmt(maxY*(1-i/4),1),'label','end')}svg.appendChild(el('line',{x1:L,y1:H-B,x2:W-R,y2:H-B,class:'axis'}));let d=SWEEP.map((r,i)=>`${i?'L':'M'}${x(r.Budget)},${y(r.Mean_Gain)}`).join(' ');svg.appendChild(el('path',{d,class:'line'}));SWEEP.forEach(r=>svg.appendChild(el('circle',{cx:x(r.Budget),cy:y(r.Mean_Gain),r:r.Budget===budget?6:3,class:'dot'})));svg.appendChild(el('line',{x1:x(budget),y1:T,x2:x(budget),y2:H-B,class:'current'}));[25000,150000,300000,450000,600000].forEach(b=>text(svg,x(b),H-B+18,'$'+b/1000+'k','label','middle'));text(svg,W/2,H-6,'District budget','label','middle');text(svg,x(budget)+5,T+12,`Selected: $${fmt(budget)}`)}
function drawLiftChart(){const svg=document.getElementById('lift-chart');svg.innerHTML='';const ds=Object.values(data()).sort((a,b)=>a.Estimated_Resulting_Score-b.Estimated_Resulting_Score),W=640,H=330,L=58,R=42,T=14,B=25,x=v=>L+(v-35)/(100-35)*(W-L-R),step=(H-T-B)/ds.length;for(let v=40;v<=100;v+=10){svg.appendChild(el('line',{x1:x(v),y1:T,x2:x(v),y2:H-B,class:'grid'}));text(svg,x(v),H-7,String(v),'label','middle')}ds.forEach((r,i)=>{const yy=T+step*(i+.5);svg.appendChild(el('line',{x1:x(r.Baseline_Green_Score),y1:yy,x2:x(r.Estimated_Resulting_Score),y2:yy,class:'lift-link'}));svg.appendChild(el('circle',{cx:x(r.Baseline_Green_Score),cy:yy,r:4,class:'lift-base'}));svg.appendChild(el('circle',{cx:x(r.Estimated_Resulting_Score),cy:yy,r:5,class:'lift-result'}));text(svg,L-7,yy+3,r.District_ID,'label','end');text(svg,x(r.Estimated_Resulting_Score)+7,yy+3,'+'+fmt(r.Estimated_Gain,1))})}
slider.oninput=e=>{budget=Number(e.target.value);update()};input.onchange=e=>{budget=clampBudget(e.target.value);update()};metric.onchange=updateMap;document.querySelectorAll('.district').forEach(p=>p.onclick=()=>{selected=p.dataset.id;updateMap();updateDetail()});update();
</script></body></html>'''
    return (
        template.replace("VIEWBOX", f"{min_x} {min_y} {width} {height}")
        .replace("PATHS", path_markup)
        .replace("SCENARIO_JSON", json.dumps(scenarios, ensure_ascii=False))
        .replace("SWEEP_JSON", json.dumps(sweep, ensure_ascii=False))
        .replace("CATALOG_JSON", json.dumps(catalog_payload, ensure_ascii=False))
    )



def score_sensitivity(scores):
    """Compare report weighting scenarios separately from the baseline map."""
    h, c, a, e = [scores[k] for k in ['Heat_Score','Canopy_Score','Air_Score','Energy_Score']]
    alternative = (0.1*h + 0.2*(scores.Canopy_Pct * 100 / 30).clip(upper=100)
                   + 0.2*100*(14-scores.PM25)/8.5 + 0.5*e)
    test = pd.DataFrame({'Baseline':scores.Green_Score,'Option_1':(h+c+a)/6+e/2,
                         'Option_2':.1*h+.2*c+.2*a+.5*e,'Option_2R':alternative})
    ranks = test.rank(ascending=False,method='min').astype(int)
    result = pd.concat([scores.District_ID,test.round(6),ranks.add_suffix('_rank')],axis=1)
    return result


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    scored = shared.load_scores()
    catalog = shared.load_catalog()
    scenarios, sweep, summaries, picks = build_payload(scored, catalog)
    geojson = shared.load_manhattan_geojson()
    paths, viewbox = shared.build_svg_paths(geojson)
    page = render_html(scenarios, sweep, catalog, paths, viewbox)
    (HERE / "mce_eas_integrated_dashboard.html").write_text(page, encoding="utf-8")
    score_sensitivity(scored).to_csv(RESULTS / "score_sensitivity.csv", index=False)
    pd.DataFrame(sweep).to_csv(RESULTS / "budget_mean_curve.csv", index=False)
    summaries.to_csv(RESULTS / "all_budget_district_results.csv", index=False)
    picks.to_csv(RESULTS / "all_budget_selected_projects.csv", index=False)
    summaries[summaries["Budget"] == 250_000].to_csv(RESULTS / "district_results_250000.csv", index=False)
    picks[picks["Budget"] == 250_000].to_csv(RESULTS / "selected_projects_250000.csv", index=False)
    print("Built", HERE / "mce_eas_integrated_dashboard.html")
    current = summaries[summaries["Budget"] == 250_000]
    print(current[["District_ID", "Estimated_Gain", "Selected_Units", "Money_Spent"]].to_string(index=False))


if __name__ == "__main__":
    main()
