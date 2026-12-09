import gzip
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.robotparser import RobotFileParser

import requests

# Config
BASE = "https://www.welcometothejungle.com"
AGENT = "EducationPurposeAgent"
HEADERS = {"User-Agent": AGENT}



# read robots.txt and get robots content and sitemaps 
def read_robots_txt(base_url, agent, headers):
    try:
        # get robots.txt content
        response = requests.get(BASE + "/robots.txt", headers=HEADERS, timeout=20)
        response.raise_for_status() # raise an error for bad responses
        robots_text = response.text

        if not robots_text.strip():
            raise ValueError("The robots.txt file is empty.")

        robots = RobotFileParser() # initialize the RobotFileParser toparse the robots.txt content
        robots.parse(robots_text.splitlines()) 
        sitemaps = robots.site_maps() or []
        print("Sitemaps :", sitemaps)
        return robots, sitemaps
    
    except requests.RequestException as e:
        raise ConnectionError(f"Error while fetching robots.txt : {e}")

robots, sitemaps = read_robots_txt(BASE, AGENT, HEADERS)
    
if not sitemaps:
    raise ValueError("No sitemap declared in robots.txt.")


# read a sitemap and return its kind and urls
def read_sitemap(url):

    # check if the URL is allowed by robots.txt
    if not robots.can_fetch(AGENT, url):
        raise PermissionError(f"URL not allowed : {url}")

    time.sleep(max(2, robots.crawl_delay(AGENT) or 0))
    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        content = response.content

        root = ET.fromstring(content) # parse the XML content of the sitemap to ElementTree
        kind = root.tag.split("}")[-1] # get the kind of sitemap (sitemapindex or urlset)

        #get only loc elements and extract their text content as URLs
        urls = []
        for element in root.findall("./{*}*/{*}loc"):
            if element.text:
                urls.append(element.text.strip())

        return kind, urls
    except requests.RequestException as e:
        raise ConnectionError(f"Error while fetching sitemap {url} : {e}")


# read sitemaps and get job sitemaps or job urls
job_sitemaps = []
job_urls = []

for url in sitemaps:
    kind, urls = read_sitemap(url)
    print(kind, "—", len(urls), "URL")

    if kind == "sitemapindex":
        # get only the sitemaps that contain job listings
        for sitemap_url in urls:
            if "job-listings" in sitemap_url:
                job_sitemaps.append(sitemap_url)

    elif kind == "urlset":
        job_urls.extend(urls)

print("Sitemaps with job listings :", len(job_sitemaps))
print(job_sitemaps, sep="\n")


# get job urls from job sitemaps
for url in job_sitemaps:
    kind, urls = read_sitemap(url)
    if kind == "urlset":
        job_urls.extend(urls)

print(job_urls[:5], sep="\n")


# get only the job urls that contain "/fr/companies/" and "/jobs/"
filtered_urls = []
for url in job_urls: 
    if "/fr/companies/" in url and "/jobs/" in url:
        if url not in filtered_urls:
            filtered_urls.append(url)

job_urls = filtered_urls
print("Number of filtered job URLs:", len(job_urls))
print(*job_urls[:5], sep="\n")


# save the job urls to a text file if any were found, otherwise raise an error
if not job_urls:
    raise ValueError("Aucune offre trouvée : vérifier le contenu des sitemaps.")

output = Path(__file__).resolve().parent / "data" / "job_urls.txt"
output.parent.mkdir(parents=True, exist_ok=True)

with output.open("w", encoding="utf-8") as f:
    f.writelines(f"{url}\n" for url in job_urls)

print(f"Urls saved to : {output}")
