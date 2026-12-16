"""Thu thập tin IT từ ITviec, chuẩn hóa và lưu SQLite của IT Career Lens.

Tin có công bố khoảng lương được lưu vào job_postings; tin ẩn lương được ghi
riêng ra một file JSONL để xử lý sau.
"""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import folded, normalize_job, salary_fields
from .repository import is_database_locked, prepare_database, save_job

SOURCE_CODE = "ITVIEC"
BASE_URL = "https://itviec.com"
LIST_URL = BASE_URL + "/it-jobs"
HOSTS = {"itviec.com", "www.itviec.com"}
DEFAULT_HIDDEN_OUT = Path(__file__).resolve().parent.parent / "data" / "itviec_hidden_salary_jobs.jsonl"
JOB_PATH = re.compile(r"^/it-jobs/(?P<slug>[a-z0-9][a-z0-9-]*-\d+)/?$")
COMPANY_PATH = re.compile(r"^/companies/(?P<slug>[a-z0-9][a-z0-9-]*)/?$")

SECTION_KEYS = {
    "job description": "description",
    "mo ta cong viec": "description",
    "your skills and experience": "requirements",
    "yeu cau ung vien": "requirements",
    "yeu cau cong viec": "requirements",
}

EXP_PATTERNS = (
    re.compile(
        r"(?<![a-zà-ỹ])(?:minimum(?:\s+of)?|at\s+least|min\.?|t[oố]i\s+thi[eể]u|[ií]t\s+nh[aấ]t|từ|trên|h[ơo]n)\s*"
        r"(\d{1,2})\s*(?:[-–]\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?|n[aă]m)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![a-zà-ỹ])(\d{1,2})\s*\+?\s*(?:[-–]\s*(\d{1,2}))?\s*(?:years?|yrs?|n[aă]m)\s*"
        r"(?:of\s+)?(?:relevant\s+|working\s+|professional\s+|hands[-\s]?on\s+)?(?:experience|kinh\s+nghi[eệ]m)",
        re.IGNORECASE,
    ),
    re.compile(
        r"kinh\s+nghi[eệ]m[^.\n]{0,60}?(\d{1,2})\s*(?:[-–]\s*(\d{1,2}))?\s*n[aă]m",
        re.IGNORECASE,
    ),
)
EXP_EXCLUDE = re.compile(
    r"(less than|fewer than|under|d[ưu][ớo]i|kh[ôo]ng qu[áa]|years? old|tu[ổo]i)\s*$",
    re.IGNORECASE,
)
NO_EXP = re.compile(
    r"no experience (?:is )?(?:required|necessary)|kh[ôo]ng y[êe]u c[ầa]u kinh nghi[eệ]m|"
    r"ch[ưu]a c[ầa]n kinh nghi[eệ]m|fresh graduate",
    re.IGNORECASE,
)


class PageGone(Exception):
    pass


class FetchBlocked(Exception):
    pass


def get_text(element):
    return " ".join(element.get_text(" ", strip=True).split()) if element else ""


def html_to_text(node):
    if node is None:
        return None
    soup = BeautifulSoup(str(node), "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"]):
        tag.append("\n")
    lines = [" ".join(line.split()) for line in soup.get_text("").splitlines()]
    return "\n".join(line for line in lines if line) or None


def job_identity(url):
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL chi tiết ITviec không hợp lệ.")
    parts = urlsplit(urljoin(BASE_URL, url))
    match = JOB_PATH.fullmatch(parts.path)
    if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in HOSTS or not match:
        raise ValueError(f"URL chi tiết ITviec không hợp lệ: {url}")
    slug = match["slug"]
    return f"{BASE_URL}/it-jobs/{slug}", slug.rsplit("-", 1)[1]


def company_identity(link):
    if not isinstance(link, str) or not link.strip():
        return None
    parts = urlsplit(urljoin(BASE_URL, link))
    match = COMPANY_PATH.fullmatch(parts.path)
    if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in HOSTS or not match:
        return None
    slug = match["slug"]
    return f"{BASE_URL}/companies/{slug}", slug


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=25)
    if response.status_code in {401, 403, 429} or response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"ITviec từ chối truy cập (HTTP {response.status_code}): {url}")
    if response.status_code in {404, 410}:
        raise PageGone(f"HTTP {response.status_code}: {url}")
    response.raise_for_status()
    if urlsplit(response.url).netloc.lower() not in HOSTS:
        raise ValueError(f"Trang chuyển hướng ra ngoài ITviec: {url}")
    return response.content


def parse_listing(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("div.job-card"):
        slug = (card.get("data-search--job-selection-job-slug-value") or "").strip()
        link = card.select_one("h3 a[href]")
        if not slug or link is None:
            continue
        try:
            job_url, job_id = job_identity(f"{BASE_URL}/it-jobs/{slug}")
        except ValueError:
            continue
        title = get_text(link)
        if not title:
            continue
        name_link = card.select_one("span.ims-2 a[href^='/companies/']") or card.select_one("span.ims-2 a")
        logo_link = card.select_one("a[href^='/companies/']")
        profile = company_identity((name_link or logo_link).get("href")) if (name_link or logo_link) else None
        position = card.select_one("div.imt-1 a[href^='/it-jobs/']")
        if position is None:
            position = next(
                (a for a in card.select("a[href^='/it-jobs/']") if not a.get("data-responsive-tag-list-target")),
                None,
            )
        location_node = next((d for d in card.select("div.text-truncate[title]") if d.get("title")), None)
        card_text = folded(get_text(card))
        modes = [mode for mode in ("At office", "Hybrid", "Remote") if folded(mode) in card_text]
        salary_node = card.select_one("div.salary")
        jobs.append({
            "source_job_id": job_id,
            "source_url": job_url,
            "title": title,
            "company_name_raw": get_text(name_link) or None,
            "source_company_id": profile[1] if profile else None,
            "source_company_profile_url": profile[0] if profile else None,
            "specialty": get_text(position) or None,
            "location_raw": " ".join((location_node.get("title") or "").split()) or None,
            "work_mode": ", ".join(modes) or None,
            "skills": [get_text(a) for a in card.select("a[data-responsive-tag-list-target='tag']") if get_text(a)],
            "salary_raw": get_text(salary_node) or None,
        })
    next_link = soup.select_one("a[rel=next][href]")
    next_url = None
    if next_link:
        parts = urlsplit(urljoin(page_url, next_link["href"]))
        if (parts.scheme in {"http", "https"} and parts.netloc.lower() in HOSTS
                and parts.path.rstrip("/") == "/it-jobs"):
            next_url = urlunsplit(("https", "itviec.com", parts.path, parts.query, ""))
    return jobs, next_url


def jsonld(soup, kind):
    def nodes(value):
        if isinstance(value, list):
            for item in value:
                yield from nodes(item)
        if isinstance(value, dict):
            yield value
            yield from nodes(value.get("@graph"))

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            continue
        for node in nodes(data):
            type_ = node.get("@type")
            if type_ == kind or isinstance(type_, list) and kind in type_:
                return node
    return {}


def sections(soup):
    found = {}
    content = soup.select_one("section.job-content")
    if content is None:
        return found
    for div in content.select("div.paragraph"):
        heading = div.find("h2")
        if heading is None:
            continue
        key = SECTION_KEYS.get(folded(get_text(heading)))
        if key is None:
            continue
        html_part = "".join(str(sibling) for sibling in heading.next_siblings)
        value = html_to_text(html_part)
        if value:
            found[key] = value
    return found


def label_values(soup, label):
    for div in soup.select("div.w-xl-fixed-100"):
        if folded(get_text(div)).startswith(label.casefold()):
            return [get_text(tag) for tag in div.parent.select(".itag") if get_text(tag)]
    return []


def job_locations(posting):
    entries = posting.get("jobLocation")
    entries = entries if isinstance(entries, list) else [entries]
    values = []
    for entry in entries:
        address = entry.get("address") if isinstance(entry, dict) else entry
        if isinstance(address, dict):
            parts = [address.get(key) for key in ("streetAddress", "addressLocality", "addressRegion")]
            value = ", ".join(part.strip() for part in parts if isinstance(part, str) and part.strip())
        else:
            value = html_to_text(address) or ""
        if value and value not in values:
            values.append(value)
    return "; ".join(values) or None


def preview_locations(soup):
    values = []
    for item in soup.select("div.preview-header-item"):
        value = get_text(item)
        text = folded(value)
        if not value or text.startswith("posted") or re.search(r"\b(?:at office|hybrid|remote)\b", text):
            continue
        if value not in values:
            values.append(value)
    return "; ".join(values) or None


def work_mode_text(soup):
    found = []
    for item in soup.select("div.preview-header-item"):
        value = get_text(item)
        if re.search(r"\b(?:at office|hybrid|remote)\b", folded(value)):
            found.append(value)
    return "; ".join(dict.fromkeys(found)) or None


def salary_parts(posting, soup):
    base = posting.get("baseSalary")
    structured = base if isinstance(base, dict) else None
    raw = None
    if isinstance(base, str):
        raw = base.strip() or None
    elif isinstance(structured, dict):
        value = structured.get("value")
        if isinstance(value, dict):
            candidate = value.get("value")
            raw = str(candidate).strip() or None if candidate is not None else None
        elif value is not None:
            raw = str(value).strip() or None
    if raw is None:
        node = soup.select_one(".job-show-header div.salary") or soup.select_one("div.salary")
        raw = get_text(node) or None
    return raw, structured


def refine_salary_text(value):
    """Đổi nhãn lương ITviec sang câu lệnh normalize.salary_fields đọc được."""
    text = folded(value)
    if not text or not re.search(r"\d", text):
        return None
    text = re.sub(r"\bup\s*to\b", "toi da", text)
    text = re.sub(r"\$\s*(\d[\d.,]*)", r"\1 usd", text)
    text = text.replace("$", " usd ")
    text = re.sub(r"(?<=\d)\s*(?:tr|m)\b", " trieu ", text)
    text = re.sub(r"\b(?:millions?|mil)\b", " trieu ", text)
    text = re.sub(r"\btrieu\s+(?:vnd|dong)\b", "trieu", text)
    match = re.search(
        r"(?P<qual>toi da|tu|tren|den|duoi)?\s*"
        r"(?P<low>\d+(?:[.,]\d{1,2})?)\s*(?P<low_unit>trieu|usd|vnd)?"
        r"(?:\s*[-–—]\s*(?P<high>\d+(?:[.,]\d{1,2})?)\s*(?P<high_unit>trieu|usd|vnd)?)?",
        text,
    )
    if match is None:
        return None
    low_unit, high_unit = match["low_unit"], match["high_unit"]
    unit = low_unit or high_unit
    if unit is None or (low_unit and high_unit and low_unit != high_unit):
        return None
    if match["high"] is not None:
        body = f"{match['low']}-{match['high']} {unit}"
    else:
        body = f"{match['low']} {unit}"
    return f"{match['qual']} {body}/thang" if match["qual"] else f"{body}/thang"


def refined_structured_salary(raw_salary, structured):
    base = structured if isinstance(structured, dict) else {}
    minimum, maximum, _, _ = salary_fields(raw_salary, base)
    if minimum is not None or maximum is not None or not raw_salary:
        return structured
    refined = refine_salary_text(raw_salary)
    if not refined:
        return structured
    minimum, maximum, currency, period = salary_fields(refined, base)
    if minimum is None and maximum is None:
        return structured
    value = {"@type": "QuantitativeValue", "unitText": period or "MONTH"}
    if minimum is not None:
        value["minValue"] = minimum
    if maximum is not None:
        value["maxValue"] = maximum
    result = {"@type": "MonetaryAmount", "value": value}
    if currency:
        result["currency"] = currency
    return result


def extract_experience(text):
    if not text:
        return None
    if NO_EXP.search(text):
        return 0.0, None
    candidates = []
    for pattern in EXP_PATTERNS:
        for match in pattern.finditer(text):
            prefix_window = text[max(0, match.start() - 25):match.start()]
            if EXP_EXCLUDE.search(prefix_window):
                continue
            low = float(match.group(1))
            high = float(match.group(2)) if match.lastindex and match.lastindex >= 2 and match.group(2) else None
            if low > 30:
                continue
            candidates.append((low, high))
    if not candidates:
        return None
    low = min(item[0] for item in candidates)
    high = next((item[1] for item in candidates if item[0] == low and item[1] is not None), None)
    return low, high


def format_experience(low, high):
    if low == 0:
        return "không yêu cầu kinh nghiệm"
    low_text = str(int(low)) if low.is_integer() else str(low)
    if high is None:
        return f"{low_text} năm"
    high_text = str(int(high)) if high.is_integer() else str(high)
    return f"{low_text}-{high_text} năm"


def experience_phrase(requirements, description, months_raw):
    for text in (requirements, description):
        found = extract_experience(text)
        if found is not None:
            return format_experience(*found)
    if isinstance(months_raw, str) and "no requirement" in folded(months_raw):
        return "không yêu cầu kinh nghiệm"
    return None


def parse_job_detail(html, url, summary=None):
    summary = summary or {}
    canonical, source_id = job_identity(url)
    soup = BeautifulSoup(html, "html.parser")
    posting = jsonld(soup, "JobPosting")
    if not posting:
        raise PageGone(f"ITviec không trả về JobPosting (tin có thể đã hết hạn): {canonical}")
    organization = posting.get("hiringOrganization")
    organization = organization if isinstance(organization, dict) else {}
    title = get_text(soup.find("h1")) or get_text(BeautifulSoup(str(posting.get("title") or ""), "html.parser"))
    title = title or summary.get("title")
    if not title:
        raise ValueError(f"Trang chi tiết ITviec thiếu tiêu đề: {canonical}")

    found = sections(soup)
    description = found.get("description") or html_to_text(posting.get("description"))
    requirements = found.get("requirements") or html_to_text(posting.get("qualifications"))

    profile_url = company_id = None
    for link in soup.select("section.job-show-employer-info a[href^='/companies/']"):
        identity = company_identity(link.get("href"))
        if identity:
            profile_url, company_id = identity
            break
    if profile_url is None:
        identity = company_identity(summary.get("source_company_profile_url"))
        if identity:
            profile_url, company_id = identity

    skills = label_values(soup, "skills")
    if not skills and posting.get("skills"):
        raw_skills = posting["skills"]
        if isinstance(raw_skills, str):
            skills = [part.strip() for part in raw_skills.split(",") if part.strip()]
        elif isinstance(raw_skills, list):
            skills = [get_text(BeautifulSoup(str(part), "html.parser")) for part in raw_skills]
            skills = [part for part in skills if part]

    employment = posting.get("employmentType")
    if isinstance(employment, list):
        employment = employment[0] if len(employment) == 1 else None
    experience_req = posting.get("experienceRequirements")
    months_raw = experience_req.get("monthsOfExperience") if isinstance(experience_req, dict) else experience_req
    salary_raw, structured_salary = salary_parts(posting, soup)
    structured_salary = refined_structured_salary(salary_raw, structured_salary)

    return {
        "source_job_id": source_id,
        "source_url": canonical,
        "title": title,
        "company_name_raw": get_text(soup.select_one(".employer-name")) or (
            organization.get("name") if isinstance(organization.get("name"), str) else None
        ) or summary.get("company_name_raw"),
        "source_company_id": company_id,
        "source_company_profile_url": profile_url,
        "description": description,
        "requirements": requirements,
        "location_raw": job_locations(posting) or preview_locations(soup),
        "work_mode": work_mode_text(soup),
        "employment": employment if isinstance(employment, str) else None,
        "salary_raw": salary_raw,
        "structured_salary": structured_salary,
        "posted": posting.get("datePosted"),
        "level": ", ".join(label_values(soup, "job level")) or None,
        "specialty": ", ".join(label_values(soup, "job expertise")) or None,
        "skills": skills,
        "experience": experience_phrase(requirements, description, months_raw),
    }


def normalize_website(value):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    url = "https:" + raw if raw.startswith("//") else raw if "://" in raw else "https://" + raw
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in {"http", "https"} or parts.username or parts.password:
        return None
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host, flags=re.I):
        return None
    if host == "itviec.com" or host.endswith(".itviec.com"):
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), parts.query, ""))


def general_value(block, label):
    if block is None:
        return None
    for node in block.select(".text-dark-grey"):
        if folded(get_text(node)) == label:
            return get_text(node.find_next_sibling()) or None
    return None


def parse_company(html):
    soup = BeautifulSoup(html, "html.parser")
    name = get_text(soup.find("h1"))
    if not name or folded(name) == "oops":
        raise ValueError("HTML không có hồ sơ công ty ITviec hợp lệ.")
    website_raw = None
    for link in soup.select("[data-redirect-url-url-value]"):
        if "company website" in folded(get_text(link)):
            website_raw = link.get("data-redirect-url-url-value")
            break
    website = normalize_website(website_raw)
    locations = []
    for place in soup.select("[data-employers--location-target='place'][data-location]"):
        value = " ".join((place.get("data-location") or "").split())
        if value and value not in locations:
            locations.append(value)
    general = next(
        (heading.find_parent() for heading in soup.select("h2") if folded(get_text(heading)) == "general information"),
        None,
    )
    return {
        "name": name,
        "website_raw": website_raw if website else None,
        "website": website,
        "address": "; ".join(locations) or None,
        "work_schedule_raw": general_value(general, "working days"),
        "overtime_raw": general_value(general, "overtime policy"),
    }


def load_hidden(path):
    records = {}
    if not path.exists():
        return records
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        key = record.get("source_job_id") or record.get("source_url")
        if isinstance(record, dict) and key:
            records[key] = record
    return records


def write_hidden(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            for key in sorted(records):
                stream.write(json.dumps(records[key], ensure_ascii=False) + "\n")
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def job_summaries(args, session):
    if args.job_url:
        url, job_id = job_identity(args.job_url)
        yield {"source_job_id": job_id, "source_url": url}
        return
    page_url = LIST_URL
    visited = set()
    while page_url and page_url not in visited and (args.pages == 0 or len(visited) < args.pages):
        visited.add(page_url)
        jobs, page_url = parse_listing(fetch(session, page_url, args.delay), page_url)
        if not jobs:
            raise ValueError("Trang danh sách ITviec không trả về thẻ tin tuyển dụng.")
        yield from jobs


def enrich(summary, session, args, company_cache):
    raw = summary.copy()
    stop = None
    partial = False
    job_id = raw["source_job_id"]
    try:
        if args.html is not None:
            detail = args.html.read_bytes()
        else:
            detail = fetch(session, raw["source_url"], args.delay)
        parsed = parse_job_detail(detail, raw["source_url"], raw)
    except FetchBlocked as exc:
        return raw, None, exc, True, True
    except PageGone as exc:
        print(f"Bỏ qua tin {job_id}: {exc}", file=sys.stderr)
        return raw, None, None, False, True
    except (OSError, RequestException, ValueError) as exc:
        print(f"Không đọc được chi tiết tin {job_id}: {exc}", file=sys.stderr)
        return raw, None, None, True, True

    raw["has_detail_location"] = bool(parsed.get("location_raw"))
    raw.update({key: value for key, value in parsed.items() if value is not None})

    profile_url = raw.get("source_company_profile_url")
    company_id = raw.get("source_company_id")
    profile = None
    if company_id and (args.html is None or args.company_html is not None):
        if company_id not in company_cache:
            try:
                company_html = (args.company_html.read_bytes() if args.company_html is not None
                                else fetch(session, profile_url, args.delay))
                company_cache[company_id] = parse_company(company_html)
            except FetchBlocked as exc:
                stop = exc
                partial = True
            except (OSError, RequestException, ValueError, PageGone) as exc:
                print(f"Hồ sơ công ty {company_id}: {exc}", file=sys.stderr)
                company_cache[company_id] = None
        profile = company_cache.get(company_id)
        partial = partial or (profile is None and stop is None)
        if profile:
            raw["company_name_raw"] = raw.get("company_name_raw") or profile["name"]
            raw["company_website_url_raw"] = profile["website_raw"]
            raw["company_address_raw"] = profile["address"]
            raw["work_schedule_raw"] = profile.get("work_schedule_raw")
            raw["overtime_raw"] = profile.get("overtime_raw")
    return raw, profile, stop, partial, False


def renormalize_hidden(db, source_id, hidden_path):
    records = load_hidden(hidden_path)
    remaining = {}
    moved = failures = 0
    for key, record in records.items():
        minimum, maximum, currency, period = salary_fields(refine_salary_text(record.get("salary_raw")), None)
        if minimum is None and maximum is None:
            remaining[key] = record
            continue
        job = {name: value for name, value in record.items() if name not in {"province_ids", "skills"}}
        job.update({
            "salary_min": minimum, "salary_max": maximum,
            "salary_currency": currency, "salary_period": period,
        })
        province_ids = record.get("province_ids") or []
        skills = {
            item["slug"]: item["name"]
            for item in record.get("skills") or []
            if isinstance(item, dict) and item.get("slug") and item.get("name")
        }
        profile = None
        if (job.get("source_company_id") or job.get("source_company_profile_url")) and job.get("company_name_raw"):
            profile = {
                "name": job["company_name_raw"],
                "website": normalize_website(job.get("company_website_url_raw")),
                "address": job.get("company_address_raw"),
            }
        try:
            posting_id = save_job(
                db, source_id, job, province_ids, skills, profile,
                has_detail_location=bool(job.get("location_raw")),
            )
        except (sqlite3.Error, ValueError) as exc:
            if is_database_locked(exc):
                raise
            failures += 1
            print(f"Không lưu được tin {key} từ JSONL: {exc}", file=sys.stderr)
            remaining[key] = record
        else:
            moved += 1
            print(f"Đã chuyển tin {key} từ JSONL vào job_postings.id={posting_id}")
    write_hidden(hidden_path, remaining)
    print(f"Đã chuyển {moved} tin lương dạng text vào DB, giữ lại {len(remaining)} tin ẩn lương tại {hidden_path}.")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="DB đã tạo schema và nạp seed. Mặc định dùng config.DATABASE.")
    parser.add_argument("--db-timeout", type=int, default=30,
                        help="Số giây tối đa chờ SQLite nhả khóa cho mỗi thao tác, mặc định 30.")
    parser.add_argument("--pages", type=int, default=3, help="Số trang danh sách. 0 để đi tới trang cuối.")
    parser.add_argument("--limit", type=int, default=0, help="Số tin tối đa. 0 để xử lý toàn bộ.")
    parser.add_argument("--delay", type=float, default=2, help="Giây chờ trước mỗi request.")
    parser.add_argument("--job-url", help="Chỉ xử lý URL chi tiết của một tin ITviec.")
    parser.add_argument("--html", type=Path, help="Đọc chi tiết tin từ HTML cục bộ, dùng cùng --job-url.")
    parser.add_argument("--company-html", type=Path, help="Trang công ty đã lưu, dùng cùng --html.")
    parser.add_argument("--hidden-out", type=Path,
                        help="File JSONL chứa tin ẩn lương. Mặc định data/itviec_hidden_salary_jobs.jsonl.")
    parser.add_argument("--renormalize-hidden", action="store_true",
                        help="Chuẩn hóa lại lương dạng text trong file JSONL và chuyển tin parse được vào DB.")
    args = parser.parse_args()
    if args.pages < 0 or args.limit < 0 or not 0 <= args.delay < float("inf"):
        parser.error("--pages, --limit và --delay phải là số hữu hạn không âm.")
    if args.db_timeout < 0 or args.db_timeout > 2_147_483:
        parser.error("--db-timeout phải từ 0 đến 2147483 giây.")
    if args.html and not args.job_url:
        parser.error("--html cần dùng cùng --job-url.")
    if args.company_html and not args.html:
        parser.error("--company-html cần dùng cùng --html.")
    if args.db is None:
        try:
            from config import DATABASE
        except ImportError:
            parser.error("Không đọc được config.DATABASE. Hãy truyền --db.")
        args.db = Path(DATABASE)
    hidden_path = (args.hidden_out or DEFAULT_HIDDEN_OUT).resolve()

    db_path = args.db.resolve()
    database_step = "đọc danh mục và nguồn ITVIEC"
    saved = aside = skipped = partial_count = failures = 0
    seen = set()
    company_cache = {}
    try:
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True, timeout=args.db_timeout)) as db:
            source_id, roles, provinces = prepare_database(db, SOURCE_CODE)
            if args.renormalize_hidden:
                return renormalize_hidden(db, source_id, hidden_path)
            hidden_records = load_hidden(hidden_path)
            with requests.Session(
                impersonate="chrome",
                headers={"Accept-Language": "vi-VN,vi;q=0.9"},
            ) as session:
                for summary in job_summaries(args, session):
                    job_id = summary["source_job_id"]
                    if job_id in seen:
                        continue
                    seen.add(job_id)
                    raw, profile, stop, partial, skip = enrich(summary, session, args, company_cache)
                    partial_count += bool(partial)
                    if skip:
                        skipped += 1
                    elif raw.get("title"):
                        job, province_ids, skills = normalize_job(raw, roles, provinces)
                        hidden_key = job["source_job_id"] or job["source_url"]
                        if job["salary_min"] is None and job["salary_max"] is None:
                            record = {
                                **job,
                                "province_ids": province_ids,
                                "skills": [{"slug": slug, "name": name} for slug, name in skills.items()],
                            }
                            database_step = f"ghi tin ẩn lương ITviec {job_id}"
                            hidden_records[hidden_key] = record
                            write_hidden(hidden_path, hidden_records)
                            aside += 1
                            print(f"Đã để riêng tin ẩn lương ITviec {job_id} vào {hidden_path}")
                        else:
                            database_step = f"lưu tin ITviec {job_id}"
                            if profile is None and raw.get("company_name_raw") and raw.get("source_company_id"):
                                profile = {"name": raw["company_name_raw"], "website": None, "address": None}
                            try:
                                posting_id = save_job(
                                    db, source_id, job, province_ids, skills, profile,
                                    has_detail_location=raw.get("has_detail_location", False),
                                )
                            except (sqlite3.Error, ValueError) as exc:
                                if is_database_locked(exc):
                                    raise
                                failures += 1
                                print(f"Không lưu được tin {job_id}: {exc}", file=sys.stderr)
                            else:
                                saved += 1
                                if hidden_records.pop(hidden_key, None) is not None:
                                    write_hidden(hidden_path, hidden_records)
                                print(f"Đã lưu ITviec {job_id} vào job_postings.id={posting_id}")
                    else:
                        failures += 1
                        print(f"Tin {job_id} thiếu tiêu đề, không lưu được.", file=sys.stderr)
                    if stop:
                        raise stop
                    if args.limit and len(seen) >= args.limit:
                        break
    except (FetchBlocked, OSError, sqlite3.Error, RequestException, ValueError) as exc:
        failures += 1
        if is_database_locked(exc):
            print(f"Dừng crawl: SQLite đang bị khóa khi {database_step}. Tệp DB: {db_path}",
                  file=sys.stderr)
            print("Hoàn tất giao dịch đang mở trong DB Browser hoặc chờ tiến trình ghi khác "
                  "chạy xong rồi chạy lại crawler. Có thể tăng thời gian chờ bằng --db-timeout.",
                  file=sys.stderr)
        else:
            print(f"Dừng crawl: {exc}", file=sys.stderr)

    print(f"Đã lưu {saved} tin công khai lương vào DB, để riêng {aside} tin ẩn lương tại {hidden_path}, "
          f"bỏ qua {skipped} tin, {partial_count} tin thiếu hồ sơ công ty, {failures} lỗi.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
