import json
from pathlib import Path
import random
import time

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

        for url in job_urls[:10]:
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
            job_data = extract_job(script_content, url)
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
