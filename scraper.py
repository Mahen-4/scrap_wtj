import json
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# config 
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36" # my chrome agent
HEADLESS = False  

def create_driver():
    options = Options()

    # config chrome options
    if HEADLESS:
        options.add_argument("--headless=new")

    options.add_argument(f"--user-agent={AGENT}")
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--lang=fr-FR")

    # config driver
    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(30)  # max 30s to load a page
    return driver


def extract_job(script_content, url):
    # 1. Garder ce qui se trouve entre les parenthèses de push(...).
    content = script_content.split("push(", 1)[1].rsplit(")", 1)[0]
    data = json.loads(content)  # Transforme [1, "..."] en liste Python.

    # 2. data[1] contient le texte '191:[...]'.
    # Retirer le numéro avant le premier ':' puis décoder la liste intérieure.
    payload = data[1].split(":", 1)[1]
    page_data = json.loads(payload)

    # 3. Le quatrième élément contient initialJobDescription.
    job = page_data[3]["initialJobDescription"]["data"]["job"]

    # Une offre peut avoir plusieurs lieux : les conserver dans une liste.
    locations = []
    for office in job.get("offices") or []:
        locations.append({
            "ville": office.get("city"),
            "pays": office.get("country_code"),
            "latitude": office.get("latitude"),
            "longitude": office.get("longitude"),
        })

    # get() renvoie None si le champ est absent (null en JSON).
    return {
        "id": job.get("wttj_reference"),
        "titre": job.get("name"),
        "entreprise": (job.get("organization") or {}).get("name"),
        "date_publication": job.get("published_at"),
        "contrat": job.get("contract_type"),
        "teletravail": job.get("remote"),
        "salaire_min": job.get("salary_min"),
        "salaire_max": job.get("salary_max"),
        "devise": job.get("salary_currency"),
        "periode_salaire": job.get("salary_period"),
        "localisations": locations,
        "url": url,
    }


if __name__ == "__main__":
    
    urls_file = Path(__file__).resolve().parent / "data" / "job_urls.txt"
    job_urls = []

    # read the job urls from the file
    with urls_file.open("r", encoding="utf-8") as file:
        for line in file:
            url = line.strip()  # remove whitespace and newline characters
            if url: 
                job_urls.append(url)

    if not job_urls:
        raise ValueError("No job URLs found.")

    print("Number of job URLs found:", len(job_urls))

    driver = create_driver()
    try:
        # wait till the page is loaded
        wait = WebDriverWait(driver, 15)
        print("Chrome is ready. Mode headless :", HEADLESS)

        # Pour commencer, ouvrir uniquement la première offre.
        url = job_urls[0]
        print("Opening:", url)
        driver.get(url)

        # Attendre une balise <script> contenant initialJobDescription.
        script = wait.until(
            EC.presence_of_element_located(
                (By.XPATH, '//script[contains(., "initialJobDescription")]')
            )
        )

        # Le contenu d'un script n'est pas visible : utiliser textContent.
        script_content = script.get_attribute("textContent")
        job_data = extract_job(script_content, url)
        print(json.dumps(job_data, ensure_ascii=False, indent=4))

    except TimeoutException:
        print("Délai dépassé : page non chargée ou script initialJobDescription absent.")
        print("URL actuelle :", driver.current_url)
        print("Titre de la page :", driver.title)
    finally:
        # Fermer le navigateur même si une erreur survient.
        driver.quit()
