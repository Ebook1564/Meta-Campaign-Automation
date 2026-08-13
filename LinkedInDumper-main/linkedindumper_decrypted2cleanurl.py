import requests
import random
import json
import re
import argparse
from argparse import RawTextHelpFormatter
import sys
import time
import unidecode
from datetime import datetime
import urllib.parse
import threading
import csv
import os
from urllib.parse import urlparse

# You may store your session cookie here persistently
li_at = "AQEDAV8bdg8AEwONAAABn2ToPX4AAAGgDsGpS00AR8nNSxSDDa4mPmeA19OUA7dZ4jCt3iTJOLvg3SL30J5P1FD823KBUc89NFZ40btpNqby-iVztSouh4bZFdeLr--nDoLQpfPE8GqrOj4R0UuJNCKe"

# Separate session cookie for Sales Navigator ("encrypted") lead URLs, since Sales Nav
# access is tied to its own subscription/session and may differ from the regular li_at above
sales_li_at = ""

# CSV input options (alternative to --url)
# Set csv_file to the path of a CSV containing LinkedIn / Sales Navigator links;
# it is used automatically when --csv is not given on the command line.
csv_file = "Author_book-data - Sheet1"

# Column within csv_file that contains the encrypted / profile links.
# Use a header name (e.g. "LinkedIn URL") or a 0-based column index.
# Leave empty ("") to auto-detect URLs in any column.
csv_url_column = "linkedin_url"

# Proxies for dev
proxies = {
  "http": "http://127.0.0.1:8080",
  "https": "http://127.0.0.1:8080",
}

# Converting German umlauts
special_char_map = {ord('ä'):'ae', ord('ü'):'ue', ord('ö'):'oe', ord('ß'):'ss'}

format_examples = '''
--email-format '{0}.{1}@example.com' --> john.doe@example.com
--email-format '{0[0]}.{1}@example.com' --> j.doe@example.com
--email-format '{1}@example.com' --> doe@example.com
--email-format '{0}@example.com' --> john@example.com
--email-format '{0[0]}{1[0]}@example.com' --> jd@example.com
'''

parser = argparse.ArgumentParser("linkedindumper.py", formatter_class=RawTextHelpFormatter)
parser.add_argument("--url", metavar='<linkedin-url>', help="A LinkedIn company url - https://www.linkedin.com/company/<company>\nor an individual profile url - https://www.linkedin.com/in/<username>\nor a Sales Navigator lead url - https://www.linkedin.com/sales/lead/<id>,NAME_SEARCH,xxxx\n(alternative to --csv)", type=str, required=False)
parser.add_argument("--csv", metavar='<file>', help="Input CSV containing Sales Navigator / LinkedIn profile URLs (auto-detected in any column, or restricted to the csv_url_column variable). Falls back to the 'csv_file' variable if not given. One JSON per profile is written to --csv-output-dir, and each processed row is annotated with a 'cleaned_url' column.", type=str, required=False)
parser.add_argument("--csv-output-dir", metavar='<dir>', help="Output directory for per-profile JSONs when using --csv (default: ./outputs)", type=str, default="outputs")
parser.add_argument("--delay", metavar='<seconds>', help="Delay between CSV rows in seconds (default: 0.5)", type=float, default=0.5)
parser.add_argument("--cookie", metavar='<cookie>', help="LinkedIn 'li_at' session cookie", type=str, required=False)
parser.add_argument("--sales-cookie", metavar='<sales-cookie>', help="LinkedIn Sales Navigator 'li_at' session cookie, used for encrypted /sales/lead/ URLs", type=str, required=False)
parser.add_argument("--include-private-profiles", help="Show private accounts too", required=False, action='store_true')
parser.add_argument("--include-contact-infos", help="Query each employee and retrieve contact infos", required=False, action='store_true')
parser.add_argument("--jitter", help="Add a random jitter to HTTP requests", required=False, action='store_true')
parser.add_argument("--email-format", help="Python string format for emails; for example:"+format_examples, metavar="<mail-format>", required=False, type=str)
parser.add_argument("--output-json", help="Store single profile result in json output file (ignored with --csv)", metavar="<json-file>", type=str, required=False)
parser.add_argument("--output-csv", help="Store single profile result in csv output file (ignored with --csv)", metavar="<csv-file>", type=str, required=False)

args = parser.parse_args()
url = args.url

# Optional CSRF token, not needed for GET requests but still defined to be sure
JSESSIONID = "ajax:5739908118104050450"

# Overwrite variables if set via CLI
if args.cookie:
    li_at = args.cookie
if args.sales_cookie:
    sales_li_at = args.sales_cookie

mailformat = args.email_format if args.email_format else False

headers = {
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:102.0) Gecko/20100101 Firefox/102.0',
    'Content-type': 'application/json',
    'Csrf-Token': JSESSIONID
}
cookies_dict = {"li_at": li_at, "JSESSIONID": JSESSIONID}
sales_cookies_dict = {"li_at": sales_li_at or li_at, "JSESSIONID": JSESSIONID}

def print_logo():
    print("""\

 ██▓     ██▓ ███▄    █  ██ ▄█▀▓█████ ▓█████▄  ██▓ ███▄    █ ▓█████▄  █    ██  ███▄ ▄███▓ ██▓███  ▓█████  ██▀███  
▓██▒    ▓██▒ ██ ▀█   █  ██▄█▒ ▓█   ▀ ▒██▀ ██▌▓██▒ ██ ▀█   █ ▒██▀ ██▌ ██  ▓██▒▓██▒▀█▀ ██▒▓██░  ██▒▓█   ▀ ▓██ ▒ ██▒
▒██░    ▒██▒▓██  ▀█ ██▒▓███▄░ ▒███   ░██   █▌▒██▒▓██  ▀█ ██▒░██   █▌▓██  ▒██░▓██    ▓██░▓██░ ██▓▒▒███   ▓██ ░▄█ ▒
▒██░    ░██░▓██▒  ▐▌██▒▓██ █▄ ▒▓█  ▄ ░▓█▄   ▌░██░▓██▒  ▐▌██▒░▓█▄   ▌▓▓█  ░██░▒██    ▒██ ▒██▄█▓▒ ▒▒▓█  ▄ ▒██▀▀█▄  
░██████▒░██░▒██░   ▓██░▒██▒ █▄░▒████▒░▒████▓ ░██░▒██░   ▓██░░▒████▓ ▒▒█████▓ ▒██▒   ░██▒▒██▒ ░  ░░▒████▒░██▓ ▒██▒
░ ▒░▓  ░░▓  ░ ▒░   ▒ ▒ ▒ ▒▒ ▓▒░░ ▒░ ░ ▒▒▓  ▒ ░▓  ░ ▒░   ▒ ▒  ▒▒▓  ▒ ░▒▓▒ ▒ ▒ ░ ▒░   ░  ░▒▓▒░ ░  ░░░ ▒░ ░░ ▒▓ ░▒▓░
░ ░ ▒  ░ ▒ ░░ ░░   ░ ▒░░ ░▒ ▒░ ░ ░  ░ ░ ▒  ▒  ▒ ░░ ░░   ░ ▒░ ░ ▒  ▒ ░░▒░ ░ ░ ░  ░      ░░▒ ░      ░ ░  ░  ░▒ ░ ▒░
  ░ ░    ▒ ░   ░   ░ ░ ░ ░░ ░    ░    ░ ░  ░  ▒ ░   ░   ░ ░  ░ ░  ░  ░░░ ░ ░ ░      ░   ░░          ░     ░░   ░ 
    ░  ░ ░           ░ ░  ░      ░  ░   ░     ░           ░    ░       ░            ░               ░  ░   ░     
                                      ░                      ░                                         ░ by LRVT      
    """)

def clean_data(data):
    emoj = re.compile("[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF"
                      "\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF"
                      "\U00002500-\U00002BEF\U00002702-\U000027B0"
                      "\U000024C2-\U0001F251\U0001f926-\U0001f937"
                      "\U00010000-\U0010ffff\u2640-\u2642\u2600-\u2B55"
                      "\u200d\u23cf\u23e9\u231a\ufe0f\u3030]+", re.UNICODE)
    cleaned = re.sub(emoj, '', data).strip()
    cleaned = cleaned.replace('Ü','Ue').replace('Ä','Ae').replace('Ö','Oe').replace('ü','ue').replace('ä','ae').replace('ö','oe')
    cleaned = cleaned.replace(',', '').replace(';', ',')
    cleaned = unidecode.unidecode(cleaned)
    return cleaned.strip()

def parse_employee_results(results):
    employee_dict = []
    for employee in results:
        try:
            account_name = clean_data(employee["itemUnion"]['entityResult']["title"]["text"]).split(" ")
            badwords = ['Prof.', 'Dr.', 'M.A.', ',', 'LL.M.']
            for word in list(account_name):
                if word in badwords:
                    account_name.remove(word)
            firstname = ' '.join(account_name[:-1]) if len(account_name) > 2 else account_name[0]
            lastname = account_name[-1]
        except:
            continue

        try:
            position = clean_data(employee["itemUnion"]['entityResult']["primarySubtitle"]["text"])
        except:
            position = "N/A"

        gender = "N/A"

        try:
            location = employee["itemUnion"]['entityResult']["secondarySubtitle"]["text"]
        except:
            location = "N/A"

        try:
            profile_link = employee["itemUnion"]['entityResult']["navigationUrl"].split("?")[0]
        except:
            profile_link = "N/A"

        if args.include_private_profiles or (firstname != "LinkedIn" and lastname != "Member"):

            if args.include_contact_infos and profile_link.startswith("https://www.linkedin.com/in/"):
                username = profile_link.rstrip("/").split("/")[-1]
                full_details = get_employee_contact_infos(username)

                employee_dict.append({
                    "firstname": firstname,
                    "lastname": lastname,
                    "position": position,
                    "gender": gender,
                    "location": location,
                    "profile_link": profile_link,
                    "contact_info": full_details
                })
            else:
                if (firstname != "LinkedIn" and lastname != "Member"):
                    profile_link = profile_link
                else:
                    profile_link = "N/A"
                    
                employee_dict.append({
                    "firstname": firstname,
                    "lastname": lastname,
                    "position": position,
                    "gender": gender,
                    "location": location,
                    "profile_link": profile_link,
                    "contact_info": {}
                })                

    return employee_dict

def get_company_id(company):
    company_encoded = urllib.parse.quote(company)
    api1 = f"https://www.linkedin.com/voyager/api/voyagerOrganizationDashCompanies?decorationId=com.linkedin.voyager.dash.deco.organization.MiniCompany-10&q=universalName&universalName={company_encoded}"
    r = requests.get(api1, headers=headers, cookies=cookies_dict, timeout=200)#, proxies=proxies, verify=False)
    return r.json()["elements"][0]["entityUrn"].split(":")[-1]

def get_employee_data(company_id, start, count=10):
    api2 = f"https://www.linkedin.com/voyager/api/search/dash/clusters?decorationId=com.linkedin.voyager.dash.deco.search.SearchClusterCollection-165&origin=COMPANY_PAGE_CANNED_SEARCH&q=all&query=(flagshipSearchIntent:SEARCH_SRP,queryParameters:(currentCompany:List({company_id}),resultType:List(PEOPLE)),includeFiltersInResponse:false)&count={count}&start={start}"
    r = requests.get(api2, headers=headers, cookies=cookies_dict, timeout=200)#, proxies=proxies, verify=False)
    return r.json()

def _profile_elements(data):
    return data.get("data", {}) \
        .get("identityDashProfilesByMemberIdentity", {}) \
        .get("elements", [])

def fetch_profile_json(username, cookies):
    api3 = f"https://www.linkedin.com/voyager/api/graphql?includeWebMetadata=true&variables=(memberIdentity:{username})&queryId=voyagerIdentityDashProfiles.c7452e58fa37646d09dae4920fc5b4b9"
    r = requests.get(api3, headers=headers, cookies=cookies, timeout=200)#, proxies=proxies, verify=False)

    try:
        return r.json()
    except Exception as e:
        print("[!] Failed to decode JSON:", e)
        return None

def get_employee_contact_infos(username, cookies=None):
    request_cookies = cookies if cookies else cookies_dict

    # Sales Navigator ('encrypted') ids like "ACwA..." / "ACoA..." are NOT public
    # identifiers. Voyager can often resolve them directly as memberIdentity (that is
    # what Sales Nav's own frontend does). If that returns no profile, fall back to
    # resolving the id via LinkedIn's web redirect, then query with the public id.
    if username.startswith("ACwA") or username.startswith("ACoA"):
        data = fetch_profile_json(username, request_cookies)
        if data is None:
            return None
        if not _profile_elements(data):
            resolved = resolve_encrypted_member_id(username, request_cookies)
            if resolved is None:
                return None
            username = resolved
            data = fetch_profile_json(username, request_cookies)
            if data is None:
                return None
    else:
        data = fetch_profile_json(username, request_cookies)
        if data is None:
            return None

    # Init default values
    full_name = email = birthdate = address = phone = public_identifier = None
    websites = []
    instant_messengers = []

    elements = _profile_elements(data)

    # Pick the first profile if it exists
    if elements:
        profile = elements[0]

        first = profile.get("firstName")
        last = profile.get("lastName")
        public_identifier = profile.get("publicIdentifier")

        # Email
        email_data = profile.get("emailAddress")
        email = email_data.get("emailAddress") if isinstance(email_data, dict) else None

        # Address
        address = profile.get("address")

        # Birthdate
        birth = profile.get("birthDateOn")
        if isinstance(birth, dict):
            day = birth.get("day")
            month = birth.get("month")
            birthdate = f"{day}. {month_to_string(month)}" if day and month else None
        else:
            birthdate = None

        # Phone
        phone = None
        phones = profile.get("phoneNumbers", [])
        if phones and isinstance(phones, list):
            phone_obj = phones[0].get("phoneNumber")
            if isinstance(phone_obj, dict):
                phone = phone_obj.get("number")

        # Websites
        websites_data = profile.get("websites", [])
        for site in websites_data:
            url = site.get("url")
            if url:
                websites.append(url)

        ims = profile.get("instantMessengers", [])
        for im in ims:
            provider = im.get("provider")
            im_username = im.get("id")
            if provider and im_username:
                instant_messengers.append(f"{provider}:{im_username}")                

    return {
        "firstname": first,
        "lastname": last,
        "email": email,
        "birthdate": birthdate,
        "address": address,
        "phone": phone,
        "websites": websites,
        "instant_messengers": instant_messengers,
        "public_identifier": public_identifier
    }

def get_profile_username(profile_url):
    path = urlparse(profile_url).path
    last_segment = path.rstrip("/").split("/")[-1]
    # Sales Navigator lead URLs encode "<id>,<context>,<highlight>" in the last segment.
    # Commas (or other characters) may also be percent-encoded (%2C), so unquote first.
    return urllib.parse.unquote(last_segment).split(",")[0]

# Browser-like headers for LinkedIn web pages. The Voyager API headers (with the fake
# Csrf-Token and application/json content-type) trigger bot detection / authwall on
# page requests, so never reuse them for page GETs.
browser_headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

def resolve_encrypted_member_id(enc_id, cookies):
    """Resolve a Sales Navigator ('encrypted') member id to the public vanity identifier.

    LinkedIn recognizes /in/<encrypted-id> as a 'Unique ID URL' and redirects it to the
    public profile URL when requested with a valid session cookie. We follow that redirect
    and extract the vanity slug. If no redirect happens, fall back to parsing the returned
    page for the publicIdentifier / member URN.
    """
    probe = requests.get(
        f"https://www.linkedin.com/in/{enc_id}",
        headers=browser_headers,
        cookies=cookies,
        allow_redirects=True,
        timeout=200,
    )

    final_url = probe.url
    final_path = urlparse(final_url).path.rstrip("/")
    final_segment = final_path.split("/")[-1] if final_path else ""

    if final_segment and final_segment != enc_id and "/in/" in final_path:
        return final_segment

    if "/authwall" in final_url or "/login" in final_url or probe.status_code in (401, 403):
        print("[!] Resolving the encrypted id hit a LinkedIn login/authwall.")
        print("    > The session cookie may be invalid/expired or the profile is out of network.")
        return None

    m = re.search(r'"publicIdentifier":\s*"([^"]+)"', probe.text)
    if m:
        return m.group(1)

    m = re.search(r'urn:li:member:([0-9]+)', probe.text)
    if m:
        print(f"[i] Encrypted id resolved to numeric member id {m.group(1)}, but no public identifier found.")
        return None

    print(f"[!] Could not resolve encrypted member id '{enc_id}' to a public identifier.")
    return None

def get_url_type(link):
    parsed = urlparse(link)
    if parsed.scheme not in ('https', 'http') or parsed.netloc not in ('www.linkedin.com', 'linkedin.com'):
        return "invalid"
    if parsed.path.startswith('/company/'):
        return "company"
    if parsed.path.startswith('/sales/lead/'):
        return "encrypted"
    if parsed.path.startswith('/in/'):
        return "decrypted"
    return "invalid"

def decrypt_profile_url(link):
    """Normalize a Sales Navigator lead URL ('encrypted') into its canonical /in/<id> form ('decrypted')."""
    member_id = get_profile_username(link)
    return f"https://www.linkedin.com/in/{member_id}"

def month_to_string(month):
    months = {
        1: "Januar", 2: "Februar", 3: "März", 4: "April",
        5: "Mai", 6: "Juni", 7: "Juli", 8: "August",
        9: "September", 10: "Oktober", 11: "November", 12: "Dezember"
    }
    return months.get(month, f"Monat {month}")

def progressbar(it, prefix="", size=60, out=sys.stdout):
    count = len(it)
    def show(j):
        x = int(size * j / count)
        print("{}[{}{}] {}/{}".format(prefix, "#" * x, "." * (size - x), j, count), end='\r', file=out, flush=True)
    show(0)
    for i, item in enumerate(it):
        yield item
        show(i + 1)
    print("\n", flush=True, file=out)

def dump_profile(url, url_type="decrypted", original_url=None, output_dir=None, show_logo=True):
    try:
        username = get_profile_username(url)

        if show_logo:
            print_logo()

        if url_type == "encrypted":
            print("[i] URL Type: Encrypted (Sales Navigator Lead)")
            print("[i] Original URL: " + original_url)
            print("[i] Decrypted URL: " + url)
            print("[i] Cookie Used: sales_li_at")
            request_cookies = sales_cookies_dict
        else:
            print("[i] URL Type: Decrypted (Profile)")
            print("[i] Cookie Used: li_at")
            request_cookies = cookies_dict

        print("[i] Profile Username: " + username)
        print("[i] Dumping Date: " + datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
        print()

        contact_info = get_employee_contact_infos(username, cookies=request_cookies)

        if contact_info is None:
            print("[!] Could not retrieve profile data. Either the profile doesn't exist, is out of network, or the session cookie is invalid/expired.")
            return False, None

        resolved_username = contact_info.get("public_identifier") or username
        profile_link = f"https://www.linkedin.com/in/{resolved_username}"

        if mailformat:
            firstname_clean = (contact_info.get("firstname") or "").replace(".", "").lower().translate(special_char_map)
            lastname_clean = (contact_info.get("lastname") or "").replace(".", "").lower().translate(special_char_map)
            contact_info["email"] = mailformat.format(firstname_clean, lastname_clean) if not contact_info.get("email") else contact_info["email"]

        contact_info["profile_link"] = profile_link

        if contact_info.get("public_identifier") and contact_info["public_identifier"] != username:
            print(f"[i] Resolved Vanity URL: {profile_link}")
            print()

        # Decide the output file AFTER resolution so filenames use the cleaned username
        # (e.g. florianpoullin.json) instead of the encrypted/decrypted id.
        if output_dir:
            output_json = os.path.join(output_dir, str(resolved_username) + ".json")
        elif args.output_json:
            output_json = args.output_json
        elif not args.output_csv:
            output_json = str(resolved_username) + ".json"
        else:
            output_json = None

        legend = "Firstname;Lastname;Email;Birthdate;Address;Phone;Websites;InstantMessengers;Profile"
        if output_dir:
            print(f"[i] {contact_info.get('firstname')} {contact_info.get('lastname')} -> {profile_link}")
            print()
        elif not args.output_csv and not output_json:
            print(legend)
            print(f"{contact_info.get('firstname')};{contact_info.get('lastname')};{contact_info.get('email')};{contact_info.get('birthdate')};{contact_info.get('address')};{contact_info.get('phone')};{','.join(contact_info.get('websites') or [])};{','.join(contact_info.get('instant_messengers') or [])};{contact_info.get('profile_link')}")
            print()
        else:
            for key, value in contact_info.items():
                print(f"[i] {key}: {value}")
            print()

        if output_json:
            try:
                output_data = {
                    "profile_username": resolved_username,
                    "profile_url": profile_link,
                    "input_url": original_url or url,
                    "timestamp": datetime.now().isoformat(),
                    "profile": contact_info
                }
                with open(output_json, 'w', encoding='utf-8') as f:
                    json.dump(output_data, f, ensure_ascii=False, indent=4)
                print(f"[i] Results written to JSON: {output_json}")
            except Exception as e:
                print(f"[!] Error writing JSON: {e}")

        if args.output_csv and not output_dir:
            try:
                with open(args.output_csv, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f, delimiter=';')
                    writer.writerow(["Firstname", "Lastname", "Email", "Birthdate", "Address", "Phone", "Websites", "InstantMessengers", "Profile"])
                    writer.writerow([
                        contact_info.get('firstname'), contact_info.get('lastname'), contact_info.get('email'),
                        contact_info.get('birthdate'), contact_info.get('address'), contact_info.get('phone'),
                        ','.join(contact_info.get('websites') or []), ','.join(contact_info.get('instant_messengers') or []),
                        contact_info.get('profile_link')
                    ])
                print(f"[i] Results written to CSV: {args.output_csv}")
            except Exception as e:
                print(f"[!] Error writing CSV: {e}")

        print(f"[i] Successfully crawled profile '{resolved_username}'. Hurray ^_-")
        return True, profile_link

    except Exception as e:
        print("[!] Exception. Either API has changed and this script is broken or authentication failed.")
        print("    > Set 'li_at' variable permanently in script or use the '--cookie' CLI flag!")
        print(f"[debug] {e}")
        return False, None

def dump_company(url):
    if url.startswith('https://www.linkedin.com/company/'):
        try:
            company = url.partition('company/')[2].split('/')[0]
            company_id = get_company_id(company)
            response = get_employee_data(company_id, 0)
            paging_total = response["paging"]["total"]
            required_pagings = -(-paging_total // 10)

            if args.include_contact_infos and not args.output_json:
                args.output_json = str(company) + ".json"

            employee_dict = []

            print_logo()

            print("[i] Company Name: " + company)
            print("[i] Company X-ID: " + company_id)
            print("[i] LN Employees: " + str(paging_total) + " employees found")
            print("[i] Dumping Date: " + datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
            if mailformat:
                print("[i] Email Format: " + mailformat)

            if args.output_csv or args.output_json:
                print()
            for page in progressbar(range(required_pagings), "Progress: ", 40):
                if args.jitter:
                    time.sleep(random.choice([0.5, 1, 0.8, 0.3, 3, 1.5, 5]))
                data = get_employee_data(company_id, page * 10)
                for i in range(3):
                    try:
                        results = data["elements"][i]["items"]
                        employee_dict.extend(parse_employee_results(results))
                    except:
                        pass

            seen = set()
            unique_employees = []
            for d in employee_dict:
                dedupe_key = (d.get("firstname"), d.get("lastname"), d.get("profile_link"))
                if dedupe_key not in seen:
                    seen.add(dedupe_key)
                    unique_employees.append(d)
            employee_dict = unique_employees

            if mailformat:
                for person in employee_dict:
                    firstname_clean = person["firstname"].replace(".", "").lower().translate(special_char_map)
                    lastname_clean = person["lastname"].replace(".", "").lower().translate(special_char_map)
                    if firstname_clean == "linkedin" and lastname_clean == "member":
                        person["email"] = "N/A"
                    else:
                        person["email"] = mailformat.format(firstname_clean, lastname_clean)

            if mailformat:
                legend = "Firstname;Lastname;Email;Position;Gender;Location;Profile"
            else:
                legend = "Firstname;Lastname;Position;Gender;Location;Profile"

            if not args.output_csv and not args.output_json:
                print(legend)
                for person in employee_dict:
                    if mailformat:
                        print(f"{person['firstname']};{person['lastname']};{person['email']};{person['position']};{person['gender']};{person['location']};{person['profile_link']}")                        
                    else:
                        print(f"{person['firstname']};{person['lastname']};{person['position']};{person['gender']};{person['location']};{person['profile_link']}")
                print()

            if args.output_json:
                try:
                    output_data = {
                        "company_id": company_id,
                        "company_url": url,
                        "company_slug": company,
                        "timestamp": datetime.now().isoformat(),
                        "employees": employee_dict
                    }
                    with open(args.output_json, 'w', encoding='utf-8') as f:
                        json.dump(output_data, f, ensure_ascii=False, indent=4)
                    print(f"[i] Results written to JSON: {args.output_json}")
                except Exception as e:
                    print(f"[!] Error writing JSON: {e}")

            if args.output_csv:
                try:
                    with open(args.output_csv, 'w', newline='', encoding='utf-8') as f:
                        writer = csv.writer(f, delimiter=';')
                        if mailformat:
                            writer.writerow(["Firstname", "Lastname", "Email", "Position", "Gender", "Location", "Profile"])
                            for p in employee_dict:
                                writer.writerow([p['firstname'], p['lastname'], p['email'], p['position'], p['gender'], p['location'], p['profile_link']])
                        else:
                            writer.writerow(["Firstname", "Lastname", "Position", "Gender", "Location", "Profile"])
                            for p in employee_dict:
                                writer.writerow([p['firstname'], p['lastname'], p['position'], p['gender'], p['location'], p['profile_link']])
                    print(f"[i] Results written to CSV: {args.output_csv}")
                except Exception as e:
                    print(f"[!] Error writing CSV: {e}")

            print(f"[i] Successfully crawled {len(employee_dict)} unique {company} employee(s). Hurray ^_-")

        except Exception as e:
            print("[!] Exception. Either API has changed and this script is broken or authentication failed.")
            print("    > Set 'li_at' variable permanently in script or use the '--cookie' CLI flag!")
            print(f"[debug] {e}")

def normalize_candidate_url(raw):
    """Normalize a raw CSV cell into a parseable URL, or None if it is not a LinkedIn URL."""
    if raw is None:
        return None
    candidate = str(raw).strip().strip('"').strip("'").strip()
    if not candidate:
        return None
    if candidate.startswith("linkedin.com/"):
        candidate = "https://" + candidate
    elif candidate.startswith("www.linkedin.com/"):
        candidate = "https://" + candidate
    return candidate

def read_csv_profile_urls(path):
    """Read a CSV, pick the column with the encrypted / profile links, and return
    (urls, positions, skipped).

    csv_url_column (header name or 0-based index) restricts which column is read;
    otherwise URL cells are auto-detected in any column. 'positions' maps each
    deduplicated profile key to the full-file row indices that produced it, so the
    CSV can be annotated with a cleaned_url column later."""
    with open(path, 'r', encoding='utf-8-sig') as f:
        rows = list(csv.reader(f))

    target_index = None
    data_start = 0
    if csv_url_column:
        try:
            target_index = int(csv_url_column)
        except ValueError:
            data_start = 1 if rows else 0
            if rows:
                wanted = csv_url_column.strip().lower()
                for i, cell in enumerate(rows[0]):
                    if cell and cell.strip().lower() == wanted:
                        target_index = i
                        break
            if target_index is None:
                print(f"[!] Column '{csv_url_column}' not found in CSV header. Falling back to auto-detection.")

    urls = []
    positions = {}
    seen = set()
    skipped = 0
    for row_idx in range(data_start, len(rows)):
        row = rows[row_idx]
        if target_index is None:
            cells = row
        elif target_index < len(row):
            cells = [row[target_index]]
        else:
            cells = []
        for cell in cells:
            candidate = normalize_candidate_url(cell)
            if not candidate:
                skipped += 1
                continue
            url_type = get_url_type(candidate)
            if url_type == "invalid":
                skipped += 1
                continue
            if url_type == "company":
                skipped += 1
                continue
            key = get_profile_username(candidate)
            if not key:
                skipped += 1
                continue
            positions.setdefault(key, []).append(row_idx)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            urls.append(candidate)
    return urls, positions, skipped

def dump_profiles_from_csv(path):
    output_dir = args.csv_output_dir
    os.makedirs(output_dir, exist_ok=True)

    print_logo()
    print(f"[i] Reading URLs from CSV: {path}")
    if csv_url_column:
        print(f"[i] Using column: '{csv_url_column}'")
    print(f"[i] Output directory: {output_dir}")

    urls, positions, skipped = read_csv_profile_urls(path)
    if not urls:
        print("[!] No profile / Sales Navigator lead URLs found in CSV.")
        return
    print(f"[i] Found {len(urls)} unique profile URL(s) in CSV. ({skipped} cell(s) skipped as invalid/duplicate/company)")
    print()

    # Load the full CSV so each matching row can be annotated with its cleaned URL.
    with open(path, 'r', encoding='utf-8-sig') as f:
        rows = list(csv.reader(f))
    header = rows[0] if rows else []
    cleaned_col = None
    for i, cell in enumerate(header):
        if cell and cell.strip().lower() == "cleaned_url":
            cleaned_col = i
            break
    if cleaned_col is None:
        cleaned_col = len(header)
        header.append("cleaned_url")
        for row in rows[1:]:
            while len(row) <= cleaned_col:
                row.append("")

    ok = 0
    failed = 0
    for i, csv_url in enumerate(urls, start=1):
        print(f"--- [{i}/{len(urls)}] ---")
        url_type = get_url_type(csv_url)
        if url_type == "encrypted":
            success, profile_link = dump_profile(decrypt_profile_url(csv_url), url_type="encrypted",
                                                 original_url=csv_url, output_dir=output_dir, show_logo=False)
        elif url_type == "decrypted":
            success, profile_link = dump_profile(csv_url, url_type="decrypted",
                                                 original_url=csv_url, output_dir=output_dir, show_logo=False)
        else:
            print(f"[!] Skipping unsupported URL: {csv_url}")
            failed += 1
            continue

        if success and profile_link:
            ok += 1
            key = get_profile_username(csv_url)
            for row_idx in positions.get(key, []):
                row = rows[row_idx]
                while len(row) <= cleaned_col:
                    row.append("")
                row[cleaned_col] = profile_link
        else:
            failed += 1
        print()

        if i < len(urls) and args.delay > 0:
            delay = args.delay + random.uniform(0, args.delay)
            print(f"[i] Waiting {delay:.1f}s before next request...")
            time.sleep(delay)
            print()

    try:
        with open(path, 'w', encoding='utf-8', newline='') as f:
            csv.writer(f).writerows(rows)
        print(f"[i] Annotated {path} with cleaned_url column.")
    except Exception as e:
        print(f"[!] Error writing cleaned_url column back to CSV: {e}")

    print(f"[i] Finished. Successfully crawled {ok} profile(s), {failed} failed.")

def main():
    csv_path = args.csv or csv_file

    if args.url and csv_path:
        print("[!] Provide either --url OR --csv, not both.")
        sys.exit(1)

    if csv_path:
        dump_profiles_from_csv(csv_path)
        return

    if not args.url:
        print("\n[!] No URL provided. Use --url <linkedin-url> or --csv <file>, or set the 'csv_file' variable.")
        print("[i] Example company URL: 'https://www.linkedin.com/company/apple'")
        print("[i] Example profile URL (decrypted): 'https://www.linkedin.com/in/<username>'")
        print("[i] Example Sales Navigator lead URL (encrypted): 'https://www.linkedin.com/sales/lead/<id>,NAME_SEARCH,xxxx'")
        sys.exit(1)

    url_type = get_url_type(url)

    if url_type == "company":
        dump_company(url)
    elif url_type == "encrypted":
        dump_profile(decrypt_profile_url(url), url_type="encrypted", original_url=url)
    elif url_type == "decrypted":
        dump_profile(url, url_type="decrypted")
    else:
        print("\n[!] Invalid URL provided.")
        print("[i] Example company URL: 'https://www.linkedin.com/company/apple'")
        print("[i] Example profile URL (decrypted): 'https://www.linkedin.com/in/<username>'")
        print("[i] Example Sales Navigator lead URL (encrypted): 'https://www.linkedin.com/sales/lead/<id>,NAME_SEARCH,xxxx'")

if __name__ == "__main__":
    main()
