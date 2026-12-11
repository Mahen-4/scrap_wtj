import json
import unicodedata
from html import escape, unescape
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import folium
import plotly.express as px
from folium.plugins import MarkerCluster
import streamlit as st
from streamlit_folium import st_folium


st.set_page_config(page_title="Web scraping", page_icon="📊", layout="wide")

# Small visual touches; the main colours are in .streamlit/config.toml.
st.markdown("""
<style>
    h1 { border-left: 7px solid #F4C542; padding-left: 18px !important; }
    [data-testid="stMetric"] {
        background: #FFF4CF;
        border: 1px solid #EAD28B;
        border-radius: 16px;
        padding: 18px 24px;
        margin-bottom: 16px;
    }
    [data-testid="stMetricValue"] { color: #785600; }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: #EAD28B !important;
        border-radius: 16px !important;
    }
    [data-testid="stLinkButton"] a[kind="primary"] {
        background: #F4C542;
        color: #24211A;
        border: 1px solid #D4A017;
        border-radius: 10px;
        font-weight: 700;
    }
    [data-testid="stLinkButton"] a[kind="primary"]:hover {
        background: #E8B82E;
        color: #24211A;
    }
    iframe { border-radius: 16px; }
    /* Compact spacing only inside the offer details card. */
    .st-key-job_details [data-testid="stVerticalBlock"] { gap: 0.55rem; }
    .st-key-job_details [data-testid="stCaptionContainer"] p {
        margin-bottom: 0;
        font-size: 0.75rem;
    }
    .st-key-job_details [data-testid="stMarkdownContainer"] p {
        margin-bottom: 0.3rem;
    }
    .st-key-job_details hr { margin: 0.7rem 0; }
    .st-key-job_details h3 { padding-top: 0.2rem; padding-bottom: 0.35rem; }
</style>
""", unsafe_allow_html=True)

st.title("Exploring Welcome to the Jungle job offers")
st.caption("This page displays the job offers collected by the scraper. You can filter them by category or search for a specific job title or company. Click on a colored point on the map to see the details of the offer.")

# get the path to the jobs.json file
jobs_file = Path(__file__).resolve().parent / "data" / "jobs.json"

if not jobs_file.exists():
    st.info("No jobs.json file found. Please run the scraper first.")
    st.stop()

try:
    # read the jobs.json file
    with jobs_file.open("r", encoding="utf-8") as file:
        jobs = json.load(file)
except json.JSONDecodeError:
    st.error("The jobs.json file is empty or invalid. Please check the scraper's output.")
    st.stop()

# two compact counters, with empty space on the right.
collected_column, matching_column, spacer = st.columns([1, 1, 3])
collected_column.metric(label="Offers collected", value=len(jobs))

# ignore accents and uppercase letters when searching.
def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold()) 
    # remove accents from letters
    return "".join(character for character in text if not unicodedata.combining(character)) 

def get_publication_date(value):
    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if published.tzinfo is not None:
            published = published.astimezone(ZoneInfo("Europe/Paris"))
        return published.date()
    except (ValueError, AttributeError):
        return None


publication_dates = [get_publication_date(job.get("published_at")) for job in jobs]
known_dates = [date for date in publication_dates if date is not None]
today = datetime.now(ZoneInfo("Europe/Paris")).date()

# place the search box and filters side by side.
search_column, category_column, contract_column, date_column = st.columns(4)
with search_column:
    search = st.text_input("Search for a job or company", placeholder="Ex. engineer, Thales…")
with category_column:
    categories = sorted({job.get("category_name") or "Not specified" for job in jobs})
    selected_categories = st.multiselect("Category", categories, placeholder="All categories")
with contract_column:
    contract_types = sorted({job.get("contract_type") or "Not specified" for job in jobs})
    selected_contracts = st.multiselect("Contract type", contract_types, placeholder="All contracts")
with date_column:
    date_range = st.date_input(
        "Publication date range",
        value=(),  # No date filter by default.
        min_value=min(known_dates) if known_dates else today,
        max_value=max(known_dates) if known_dates else today,
        format="DD/MM/YYYY",
        help="Select a start and end date (both included). Clear the field to show all dates. Dates use Europe/Paris time.",
    )
    if len(date_range) == 1:
        st.caption("Select the end date to apply the filter.")
    elif len(date_range) == 2:
        st.caption("Offers without a valid publication date are excluded.")

# Search and filter the jobs based on the user's input. 
# keep track of the indices of the matching jobs to display them on the map and in the details section.
filtered_indices = []
for index, job in enumerate(jobs):
    category = job.get("category_name") or "Not specified"
    text = f"{job.get('title') or ''} {job.get('company') or ''}"
    if selected_categories and category not in selected_categories:
        continue
    contract = job.get("contract_type") or "Not specified"
    if selected_contracts and contract not in selected_contracts:
        continue
    if normalize(search.strip()) not in normalize(text):
        continue
    if len(date_range) == 2:
        published = publication_dates[index]
        if published is None or not date_range[0] <= published <= date_range[1]:
            continue
    filtered_indices.append(index)

matching_column.metric("Matching Offers", len(filtered_indices))
if not filtered_indices:
    st.info("No offers match these filters.")

# hide a selected offer if it no longer matches the filters.
if st.session_state.get("selected_job_index") not in filtered_indices:
    st.session_state.pop("selected_job_index", None)

st.subheader("Offers in France")
st.caption("🟢 0 to 7 days · 🟠 8 to 14 days · 🔴 More than 14 days · ⚪ Unknown or future date")


def get_marker_color(published_at):
    try:
        # convert the published_at string to a datetime object, handling the 'Z' timezone indicator.
        published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        # convert to Europe/Paris timezone for accurate age calculation if the datetime object has timezone info.
        if published.tzinfo is not None:
            published = published.astimezone(ZoneInfo("Europe/Paris"))
        today = datetime.now(ZoneInfo("Europe/Paris")).date()
        age = (today - published.date()).days
    except (ValueError, AttributeError):
        return "gray"

    if age < 0:
        return "gray"
    if age <= 7:
        return "green"
    if age <= 14:
        return "orange"
    return "red"

# create a map centred on France.
job_map = folium.Map(location=[46.6, 2.5], zoom_start=6)

# gold circles for groups of nearby offers
markers = MarkerCluster(icon_create_function="""
function(cluster) {
    return L.divIcon({
        html: '<div style="background:#F4C542;color:#24211A;border:3px solid #FFF2CC;'
            + 'border-radius:50%;width:42px;height:42px;display:flex;align-items:center;'
            + 'justify-content:center;font-weight:700;box-shadow:0 2px 8px #0002;">'
            + cluster.getChildCount() + '</div>',
        className: 'gold-cluster',
        iconSize: [48, 48]
    });
}
""").add_to(job_map)
marker_count = 0
offers_by_label = {}

for index in filtered_indices:
    job = jobs[index]
    marker_color = get_marker_color(job.get("published_at"))
    
    # A job can have several locations.
    for location in job.get("locations") or []:
        # Only show locations in France with valid coordinates.
        if location.get("country_code") != "FR":
            continue

        latitude = location.get("latitude")
        longitude = location.get("longitude")
        if latitude is None or longitude is None:
            continue

        # show the title and company when hovering over the marker.
        # A unique label identifies the offer even when several share a location.
        label = f"Offre {index + 1} · {job.get('title') or ''} — {job.get('company') or ''}"
        offers_by_label[label] = index
        # add a circle marker for each location, with the appropriate color based on the publication date.
        folium.CircleMarker(
            location=[latitude, longitude],
            radius=8,
            color=marker_color,
            fill=True,
            fill_color=marker_color,
            fill_opacity=0.9,
            tooltip=escape(label),
        ).add_to(markers)
        marker_count += 1

st.caption(f"{marker_count} locations displayed · Click on a golden group to explore nearby offers.")
if marker_count == 0:
    st.info("No locations in France with coordinates available.")

map_column, details_column = st.columns([2, 1], gap="large")

with map_column:
    map_event = st_folium(
        job_map,
        height=750,
        use_container_width=True,
        key="jobs_map",
        returned_objects=["last_object_clicked_tooltip"],
    )

# keep the selected offer between Streamlit reruns.
clicked_label = (map_event or {}).get("last_object_clicked_tooltip")
if clicked_label:
    selected_index = offers_by_label.get(unescape(clicked_label))
    if selected_index is not None:
        st.session_state["selected_job_index"] = selected_index

with details_column:
    st.subheader("Offer Details")
    selected_index = st.session_state.get("selected_job_index")
    if selected_index is None or selected_index >= len(jobs):
        st.info("Click on a colored point to discover the offer. Zoom in or click on a group to separate nearby points.")
    else:
        selected_job = jobs[selected_index] # get the selected job details
        with st.container(border=True, key="job_details"):
            st.caption(selected_job.get("company") or "Enterprise not specified")
            st.subheader(selected_job.get("title") or "Title not specified")

            # get all unique cities 
            cities = sorted({place["city"] for place in (selected_job.get("locations") or []) if place.get("city")})
            st.write("📍 " + (", ".join(cities) or "Location not specified"))

            published_at = selected_job.get("published_at")
            try:
                # conver to "%d/%m/%Y" format
                published_at = datetime.fromisoformat(published_at.replace("Z", "+00:00")).strftime("%d/%m/%Y") if published_at else "Not specified"
            except ValueError:
                published_at = "Not specified"

            # display the publication date and job category side by side.
            publication_column, category_column = st.columns(2)
            with publication_column:
                st.caption("PUBLICATION")
                st.write(published_at)
            with category_column:
                st.caption("JOB CATEGORY")
                st.write(selected_job.get("category_name") or "Not specified")
            st.divider()

            contract = selected_job.get("contract_type")
            remote = selected_job.get("remote")
            left, right = st.columns(2)
            with left:
                st.caption("CONTRAT")
                st.write(contract or "Not specified")
            with right:
                st.caption("REMOTE WORK")
                st.write(remote or "Not specified")

            st.caption("ANNOUNCED SALARY")
            minimum = selected_job.get("salary_min")
            maximum = selected_job.get("salary_max")
            if minimum is None and maximum is None:
                st.write("Not specified")
            else:
                if minimum is not None and maximum is not None:
                    salary = f"{minimum:,.0f} – {maximum:,.0f}"
                elif minimum is not None:
                    salary = f"From {minimum:,.0f}"
                else:
                    salary = f"Up to {maximum:,.0f}"
                period = selected_job.get("salary_period")
                st.write(f"{salary.replace(',', ' ')} {selected_job.get('salary_currency') or ''}" + (f" / {period}" if period else ""))

            st.divider()
            # Display these details directly, in two compact rows.
            for fields in [
                [("EXPERIENCE", "experience_level"), ("EDUCATION", "education_level")],
                [("START DATE", "start_date"), ("MINIMUM DURATION (SOURCE VALUE)", "contract_duration_min")],
            ]:
                columns = st.columns(2)
                # 
                for column, (label, field) in zip(columns, fields):
                    with column:
                        st.caption(label)
                        value = selected_job.get(field)
                        st.write(value if value is not None and value != "" else "Not specified")

            spontaneous = selected_job.get("is_spontaneous_application")
            st.caption("SPONTANEOUS APPLICATION")
            st.write("Not specified" if spontaneous is None else "Yes" if spontaneous else "No")

            for label, field in [("Skills", "skills"), ("Tools", "tools"), ("Perks and Benefits", "perks_and_benefits")]:
                with st.expander(label):
                    values = selected_job.get(field) or []
                    if values:
                        for value in values:
                            st.write("• " + str(value))
                    else:
                        st.caption("Not specified")

            offer_url = selected_job.get("url") or ""
            if offer_url.startswith(("https://", "http://")):
                st.link_button("View the original offer ↗", offer_url, type="primary", use_container_width=True)


st.subheader("Number of offers by contract type")
st.caption("The offers corresponding to the filters are counted only once, even with multiple locations.")

# Count the offers for each contract type.
contract_counts = {}
for index in filtered_indices:
    contract = jobs[index].get("contract_type") or "Not specified"
    contract_counts[contract] = contract_counts.get(contract, 0) + 1

if contract_counts:
    figure = px.bar(
        x=list(contract_counts.keys()),
        y=list(contract_counts.values()),
        labels={"x": "Contract Type", "y": "Number of Offers"},
        text_auto=True,
        color_discrete_sequence=["#F4C542"],
    )
    figure.update_yaxes(nticks=6, tickformat="d", rangemode="tozero")
    st.plotly_chart(figure, use_container_width=True)
else:
    st.info("No offers to display with these filters.")
