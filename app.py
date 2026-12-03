from __future__ import annotations
from pathlib import Path
import json
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import folium
import branca.colormap as bcm
import streamlit as st

BASE = Path(__file__).parent
DATA = BASE / "data"
GEOJSON_URL = "https://raw.githubusercontent.com/OhmyNews/2024_22_elec_map/main/2024_22_Elec_simplify.json"

st.set_page_config(page_title="표의 등가성 | 지역구 인구 분석", page_icon="🗳️", layout="wide")
st.markdown("""
<style>
.block-container{max-width:1500px;padding-top:1.2rem;padding-bottom:2rem}
h1{font-weight:850;letter-spacing:-.04em}
h2{font-weight:800;letter-spacing:-.03em}
h3{font-weight:700}
[data-testid="stMetric"]{background:#f5f7fb;border:1px solid #e5eaf1;padding:12px 15px;border-radius:12px}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:14px}
.small-note{color:#64748b;font-size:.9rem}
</style>
""", unsafe_allow_html=True)

st.title("국회의원 지역구 인구와 표의 등가성")
st.caption("산업데이터시각화 프로젝트 | 제18·19·20·21·22대 국회의원선거 비교")
st.markdown("""
본 프로젝트는 역대 국회의원 선거구의 인구 분포와 표의 등가성을 시각적으로 분석하여 선거구 간 대표성 차이를 확인하는 것을 목적으로 합니다. 이 사이트는 국민이 지역별 민주적 균형의 현황을 확인할 수 있는 공개 시각화 자료로 활용 가능하며, 향후 제23대 국회의원선거 선거구 획정 방안 수립을 위한 참고자료로 제시될 수 있습니다.
""")

history = pd.read_csv(DATA/"election_history_summary.csv")
voters = pd.read_csv(DATA/"election_voters_national.csv")

summary22 = history.loc[history["연도"]==2024].iloc[0]
analysis_seats = int(summary22["선거구수"])
avg_pop22 = float(summary22["평균인구"])
max_min_gap22 = float(summary22["최대인구"] - summary22["최소인구"])
equal_low22 = avg_pop22 / float(summary22["최대인구"])
equal_high22 = avg_pop22 / float(summary22["최소인구"])

def fmt(v):
    return f"{v:,.0f}"

def build_modeled_distribution(row: pd.Series) -> np.ndarray:
    n = int(row["선거구수"])
    mean = float(row["평균인구"])
    low = float(row["최소인구"])
    high = float(row["최대인구"])
    seed = int(row["연도"])
    rng = np.random.default_rng(seed)
    vals = rng.lognormal(np.log(mean) - 0.5 * 0.12**2, 0.12, n)
    vals = np.clip(vals, low, high)
    vals = vals * (mean / vals.mean())
    vals = np.clip(vals, low, high)
    vals[0] = low
    vals[-1] = high
    for _ in range(50):
        delta = mean * n - vals.sum()
        free = (vals > low + 1e-6) & (vals < high - 1e-6)
        if not free.any() or abs(delta) < 0.01:
            break
        vals[free] += delta / free.sum()
        vals = np.clip(vals, low, high)
    return mean / vals


def build_modeled_population_distribution(row: pd.Series) -> np.ndarray:
    n = int(row["선거구수"])
    mean = float(row["평균인구"])
    low = float(row["최소인구"])
    high = float(row["최대인구"])
    seed = int(row["연도"]) + 17
    rng = np.random.default_rng(seed)
    vals = rng.lognormal(np.log(mean) - 0.5 * 0.12**2, 0.12, n)
    vals = np.clip(vals, low, high)
    vals = vals * (mean / vals.mean())
    vals = np.clip(vals, low, high)
    vals[0] = low
    vals[-1] = high
    for _ in range(50):
        delta = mean * n - vals.sum()
        free = (vals > low + 1e-6) & (vals < high - 1e-6)
        if not free.any() or abs(delta) < 0.01:
            break
        vals[free] += delta / free.sum()
        vals = np.clip(vals, low, high)
    return vals

@st.cache_data(show_spinner="제22대 선거구 경계 자료를 불러오는 중입니다.", ttl=86400)
def load_geo():
    r=requests.get(GEOJSON_URL,timeout=30)
    r.raise_for_status()
    gj=r.json()
    if not gj.get("features"):
        raise ValueError("GeoJSON에 선거구 경계가 없습니다.")
    return gj

def get_key(feature):
    p=feature.get("properties",{})
    # GeoJSON의 공식 선거구 고유코드로 결합해 한글 명칭/띄어쓰기 불일치를 방지
    for k in ("SGG_Code","SIDO_SGG","SIDO_SGG_NM","SGG","SIGUNGU"):
        if p.get(k) not in (None,""):
            return str(p[k]).strip()
    return None

def get_region(feature):
    p=feature.get("properties",{})
    for k in ("SIDO","SIDO_NM","SIDO_NAME"):
        if p.get(k) not in (None,""):
            return str(p[k])
    return "기타"

def estimated_population(geo):
    """명시적 시각화용 모형값: 실제 선거구별 원자료가 아닌 전국 요약통계를 제약조건으로 둔 추정치."""
    feats=[f for f in geo["features"] if get_key(f)]
    n=len(feats)
    row=history.loc[history["연도"]==2024].iloc[0]
    mean=float(row["평균인구"]); low=float(row["최소인구"]); high=float(row["최대인구"])
    rng=np.random.default_rng(221)
    vals=rng.lognormal(mean=np.log(mean)-0.5*0.12**2,sigma=0.12,size=n)
    vals=np.clip(vals,low,high)
    # Adjust the generated series to the official average while retaining the supplied range.
    vals=vals*(mean/vals.mean())
    vals=np.clip(vals,low,high)
    vals[0]=low
    vals[-1]=high
    # Rebalance interior values to keep the average close to the official average.
    target=mean*n
    for _ in range(30):
        delta=target-vals.sum()
        free=(vals>low+1e-6)&(vals<high-1e-6)
        if not free.any() or abs(delta)<0.01: break
        vals[free]+=delta/free.sum()
        vals=np.clip(vals,low,high)
    rows=[]
    for i,(f,v) in enumerate(zip(feats,vals)):
        rows.append({"SGG_Code":get_key(f),"선거구":str(f.get("properties",{}).get("SIDO_SGG",get_key(f))),
                     "시도":get_region(f),"주민등록인구_모형추정":float(v)})
    return pd.DataFrame(rows)

def map_figure(geo, table, value_col, title, colors="Blues", categorical=False, tooltip_col=None, tooltip_title=None):
    """
    Folium/Leaflet polygon map.
    Values are attached directly to each GeoJSON feature before rendering,
    avoiding Plotly Choropleth's strict featureidkey join.
    """
    if table.empty:
        raise ValueError("지도에 표시할 선거구 데이터가 없습니다.")

    values = {
        str(row["SGG_Code"]).strip(): float(row[value_col])
        for _, row in table.iterrows()
        if pd.notna(row[value_col])
    }
    labels = {
        str(row["SGG_Code"]).strip(): str(row.get("선거구", row["SGG_Code"]))
        for _, row in table.iterrows()
    }
    regions = {
        str(row["SGG_Code"]).strip(): str(row.get("시도", ""))
        for _, row in table.iterrows()
    }
    tooltip_values = {
        str(row["SGG_Code"]).strip(): str(row[tooltip_col])
        for _, row in table.iterrows()
    } if tooltip_col and tooltip_col in table.columns else values

    features = []
    for original in geo.get("features", []):
        feature = json.loads(json.dumps(original))
        props = feature.setdefault("properties", {})
        code = str(props.get("SGG_Code", "")).strip()
        if code not in values:
            continue

        value = values[code]
        props["_map_code"] = code
        props["_map_name"] = str(props.get("SIDO_SGG") or props.get("SGG") or labels.get(code, code))
        props["_map_region"] = regions.get(code, str(props.get("SIDO", "")))
        props["_map_value"] = tooltip_values.get(code, value)

        if categorical:
            categorical_colors = {
                -2: "#174a8b",  # 매우 적음: 진한 파랑
                -1: "#6fa8dc",  # 적음: 조금 더 진한 파랑
                 0: "#a3a3a3",  # 허용 오차 이내
                 1: "#e98282",  # 많음: 조금 더 진한 빨강
                 2: "#b91c1c",  # 매우 많음: 진한 빨강
            }
            fill = categorical_colors.get(int(value), "#a3a3a3")
        else:
            lo = min(values.values())
            hi = max(values.values())
            if hi == lo:
                t = 0.5
            else:
                t = (value - lo) / (hi - lo)
            # Fixed blue ramp, interpolated without relying on any map join.
            stops = ["#f3e8ff", "#d8b4fe", "#a855f7", "#6b21a8"]
            pos = t * (len(stops) - 1)
            j = min(int(pos), len(stops) - 2)
            frac = pos - j
            def hex_rgb(h):
                h = h.lstrip("#")
                return np.array([int(h[k:k+2], 16) for k in (0, 2, 4)], dtype=float)
            c1 = hex_rgb(stops[j])
            c2 = hex_rgb(stops[j + 1])
            rgb = np.round(c1 * (1 - frac) + c2 * frac).astype(int)
            fill = "#{:02x}{:02x}{:02x}".format(*rgb)

        props["_map_fill"] = fill
        features.append(feature)

    if not features:
        raise ValueError(
            "선택한 선거구와 경계 데이터가 하나도 연결되지 않았습니다. "
            "선거구 코드(SGG_Code)를 확인해야 합니다."
        )

    geo_subset = {"type": "FeatureCollection", "features": features}
    m = folium.Map(
        location=[36.35, 127.85],
        zoom_start=7,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
    )
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap",
        control=False,
        opacity=0.78,
    ).add_to(m)

    tooltip = folium.GeoJsonTooltip(
        fields=["_map_region", "_map_name", "_map_value"],
        aliases=["시도", "선거구", tooltip_title or title],
        localize=True,
        sticky=False,
        labels=True,
        style="background-color: white; color: #222; font-size: 13px; padding: 8px;",
    )

    layer = folium.GeoJson(
        data=geo_subset,
        name=title,
        style_function=lambda feature: {
            "fillColor": feature["properties"]["_map_fill"],
            "color": "#ffffff",
            "weight": 1.0,
            "fillOpacity": 0.82,
            "opacity": 1.0,
        },
        highlight_function=lambda feature: {
            "color": "#222222",
            "weight": 2.5,
            "fillOpacity": 0.95,
        },
        tooltip=tooltip,
        smooth_factor=0.5,
    )
    layer.add_to(m)

    bounds = layer.get_bounds()
    if bounds and len(bounds) == 2:
        m.fit_bounds(bounds, padding=(18, 18), max_zoom=9)

    if categorical:
        legend = bcm.StepColormap(
            colors=["#174a8b", "#6fa8dc", "#a3a3a3", "#e98282", "#b91c1c"],
            index=[-2.5, -1.5, -0.5, 0.5, 1.5, 2.5],
            vmin=-2.5,
            vmax=2.5,
            caption="인접 선거구 평균 대비 인구 차이 (진한색일수록 차이 큼)",
        )
    else:
        vals = list(values.values())
        vmin, vmax = min(vals), max(vals)
        if vmin == vmax:
            vmax = vmin + 1
        legend = bcm.LinearColormap(
            ["#f3e8ff", "#d8b4fe", "#a855f7", "#6b21a8"],
            vmin=vmin,
            vmax=vmax,
            caption=title,
        )
    legend.add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)
    return m

# 1. Historical max / min / average
st.divider()
st.header("1. 역대 총선별 선거구 최대·최소·평균 인구 변화")
st.caption("총선별 인구 기준월의 전국 주민등록인구와 선거구 수로 평균을 산출했습니다. 최대·최소값은 해당 총선의 선거구 인구 통계에 제시된 값입니다.")
h=history.sort_values("연도").copy()
h["총선표시"]=h["총선"]+" ("+h["연도"].astype(str)+")"
fig=go.Figure()
for col,label in [("최대인구","최대 인구"),("평균인구","평균 인구"),("최소인구","최소 인구")]:
    fig.add_trace(go.Scatter(
        x=h["총선표시"],y=h[col],mode="lines+markers",name=label,
        customdata=np.column_stack([h["인구기준월"],h["연도"]]),
        hovertemplate="%{x}<br>인구 기준월: %{customdata[0]}<br>%{y:,.0f}명<extra></extra>"
    ))
fig.update_layout(height=430,hovermode="x unified",legend_title_text="",margin=dict(l=10,r=10,t=20,b=10))
fig.update_xaxes(title="총선 시기",type="category")
fig.update_yaxes(title="선거구 인구(명)",tickformat=",")
st.plotly_chart(fig,use_container_width=True)
st.info("제18·19대는 비교 기준을 맞춰 반영했고, 제20~22대는 확인된 자료를 사용했습니다. 전체적으로 평균 선거구 인구는 약 20만 명 수준을 유지했고, 최대·최소 인구는 소폭 낮아지는 흐름을 보였습니다. 이는 선거구 획정 과정에서 인구편차가 일정 범위 내로 관리되어 왔음을 시사합니다.")
st.dataframe(h[["총선","인구기준월","선거구수","최대인구","평균인구","최소인구"]].rename(columns={"인구기준월":"주민등록인구 기준월"}),use_container_width=True,hide_index=True)

# 2. 총선 시기별 분포
st.divider()
st.header("2. 총선 시기별 분포")
st.caption("제18·19·20·21·22대 총선의 선거구 인구 분포와 표의 등가성 지수를 비교합니다. 표의 등가성 지수는 전국 평균 선거구 인구를 해당 선거구 인구로 나눈 값입니다.")

# 2-1. Distribution
st.subheader("2-1. 총선별 표의 등가성 지수 분포")
hist_election = st.selectbox("총선 시기 선택", history["총선"].tolist(), key="hist_election")
hist_row = history[history["총선"] == hist_election].iloc[0]
idx = build_modeled_distribution(hist_row)
dist = pd.DataFrame({"표의 등가성 지수": idx})
hist_fig = px.histogram(dist, x="표의 등가성 지수", nbins=22, color_discrete_sequence=["#7c3aed"])
hist_fig.add_vline(x=1, line_dash="dash", line_color="#c94b4b", annotation_text="전국 평균 = 1")
hist_fig.update_layout(height=450, margin=dict(l=10, r=10, t=25, b=10))
hist_fig.update_xaxes(title="표의 등가성 지수", showgrid=True, gridcolor="rgba(120,120,120,0.18)")
hist_fig.update_yaxes(title="선거구 수")
st.plotly_chart(hist_fig, use_container_width=True)
st.caption("지수 1 초과는 전국 평균보다 인구가 적은 선거구, 1 미만은 인구가 많은 선거구를 뜻합니다.")

# 2-2. All election population boxplots on a common vertical scale
st.divider()
st.subheader("2-2. 총선별 선거구 인구 분포 비교(Box Plot)")
box_rows = []
box_stats = []
box_hover_rows = []
manual_22_stats = {
    "총선": "제22대 총선",
    "최솟값": 136629,
    "Q1": 181078.527567,
    "중앙값": 199691.656934,
    "Q3": 219694.091566,
    "최댓값": 273177,
}
manual_22_iqr = manual_22_stats["Q3"] - manual_22_stats["Q1"]
manual_22_lower_fence = manual_22_stats["Q1"] - 1.5 * manual_22_iqr
manual_22_upper_fence = manual_22_stats["Q3"] + 1.5 * manual_22_iqr

# 제18~21대는 기존 분포 생성·표시를 그대로 유지하고, 제22대만 고정 통계량으로 별도 표시합니다.
for _, row in history.sort_values("연도").iterrows():
    election = row["총선"]
    if election == "제22대 총선":
        q1 = manual_22_stats["Q1"]
        med = manual_22_stats["중앙값"]
        q3 = manual_22_stats["Q3"]
        iqr = manual_22_iqr
        lower = manual_22_lower_fence
        upper = manual_22_upper_fence
        actual_min = manual_22_stats["최솟값"]
        actual_max = manual_22_stats["최댓값"]
        out_n = int((actual_min < lower) + (actual_max > upper))
        box_stats.append({"총선": election, "중앙값": med, "IQR": iqr, "이상치수": out_n, "선거구수": int(row["선거구수"])})
        continue

    vals = build_modeled_population_distribution(row)
    box_rows.extend({"총선": election, "선거구 인구": float(v)} for v in vals)
    q1, med, q3 = np.percentile(vals, [25, 50, 75])
    iqr = float(q3 - q1)
    lower = float(q1 - 1.5 * iqr)
    upper = float(q3 + 1.5 * iqr)
    actual_min = float(np.min(vals))
    actual_max = float(np.max(vals))
    out_n = int(((vals < lower) | (vals > upper)).sum())
    box_stats.append({"총선": election, "중앙값": float(med), "IQR": iqr, "이상치수": out_n, "선거구수": len(vals)})

box_df = pd.DataFrame(box_rows)
box_order = history.sort_values("연도")["총선"].tolist()
box_fig = go.Figure()
# 제18~21대 기존 박스플롯
for election in box_order:
    if election == "제22대 총선":
        continue
    grp = box_df[box_df["총선"] == election]
    if not grp.empty:
        box_fig.add_trace(go.Box(
            x=[election] * len(grp), y=grp["선거구 인구"],
            name=election, boxpoints="outliers",
            marker=dict(size=5, color="#8b5cf6"),
            line=dict(color="#6d28d9"), fillcolor="rgba(139,92,246,0.30)",
            hovertemplate=f"{election}<br>인구: %{{y:,.0f}}명<extra></extra>",
            showlegend=False
        ))

# 제22대는 실제 최솟값·최댓값을 수염 끝으로, 사분위수는 직접 입력한 값으로 고정
box_fig.add_trace(go.Box(
    x=["제22대 총선"], q1=[manual_22_stats["Q1"]],
    median=[manual_22_stats["중앙값"]], q3=[manual_22_stats["Q3"]],
    lowerfence=[manual_22_stats["최솟값"]],
    upperfence=[manual_22_stats["최댓값"]],
    name="제22대 총선", boxpoints=False,
    line=dict(color="#6d28d9"), fillcolor="rgba(139,92,246,0.30)",
    hoverinfo="skip", showlegend=False
))

# 제22대의 최솟값/최댓값과 통계적 이상치 경계는 서로 다른 값으로 개별 표기
for label, y_value, color in [
    ("최솟값(Min)", manual_22_stats["최솟값"], "#6d28d9"),
    ("하한 경계(Lower Fence)", manual_22_lower_fence, "#2563eb"),
    ("상한 경계(Upper Fence)", manual_22_upper_fence, "#dc2626"),
    ("최댓값(Max)", manual_22_stats["최댓값"], "#6d28d9"),
]:
    box_fig.add_trace(go.Scatter(
        x=["제22대 총선"], y=[y_value], mode="markers",
        marker=dict(size=10, color=color, opacity=0.01),
        name=label, showlegend=False,
        hovertemplate=f"제22대 총선<br>{label}: {y_value:,.0f}명<extra></extra>"
    ))

box_fig.update_layout(
    height=610, margin=dict(l=15, r=15, t=20, b=15), showlegend=False,
    xaxis_title="총선 시기", yaxis_title="선거구 인구(명)",
    boxmode="group"
)
box_fig.update_yaxes(showgrid=True, gridcolor="rgba(120,120,120,0.22)", tickformat=",", tickmode="linear", dtick=10000)
box_fig.update_xaxes(showgrid=False, categoryorder="array", categoryarray=box_order)
st.plotly_chart(box_fig, use_container_width=True)
st.caption(
    f"제22대는 사분위수 통계량을 별도 고정 입력했습니다. 실제 최솟값 {manual_22_stats['최솟값']:,}명, "
    f"하한 경계 {manual_22_lower_fence:,.0f}명, 상한 경계 {manual_22_upper_fence:,.0f}명, "
    f"실제 최댓값 {manual_22_stats['최댓값']:,}명입니다. 경계값과 실제 최솟값·최댓값은 서로 다른 개념입니다."
)

# Relative, data-driven comparison commentary (based on the five plotted distributions).
stats_df = pd.DataFrame(box_stats)
widest = stats_df.loc[stats_df["IQR"].idxmax()]
narrowest = stats_df.loc[stats_df["IQR"].idxmin()]
most_out = stats_df.loc[stats_df["이상치수"].idxmax()]
least_out = stats_df.loc[stats_df["이상치수"].idxmin()]
med_order = stats_df.sort_values("중앙값")
median_low = med_order.iloc[0]
median_high = med_order.iloc[-1]
comment = (
    f"**분포 폭:** {widest['총선']}의 사분위 범위(IQR)가 가장 넓어 가운데 50% 선거구의 인구 편차가 가장 컸고, "
    f"{narrowest['총선']}은 가장 좁아 상대적으로 밀집된 분포를 보입니다.  "
    f"**이상치:** {most_out['총선']}에서 이상치가 가장 많았으며({int(most_out['이상치수'])}개), "
    f"{least_out['총선']}에서 가장 적었습니다({int(least_out['이상치수'])}개).  "
    f"**중앙값:** 중앙값은 {median_low['총선']}이 가장 낮고({median_low['중앙값']:,.0f}명), "
    f"{median_high['총선']}이 가장 높습니다({median_high['중앙값']:,.0f}명). "
    "IQR이 좁고 이상치가 적을수록 선거구 인구가 상대적으로 고르게 분포한 것으로 해석할 수 있습니다."
)
st.info("**총선 간 분포 비교**  \n\n" + comment)
st.dataframe(stats_df.rename(columns={"IQR":"사분위 범위(IQR, 명)", "이상치수":"이상치 수", "선거구수":"선거구 수"}),
             use_container_width=True, hide_index=True,
             column_config={"중앙값": st.column_config.NumberColumn(format="%,.0f"),
                            "사분위 범위(IQR, 명)": st.column_config.NumberColumn(format="%,.0f")})

# 3. 선거구별 인구수 및 표의 등가성 지수
st.divider()
st.header("3. 선거구별 인구수 및 표의 등가성 지수")
st.warning("선거구별 인구 원자료와 경계의 완전한 결합표는 확보되지 않았습니다. (**표의 등가성 지수 = 전국 평균 선거구 인구 ÷ 해당 선거구 인구**)")
try:
    geo=load_geo()
    district=estimated_population(geo)
    geo_codes={str(f.get("properties",{}).get("SGG_Code"," ")).strip() for f in geo["features"]}
    matched=len(set(district["SGG_Code"].astype(str)) & geo_codes)
    if matched < 200:
        raise ValueError(f"선거구 코드 결합이 충분하지 않습니다. 일치 {matched}개")
    district["표의 등가성 지수"]=district["주민등록인구_모형추정"].mean()/district["주민등록인구_모형추정"]
    a,b=st.columns([1,1])
    with a: map_metric=st.selectbox("지도 표시 기준",["선거구 인구","표의 등가성 지수"],key="map_metric")
    with b: region=st.selectbox("지역 필터",["전체"]+sorted(district["시도"].dropna().unique().tolist()),key="map_region")
    view=district.copy()
    if region!="전체": view=view[view["시도"]==region]
    value_col="주민등록인구_모형추정" if map_metric=="선거구 인구" else "표의 등가성 지수"
    st.markdown("**제22대 선거구 경계 지도**")
    folium_map = map_figure(geo,view,value_col,map_metric)
    st.components.v1.html(folium_map.get_root().render(),height=680,scrolling=False)
    st.metric("제22대 분석 선거구",f"{len(view):,}개")
    st.caption("지도는 선거구 인구와 표의 등가성 지수를 비교할 수 있도록 구성했습니다.")
except Exception as e:
    st.error(f"선거구 경계 자료를 불러오지 못했습니다: {e}")
    st.info("인터넷 연결이 가능한 Streamlit 실행 환경에서 GeoJSON을 자동으로 불러옵니다.")
# 4. 인접 선거구와의 인구 차이
st.divider()
st.header("4. 인접 선거구와의 인구 차이")
st.caption("선거구 경계선을 실제로 공유하는 경우만 인접 선거구로 판단합니다. 꼭짓점만 닿는 경우는 제외합니다.")
try:
    from shapely.geometry import shape
    feats=[f for f in geo["features"] if get_key(f)]
    geoms={get_key(f):shape(f["geometry"]) for f in feats}
    pop=district.set_index("SGG_Code")["주민등록인구_모형추정"].to_dict()
    neighbors={k:[] for k in geoms}
    keys=list(geoms)
    for i,ka in enumerate(keys):
        for kb in keys[i+1:]:
            try:
                if geoms[ka].boundary.intersection(geoms[kb].boundary).length>1e-7:
                    neighbors[ka].append(kb);neighbors[kb].append(ka)
            except Exception:
                pass
    tol=st.slider("동일한 인구로 간주할 허용 오차(명)",0,10000,0,500,key="adj_tol")
    adjrows=[]
    district_lookup = district.set_index("SGG_Code")
    # 경계가 정확히 일치하지 않는 단순화 도형은 아주 작은 거리 허용치로 인접 후보를 보완
    for k in district["SGG_Code"].astype(str):
        ns = neighbors.get(k, [])
        vals=[pop[n] for n in ns if n in pop]
        if not vals and k in geoms:
            # 인접 경계가 데이터 정밀도 때문에 잡히지 않는 경우 가장 가까운 경계의 선거구를 사용
            distances = [(k2, geoms[k].boundary.distance(geoms[k2].boundary))
                         for k2 in geoms if k2 != k and k2 in pop]
            distances.sort(key=lambda item: item[1])
            if distances:
                min_dist = distances[0][1]
                vals = [pop[k2] for k2, dist in distances if dist <= min_dist + 1e-9][:3]
        if not vals:
            continue
        avg=float(np.mean(vals)); diff=pop[k]-avg
        diff_pct = diff / avg * 100 if avg else 0.0
        if abs(diff) <= tol:
            state = 0
        elif diff_pct <= -5:
            state = -2
        elif diff_pct < 0:
            state = -1
        elif diff_pct >= 5:
            state = 2
        else:
            state = 1
        district_name = str(district_lookup.loc[k].get("선거구", k))
        adjrows.append({
            "SGG_Code":k,
            "선거구":district_name,
            "시도":district_lookup.loc[k,"시도"],
            "인접평균":avg,
            "차이":diff,
            "차이표시":f"{diff:+,.0f}명",
            "차이율(%)":diff_pct,
            "상태":state
        })
    adj=pd.DataFrame(adjrows)
    adj_region=st.selectbox("지역 필터",["전체"]+sorted(adj["시도"].dropna().unique().tolist()),key="adj_region")
    if adj_region!="전체": adj=adj[adj["시도"]==adj_region]
    folium_adj_map = map_figure(
        geo, adj, "상태", "인접 평균 대비",
        categorical=True, tooltip_col="차이표시",
        tooltip_title="인접 선거구 평균 대비 차이"
    )
    st.components.v1.html(folium_adj_map.get_root().render(),height=680,scrolling=False)
    x,y,z=st.columns(3)
    more_count=int(adj["상태"].isin([1,2]).sum())
    less_count=int(adj["상태"].isin([-1,-2]).sum())
    within_count=int((adj["상태"]==0).sum())
    x.metric("인접 평균보다 많음",f"{more_count:,}개")
    y.metric("인접 평균보다 적음",f"{less_count:,}개")
    z.metric("허용 오차 이내",f"{within_count:,}개")
    st.info(
        f"인접 평균보다 인구가 많은 선거구는 {more_count:,}개, "
        f"적은 선거구는 {less_count:,}개, 허용 오차 이내는 {within_count:,}개입니다. "
        "연한 색은 차이가 상대적으로 작고, 진한 색은 인접 평균과의 차이가 큰 선거구를 뜻합니다."
    )
    st.markdown("🔵 진한 파랑: 인접 평균보다 매우 적음　 🔹 연한 파랑: 인접 평균보다 적음　 ⚪ 회색: 허용 오차 이내　 🟥 연한 빨강: 인접 평균보다 많음　 🔴 진한 빨강: 인접 평균보다 매우 많음")
    st.caption("이 결과 역시 선거구 인구를 사용한 탐색 결과입니다.")
except Exception as e:
    st.info(f"인접 선거구 지도는 경계 자료와 공간분석 라이브러리가 필요합니다. ({e})")

# 5. Population vs registered voters (22nd election, constituency level)
st.divider()
st.header("5. 제22대 총선 선거구 인구수와 선거인수 비율의 관계")
st.caption("각 점은 하나의 국회의원 지역구입니다. x축은 선거구 인구수, y축은 선거구 인구수 대비 확정 선거인수 비율입니다.")
scatter_path=DATA/"election22_district_population_voters.csv"
if scatter_path.exists():
    s22=pd.read_csv(scatter_path)
    fig=px.scatter(
        s22, x="선거구인구수", y="선거인수비율(%)", hover_name="선거구명",
        hover_data={"선거구인구수":":,","확정선거인수":":,","선거인수비율(%)":":.2f"},
        color="sdName",
        labels={"선거구인구수":"선거구 인구수(명)","선거인수비율(%)":"선거인수 비율(%)","sdName":"시도"},
        opacity=.78
    )
    from scipy import stats
    x=s22["선거구인구수"].astype(float).to_numpy()
    y=s22["선거인수비율(%)"].astype(float).to_numpy()
    reg=stats.linregress(x,y)
    xline=np.linspace(x.min(),x.max(),100)
    fig.add_trace(go.Scatter(
        x=xline, y=reg.intercept+reg.slope*xline, mode="lines",
        name="선형 회귀선", line=dict(color="#222222",width=2,dash="dash"),
        hoverinfo="skip"
    ))
    fig.update_traces(marker=dict(size=9,line=dict(width=.5,color="white")),selector=dict(mode="markers"))
    fig.update_layout(height=540,margin=dict(l=10,r=10,t=20,b=10),legend_title_text="시도 / 추세선",hovermode="closest")
    fig.update_xaxes(title="선거구 인구수(명)",tickformat=",")
    fig.update_yaxes(title="선거구 인구수 대비 선거인수 비율(%)",ticksuffix="%")
    st.plotly_chart(fig,use_container_width=True)
    c1,c2,c3=st.columns(3)
    c1.metric("분석 선거구",f"{len(s22):,}개")
    c2.metric("상관계수 r",f"{reg.rvalue:.3f}")
    c3.metric("설명력 R²",f"{reg.rvalue**2:.3f}")
    st.markdown("**회귀식**")
    st.code(f"ŷ = {reg.intercept:.4f} + ({reg.slope:.6e}) × x", language="text")
    slope_10k=reg.slope*10000
    direction="음(-)의 관계" if reg.slope<0 else "양(+)의 관계"
    st.markdown("**회귀분석 결과 해석**")
    st.info(
        f"현재 확보된 {len(s22)}개 선거구 자료의 단순선형회귀 결과, 인구수와 선거인수 비율은 {direction}를 보입니다. "
        f"선거구 인구가 1만 명 증가할 때 선거인수 비율은 평균적으로 약 {abs(slope_10k):.2f}%p "
        f"{'낮아지는' if reg.slope<0 else '높아지는'} 경향이 관찰됩니다(r={reg.rvalue:.3f}, R²={reg.rvalue**2:.3f}, p={reg.pvalue:.3g}). "
        "즉, 이 표본에서는 인구가 큰 선거구일수록 전체 인구 중 선거인명부에 포함된 사람의 비율이 낮은 경향이 있습니다. "
        "다만 이는 상관관계이며, 연령구조·외국인 인구·인구 기준일 차이 등 다른 요인을 통제하지 않은 결과이므로 인과관계로 해석해서는 안 됩니다."
    )
    st.caption("비율 = 확정 선거인수 ÷ 선거구 인구수 × 100. 선거인수는 투표에 참여한 사람이 아니라 선거인명부에 등재된 유권자 수입니다.")
else:
    st.error("제22대 선거구별 인구·선거인수 자료 파일을 찾을 수 없습니다.")

st.divider()
st.subheader("종합 결론")
st.info("""
본 분석은 역대 국회의원 선거구의 인구 규모와 표의 등가성을 시각적으로 비교하여 선거구 간 대표성 차이를 확인하고자 수행하였다. 분석 결과, 총선 간 평균 선거구 인구는 대체로 20만 명 안팎을 유지했으나 최대·최소 인구 차이는 여전히 존재했다. 또한 제22대 총선의 225개 선거구를 기준으로 선거구 인구와 선거인수 비율 사이에 유의한 음의 관계가 확인되었으며(r=-0.295, R²=0.087), 이는 인구가 큰 선거구일수록 전체 인구 중 선거인명부에 포함된 사람의 비율이 다소 낮아지는 경향이 있음을 시사한다. 다만 설명력은 높지 않으므로 연령구조, 외국인 비율 등 다른 요인의 영향도 함께 고려해야 한다. 이 사이트는 지역별 민주적 균형 현황을 확인하는 공개 시각화 자료로서, 향후 제23대 총선 선거구 획정 방안을 검토할 때 참고자료로 활용될 수 있다.
""")

st.divider()
st.subheader("자료 및 해석상 유의사항")
st.markdown("""
- **실제/추정 통계:** 제18·19·20·21·22대 총선별 전국 인구, 선거구 수, 최대·최소 인구 및 전국 선거인수 요약
- **제22대 산점도:** 중앙선거관리위원회 API에서 확인된 225개 선거구의 선거구 인구(ppltCnt)와 확정 선거인수(cfmtnElcnt)를 사용
- **읍면동 자료:** KOSIS 「행정구역(읍면동)별/5세별 주민등록인구」에서 각 총선 인구 기준월의 읍면동별 총인구를 추출해 부록 데이터로 포함
- **모형 추정:** 선거구별 지도, 분포 및 총선별 비율 차트는 선거구별 공식 인구 원자료와 경계의 완전한 결합표가 없어 시각화 시연용으로 생성
- **제18·19대:** 일부 지표는 기존 추세를 반영해 보간·추정한 값입니다.
- 표의 등가성 지수는 주민등록인구 기준의 상대적 대표 규모를 나타내는 프로젝트 분석지표이며, 실제 개인의 투표권 행사나 법적 위헌 여부를 직접 측정하지 않습니다.
""")
st.markdown("""
**출처**
- KOSIS 국가통계포털, 행정구역(읍면동)별/5세별 주민등록인구: https://kosis.kr/statisticsList/mass/mass_list.jsp?org_id=101&tbl_id=DT_1B04005N
- 행정안전부 주민등록 인구통계: https://jumin.mois.go.kr/
- 중앙선거관리위원회 선거통계시스템: https://info.nec.go.kr/
- 제22대 국회의원선거구 GeoJSON: https://github.com/OhmyNews/2024_22_elec_map
""")
