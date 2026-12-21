"""Thu thập tin IT từ ViecOi và lưu qua repository của IT Career Lens."""

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import folded, normalize_date, normalize_job, salary_fields
from .repository import is_database_locked, prepare_database, save_job

BASE_URL = "https://it.viecoi.vn"
SOURCE_CODE = "VIECOI"
CATEGORIES = {
    "software": ("211", "linh-vuc-it-phan-mem-lap-trinh-211.html"),
    "hardware": ("212", "linh-vuc-212.html"),
}
HOSTS = {"it.viecoi.vn", "viecoi.vn", "www.viecoi.vn"}
JOB_PATH = re.compile(r"^/viec-lam/[^/]+-(\d+)\.html$")
COMPANY_PATH = re.compile(r"^/gioi-thieu-cong-ty/[^/]+-(\d+)\.html$")
GROUPED_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{3})+)"
GROUPED_SALARY = re.compile(
    rf"(?P<minimum>{GROUPED_AMOUNT})(?:\s*[-–—]\s*(?P<maximum>{GROUPED_AMOUNT}))?"
    r"\s*(?P<currency>vnđ|vnd|đ|usd|\$)?"
    r"(?:\s*/\s*(?:giờ|ngày|tuần|tháng|năm))?", re.I,
)
EMPLOYMENT_LABELS = {"loai hinh viec lam", "loai hinh lam viec", "hinh thuc lam viec",
                     "hinh thuc tuyen dung", "employment type", "job type"}
SECTION_NAMES = {
    "description": {"chi tiet cong viec", "mo ta cong viec", "noi dung cong viec", "nhiem vu chinh",
                    "job description", "responsibilities"},
    "requirements": {"yeu cau", "yeu cau ung vien", "yeu cau cong viec", "yeu cau tuyen dung",
                     "yeu cau ky nang", "requirements", "qualifications", "job requirements"},
    "benefits": {"quyen loi", "quyen loi ung vien", "che do phuc loi", "phuc loi", "benefits"},
    "work_schedule_raw": {"thoi gian lam viec", "lich lam viec", "working hours", "working time"},
    "overtime_raw": {"tang ca", "lam them gio", "chinh sach ot", "overtime"},
    "employment": EMPLOYMENT_LABELS,
}


def text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else None


def key(value):
    return folded(value).strip(" :")


def site_url(base, href, *, keep_query=False):
    if not isinstance(href, str) or not href.strip():
        return None
    url = urlsplit(urljoin(base, href))
    if url.scheme not in {"http", "https"} or url.netloc.lower() not in HOSTS:
        return None
    return url._replace(scheme="https", query=url.query if keep_query else "", fragment="").geturl()


def source_id(url, pattern):
    match = pattern.fullmatch(urlsplit(url).path) if url else None
    return match.group(1) if match else None


def listing_url(category, page):
    category_id, path = CATEGORIES[category]
    url = f"{BASE_URL}/tim-viec/{path}"
    if page > 1:
        url += "?" + urlencode({"page": page, "functional_role_id": category_id})
    return url


def unique(values):
    return list(dict.fromkeys(value for value in values if value))


def read_soup(html):
    return BeautifulSoup(html, "html.parser", from_encoding="utf-8" if isinstance(html, bytes) else None)


def objects(value):
    if isinstance(value, dict):
        yield value
        yield from objects(value.get("@graph"))
    elif isinstance(value, list):
        for item in value:
            yield from objects(item)


def jsonld(soup, kind):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except ValueError:
            continue
        for item in objects(data):
            types = item.get("@type")
            if types == kind or isinstance(types, list) and kind in types:
                yield item


def parse_listing(html, url):
    soup = read_soup(html)
    summaries = []
    for card in soup.select(".jobs-detail"):
        link = card.select_one(".jobs-title a[href]")
        if not link:
            continue
        job_url = site_url(url, link["href"])
        job_id = source_id(job_url, JOB_PATH)
        title = link.get("title") or text(link)
        if not job_id or not title:
            continue
        company = card.select_one(".company-name a[href]")
        locations = unique(text(anchor) for anchor in card.select(".location-container a"))
        summaries.append({
            "source_job_id": job_id,
            "source_url": job_url,
            "title": title,
            "company_name_raw": text(company),
            "source_company_profile_url": site_url(url, company["href"]) if company else None,
            "salary_raw": text(card.select_one(".icon-hight-light .added-detail-information")),
            "location_raw": ", ".join(locations) or None,
            "work_mode": "REMOTE" if "việc làm tại nhà" in [item.casefold() for item in locations] else None,
            "skills": unique(text(a) for a in card.select(".jobs-deatails-tag a[href]")),
        })
    next_link = soup.select_one('a[rel~="next"][href]')
    next_url = site_url(url, next_link["href"], keep_query=True) if next_link else None
    return summaries, next_url


def info_fields(soup):
    values = {}
    for item in soup.select(".jobs-insights-details .info-item"):
        label = key(text(item.select_one(".title-info")))
        value = text(item.select_one(".details-info"))
        if label and value:
            values.setdefault(label, value)
    return values


def content_sections(container):
    """Tách mô tả, yêu cầu và quyền lợi theo các tiêu đề nằm trong nội dung."""
    sections = {name: [] for name in SECTION_NAMES}
    if container is None:
        return {}
    content = read_soup(str(container))
    for br in content.select("br"):
        br.replace_with("\n")
    for block in content.select("p,li,h2,h3,h4,h5,div"):
        block.insert_before("\n")
        block.append("\n")
    current = "description"
    for raw in content.get_text().splitlines():
        line = " ".join(raw.split()).lstrip("•- ").strip()
        if not line:
            continue
        label, separator, value = line.partition(":")
        section = next((name for name, labels in SECTION_NAMES.items() if key(label) in labels), None)
        if section:
            if section in {"description", "requirements", "benefits"}:
                current = section
            if separator and value.strip():
                sections[section].append(value.strip())
        else:
            sections[current].append(line)
    return {name: "\n".join(unique(lines)) for name, lines in sections.items() if lines}


def structured_locations(locations):
    if isinstance(locations, dict):
        locations = [locations]
    if not isinstance(locations, list):
        return []
    names = []
    for location in locations:
        address = location.get("address") if isinstance(location, dict) else None
        if isinstance(address, dict):
            # Địa chỉ đường trong JSON-LD có thể là trụ sở nhà tuyển dụng.
            area = address.get("addressRegion") or address.get("addressLocality")
            if isinstance(area, str):
                names.append(area)
    return unique(names)


def external_website(value):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    candidate = "https:" + raw if raw.startswith("//") else raw
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    url = urlsplit(candidate)
    host = url.hostname or ""
    if (url.scheme not in {"http", "https"} or url.username or url.password
            or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
            or host == "viecoi.vn" or host.endswith(".viecoi.vn")):
        return None
    return url._replace(fragment="").geturl()


def structured_salary(raw, metadata):
    minimum, maximum, _, _ = salary_fields(None, metadata)
    if minimum is not None or maximum is not None:
        return metadata
    match = GROUPED_SALARY.fullmatch(raw or "")
    if not match:
        return metadata
    first, last, unit = match.group("minimum", "maximum", "currency")
    minimum = int(first.replace(",", "").replace(".", ""))
    maximum = int(last.replace(",", "").replace(".", "")) if last else minimum
    if not 0 < minimum <= maximum < 10**15:
        return metadata
    currency = "USD" if unit and unit.lower() in {"usd", "$"} else "VND"
    if not unit and isinstance(metadata, dict) and metadata.get("currency"):
        currency = metadata["currency"]
    return {"currency": currency, "value": {"minValue": minimum, "maxValue": maximum}}


def parse_job_detail(html, url):
    soup = read_soup(html)
    job_id = source_id(url, JOB_PATH)
    records = list(jsonld(soup, "JobPosting"))
    metadata = {}
    for record in records:
        identifier = record.get("identifier")
        value = identifier.get("value") if isinstance(identifier, dict) else identifier
        if value is None or str(value) == job_id:
            metadata = record
            break
    if records and not metadata:
        raise ValueError("JSON-LD không khớp mã tin.")
    body = soup.select_one(".job-detail-description-shell__content .ul-sub-detail")
    if not (metadata or body):
        raise ValueError("Trang không có chi tiết tuyển dụng. Tin có thể đã đóng hoặc đã chuyển hướng.")
    body = body or (read_soup(metadata["description"]) if isinstance(metadata.get("description"), str) else None)
    content = content_sections(body)
    info = info_fields(soup)
    organization = metadata.get("hiringOrganization")
    organization = organization if isinstance(organization, dict) else {}
    company = soup.select_one(".name-cpn-title a[href], a.job-detail-logo-anchor[href]")
    profile_url = site_url(url, company["href"]) if company else None
    profile_url = profile_url or site_url(url, organization.get("sameAs"))
    if not source_id(profile_url, COMPANY_PATH):
        profile_url = None
    areas = structured_locations(metadata.get("jobLocation"))
    location_parts = unique([info.get("noi lam viec"), info.get("dia diem lam viec"), *areas])
    location = ", ".join(location_parts) or None
    experience = re.sub(r"^kinh nghiem\s+", "", folded(info.get("kinh nghiem"))).replace("~", "-").strip()
    mode = info.get("che do lam viec") or info.get("hinh thuc lam viec")
    if metadata.get("jobLocationType") == "TELECOMMUTE" or key(location) in {"viec lam tai nha", "lam viec tai nha"}:
        mode = "REMOTE"
    employment = metadata.get("employmentType")
    if isinstance(employment, list):
        employment = unique(value.strip() for value in employment if isinstance(value, str))
        employment = employment[0] if len(employment) == 1 else None
    if not isinstance(employment, str) or not employment.strip():
        employment = next((value for label, value in info.items() if label in EMPLOYMENT_LABELS), None)
        employment = employment or content.get("employment")
    skills = [text(a) for a in soup.select('.jobs-skill-details a[href*="theo-ky-nang-"]')]
    if not skills and isinstance(metadata.get("skills"), str):
        skills = re.split(r"[,;\n]", metadata["skills"])
    elif not skills and isinstance(metadata.get("skills"), list):
        skills = metadata["skills"]
    benefits = unique([content.get("benefits"), metadata.get("jobBenefits") if isinstance(metadata.get("jobBenefits"), str) else None,
                       *[text(a) for a in soup.select('.jobs-benefits-details a[href*="theo-quyen-loi-"]')]])
    requirements = content.get("requirements") or (
        text(read_soup(metadata["qualifications"])) if isinstance(metadata.get("qualifications"), str) else None
    )
    title = metadata.get("title")
    if not title:
        title = text(soup.select_one("h1.job-detail-expandable-title__text"))
    return {
        "title": title,
        "company_name_raw": organization.get("name") or text(company),
        "source_company_profile_url": profile_url,
        "company_website_url_raw": external_website(organization.get("url")),
        "description": content.get("description"),
        "requirements": requirements,
        "benefits": "\n".join(benefits) or None,
        "skills": unique(item.strip() for item in skills if isinstance(item, str)),
        "location_raw": location,
        "education_raw": info.get("bang cap") or info.get("trinh do hoc van") or info.get("hoc van"),
        "experience": experience or None,
        "level": info.get("vi tri") or info.get("cap bac"),
        "specialty": info.get("chuyen mon"),
        "employment": employment if isinstance(employment, str) else None,
        "work_mode": mode,
        "work_schedule_raw": info.get("thoi gian lam viec") or content.get("work_schedule_raw"),
        "overtime_raw": info.get("tang ca") or content.get("overtime_raw"),
        "salary_raw": info.get("muc luong") or text(soup.select_one(".jobs-salary-text, [itemprop=baseSalary]")),
        "structured_salary": metadata.get("baseSalary"),
        "posted": normalize_date(metadata.get("datePosted")) or normalize_date(info.get("ngay dang")),
    }


def parse_company(html):
    soup = read_soup(html)
    name = text(soup.select_one(".company-detail-hero h1, .company-detail-hero__copy h1"))
    if not name:
        raise ValueError("Trang không có hồ sơ công ty hợp lệ.")
    fields = {}
    for label in soup.select(".company-detail-info-section dt, .company-detail-sidebar-block dt"):
        value = label.find_next_sibling("dd")
        if value:
            fields.setdefault(key(text(label)), value)
    website_field = fields.get("website")
    link = website_field.select_one("a[href]") if website_field else None
    website = external_website(link["href"] if link else text(website_field))
    return {"name": name, "address": text(fields.get("dia chi")), "website": website}


class FetchBlocked(Exception):
    """Nguồn yêu cầu xác minh, từ chối truy cập hoặc giới hạn tần suất."""


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=25)
    if response.status_code in {401, 403, 429} or response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"ViecOi từ chối hoặc yêu cầu xác minh (HTTP {response.status_code}): {url}")
    response.raise_for_status()
    final_url = site_url(url, response.url, keep_query=True)
    if not final_url:
        raise ValueError("ViecOi chuyển hướng sang website khác.")
    for pattern in (JOB_PATH, COMPANY_PATH):
        expected = source_id(url, pattern)
        if expected and source_id(final_url, pattern) != expected:
            raise ValueError("ViecOi chuyển hướng sang tin hoặc hồ sơ khác.")
    if urlsplit(url).path.startswith("/tim-viec/"):
        expected_page = parse_qs(urlsplit(url).query).get("page", ["1"])
        actual_page = parse_qs(urlsplit(final_url).query).get("page", ["1"])
        if expected_page != actual_page:
            raise ValueError(f"ViecOi chuyển hướng sang trang danh sách số {actual_page[0]}.")
    return response.content


def read_page(session, args, url, filename):
    if args.snapshots is not None:
        return (args.snapshots / filename).read_bytes()
    return fetch(session, url, args.delay)


def job_summaries(session, args):
    if args.job_url:
        url = site_url(BASE_URL, args.job_url)
        job_id = source_id(url, JOB_PATH)
        if not job_id:
            raise ValueError("--job-url cần URL chi tiết ViecOi hợp lệ.")
        yield {"source_job_id": job_id, "source_url": url}
        return

    if args.list_url:
        html = read_page(session, args, args.list_url, "list-url.html")
        summaries, _ = parse_listing(html, args.list_url)
        if not summaries:
            raise ValueError(f"Trang danh sách không có thẻ tin tuyển dụng: {args.list_url}")
        yield from summaries
        return

    categories = CATEGORIES if args.category == "all" else (args.category,)
    for category in categories:
        page = args.page_no or 1
        url = listing_url(category, page)
        visited = set()
        while url and url not in visited:
            visited.add(url)
            html = read_page(session, args, url, f"list-{category}-{page}.html")
            summaries, next_url = parse_listing(html, url)
            if not summaries:
                raise ValueError(f"Danh mục {category}, trang {page} không có thẻ tin tuyển dụng.")
            yield from summaries
            if args.page_no is not None or (args.pages and page >= args.pages):
                break
            page += 1
            url = next_url


def enrich(summary, session, args, company_cache):
    job_id = summary["source_job_id"]
    url = summary["source_url"]
    detail = parse_job_detail(read_page(session, args, url, f"job-{job_id}.html"), url)
    raw = {**summary, **{name: value for name, value in detail.items() if value is not None}}
    raw["skills"] = unique([*detail["skills"], *summary.get("skills", [])])
    raw["structured_salary"] = structured_salary(raw.get("salary_raw"), raw.get("structured_salary"))
    if not raw.get("title"):
        raise ValueError("Thiếu tiêu đề tin.")
    profile_url = raw.get("source_company_profile_url")
    company_id = source_id(profile_url, COMPANY_PATH)
    raw["source_company_id"] = company_id
    profile = None
    if company_id:
        if company_id not in company_cache:
            try:
                html = read_page(session, args, profile_url, f"company-{company_id}.html")
                company_cache[company_id] = parse_company(html)
            except FetchBlocked:
                raise
            except (OSError, RequestException, ValueError) as exc:
                print(f"Hồ sơ công ty {company_id}: {exc}", file=sys.stderr)
                company_cache[company_id] = None
        profile = company_cache[company_id]
        if profile is None and raw.get("company_name_raw"):
            profile = {"name": raw["company_name_raw"], "website": raw.get("company_website_url_raw"), "address": None}
    if profile:
        raw["company_name_raw"] = raw.get("company_name_raw") or profile["name"]
        raw["company_website_url_raw"] = profile["website"] or raw.get("company_website_url_raw")
        raw["company_address_raw"] = profile["address"]
    return raw, profile, bool(detail.get("location_raw"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="DB hiện có. Mặc định dùng config.DATABASE.")
    parser.add_argument("--db-timeout", type=int, default=30)
    pagination = parser.add_mutually_exclusive_group()
    pagination.add_argument("--pages", type=int, help="Số trang mỗi danh mục. Mặc định 3, 0 để đi tới trang cuối.")
    pagination.add_argument("--pageNo", "--page-no", dest="page_no", type=int, help="Chỉ lấy trang này.")
    parser.add_argument("--category", choices=("all", *CATEGORIES), help="Mặc định lấy cả hai danh mục IT.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--job-url", help="Chỉ xử lý một tin.")
    source.add_argument("--list-url", help="Lấy tin từ đúng một URL danh sách ViecOi.")
    parser.add_argument("--limit", type=int, default=0, help="Tối đa bao nhiêu tin khác nhau. 0 là không giới hạn.")
    parser.add_argument("--delay", type=float, default=2, help="Số giây chờ trước mỗi request.")
    parser.add_argument("--snapshots", type=Path,
                        help="Đọc HTML cục bộ: list-<category>-<page>.html hoặc list-url.html, "
                             "cùng với job-<id>.html và company-<id>.html.")
    args = parser.parse_args()
    if args.list_url is not None:
        try:
            args.list_url = site_url(BASE_URL, args.list_url, keep_query=True)
        except ValueError:
            args.list_url = None
        if not args.list_url or not urlsplit(args.list_url).path.startswith("/tim-viec/"):
            parser.error("--list-url cần một URL danh sách ViecOi có đường dẫn /tim-viec/.")
        if args.pages is not None or args.page_no is not None or args.category is not None:
            parser.error("--list-url dùng riêng với các tùy chọn --pages, --pageNo và --category.")
    args.pages = 3 if args.pages is None else args.pages
    args.category = args.category or "all"
    if args.pages < 0 or args.limit < 0 or not math.isfinite(args.delay) or args.delay < 0:
        parser.error("--pages, --limit và --delay phải là số hữu hạn không âm.")
    if args.page_no is not None and (args.page_no < 1 or args.job_url):
        parser.error("--pageNo phải từ 1 và dùng cho trang danh sách.")
    if not 0 <= args.db_timeout <= 2_147_483:
        parser.error("--db-timeout phải từ 0 đến 2147483 giây.")
    if args.snapshots is not None and not args.snapshots.is_dir():
        parser.error("--snapshots phải là thư mục có sẵn.")
    if args.db is None:
        try:
            from config import DATABASE
        except ImportError:
            parser.error("Không tìm thấy config.DATABASE. Hãy truyền --db.")
        args.db = Path(DATABASE)

    saved = failures = 0
    seen = set()
    company_cache = {}
    try:
        db_url = args.db.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(db_url, uri=True, timeout=args.db_timeout)) as db:
            source, roles, provinces = prepare_database(db, SOURCE_CODE)
            columns = {row[1] for row in db.execute("PRAGMA table_info(job_postings)")}
            with requests.Session(impersonate="chrome", headers={"Accept-Language": "vi-VN,vi;q=0.9"}) as session:
                for summary in job_summaries(session, args):
                    job_id = summary["source_job_id"]
                    if job_id in seen:
                        continue
                    seen.add(job_id)
                    try:
                        raw, profile, has_detail_location = enrich(summary, session, args, company_cache)
                        job, province_ids, skills = normalize_job(raw, roles, provinces)
                        if "benefits" in columns:
                            job["benefits"] = raw.get("benefits")
                        posting_id = save_job(db, source, job, province_ids, skills, profile,
                                              has_detail_location=has_detail_location)
                    except (OSError, RequestException, ValueError, sqlite3.Error) as exc:
                        if is_database_locked(exc):
                            raise
                        failures += 1
                        print(f"Lỗi tin ViecOi {job_id}: {exc}", file=sys.stderr)
                    else:
                        saved += 1
                        print(f"Đã lưu ViecOi {job_id} vào job_postings.id={posting_id}")
                    if args.limit and len(seen) >= args.limit:
                        break
    except (FetchBlocked, OSError, RequestException, ValueError, sqlite3.Error) as exc:
        failures += 1
        print(f"Dừng crawler ViecOi: {exc}", file=sys.stderr)
    print(f"Đã lưu {saved} tin, {failures} lỗi.")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
