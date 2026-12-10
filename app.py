import json
import unicodedata
from html import escape, unescape
from datetime import datetime
from pathlib import Path

import folium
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
</style>
""", unsafe_allow_html=True)
st.title("Explore les offres d’emploi")
st.caption("Les annonces Welcome to the Jungle, réunies sur une carte.")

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

# Two compact counters, with empty space on the right.
collected_column, matching_column, spacer = st.columns([1, 1, 3])
collected_column.metric(label="Offres collectées", value=len(jobs))

# Ignore accents and uppercase letters when searching.
def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in text if not unicodedata.combining(character))


search_column, category_column = st.columns(2)
with search_column:
    search = st.text_input("Rechercher un poste ou une entreprise", placeholder="Ex. ingénieur, Thales…")
with category_column:
    categories = sorted({job.get("category_name") or "Non renseignée" for job in jobs})
    selected_categories = st.multiselect("Catégorie", categories, placeholder="Toutes les catégories")

# Keep the original indices so clicks still identify the right offer.
filtered_indices = []
for index, job in enumerate(jobs):
    category = job.get("category_name") or "Non renseignée"
    text = f"{job.get('title') or ''} {job.get('company') or ''}"
    if selected_categories and category not in selected_categories:
        continue
    if normalize(search.strip()) not in normalize(text):
        continue
    filtered_indices.append(index)

matching_column.metric("Offres correspondantes", len(filtered_indices))
if not filtered_indices:
    st.info("Aucune offre ne correspond à ces filtres.")

# Hide a selected offer if it no longer matches the filters.
if st.session_state.get("selected_job_index") not in filtered_indices:
    st.session_state.pop("selected_job_index", None)

st.subheader("Les opportunités en France")

# create a map centred on France.
job_map = folium.Map(location=[46.6, 2.5], zoom_start=6)
# Gold circles for groups of nearby offers, drawn without an image file.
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
    # A job can have several locations.
    for location in job.get("locations") or []:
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
        folium.CircleMarker(
            location=[latitude, longitude],
            radius=8,
            color="#916600",
            fill=True,
            fill_color="#F4C542",
            fill_opacity=0.9,
            tooltip=escape(label),
        ).add_to(markers)
        marker_count += 1

st.caption(f"{marker_count} localisations affichées · Clique sur un groupe doré pour explorer les offres proches.")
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

# Keep the selected offer between Streamlit reruns.
clicked_label = (map_event or {}).get("last_object_clicked_tooltip")
if clicked_label:
    selected_index = offers_by_label.get(unescape(clicked_label))
    if selected_index is not None:
        st.session_state["selected_job_index"] = selected_index

with details_column:
    st.subheader("Détail de l’offre")
    selected_index = st.session_state.get("selected_job_index")
    if selected_index is None or selected_index >= len(jobs):
        st.info("Clique sur un point doré pour découvrir l’offre. Zoome ou clique sur un groupe pour séparer les points proches.")
    else:
        selected_job = jobs[selected_index]
        with st.container(border=True):
            st.caption(selected_job.get("company") or "Entreprise non renseignée")
            st.subheader(selected_job.get("title") or "Titre non renseigné")

            cities = sorted({place["city"] for place in (selected_job.get("locations") or []) if place.get("city")})
            st.write("📍 " + (", ".join(cities) or "Lieu non renseigné"))

            published_at = selected_job.get("published_at")
            try:
                published_at = datetime.fromisoformat(published_at.replace("Z", "+00:00")).strftime("%d/%m/%Y") if published_at else "Non renseignée"
            except ValueError:
                published_at = "Non renseignée"
            st.caption(f"Publication : {published_at}")
            st.divider()

            contracts = {"full_time": "Temps plein", "part_time": "Temps partiel", "internship": "Stage", "freelance": "Freelance", "temporary": "Temporaire", "apprenticeship": "Alternance"}
            remote_labels = {"partial": "Partiel", "fulltime": "Complet", "full": "Complet", "no": "Sur site", "unknown": "Non renseigné"}
            contract = selected_job.get("contract_type")
            remote = selected_job.get("remote")
            left, right = st.columns(2)
            with left:
                st.caption("CONTRAT")
                st.write(contracts.get(contract, contract) or "Non renseigné")
            with right:
                st.caption("TÉLÉTRAVAIL")
                st.write(remote_labels.get(remote, remote) or "Non renseigné")

            st.caption("RÉMUNÉRATION ANNONCÉE")
            minimum = selected_job.get("salary_min")
            maximum = selected_job.get("salary_max")
            if minimum is None and maximum is None:
                st.write("Non renseignée")
            else:
                if minimum is not None and maximum is not None:
                    salary = f"{minimum:,.0f} – {maximum:,.0f}"
                elif minimum is not None:
                    salary = f"À partir de {minimum:,.0f}"
                else:
                    salary = f"Jusqu’à {maximum:,.0f}"
                period = selected_job.get("salary_period")
                period = {"yearly": "an", "monthly": "mois", "daily": "jour", "hourly": "heure"}.get(period, period)
                st.write(f"{salary.replace(',', ' ')} {selected_job.get('salary_currency') or ''}" + (f" / {period}" if period else ""))

            with st.expander("Profil et conditions"):
                for label, field in [("Métier", "category_name"), ("Expérience", "experience_level"), ("Études", "education_level"), ("Début", "start_date"), ("Durée minimale (valeur source)", "contract_duration_min")]:
                    value = selected_job.get(field)
                    st.write(f"{label} : {value if value is not None else 'Non renseigné'}")
                spontaneous = selected_job.get("is_spontaneous_application")
                st.write("Candidature spontanée : " + ("Non renseigné" if spontaneous is None else "Oui" if spontaneous else "Non"))

            for label, field in [("Compétences", "skills"), ("Outils", "tools"), ("Avantages", "perks_and_benefits")]:
                with st.expander(label):
                    values = selected_job.get(field) or []
                    if values:
                        for value in values:
                            st.write("• " + str(value))
                    else:
                        st.caption("Non renseignés")

            offer_url = selected_job.get("url") or ""
            if offer_url.startswith(("https://", "http://")):
                st.link_button("Voir l’offre originale ↗", offer_url, type="primary", use_container_width=True)
