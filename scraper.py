import json
import os
from pathlib import Path
import random
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# config 
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36" # my chrome agent
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

def create_driver():
    options = Options()

    # config chrome options
    if HEADLESS:
        options.add_argument("--headless=new")

    options.add_argument(f"--user-agent={AGENT}")
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--lang=fr-FR")

    # Docker supplies Chromium and its driver; local use keeps Selenium Manager.
    if os.getenv("CHROME_BIN"):
        options.binary_location = os.environ["CHROME_BIN"]
    if os.getenv("RUNNING_IN_DOCKER") == "1":
        options.add_argument("--no-sandbox")

    # config driver
    if os.getenv("CHROMEDRIVER"):
        driver = webdriver.Chrome(service=Service(os.environ["CHROMEDRIVER"]), options=options)
    else:
        driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(30)  # max 30s to load a page
    return driver

def get_job_advantages(driver):
    benefits = set() 

    # Get the benefits from the main page.
    tags = driver.find_elements(By.CSS_SELECTOR, "._benefit-tag_46bm2_36")
    for tag in tags:
        spans = tag.find_elements(By.XPATH, "(.//span)[1]") # first of all span (including nested ones) in the tag
        if spans and spans[0].text.strip():
            benefits.add(spans[0].text.strip())

    # search the button "Voir tout" in the section "Avantages" and click it to get more benefits
    buttons = driver.find_elements(By.XPATH,
        '//h2[normalize-space(.)="Avantages"]' # all (including nested) h2 with text "Avantages"
        '/ancestor::*[.//button[contains(normalize-space(.), "Voir tout")]][1]' # get the first ancestor of the h2 that contains a button with text "Voir tout"
        '//button[contains(normalize-space(.), "Voir tout")]', # get the button with text "Voir tout" in the ancestor
    )

    if buttons:
        try:
            wait = WebDriverWait(driver, 10) 
            button = wait.until(EC.element_to_be_clickable(buttons[0]))
            button.click()

            # wait for the benefits window to be visible
            wait.until(EC.visibility_of_element_located(
                (By.CSS_SELECTOR, '[aria-label="Benefits"]')
            ))
            # wait for the benefits to be visible and get them
            tags = wait.until(EC.visibility_of_all_elements_located((
                By.CSS_SELECTOR,
                '[aria-label="Benefits"] ._root_7gysw_7._variant-warm_7gysw_128._size-md_7gysw_375',
            )))
            # get the text of the benefits and add them to the set
            for tag in tags:
                spans = tag.find_elements(By.XPATH, "(.//span)[1]") # first of all span (including nested ones) in the tag
                if spans and spans[0].text.strip():
                    benefits.add(spans[0].text.strip())
        except (TimeoutException, ElementClickInterceptedException):
            print("TimeoutException or ElementClickInterceptedException: Could not click the 'Voir tout' button or load the benefits window.")

    # Convertir le set en liste triée pour le fichier JSON.
    return sorted(benefits)


def extract_job(script_content, url, driver):
    # only extract content between push( and the last )
    content = script_content.split("push(", 1)[1].rsplit(")", 1)[0]

    data = json.loads(content)  # content to a list 

    # get the payload from the second element and split it by the first column to get the json string
    payload = data[1].split(":", 1)[1]
    page_data = json.loads(payload) # make it a list 


    # content can change depending on the page
    # find the block that contains the initialJobDescription
    if page_data and isinstance(page_data[0], list):
        blocks = page_data
    else:
        blocks = [page_data]

    job = None
    for block in blocks:
        if isinstance(block, list) and len(block) > 3:
            properties = block[3]
            if isinstance(properties, dict) and "initialJobDescription" in properties:
                job = properties["initialJobDescription"]["data"]["job"]
                break

    if job is None:
        raise ValueError(f" No initialJobDescription found for {url}")

    # get job advantages
    benefits = get_job_advantages(driver)
    
    # get the locations from the job data
    locations = []
    for office in job.get("offices") or []:
        locations.append({
            "city": office.get("city"),
            "country_code": office.get("country_code"),
            "latitude": office.get("latitude"),
            "longitude": office.get("longitude"),
        })

    return {
        "id": job.get("wttj_reference"),
        "title": job.get("name"),
        "company": (job.get("organization") or {}).get("name"),
        "published_at": job.get("published_at"),
        "is_spontaneous_application": job.get("is_spontaneous_application"),
        "contract_type": job.get("contract_type"),
        "contract_duration_min": job.get("contract_duration_min"),
        "experience_level": job.get("experience_level"),
        "education_level": job.get("education_level"),
        "start_date": job.get("start_date"),
        "category_name": ((job.get("profession") or {}).get("category_name") or {}).get("fr"),
        "skills": [skill["name"]["fr"] for skill in (job.get("skills") or []) if (skill.get("name") or {}).get("fr")],
        "tools": [tool["name"] for tool in (job.get("tools") or []) if (tool.get("name") or {})],
        "remote": job.get("remote"),
        "perks_and_benefits": benefits,
        "salary_min": job.get("salary_min"),
        "salary_max": job.get("salary_max"),
        "salary_currency": job.get("salary_currency"),
        "salary_period": job.get("salary_period"),
        "locations": locations,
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

    # Store the offers collected during this run.
    jobs = []
    output_file = urls_file.parent / "jobs.json"

    driver = create_driver()
    try:
        # wait till the page is loaded
        wait = WebDriverWait(driver, 15)
        print("Chrome is ready. Mode headless :", HEADLESS)

        for url in job_urls[:100]:
            random_delay = random.uniform(1, 5)  # random delay between 1 and 5 seconds
            time.sleep(random_delay)
            driver.get(url)

            # wait for the script containing initialJobDescription to be present in the page
            script = wait.until(
                EC.presence_of_element_located(
                    (By.XPATH, '//script[contains(., "initialJobDescription")]')
                )
            )

            script_content = script.get_attribute("textContent") # get the content of the script tag
            job_data = extract_job(script_content, url, driver)
            jobs.append(job_data)

            # Save after each offer. Replace the file with this run's results.
            with output_file.open("w", encoding="utf-8") as file:
                json.dump(jobs, file, ensure_ascii=False, indent=4)

            print(f"{len(jobs)} offers saved to {output_file}")

    except TimeoutException:
        print("TimeoutException: The page took too long to load or the script was not found.")
        print("Current URL:", driver.current_url)
        print("Page Title:", driver.title)
    finally:
        driver.quit()
