import html
import re
import pandas as pd
import folium
import pydeck as pdk
import streamlit as st
import streamlit.components.v1 as components

from timelapse import timelapse_map

st.set_page_config(page_title="Safer Roads: New Brunswick", layout="wide", page_icon="🚙")

# Tighter top spacing: Streamlit leaves a tall gap above the page and sidebar by default
st.html("""
<style>
[data-testid="stMainBlockContainer"], .block-container { padding-top: 2.5rem; }
[data-testid="stSidebarUserContent"] { padding-top: 0.5rem; }
[data-testid="stSidebarHeader"] { height: 2.5rem; min-height: 2.5rem; padding-top: 0.75rem; }
</style>
""")

# ---------- Data ----------
@st.cache_data
def load_data():
    return pd.read_csv("crashes_clean.csv")

df = load_data()

SEVERITY_ORDER = ["No Apparent Injury (O)", "Possible Injury (C)", "Suspected Minor Injury (B)",
                  "Suspected Serious Injury (A)", "Fatal Injury (K)"]
SEVERITY_COLORS = {"Fatal Injury (K)": "#000000", "Suspected Serious Injury (A)": "#b13e53",
                   "Possible Injury (C)": "#ffcd75", "Suspected Minor Injury (B)": "#ef7d57",
                   "No Apparent Injury (O)": "#38b764"}
SERIOUS = ["Suspected Serious Injury (A)", "Fatal Injury (K)"]
DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
SEV_SHORT = {"No Apparent Injury (O)": "No injury", "Possible Injury (C)": "Possible",
             "Suspected Minor Injury (B)": "Minor", "Suspected Serious Injury (A)": "Serious",
             "Fatal Injury (K)": "Fatal"}
LIGHT_SHORT = {"Daylight": "Daylight", "Dark (street lights on, continuous)": "Dark, lit street",
               "Dark (street lights on, spot)": "Dark, spot lighting", "Dark (no street lights)": "Dark, no lights",
               "Dusk": "Dusk", "Dawn": "Dawn"}
TYPE_SHORT = {"Same Direction (Rear End)": "Rear end", "Same Direction (Side Swipe)": "Sideswipe",
              "Opposite Direction (Head On, Angular)": "Head-on", "Opposite Direction (Side Swipe)": "Opposite sideswipe",
              "Struck Parked Vehicle": "Parked vehicle", "Left Turn/U Turn": "Left/U-turn"}
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
BASE_TILES = ESRI.format("World_Light_Gray_Base")
LABEL_TILES = ESRI.format("World_Light_Gray_Reference")


ABBREV = {"Avenue": "Ave", "Street": "St", "Boulevard": "Blvd", "Road": "Rd", "Place": "Pl",
          "Lane": "Ln", "Drive": "Dr", "Highway": "Hwy"}


def short_street(name):
    """'NJ 27 (French Street)' -> 'French St (Rt 27)', 'George Street (MIDDLESEX COUNTY 672)' -> 'George St'."""
    if not isinstance(name, str):
        return name
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", name)
    base, extra = (m.group(1), m.group(2)) if m else (name, "")
    route = re.match(r"^(NJ|US|Rt|CR|I)[\s-]*(\d+)$", base.strip())
    if route:
        num = route.group(2)
        label = f"US {num}" if route.group(1) == "US" else f"Route {num}"
        if extra and "Hwy" not in extra and "Highway" not in extra and "COUNTY" not in extra.upper():
            label = f"{extra} ({label.replace('Route', 'Rt')})"
    else:
        label = base
    for long, abbr in ABBREV.items():
        label = re.sub(rf"\b{long}\b", abbr, label)
    return label.strip()


def short_inter(label):
    if not isinstance(label, str):
        return label
    # split on " & " only outside parentheses (some highway names contain "&")
    parts, depth, cur = [], 0, ""
    i = 0
    while i < len(label):
        ch = label[i]
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0 and label.startswith(" & ", i):
            parts.append(cur)
            cur, i = "", i + 3
            continue
        cur += ch
        i += 1
    parts.append(cur)
    return " & ".join(short_street(p) for p in parts)


def hour_label(h):
    h = int(h)
    return "12am" if h == 0 else "12pm" if h == 12 else f"{h}am" if h < 12 else f"{h - 12}pm"


def rank_table(counts, label, shorten):
    """Ranked 'bar list': each label sits on a tinted bar sized to its count."""
    if counts.empty:
        st.write("Nothing to show for these filters.")
        return
    top = counts.max()
    total = counts.sum()
    rows = []
    for i, (name, n) in enumerate(counts.items(), start=1):
        pct = 100 * n / top
        lead = " lead" if i == 1 else ""
        rows.append(
            f'<div class="bl-row{lead}">'
            f'<span class="bl-rank">{i}</span>'
            f'<div class="bl-track"><div class="bl-fill" style="width:{pct:.1f}%"></div>'
            f'<span class="bl-name">{html.escape(str(shorten(name)))}</span></div>'
            f'<span class="bl-val">{int(n)}</span></div>')
    st.html(f"""
<style>
.bl {{ color: inherit; font-family: inherit; }}
.bl-head {{ display:flex; justify-content:space-between; font-size:0.75rem; color:#5379AE;
            padding:0 0 8px 34px; text-transform:uppercase; letter-spacing:0.08em; font-weight:600; }}
.bl-row {{ display:flex; align-items:center; gap:12px; margin:7px 0; }}
.bl-rank {{ width:22px; text-align:right; font-size:0.85rem; color:#5379AE; font-weight:600;
            font-variant-numeric: tabular-nums; }}
.bl-track {{ position:relative; flex:1; height:36px; background:#EEF3FB; }}
.bl-fill {{ position:absolute; inset:0 auto 0 0; background:#A8C4EC;
            box-shadow: inset -3px 0 0 #5379AE; }}
.bl-row.lead .bl-fill {{ background:#0474C4; box-shadow: inset -3px 0 0 #06457F; }}
.bl-row.lead .bl-name {{ color:#FFFFFF; }}
.bl-name {{ position:relative; line-height:36px; padding-left:12px; font-size:0.95rem; white-space:nowrap;
            color:#262B40; }}
.bl-val {{ width:48px; text-align:right; font-size:1rem; font-weight:700; color:#06457F;
           font-variant-numeric: tabular-nums; }}
</style>
<div class="bl">
  <div class="bl-head"><span>{label}</span><span>Crashes</span></div>
  {''.join(rows)}
</div>""")


# ---------- Sidebar filters ----------
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
WEEKEND = ["Saturday", "Sunday"]
BAD_ROADS = ["Wet", "Snowy", "Icy", "Slush"]

DEFAULTS = {"f_hours": (0, 23), "f_days": "All", "f_kind": "All", "f_road": "All", "f_serious": False}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)


def reset_filters():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


st.sidebar.header("Filters")

hours = st.sidebar.slider("Time of day", 0, 23, format="%d:00", key="f_hours")
day_choice = st.sidebar.segmented_control("Days", ["All", "Weekday", "Weekend"], key="f_days") or "All"
crash_kind = st.sidebar.segmented_control("Crash type", ["All", "Pedestrian", "Cyclist"], key="f_kind") or "All"
road_choice = st.sidebar.segmented_control("Road surface", ["All", "Dry", "Wet or icy"], key="f_road",
                                           help="Wet or icy includes wet, snowy, icy and slushy roads.") or "All"
serious_only = st.sidebar.toggle("Serious or fatal injuries only", key="f_serious")
st.sidebar.button("Reset filters", on_click=reset_filters, width="stretch")

days = {"All": DAYS, "Weekday": WEEKDAYS, "Weekend": WEEKEND}[day_choice]
f = df[df["hour"].between(hours[0], hours[1]) & df["Day of Week"].isin(days)]
if crash_kind == "Pedestrian":
    f = f[f["Crash Type"] == "Pedestrian"]
elif crash_kind == "Cyclist":
    f = f[f["Crash Type"] == "Pedalcyclist"]
if road_choice == "Dry":
    f = f[f["Surface Condition"] == "Dry"]
elif road_choice == "Wet or icy":
    f = f[f["Surface Condition"].isin(BAD_ROADS)]
if serious_only:
    f = f[f["Highest Injury Severity Rating"].isin(SERIOUS)]

filtered = len(f) != len(df)

# ---------- Header ----------
st.title("Safer Roads: New Brunswick", text_alignment="center", anchor=False)
st.caption("Analyzing crashes in the City of New Brunswick to help emergency services allocate resources",
           text_alignment="center")

active = []
if tuple(hours) != (0, 23):
    active.append(f"{hour_label(hours[0])} to {hour_label(hours[1])}")
if day_choice != "All":
    active.append(f"{day_choice.lower()}s")
if crash_kind != "All":
    active.append(f"{crash_kind.lower()} crashes")
if road_choice != "All":
    active.append(f"{road_choice.lower()} roads")
if serious_only:
    active.append("serious or fatal only")
if active:
    st.info(f"**Filtered:** showing {len(f):,} of {len(df):,} crashes ({', '.join(active)}). "
            "Use **Reset filters** in the sidebar to see everything.")

if f.empty:
    st.warning("No crashes match these filters. Try widening them in the sidebar.")
    st.stop()

top_inter = f["intersection"].value_counts()
peds = f[f["Crash Type"] == "Pedestrian"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Crashes" + (" (filtered)" if filtered else ""), f"{len(f):,}")
if len(top_inter):
    c2.metric("Most at one intersection", int(top_inter.iloc[0]),
              help=short_inter(top_inter.index[0]))
c3.metric("Peak hour", hour_label(f["hour"].value_counts().idxmax()))
c4.metric("Serious or fatal", int(f["Highest Injury Severity Rating"].isin(SERIOUS).sum()))

tab_map, tab_when, tab_peds, tab_lookup, tab_about = st.tabs(
    ["🗺️ Map", "🕒 When", "🚶 Pedestrians", "🔎 Intersection lookup", "ℹ️ About"])

# ---------- Map tab ----------
with tab_map:
    st.subheader("Which intersections have the most crashes?")
    view = st.radio("View", ["Hotspots (2D)", "Time-lapse", "Density (3D)"], horizontal=True,
                    label_visibility="collapsed")

    if view == "Hotspots (2D)":
        st.write("Blue circles are the 15 busiest intersections for the current filters, sized by crash count. "
                 "Small dots are pedestrian crashes, colored by the most serious injury.")
        spots = (f.dropna(subset=["intersection"])
                  .groupby("intersection")
                  .agg(latitude=("latitude", "median"), longitude=("longitude", "median"),
                       crashes=("intersection", "size"))
                  .sort_values("crashes", ascending=False).head(15))

        m = folium.Map(location=[40.49, -74.445], zoom_start=14, tiles=BASE_TILES, attr="Esri")
        folium.TileLayer(LABEL_TILES, attr="Esri", overlay=True, control=False).add_to(m)
        biggest = spots["crashes"].max() if len(spots) else 1
        for name, row in spots.iterrows():
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=max(4, 30 * row["crashes"] / biggest),
                popup=f"{short_inter(name)}: {int(row['crashes'])} crashes",
                tooltip=f"{short_inter(name)} ({int(row['crashes'])})",
                color="#06457F", weight=2, fill=True, fill_color="#0474C4", fill_opacity=0.45,
            ).add_to(m)
        for _, row in peds.dropna(subset=["latitude", "longitude"]).iterrows():
            sev = row["Highest Injury Severity Rating"]
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]], radius=5,
                popup=f"{short_street(row['streetname'])}: {SEV_SHORT.get(sev, sev)}",
                tooltip=short_street(row["streetname"]),
                color="#FFFFFF", weight=1, fill=True,
                fill_color=SEVERITY_COLORS.get(sev, "#94b0c2"), fill_opacity=1,
            ).add_to(m)
        map_html = m.get_root().render()
        if hasattr(st, "iframe"):
            st.iframe(map_html, height=600)
        else:
            components.html(map_html, height=600)
        st.markdown("🟢 No apparent injury &nbsp; 🟡 Possible injury &nbsp; 🟠 Minor injury "
                    "&nbsp; 🔴 Serious injury &nbsp; ⚫ Fatal")
    elif view == "Time-lapse":
        st.write("Press play to watch a day of crashes unfold, hour by hour from midnight to 11pm "
                 "(all of 2025 combined). Click any bar to jump to that hour. The sidebar filters apply.")
        tl_html = timelapse_map(f, BASE_TILES, LABEL_TILES)
        if hasattr(st, "iframe"):
            st.iframe(tl_html, height=600)
        else:
            components.html(tl_html, height=600)
    else:
        st.write("Every crash for the current filters, stacked into columns. Taller and darker columns mean "
                 "more crashes in that spot. Drag to pan, right-click and drag to tilt.")
        pts = f.dropna(subset=["latitude", "longitude"])[["latitude", "longitude"]]
        st.pydeck_chart(pdk.Deck(
            map_style=None,
            initial_view_state=pdk.ViewState(latitude=40.492, longitude=-74.445, zoom=13, pitch=50),
            layers=[pdk.Layer("HexagonLayer", data=pts, get_position="[longitude, latitude]",
                              radius=90, elevation_scale=6, elevation_range=[0, 1000],
                              extruded=True, pickable=True, coverage=0.9)],
            tooltip={"text": "{elevationValue} crashes"},
        ), height=600)

    st.subheader("Top 10 intersections by crash count")
    rank_table(top_inter.head(10), "Intersection", short_inter)
    st.caption("Crash count reflects traffic volume as well as risk: busy roads see more crashes simply "
               "because more cars use them.")

# ---------- When tab ----------
with tab_when:
    st.subheader("What time and day have the most crashes?")
    by_hour = f["hour"].value_counts().reindex(range(24), fill_value=0)
    by_hour.index = [hour_label(h) for h in by_hour.index]
    by_day = f["Day of Week"].value_counts().reindex(DAYS, fill_value=0)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Crashes by hour**")
        st.bar_chart(by_hour, x_label="Hour of day", y_label="Crashes", sort=False)
    with col2:
        st.markdown("**Crashes by day**")
        st.bar_chart(by_day, x_label="Day", y_label="Crashes", sort=False)

    weekday = by_day[["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]].mean()
    weekend = by_day[["Saturday", "Sunday"]].mean()
    peak = by_hour.idxmax()
    msg = f"Crashes peak at **{peak}** for the current filters."
    if weekend > 0 and days == DAYS:
        msg += f" An average weekday sees **{weekday / weekend:.1f}x** the crashes of an average weekend day."
    st.info(msg)

    st.markdown("**Light conditions**")
    light = f["Light Condition"].map(LIGHT_SHORT).dropna().value_counts()
    st.bar_chart(light, horizontal=True, x_label="Crashes", y_label="", sort=False)

# ---------- Pedestrians tab ----------
with tab_peds:
    st.subheader("Where are pedestrians getting struck, and how badly?")
    if peds.empty:
        st.write("No pedestrian crashes match the current filters.")
    else:
        p1, p2, p3 = st.columns(3)
        p1.metric("Pedestrian crashes", len(peds))
        p2.metric("Serious or fatal", int(peds["Highest Injury Severity Rating"].isin(SERIOUS).sum()))
        in_dark = int(peds["Light Condition"].str.startswith("Dark", na=False).sum())
        p3.metric("After dark", in_dark, help=f"{in_dark / len(peds):.0%} of pedestrian crashes")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Top 10 streets**")
            rank_table(peds["streetname"].value_counts().head(10), "Street", short_street)
        with col2:
            st.markdown("**Injury severity**")
            sev = peds["Highest Injury Severity Rating"].value_counts().reindex(SEVERITY_ORDER, fill_value=0)
            sev.index = [SEV_SHORT[x] for x in sev.index]
            st.bar_chart(sev, horizontal=True, x_label="Crashes", y_label="", sort=False)
        st.write("Pedestrian strikes cluster downtown and along Easton Avenue near the College Avenue Campus, "
                 "not at the busiest highway intersections. Seeing where they happen can help decide which "
                 "streets need crosswalk, lighting or signal upgrades.")

# ---------- Intersection lookup tab ----------
with tab_lookup:
    st.subheader("Intersection report card")
    all_top = df["intersection"].value_counts().head(25).index.tolist()
    choice = st.selectbox("Pick an intersection (top 25 overall)", all_top, format_func=short_inter)
    sub = f[f["intersection"] == choice]
    if sub.empty:
        st.write("No crashes at this intersection match the current filters.")
    else:
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Crashes", len(sub))
        r2.metric("Peak hour", hour_label(sub["hour"].value_counts().idxmax()))
        r3.metric("Busiest day", sub["Day of Week"].value_counts().idxmax())
        r4.metric("Serious or fatal", int(sub["Highest Injury Severity Rating"].isin(SERIOUS).sum()))

        dark = sub["Light Condition"].str.startswith("Dark", na=False).mean()
        wet = sub["Surface Condition"].isin(["Wet", "Snowy", "Icy", "Slush"]).mean()
        ped_share = (sub["Crash Type"] == "Pedestrian").mean()
        st.info(f"{dark:.0%} of these crashes happened after dark, {wet:.0%} on wet, snowy or icy roads, "
                f"and {ped_share:.0%} involved a pedestrian.")

        if "direction" in sub.columns:
            st.markdown("**Which road and direction**")
            st.caption("The road each crash happened on and the direction of travel on that road.")
            by_dir = sub.dropna(subset=["direction"])
            labels = by_dir["streetname"].map(short_street) + " · " + by_dir["direction"].str.lower() + "bound"
            rank_table(labels.value_counts(), "Road and direction", lambda x: x)
            unknown = sub["direction"].isna().sum()
            if unknown:
                st.caption(f"{unknown} crash report(s) here didn't record a direction.")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Most common crash types**")
            st.bar_chart(sub["Crash Type"].replace(TYPE_SHORT).value_counts().head(6), horizontal=True,
                         x_label="Crashes", y_label="", sort=False)
        with col2:
            st.markdown("**Crashes by hour**")
            h = sub["hour"].value_counts().reindex(range(24), fill_value=0)
            h.index = [hour_label(x) for x in h.index]
            st.bar_chart(h, x_label="Hour of day", y_label="Crashes", sort=False)

# ---------- About tab ----------
with tab_about:
    st.subheader("About this project")
    st.write("I'm a Public Safety Telecommunicator at Rutgers, and I take a lot of crash calls. "
             "The state's crash data is public but can be overwhelming to use, so this dashboard "
             "answers three plain questions about New Brunswick in 2025: which intersections have the "
             "most crashes, when crashes happen, and where pedestrians are struck and how badly.")
    st.markdown("**Limitations**")
    st.write("- Reported crashes only, so minor incidents are likely undercounted.\n"
             "- Some locations and street names in the source data are imperfect.\n"
             "- Crash counts reflect traffic volume as well as risk.")
    st.markdown("[NJDOT Crash Data Dashboard](https://njdot.aashtowaresafety.net/njdot-crash-data-dashboard) "
                "&nbsp;·&nbsp; [View the code on GitHub](https://github.com/juansantiagobarragan/nb-crash-analysis)")
