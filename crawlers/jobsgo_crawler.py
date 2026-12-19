"""Thu thập tin IT từ JobsGo, chuẩn hóa và lưu SQLite của IT Career Lens.

Chỉ tin có công bố khoảng lương được lưu vào job_postings; tin không có số
lương (vd "Thỏa thuận") bị bỏ qua.
"""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import folded, normalize_job, number, role_code
from .repository import is_database_locked, prepare_database, save_job

SOURCE_CODE = "JOBSGO"
BASE_URL = "https://jobsgo.vn"
LIST_URL = BASE_URL + "/viec-lam-cong-nghe-thong-tin.html"
LIST_PATH = "/viec-lam-cong-nghe-thong-tin.html"
HOSTS = {"jobsgo.vn", "www.jobsgo.vn"}
JOB_PATH = re.compile(r"^/viec-lam/(?P<slug>[a-z0-9][a-z0-9-]*)-(?P<id>\d+)\.html$")
COMPANY_PATH = re.compile(r"^/(?:tuyen-dung|brand)/(?P<slug>[a-z0-9][a-z0-9-]*)-(?P<id>\d+)\.html$")

SECTION_KEYS = {
    "mo ta cong viec": "description",
    "job description": "description",
    "yeu cau cong viec": "requirements",
    "yeu cau ung vien": "requirements",
    "job requirements": "requirements",
}
EDUCATION_CATEGORIES = {
    "high school diploma": "high school",
    "associate degree": "associate degree",
    "bachelor degree": "bachelor",
    "master degree": "master",
    "doctoral degree": "phd",
    "doctorate degree": "doctorate",
}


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
        raise ValueError("URL chi tiết JobsGo không hợp lệ.")
    parts = urlsplit(urljoin(BASE_URL, url))
    match = JOB_PATH.fullmatch(parts.path)
    if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in HOSTS or not match:
        raise ValueError(f"URL chi tiết JobsGo không hợp lệ: {url}")
    return f"{BASE_URL}{parts.path}", match["id"]


def company_identity(link):
    if not isinstance(link, str) or not link.strip():
        return None
    parts = urlsplit(urljoin(BASE_URL, link))
    match = COMPANY_PATH.fullmatch(parts.path)
    if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in HOSTS or not match:
        return None
    return f"{BASE_URL}{parts.path}", match["id"]


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=15)
    if response.status_code in {401, 403, 429, 503} or response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"JobsGo từ chối truy cập (HTTP {response.status_code}): {url}")
    if response.status_code in {404, 410}:
        raise PageGone(f"HTTP {response.status_code}: {url}")
    response.raise_for_status()
    if urlsplit(response.url).netloc.lower() not in HOSTS:
        raise ValueError(f"Trang chuyển hướng ra ngoài JobsGo: {url}")
    if b"Just a moment..." in response.content[:3000]:
        raise FetchBlocked(f"JobsGo yêu cầu xác minh Cloudflare: {url}")
    return response.content


def parse_listing(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("div.job-card[data-id]"):
        link = card.select_one("h3.job-title a[href]") or card.select_one("a.image-wrapper[href]")
        if link is None:
            continue
        try:
            job_url, job_id = job_identity(link.get("href"))
        except ValueError:
            continue
        title = get_text(link) or " ".join((link.get("title") or "").split())
        if not title:
            continue
        company_link = card.select_one("a.company-title[href]") or card.select_one("a[href*='/tuyen-dung/']")
        company = company_identity(company_link.get("href")) if company_link else None
        company_name = get_text(company_link) or None
        if not company_name:
            logo = card.select_one("img[alt]")
            company_name = " ".join((logo.get("alt") or "").split()) or None if logo else None
        info = card.select_one("div.mt-1.text-primary")
        parts = [
            get_text(span) for span in info.find_all("span", recursive=False)
            if get_text(span) and get_text(span) != "|"
        ] if info else []
        badges = {
            folded(badge.get("title") or ""): get_text(badge)
            for badge in card.select("span.badge[title]")
        }
        jobs.append({
            "source_job_id": job_id,
            "source_url": job_url,
            "title": title,
            "company_name_raw": company_name,
            "source_company_id": company[1] if company else None,
            "source_company_profile_url": company[0] if company else None,
            "salary_raw": parts[0] if parts else None,
            "location_raw": parts[1] if len(parts) > 1 else None,
            "employment": badges.get("loai hinh") or None,
            "experience": badges.get("yeu cau kinh nghiem") or None,
            "skills": [],
        })
    next_link = soup.select_one("ul.pagination li.next:not(.disabled) a[href]")
    next_url = None
    if next_link:
        parts = urlsplit(urljoin(page_url, next_link["href"]))
        if (parts.scheme in {"http", "https"} and parts.netloc.lower() in HOSTS
                and parts.path == LIST_PATH):
            next_url = urlunsplit(("https", "jobsgo.vn", parts.path, parts.query, ""))
    return jobs, next_url


def html_sections(html):
    soup = BeautifulSoup(str(html or ""), "html.parser")
    found = {}
    for heading in soup.find_all(["h2", "h3", "h4"]):
        key = SECTION_KEYS.get(folded(get_text(heading)).rstrip(":"))
        if key is None or key in found:
            continue
        parts = []
        node = heading.find_next_sibling()
        while node is not None and node.name not in {"h1", "h2", "h3", "h4"}:
            value = html_to_text(node)
            if value:
                parts.append(value)
            node = node.find_next_sibling()
        if parts:
            found[key] = "\n".join(parts)
    return found


def dom_industries(soup):
    for node in soup.select("div.text-muted"):
        if folded(get_text(node)).rstrip(":") != "nganh nghe":
            continue
        parent = node.find_parent()
        if parent is None:
            return None
        labels = [get_text(link) for link in parent.select("strong a") if get_text(link)]
        if labels:
            return ", ".join(labels)
    return None


def dom_company(soup):
    node = soup.find(string=lambda value: value and "tin tuyen dung tu cong ty" in folded(value))
    if node is not None:
        anchor = node.find_parent("a", href=True)
        if anchor is not None:
            identity = company_identity(anchor.get("href"))
            name = get_text(anchor.select_one("h6, .fw-semibold")) or None
            if identity:
                return identity, name
    card = soup.select_one("div.card-company")
    if card is not None:
        anchor = card.select_one("a[href*='/tuyen-dung/'], a[href*='/brand/']")
        identity = company_identity(anchor.get("href")) if anchor else None
        name = get_text(card.select_one("h6")) or None
        if not name:
            logo = card.select_one("img[alt]")
            name = " ".join((logo.get("alt") or "").split()) or None if logo else None
        if identity:
            return identity, name
    return None, None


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
    for heading in soup.select("div.job-detail-card h3.section-title"):
        key = SECTION_KEYS.get(folded(get_text(heading)).rstrip(":"))
        if key is None:
            continue
        parts = []
        node = heading.find_next_sibling()
        while node is not None:
            if node.name == "h3" and "section-title" in (node.get("class") or []):
                break
            value = html_to_text(node)
            if value:
                parts.append(value)
            node = node.find_next_sibling()
        if parts:
            found[key] = "\n".join(parts)
    return found


def job_labels(soup):
    values = {}
    for span in soup.select("ul.job-info-list span.text-muted"):
        label = folded(get_text(span)).rstrip(":")
        strong = span.find_next("strong")
        if strong is not None:
            values[label] = get_text(strong)
    general = next(
        (heading.find_parent() for heading in soup.select("h2") if folded(get_text(heading)) == "thong tin chung"),
        None,
    )
    if general is not None:
        for span in general.select("span.text-muted"):
            label = folded(get_text(span)).rstrip(":")
            sibling = span.find_next_sibling()
            if sibling is not None:
                values.setdefault(label, get_text(sibling))
    return values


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


def experience_text(labels, posting):
    value = labels.get("kinh nghiem")
    if value:
        return value
    requirement = posting.get("experienceRequirements")
    months = requirement.get("monthsOfExperience") if isinstance(requirement, dict) else requirement
    if isinstance(months, str) and re.fullmatch(r"\d+(?:[.,]\d+)?", folded(months).strip()):
        months = float(folded(months).replace(",", "."))
    if isinstance(months, (int, float)) and not isinstance(months, bool) and months >= 0:
        if months == 0:
            return "không yêu cầu kinh nghiệm"
        if float(months).is_integer():
            months = int(months)
            if months % 12 == 0:
                return f"{months // 12} năm"
        return f"{months:g} tháng"
    return None


def education_text(labels, posting):
    value = labels.get("bang cap")
    if value:
        return value
    requirement = posting.get("educationRequirements")
    if isinstance(requirement, dict):
        category = requirement.get("credentialCategory")
        if isinstance(category, str) and category.strip():
            return EDUCATION_CATEGORIES.get(folded(category).strip(), category)
    return None


def level_text(labels):
    value = labels.get("cap bac")
    if not value:
        return None
    text = folded(value)
    if re.search(r"\bgiam doc\b", text):
        return "Director"
    return re.sub(r"\btruong phong\b", "quan ly", text)


def work_mode_text(labels, posting):
    value = labels.get("hinh thuc lam viec") or labels.get("hinh thuc")
    text = folded(value)
    if not text and posting.get("jobLocationType") == "TELECOMMUTE":
        text = "remote"
    if not text:
        return None
    modes = []
    if re.search(r"\b(?:hybrid|ket hop)\b", text):
        modes.append("HYBRID")
    if re.search(r"\b(?:remote|tu xa|tai nha|online)\b", text):
        modes.append("REMOTE")
    if re.search(r"\b(?:office|van phong|onsite)\b", text):
        modes.append("OFFICE")
    return ", ".join(modes) or None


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
    if host == "jobsgo.vn" or host.endswith(".jobsgo.vn"):
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), parts.query, ""))


EMPTY = (None, None, None, None)
HIDDEN = re.compile(
    r"\byou['’]ll love it\b|"
    r"\b(?:thoa thuan|thuong luong|dam phan|negotiable|negotiation|competitive|"
    r"confidential|undisclosed|hidden|sign in|log in|login|dang nhap|an luong|luong an|bao mat|"
    r"khong cong khai|khong hien thi|lien he|canh tranh|trao doi)\b"
)
AMOUNT = r"(?:\d{1,3}(?:[., ]\d{3})+|\d+)(?:[.,]\d{1,2})?"
CURRENCY = r"(?:usd|vnd|dong|d|₫|\$)"
UNIT = rf"(?:(?:trieu|tr|millions?|mil|m|k|nghin|ngan)(?:\s*{CURRENCY})?|{CURRENCY})"
PAY = re.compile(
    rf"(?<![\w.,])(?:(?P<qual>up\s*to|toi da|len den|den|duoi|tu|tren|from|toi thieu|at least)\s*)?"
    rf"(?P<prefix>usd|vnd|\$)?\s*(?P<low>{AMOUNT})\s*(?P<unit>{UNIT}(?!\w))?"
    rf"(?:\s*(?:[-–—~]|den|to)\s*(?P<prefix2>usd|vnd|\$)?\s*"
    rf"(?P<high>{AMOUNT})\s*(?P<unit2>{UNIT}(?!\w))?)?(?![\w]|[.,]\d)"
)
PERIODS = {
    "HOUR": "gio|hours?|hr", "DAY": "ngay|days?", "WEEK": "tuan|weeks?",
    "MONTH": "thang|months?", "YEAR": "nam|years?|yr",
}


def salary_label(detail, base, listing):
    """Ưu tiên nhãn ở trang chi tiết, giữ nguyên văn để đối chiếu."""
    value = base.get("value") if isinstance(base, dict) else base
    if isinstance(value, dict):
        value = value.get("value")
    if detail:
        return detail
    if HIDDEN.search(" ".join(folded(listing).split())):
        return listing
    if isinstance(value, str) and not re.fullmatch(AMOUNT, value.strip()):
        return value
    return listing or (str(value) if value is not None else None)


def amount(value):
    if isinstance(value, str):
        value = value.strip().replace("\xa0", " ")
        if not re.fullmatch(AMOUNT, value):
            return None
        value = re.sub(r"[., ](?=\d{3}(?:\D|$))", "", value)
    return number(value) or None


def unit_info(prefix, unit):
    """Tách hệ số và tiền tệ, ví dụ 2k USD hoặc 20 triệu VNĐ."""
    suffix = re.search(rf"{CURRENCY}$", unit or "")
    codes = {"USD" if token in {"usd", "$"} else "VND"
             for token in (prefix, suffix and suffix[0]) if token}
    if len(codes) > 1:
        return None, None
    code = next(iter(codes), None)
    scale = unit[:suffix.start()].strip() if suffix else unit
    if not scale:
        return 1, code
    if scale in ("k", "nghin", "ngan"):
        return 1000, code
    return 1_000_000, code or "VND"


def public_salary(raw, structured):
    """Đọc mức lương dương, giữ nguyên tiền tệ và kỳ trả lương."""
    text = " ".join(folded(raw).split())
    base = structured if isinstance(structured, dict) else {}
    value = base.get("value") if base else structured
    fields = value if isinstance(value, dict) else {"value": value}
    if HIDDEN.search(text) or HIDDEN.search(folded(str(fields.get("value") or ""))):
        return EMPTY

    currency = str(base.get("currency") or "").upper()
    currency = currency if re.fullmatch("[A-Z]{3}", currency) else None
    period = str(fields.get("unitText") or "").upper()
    period = next((key for key, words in PERIODS.items()
                   if re.search(rf"(?:/|per\s+|moi\s+)\s*(?:{words})\b", text)),
                  period if period in PERIODS else "MONTH")

    # Đơn vị dùng chung cho khoảng lương như 15-20 triệu hoặc $1,000-2,000.
    for match in PAY.finditer(text):
        qual, prefix, low, unit, prefix2, high, unit2 = match.groups()
        if not (prefix or unit or prefix2 or unit2):
            continue
        scale, code = unit_info(prefix, unit)
        scale2, code2 = unit_info(prefix2, unit2)
        if not scale or not scale2 or (code and code2 and code != code2):
            return EMPTY
        code = code or code2 or currency
        if not code:
            return EMPTY
        if not prefix and not unit:
            scale = scale2
        if not prefix2 and not unit2:
            scale2 = scale
        first, second = amount(low), amount(high)
        if not first or (high and not second):
            return EMPTY
        first = round(first * scale, 2)
        if high:
            second = round(second * scale2, 2)
            return min(first, second), max(first, second), code, period
        if qual in {"tu", "tren", "from", "toi thieu", "at least"}:
            return first, None, code, period
        if qual:
            return None, first, code, period
        return first, first, code, period

    fixed = amount(fields.get("value"))
    low = amount(fields.get("minValue", fixed))
    high = amount(fields.get("maxValue", fixed))
    if not currency or not (low or high):
        return EMPTY
    if low and high and low > high:
        low, high = high, low
    return low, high, currency, period


def parse_job_detail(html, url, summary=None):
    summary = summary or {}
    canonical, source_id = job_identity(url)
    soup = BeautifulSoup(html, "html.parser")
    posting = jsonld(soup, "JobPosting")
    has_detail_dom = soup.select_one("div.job-detail-card, ul.job-info-list") is not None
    if not posting and not has_detail_dom:
        raise PageGone(f"JobsGo không trả về nội dung chi tiết (tin có thể đã hết hạn): {canonical}")
    heading = soup.select_one("h1.job-title") or soup.find("h1")
    title = get_text(heading) or get_text(BeautifulSoup(str(posting.get("title") or ""), "html.parser"))
    title = title or summary.get("title")
    if not title:
        raise ValueError(f"Trang chi tiết JobsGo thiếu tiêu đề: {canonical}")

    labels = job_labels(soup)
    found = sections(soup)
    json_found = html_sections(posting.get("description"))
    description = (found.get("description") or json_found.get("description")
                   or html_to_text(posting.get("description")) or html_to_text(posting.get("responsibilities")))
    requirements = (found.get("requirements") or json_found.get("requirements")
                    or html_to_text(posting.get("qualifications")))

    organization = posting.get("hiringOrganization")
    organization = organization if isinstance(organization, dict) else {}
    same_as = organization.get("sameAs")
    same_as = same_as if isinstance(same_as, list) else [same_as]
    identity = (company_identity(organization.get("url"))
                or next((company_identity(item) for item in same_as if company_identity(item)), None)
                or company_identity(summary.get("source_company_profile_url")))
    company_name = organization.get("name") if isinstance(organization.get("name"), str) else None
    if identity is None or not company_name:
        dom_identity, dom_name = dom_company(soup)
        if identity is None:
            identity = dom_identity
        if not company_name:
            company_name = dom_name
    profile_url, company_id = identity if identity else (None, None)
    website_raw = next((url for url in (normalize_website(item) for item in same_as) if url), None)

    industry = posting.get("industry")
    if isinstance(industry, list):
        specialty = ", ".join(str(item) for item in industry if item)
    elif isinstance(industry, str):
        specialty = industry
    else:
        specialty = dom_industries(soup)

    employment = posting.get("employmentType")
    if isinstance(employment, list):
        employment = employment[0] if len(employment) == 1 else None
    structured_salary = posting.get("baseSalary")
    label = labels.get("muc luong")
    salary_raw = salary_label(label, structured_salary, summary.get("salary_raw"))

    return {
        "source_job_id": source_id,
        "source_url": canonical,
        "title": title,
        "company_name_raw": company_name,
        "company_website_url_raw": website_raw,
        "source_company_id": company_id,
        "source_company_profile_url": profile_url,
        "description": description,
        "requirements": requirements,
        "location_raw": job_locations(posting) or labels.get("dia diem"),
        "work_mode": work_mode_text(labels, posting),
        "employment": labels.get("loai hinh") or (employment if isinstance(employment, str) else None),
        "salary_raw": salary_raw,
        "structured_salary": structured_salary,
        "posted": labels.get("ngay dang tuyen") or posting.get("datePosted"),
        "level": level_text(labels),
        "specialty": specialty,
        "experience": experience_text(labels, posting),
        "education_raw": education_text(labels, posting),
        "skills": [],
    }


def parse_company(html):
    soup = BeautifulSoup(html, "html.parser")
    name = get_text(soup.select_one(".company-info-wrapper h1") or soup.find("h1"))
    if not name or folded(name) in {"oops", "not found", "404"}:
        raise ValueError("HTML không có hồ sơ công ty JobsGo hợp lệ.")
    website_raw = None
    addresses = []
    for item in soup.select("ul.list-icon-box li"):
        icon = item.select_one("i")
        classes = " ".join(icon.get("class") or []) if icon else ""
        if "globe" in classes and website_raw is None:
            link = item.select_one("a[href^='http']")
            if link:
                website_raw = link.get("href")
        elif "map-pin" in classes:
            value = get_text(item)
            if value and value not in addresses:
                addresses.append(value)
    website = normalize_website(website_raw)
    return {
        "name": name,
        "website_raw": website_raw if website else None,
        "website": website,
        "address": "; ".join(addresses) or None,
    }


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
            raise ValueError("Trang danh sách JobsGo không trả về thẻ tin tuyển dụng.")
        yield from jobs


def unique_summaries(args, session):
    """Giới hạn theo số tin khác nhau đã xét, kể cả tin bị lọc sớm."""
    seen = set()
    for summary in job_summaries(args, session):
        job_id = summary["source_job_id"]
        if job_id in seen:
            continue
        seen.add(job_id)
        yield summary
        if args.limit and len(seen) >= args.limit:
            break


def cached_companies(db, source_id):
    """Chỉ dùng lại hồ sơ đủ dữ liệu để vẫn bổ sung được các trường còn thiếu."""
    return {
        str(company_id): {"name": name, "website": url, "website_raw": url, "address": address}
        for company_id, name, url, address in db.execute("""
            SELECT p.source_company_id, c.name, c.website_url, c.address
            FROM company_source_profiles AS p
            JOIN companies AS c ON c.id = p.company_id
            WHERE p.source_id = ? AND p.source_company_id IS NOT NULL
              AND trim(c.website_url) <> '' AND trim(c.address) <> ''
        """, (source_id,))
    }


def recent_jobs(db, source_id):
    return {
        str(job_id): (title, salary)
        for job_id, title, salary in db.execute("""
            SELECT source_job_id, title, salary_raw FROM job_postings
            WHERE source_id = ? AND source_job_id IS NOT NULL
              AND last_seen_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-24 hours')
        """, (source_id,))
    }


def load_detail(summary, session, args):
    raw = summary.copy()
    job_id = raw["source_job_id"]
    try:
        if args.html is not None:
            detail = args.html.read_bytes()
        else:
            detail = fetch(session, raw["source_url"], args.delay)
        parsed = parse_job_detail(detail, raw["source_url"], raw)
    except PageGone as exc:
        print(f"Bỏ qua tin {job_id}: {exc}", file=sys.stderr)
        return None
    except (OSError, RequestException, ValueError) as exc:
        print(f"Không đọc được chi tiết tin {job_id}: {exc}", file=sys.stderr)
        return None

    raw["has_detail_location"] = bool(parsed.get("location_raw"))
    raw.update({key: value for key, value in parsed.items() if value is not None})
    return raw


def enrich_company(raw, session, args, company_cache):
    stop = None
    partial = False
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
            if not profile.get("website") and raw.get("company_website_url_raw"):
                profile["website_raw"] = raw["company_website_url_raw"]
                profile["website"] = normalize_website(raw["company_website_url_raw"])
            raw["company_name_raw"] = raw.get("company_name_raw") or profile["name"]
            raw["company_website_url_raw"] = profile["website_raw"] or raw.get("company_website_url_raw")
            raw["company_address_raw"] = profile["address"] or raw.get("company_address_raw")
    return profile, stop, partial


# Ngành JobsGo thường gộp nhiều nghề. Chỉ dùng chức danh và nhiệm vụ
# để quyết định vai trò, không dùng tên ngành hoặc kỹ năng làm nhãn.
NON_IT_TITLE = re.compile(
    r"\b(?:ke toan (?:vien|doanh thu|cong no|tong hop)|van hanh (?:dong goi|xu ly nuoc thai)|qa kiem hang|"
    r"chuyen vien thiet bi noi|chay thu nghiem may|nhan vien cham soc khach hang|"
    r"nhan vien kinh doanh|chuyen vien kinh doanh|telesales|sales executive|nhan vien ban hang)\b"
)
NON_IT_DUTIES = re.compile(
    r"\b(?:auto insert|don kho quan ly kho|giam sat hanh trinh xe o to|"
    r"van hanh (?:va )?(?:\w+ ){0,12}day chuyen san xuat|ho tro ky thuat cho day chuyen san xuat|"
    r"kiem soat chat luong vat tu|thiet bi dien va he thong chieu sang|"
    r"hoan tat quy trinh ky ket hop dong|upsell cross sell|"
    r"tu van kinh doanh cac giai phap|bao gia va giai dap thong tin dich vu|"
    r"quan ly thong tin bom dinh muc nguyen vat lieu)\b"
)
IT_TASK = re.compile(
    r"\b(?:phat trien (?:va (?:bao tri|duy tri) )?(?:cac )?(?:ung dung|phan mem|he thong|api)|"
    r"lap trinh vien|viet test case|kiem thu phan mem|quan tri (?:mang|may chu)|"
    r"cai dat (?:va cau hinh )?phan mem|quan tri he thong cntt|ho tro nguoi dung|"
    r"software development|software testing|troubleshoot it issues)\b"
)


def jobsgo_role(raw, roles):
    """Trả về (thuộc phạm vi IT, mã nghề). Giữ NULL nếu thiếu bằng chứng."""
    def clean(value):
        return re.sub(r"[^a-z0-9]+", " ", folded(value)).strip()

    # Không nhầm Bà Rịa, Ba Đình... với chữ viết tắt BA sau khi bỏ dấu.
    original_title = raw.get("title") or ""
    title = clean(original_title)
    if not re.search(r"\bBA\b", original_title):
        title = re.sub(r"\bba\b", " ", title)
    duties = clean(raw.get("description"))
    if (NON_IT_TITLE.search(title) or NON_IT_DUTIES.search(duties)
            or ("ky su du an" in title and "hieu chuan thiet bi" in duties)):
        if not IT_TASK.search(duties):
            return False, None

    # Tin kiêm nhiệm hoặc có mô tả mâu thuẫn với chức danh.
    if "quan ly cac du an phat trien phan mem" in duties and "quan ly pham vi" in duties:
        return True, "IT_PROJECT_MANAGER" if "IT_PROJECT_MANAGER" in roles else None
    if re.search(r"\b(?:cctv|solution engineer|brse|dx assistant manager|"
                 r"truong nhom cong nghe|ai operator|phu trach ai|c b cum)\b", title):
        return True, None
    if "tang truong doanh so" in duties and "de xuat giai phap" in duties:
        return True, None

    if re.search(r"\b(?:penetration tester|cyber security engineer)\b", title):
        code = "CYBERSECURITY_ENGINEER"
    elif "phat trien ai agent" in title:
        code = "AI_ML_ENGINEER"
    elif "lap trinh vien odoo" in title:
        code = "ERP_DEVELOPER"
    elif "chuyen vien erp" in title and "phan tich yeu cau" in duties:
        code = "ERP_CONSULTANT"
    elif "quan ly du an phat trien phan mem" in duties and "quan ly chi phi du an" in duties:
        code = "IT_PROJECT_MANAGER"
    elif "business analyst" in title or ("nhan vien ba" in title and "dac ta yeu cau" in duties):
        code = "BUSINESS_ANALYST"
    elif (re.search(r"\btrien khai (?:giai phap )?phan mem\b", title)
          or "trien khai phan mem cho khach hang" in duties or "trien khai phan mem website" in duties
          or ("tu van trien khai website" in duties and "ban giao" in duties)):
        code = "SOFTWARE_IMPLEMENTATION_SPECIALIST"
    elif (re.search(r"\b(?:xay dung|phat trien)(?: \w+){0,4} backend\b", duties)
          and re.search(r"(?:xay dung|phat trien) giao dien web", duties)):
        code = "FULLSTACK_DEVELOPER"
    elif "microservices" in duties and "restful api" in duties and "backend" in duties:
        code = "BACKEND_DEVELOPER"
    elif "qc trainee" in title and "testing" in duties and "software" in duties:
        code = "QA_TESTER"
    elif "quan tri he thong" in title or ("truong nhom it" in title and "bao tri he thong cntt" in duties):
        code = "SYSTEM_ADMINISTRATOR"
    elif "it support" in title:
        code = "IT_SUPPORT_SPECIALIST"
    elif ("ho tro ky thuat helpdesk" in duties or "provide it helpdesk" in duties
          or "reset password" in duties or "ho tro nguoi dung xu ly" in duties
          or ("ho tro nhan vien trong viec" in duties and "may tinh" in duties)):
        code = "IT_HELPDESK"
    elif re.search(r"\b(?:it ho tro|ho tro it|ky thuat vien it phan mem)\b", title) or re.search(
        r"\b(?:troubleshoot it issues|nang cap linh kien may tinh|tiep nhan pc laptop|"
        r"lap rap may pc|ho tro ky thuat tu xa|ho tro trien khai cac du an chuyen doi so)\b", duties
    ):
        code = "IT_SUPPORT_SPECIALIST"
    elif "network system" in title and "cau hinh va van hanh" in duties:
        code = "SYSTEMS_ENGINEER"
    elif "phat trien cac he thong ung dung" in duties and "lap trinh" in duties:
        code = "SOFTWARE_DEVELOPER"
    else:
        code = role_code(title, None, roles)
        if code is None and title in {"nhan vien it", "nhan vien cntt", "it intern",
                                      "nhan vien cong nghe thong tin", "ky su cong nghe thong tin"}:
            code = role_code(title, None, roles, raw.get("description"))
    return True, code if code in roles else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="DB đã tạo schema và nạp seed. Mặc định dùng config.DATABASE.")
    parser.add_argument("--db-timeout", type=int, default=30,
                        help="Số giây tối đa chờ SQLite nhả khóa cho mỗi thao tác, mặc định 30.")
    parser.add_argument("--pages", type=int, default=0, help="Số trang danh sách. Mặc định 0: đi tới trang cuối.")
    parser.add_argument("--limit", type=int, default=0, help="Số tin tối đa. 0 để xử lý toàn bộ.")
    parser.add_argument("--delay", type=float, default=1, help="Giây chờ trước mỗi request (mặc định 1).")
    parser.add_argument("--skip-recent", action="store_true",
                        help="Bỏ qua tin đã lưu trong 24 giờ qua nếu tiêu đề và lương không đổi.")
    parser.add_argument("--job-url", help="Chỉ xử lý URL chi tiết của một tin JobsGo.")
    parser.add_argument("--html", type=Path, help="Đọc chi tiết tin từ HTML cục bộ, dùng cùng --job-url.")
    parser.add_argument("--company-html", type=Path, help="Trang công ty đã lưu, dùng cùng --html.")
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

    db_path = args.db.resolve()
    database_step = "đọc danh mục và nguồn JOBSGO"
    saved = no_salary = outside_it = skipped = partial_count = failures = 0
    recent_count = 0
    try:
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True, timeout=args.db_timeout)) as db:
            source_id, roles, provinces = prepare_database(db, SOURCE_CODE)
            company_cache = {} if args.html else cached_companies(db, source_id)
            recent = recent_jobs(db, source_id) if args.skip_recent and not args.job_url else {}
            with requests.Session(
                impersonate="chrome",
                headers={"Accept-Language": "vi-VN,vi;q=0.9"},
            ) as session:
                for summary in unique_summaries(args, session):
                    job_id = summary["source_job_id"]
                    salary = summary.get("salary_raw")
                    if HIDDEN.search(" ".join(folded(salary).split())):
                        no_salary += 1
                        print(f"Bỏ qua tin ẩn lương JobsGo {job_id} ({salary})")
                        continue
                    if salary and recent.get(job_id) == (summary.get("title"), salary):
                        recent_count += 1
                        continue
                    raw = load_detail(summary, session, args)
                    if raw is None:
                        skipped += 1
                    elif raw.get("title"):
                        low, high, currency, period = public_salary(raw.get("salary_raw"), raw.get("structured_salary"))
                        in_scope, role = jobsgo_role(raw, roles)
                        if not in_scope:
                            outside_it += 1
                            print(f"Bỏ qua tin ngoài IT JobsGo {job_id}")
                        elif low is None and high is None:
                            no_salary += 1
                            print(f"Bỏ qua tin không lương JobsGo {job_id} ({raw.get('salary_raw') or 'không rõ'})")
                        else:
                            profile, stop, partial = enrich_company(raw, session, args, company_cache)
                            partial_count += bool(partial)
                            raw["structured_salary"] = {
                                "currency": currency,
                                "value": {"minValue": low, "maxValue": high, "unitText": period},
                            }
                            job, province_ids, skills = normalize_job(raw, roles, provinces)
                            job["job_role_code"] = role
                            database_step = f"lưu tin JobsGo {job_id}"
                            if profile is None and raw.get("company_name_raw") and raw.get("source_company_id"):
                                profile = {
                                    "name": raw["company_name_raw"],
                                    "website": normalize_website(raw.get("company_website_url_raw")),
                                    "address": raw.get("company_address_raw"),
                                }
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
                                print(f"Đã lưu JobsGo {job_id} vào job_postings.id={posting_id}")
                            if stop:
                                raise stop
                    else:
                        failures += 1
                        print(f"Tin {job_id} thiếu tiêu đề, không lưu được.", file=sys.stderr)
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

    print(f"Đã lưu {saved} tin có lương vào DB, bỏ qua {no_salary} tin không lương, "
          f"{outside_it} tin ngoài IT, {recent_count} tin đã lưu gần đây, "
          f"{skipped} tin lỗi/hết hạn, {partial_count} tin thiếu hồ sơ công ty, {failures} lỗi.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
