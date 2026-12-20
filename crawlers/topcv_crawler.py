"""Thu thập tin TopCV và lưu vào SQLite của IT Career Lens."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import education_code, folded, normalize_date, normalize_job
from .repository import is_database_locked, prepare_database, save_job

BASE = "https://www.topcv.vn"
URL = BASE + "/tim-viec-lam-cong-nghe-thong-tin-cr257?category_family=r257&saturday_status=0&sort=new"
TOPCV_HOSTS = {"www.topcv.vn", "topcv.vn"}
JOB_PATH = re.compile(r"^/viec-lam/[^/]+/(\d+)\.html/?$|^/brand/[^/]+/tuyen-dung/[^/]+-j(\d+)\.html/?$")
COMPANY_PATH = re.compile(r"^/cong-ty/[^/]+/(\d+)\.html/?$|^/brand/([^/]+)/?$")
HEADINGS = "h1,h2,h3,h4,h5,h6"
VIETNAM_TIME = timezone(timedelta(hours=7))


def get_text(element):
    return " ".join(element.get_text(" ", strip=True).split()) if element else ""


def first_text(node, selectors):
    for selector in selectors:
        value = get_text(node.select_one(selector))
        if value:
            return value
    return None


def topcv_url(base, link, keep_query=False):
    parts = urlsplit(urljoin(base, link or ""))
    if parts.scheme not in {"https", "http"} or parts.netloc.lower() not in TOPCV_HOSTS:
        return None
    return urlunsplit(("https", "www.topcv.vn", parts.path.rstrip("/") or "/",
                       parts.query if keep_query else "", ""))


def source_key(url, pattern):
    match = pattern.fullmatch(urlsplit(url).path) if url else None
    if match:
        return next(value for value in match.groups() if value is not None)
    return None


def listing_page_url(page_no):
    if page_no == 1:
        return URL
    parts = urlsplit(URL)
    params = [(key, value) for key, value in parse_qsl(parts.query) if key != "page"]
    params.append(("page", page_no))
    return parts._replace(query=urlencode(params)).geturl()


def card_posted_date(card, observed_at):
    exact_date = normalize_date(card.get("data-date-posted"))
    if exact_date:
        return exact_date, None

    seconds_by_unit = {
        "giay": 1,
        "phut": 60,
        "gio": 3600,
        "ngay": 86400,
        "tuan": 7 * 86400,
        "thang": 30 * 86400,
        "nam": 365 * 86400,
    }
    for label in card.select(".label-update"):
        for value in (label.get("data-original-title"), label.get("title"), get_text(label)):
            text = " ".join((value or "").split())
            normalized = folded(text)
            if not re.match(r"^(?:da )?dang\b", normalized) and normalized != "vua dang":
                continue

            exact_date = normalize_date(re.sub(r"^(?:đã\s+)?đăng(?:\s+ngày)?\s*:?\s*", "", text, flags=re.I))
            if exact_date:
                return exact_date, None

            if normalized in {"dang hom qua", "da dang hom qua"}:
                return None, (observed_at - timedelta(days=1)).date().isoformat()
            if normalized in {"dang hom nay", "dang vua xong", "vua dang", "dang vai giay truoc"}:
                return None, observed_at.date().isoformat()

            match = re.fullmatch(
                r"(?:da )?dang (\d{1,3}) (giay|phut|gio|ngay|tuan|thang|nam) truoc",
                normalized,
            )
            if match:
                amount, unit = match.groups()
                elapsed = timedelta(seconds=int(amount) * seconds_by_unit[unit])
                return None, (observed_at - elapsed).date().isoformat()

    return None, None


def parse_page(html, page_url, *, observed_at=None):
    observed_at = observed_at or datetime.now(VIETNAM_TIME)
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select(".job-item-search-result[data-job-id]"):
        link = card.select_one("h3.title a[href]")
        source_id = card["data-job-id"].strip()
        if not source_id or link is None:
            continue
        job_url = topcv_url(page_url, link.get("href"))
        if not source_key(job_url, JOB_PATH):
            continue
        tooltip = link.select_one("[data-original-title], [title]")
        tooltip = tooltip if tooltip is not None else link
        title = tooltip.get("data-original-title") or tooltip.get("title") or get_text(link)
        if not title.strip():
            continue
        company = card.select_one("a.company[href]")
        profile_url = topcv_url(page_url, company.get("href")) if company else None
        profile_url = profile_url if source_key(profile_url, COMPANY_PATH) else None
        posted, posted_estimate = card_posted_date(card, observed_at)
        jobs.append({
            "source_job_id": source_id,
            "source_url": job_url,
            "title": " ".join(title.split()),
            "company_name_raw": get_text(company) or None,
            "source_company_profile_url": profile_url,
            "salary_raw": first_text(card, (".title-salary .salary", ".title-salary")),
            "location_raw": first_text(card, (".label-content .address .city-text", ".label-content .address:not(.label-update)")),
            "experience": first_text(card, (".label-content .exp",)),
            "posted": posted,
            "posted_estimate": posted_estimate,
        })
    next_link = soup.select_one("nav.box-pagination a[rel=next]")
    next_href = (next_link.get("data-href") or next_link.get("href")) if next_link else None
    return jobs, topcv_url(page_url, next_href, keep_query=True) if next_href else None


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


def label_key(value):
    return folded(value).strip().strip(":").strip()


def section(soup, *titles):
    """Lấy nội dung sát tiêu đề, dừng ở khối có tiêu đề tiếp theo."""
    keys = {label_key(title) for title in titles}
    candidates = soup.select(HEADINGS)
    candidates.extend(
        node.parent for node in soup.find_all(string=lambda value: label_key(value) in keys)
        if node.parent.name not in {"script", "style"}
    )
    for candidate in candidates:
        label = get_text(candidate)
        if label_key(label) not in keys:
            continue
        heading = candidate
        while isinstance(heading.parent, Tag) and get_text(heading.parent) == label:
            heading = heading.parent
        contents = []
        for sibling in heading.next_siblings:
            if isinstance(sibling, Tag):
                if re.fullmatch(r"h[1-6]", sibling.name) or sibling.select_one(HEADINGS):
                    break
                if get_text(sibling):
                    contents.append(sibling)
            elif sibling.strip():
                contents.append(sibling)
        if contents:
            return contents
    return []


def section_text(parts):
    lines = []
    for node in parts:
        if isinstance(node, Tag) and node.name in {"ul", "ol"}:
            lines.extend(get_text(item) for item in node.find_all("li", recursive=False))
        else:
            lines.append(get_text(node) if isinstance(node, Tag) else node.strip())
    return "\n".join(filter(None, lines)) or None


def skill_names(parts):
    skills = []
    for part in parts:
        if isinstance(part, Tag):
            items = part.select("li")
            lines = [get_text(item) for item in items] if items else part.get_text("\n", strip=True).splitlines()
        else:
            lines = [part.strip()]
        for line in lines:
            for label in re.split(r"[,;•]", line):
                label = label.strip().strip("- ")
                if 1 <= len(label) <= 85 and label_key(label) not in {
                    "xem them", "thu gon", "khong co", "khong yeu cau", "ky nang can co", "ky nang nen co",
                }:
                    skills.append(label)
    return skills


def topcv_requirement_skills(soup, requirements):
    skills = []
    for part in section(soup, "Yêu cầu", "Requirements"):
        if not isinstance(part, Tag):
            continue
        links = [part] if part.name == "a" else part.select("a[href]")
        for link in links:
            url = topcv_url(BASE, link.get("href"))
            if url and urlsplit(url).path.startswith("/tim-viec-lam-"):
                label = get_text(link)
                if label and not education_code(label) and not re.search(r"\bkinh nghiem\b", folded(label)):
                    if re.match(r"^(?:tieng han|korean|topik)\b", folded(label)):
                        label = "Tiếng Hàn"
                    skills.append(label)

    patterns = {
        "Tiếng Hàn": r"\b(?:tieng han|korean (?:communication|language)|topik\s*[1-6])\b",
        "Project Management": r"\b(?:project management|quan ly du an)\b",
        "Stakeholder Management": r"\b(?:stakeholder management|quan ly cac ben lien quan)\b",
        "Risk Management": r"\b(?:risk management|quan (?:ly|tri) rui ro)\b",
    }
    requirement_text = folded(requirements)
    for name, pattern in patterns.items():
        if re.search(pattern, requirement_text):
            skills.append(name)
    return skills


def find_profile_url(soup, page_url, company_name):
    links = soup.select('a[href*="/cong-ty/"], a[href*="/brand/"]')
    labels = {"xem trang cong ty", "xem cong ty"}
    if company_name:
        labels.add(label_key(company_name))
    candidates = [link for link in links if label_key(get_text(link)) in labels]
    candidates.extend(soup.select('.company-name a[href], a.company-name[href]'))
    for link in candidates:
        url = topcv_url(page_url, link.get("href"))
        if source_key(url, COMPANY_PATH):
            return url
    return None


def address_text(value):
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        parts = (value.get("streetAddress"), value.get("addressLocality"), value.get("addressRegion"))
        return ", ".join(dict.fromkeys(part.strip() for part in parts if isinstance(part, str) and part.strip())) or None
    return None


def job_locations(value):
    locations = value if isinstance(value, list) else [value]
    return "; ".join(dict.fromkeys(
        rendered for item in locations if isinstance(item, dict)
        if (rendered := address_text(item.get("address")))
    )) or None


def posted_date(soup, metadata):
    labels = {"ngay dang", "ngay dang tuyen", "dang ngay"}
    for node in soup.find_all(string=lambda value: label_key(value) in labels):
        for label in (node.parent, node.parent.parent):
            if not isinstance(label, Tag):
                continue
            sibling = label.find_next_sibling()
            if sibling is None:
                continue
            time_tag = sibling if sibling.name == "time" else sibling.find("time")
            datetime_value = time_tag.get("datetime") if time_tag else None
            date = normalize_date(datetime_value) or normalize_date(get_text(sibling))
            if date:
                return date
    value = metadata.get("datePosted")
    return normalize_date(value) if isinstance(value, str) else None


def education_from_detail(soup, metadata, qualifications):
    education = section_text(section(soup, "Trình độ học vấn", "Yêu cầu bằng cấp", "Bằng cấp"))
    if education:
        return education

    credential = metadata.get("educationRequirements")
    if isinstance(credential, dict):
        credential = credential.get("credentialCategory") or credential.get("name")
    if isinstance(credential, str) and credential.strip():
        return get_text(BeautifulSoup(credential, "html.parser")) or None
    if education_code(qualifications):
        return qualifications

    # Mục Tổng quan có thể hiển thị bằng cấp dưới dạng nhãn trong khối "Yêu cầu".
    candidates = {}
    for part in section(soup, "Yêu cầu", "Requirements"):
        labels = part.stripped_strings if isinstance(part, Tag) else (part.strip(),)
        for label in labels:
            code = education_code(label)
            if code:
                candidates.setdefault(code, label)
    if len(candidates) == 1:
        return next(iter(candidates.values()))
    return None


def parse_job_detail(html, url, company_name=None):
    encoding = "utf-8" if isinstance(html, bytes) else None
    soup = BeautifulSoup(html, "html.parser", from_encoding=encoding)
    metadata = jsonld(soup, "JobPosting")
    description = section_text(section(soup, "Mô tả công việc", "Job Description"))
    requirements = section_text(section(soup, "Yêu cầu ứng viên", "Yêu cầu công việc", "Candidate Requirements", "Job Requirements"))
    if not (metadata or description or requirements):
        raise ValueError("HTML không có nội dung chi tiết tin tuyển dụng.")

    html_description = BeautifulSoup(str(metadata.get("description") or ""), "html.parser")
    if not description:
        description = get_text(html_description) or None
    if not requirements:
        requirements = section_text(section(html_description, "Yêu cầu ứng viên", "Yêu cầu công việc", "Candidate Requirements", "Job Requirements"))
    qualifications = metadata.get("qualifications")
    qualifications = get_text(BeautifulSoup(qualifications, "html.parser")) if isinstance(qualifications, str) else None
    if not requirements:
        requirements = qualifications or None
    education = education_from_detail(soup, metadata, qualifications)

    organization = metadata.get("hiringOrganization")
    organization = organization if isinstance(organization, dict) else {}
    required = section(soup, "Kỹ năng cần có", "Kỹ năng bắt buộc", "Required Skills")
    preferred = section(soup, "Kỹ năng nên có", "Kỹ năng ưu tiên", "Preferred Skills")
    other_skills = section(soup, "Kỹ năng cần thiết", "Kỹ năng", "Kỹ năng yêu cầu", "Skills")
    skills = skill_names(required) + skill_names(preferred) + skill_names(other_skills)
    if not skills:
        raw_skills = metadata.get("skills")
        if isinstance(raw_skills, list):
            skills = skill_names([item for item in raw_skills if isinstance(item, str)])
        elif isinstance(raw_skills, str):
            skills = skill_names(raw_skills.splitlines())
    skills = list(dict.fromkeys(skills + topcv_requirement_skills(soup, requirements)))
    work_schedule = section_text(section(soup, "Thời gian làm việc", "Lịch làm việc"))
    overtime = section_text(section(soup, "Làm thêm giờ", "Tăng ca", "Chính sách OT", "OT"))
    if not overtime:
        # Chỉ nhận dòng có tín hiệu về OT; không suy diễn từ nội dung chung.
        for line in (requirements or "").splitlines():
            if re.search(r"\b(?:lam them gio|tang ca|ot|overtime)\b", folded(line)):
                overtime = line
                break
    profile_url = find_profile_url(soup, url, organization.get("name") or company_name)
    work_form = section_text(section(soup, "Hình thức làm việc"))
    mode = section_text(section(soup, "Chế độ làm việc"))
    if not mode and re.search(r"\b(?:hybrid|ket hop|office|van phong|remote|tu xa|client site|dia diem (?:cua )?khach hang)\b", folded(work_form)):
        mode = work_form
    if not mode and metadata.get("jobLocationType") == "TELECOMMUTE":
        mode = "REMOTE"
    employment = metadata.get("employmentType") or section_text(section(soup, "Loại hình việc làm"))
    if not employment and re.search(
        r"\b(?:toan thoi gian|ban thoi gian|full[- ]time|part[- ]time|thuc tap|hop dong)\b",
        folded(work_form),
    ):
        employment = work_form
    if isinstance(employment, list):
        employment = employment[0] if len(employment) == 1 else None
    if employment is None and re.search(r"yeu cau hinh thuc lam viec toan thoi gian\b", folded(get_text(soup))):
        employment = "FULL_TIME"
    return {
        "title": first_text(soup, ("h1.job-detail__info--title", "h1")) or metadata.get("title"),
        "company_name_raw": organization.get("name"),
        "source_company_profile_url": profile_url,
        "description": description,
        "requirements": requirements,
        "education_raw": education,
        "skills": skills,
        "location_raw": section_text(section(soup, "Địa điểm làm việc", "Khu vực làm việc")) or job_locations(metadata.get("jobLocation")),
        "level": section_text(section(soup, "Cấp bậc")),
        "experience": section_text(section(soup, "Kinh nghiệm", "Kinh nghiệm làm việc", "Yêu cầu kinh nghiệm")),
        "work_mode": mode,
        "work_schedule_raw": work_schedule,
        "overtime_raw": overtime,
        "employment": employment if isinstance(employment, str) else None,
        "specialty": section_text(section(soup, "Chuyên môn", "Specialization")),
        "salary_raw": first_text(soup, (".job-detail__info--salary", ".job-detail__info--salary-value")),
        "structured_salary": metadata.get("baseSalary"),
        "posted": posted_date(soup, metadata),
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
    if host == "topcv.vn" or host.endswith(".topcv.vn"):
        return None
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), parts.query, ""))


def parse_company(html):
    soup = BeautifulSoup(html, "html.parser")
    organization = jsonld(soup, "Organization") or jsonld(soup, "Corporation")
    name = first_text(soup, (".company-detail-name", ".company-detail__name", "h1"))
    name = name or organization.get("name")
    address = section_text(section(soup, "Địa điểm công ty", "Địa chỉ công ty", "Địa chỉ trụ sở"))
    address = address or address_text(organization.get("address"))
    website_raw = None
    heading = soup.select_one("h1")
    header = heading
    for _ in range(4):
        if header is None or header.name in {"body", "html"}:
            break
        for link in header.select("a[href]"):
            text = get_text(link)
            if text.startswith(("http://", "https://", "www.")) and normalize_website(text):
                website_raw = text
                break
            if label_key(text) in {"website", "trang web", "trang chu"} and normalize_website(link["href"]):
                website_raw = link["href"]
                break
        if website_raw:
            break
        header = header.parent
    website_raw = website_raw or organization.get("url")
    if not name or label_key(name) in {"topcv", "just a moment...", "403", "404"}:
        raise ValueError("HTML không có hồ sơ công ty hợp lệ.")
    if not (address or normalize_website(website_raw) or section(soup, "Giới thiệu công ty") or organization.get("name")):
        raise ValueError("HTML không có nội dung hồ sơ công ty.")
    website = normalize_website(website_raw)
    return {"name": name, "website_raw": website_raw if website else None, "website": website, "address": address}


class FetchBlocked(Exception):
    pass


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=25)
    if response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"TopCV yêu cầu xác minh tại {url} (HTTP {response.status_code}).")
    if response.status_code in {401, 403, 429}:
        raise FetchBlocked(f"TopCV từ chối request tại {url} (HTTP {response.status_code}).")
    response.raise_for_status()
    if not topcv_url(BASE, response.url):
        raise ValueError("Phản hồi chuyển sang một website khác.")
    for pattern in (JOB_PATH, COMPANY_PATH):
        expected = source_key(url, pattern)
        if expected and expected != source_key(response.url, pattern):
            raise ValueError("TopCV chuyển sang một tin hoặc hồ sơ khác.")
    return response.content


def get_document(session, url, delay, snapshots, filename):
    if snapshots is not None:
        path = snapshots / filename
        return path.read_bytes()
    return fetch(session, url, delay)


def job_summaries(args, session):
    if args.job_url:
        url = topcv_url(BASE, args.job_url)
        job_id = source_key(url, JOB_PATH)
        if not job_id:
            raise ValueError("--job-url cần URL chi tiết tin TopCV hợp lệ.")
        yield {"source_job_id": job_id, "source_url": url}
        return
    if args.html:
        for path in args.html:
            observed_at = datetime.fromtimestamp(path.stat().st_mtime, tz=VIETNAM_TIME)
            jobs, _ = parse_page(path.read_bytes(), URL, observed_at=observed_at)
            if not jobs:
                raise ValueError(f"Không tìm thấy tin trong {path}.")
            yield from jobs
        return
    if args.snapshots is not None:
        raise ValueError("--snapshots dùng cùng --html hoặc --job-url.")
    if args.page_no is not None:
        page_url = listing_page_url(args.page_no)
        jobs, next_url = parse_page(fetch(session, page_url, args.delay), page_url)
        if next_url:
            next_page = dict(parse_qsl(urlsplit(next_url).query)).get("page")
            if next_page and next_page.isdecimal() and int(next_page) != args.page_no + 1:
                raise ValueError(f"TopCV trả về phân trang không khớp với trang {args.page_no}.")
        if not jobs:
            raise ValueError(f"Trang danh sách TopCV số {args.page_no} không trả về thẻ tuyển dụng.")
        yield from jobs
        return

    page_url = URL
    visited = set()
    while page_url and page_url not in visited and (args.pages == 0 or len(visited) < args.pages):
        visited.add(page_url)
        jobs, page_url = parse_page(fetch(session, page_url, args.delay), page_url)
        if not jobs:
            raise ValueError("Trang danh sách TopCV không trả về thẻ tin tuyển dụng.")
        yield from jobs


def enrich(summary, session, args, company_cache):
    raw = summary.copy()
    stop = None
    partial = False
    job_id = raw["source_job_id"]
    try:
        detail = get_document(session, raw["source_url"], args.delay, args.snapshots, f"job-{job_id}.html")
        parsed = parse_job_detail(detail, raw["source_url"], raw.get("company_name_raw"))
        raw["has_detail_location"] = bool(parsed.get("location_raw"))
        raw.update({key: value for key, value in parsed.items() if value is not None})
    except FetchBlocked as exc:
        stop = exc
        partial = True
    except (OSError, RequestException, ValueError) as exc:
        print(f"Tin {job_id}, thiếu chi tiết: {exc}", file=sys.stderr)
        partial = True

    profile_url = raw.get("source_company_profile_url")
    company_id = source_key(profile_url, COMPANY_PATH)
    raw["source_company_id"] = company_id
    profile = None
    if company_id and stop is None:
        if company_id not in company_cache:
            try:
                company_cache[company_id] = parse_company(get_document(
                    session, profile_url, args.delay, args.snapshots, f"company-{company_id}.html",
                ))
            except FetchBlocked as exc:
                stop = exc
                partial = True
            except (OSError, RequestException, ValueError) as exc:
                print(f"Hồ sơ công ty {company_id}: {exc}", file=sys.stderr)
                company_cache[company_id] = None
        profile = company_cache.get(company_id)
        partial = partial or profile is None
        if profile:
            raw["company_name_raw"] = raw.get("company_name_raw") or profile["name"]
            raw["company_website_url_raw"] = profile["website_raw"]
            raw["company_address_raw"] = profile["address"]

    return raw, profile, stop, partial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="DB đã tạo schema và nạp seed. Mặc định dùng config.DATABASE.")
    parser.add_argument("--db-timeout", type=int, default=30,
                        help="Số giây tối đa chờ SQLite nhả khóa cho mỗi thao tác, mặc định 30.")
    pagination = parser.add_mutually_exclusive_group()
    pagination.add_argument("--pages", type=int, default=3, help="Số trang từ trang 1. 0 để đi tới trang cuối.")
    pagination.add_argument("--pageNo", dest="page_no", type=int, help="Chỉ lấy trang có số thứ tự này, bắt đầu từ 1.")
    parser.add_argument("--limit", type=int, default=0, help="Số tin tối đa. 0 để xử lý toàn bộ.")
    parser.add_argument("--delay", type=float, default=2, help="Giây chờ trước mỗi request.")
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--html", nargs="+", type=Path, help="Đọc trang danh sách HTML có sẵn.")
    source_group.add_argument("--job-url", help="Chỉ xử lý URL chi tiết của một tin.")
    parser.add_argument("--snapshots", type=Path, help="Đọc job-<id>.html và company-<id>.html từ thư mục cục bộ.")
    args = parser.parse_args()
    if args.page_no is not None:
        if args.page_no < 1:
            parser.error("--pageNo phải lớn hơn hoặc bằng 1.")
        if args.job_url or args.html:
            parser.error("--pageNo dùng cho trang danh sách trực tuyến, hãy bỏ --job-url và --html.")
    if not args.delay >= 0 or args.pages < 0 or args.limit < 0:
        parser.error("--pages, --limit và --delay phải lớn hơn hoặc bằng 0.")
    if args.db_timeout < 0 or args.db_timeout > 2_147_483:
        parser.error("--db-timeout phải từ 0 đến 2147483 giây.")
    if args.snapshots is not None and (not args.snapshots.is_dir() or not (args.html or args.job_url)):
        parser.error("--snapshots cần một thư mục có sẵn và dùng cùng --html hoặc --job-url.")
    if args.db is None:
        try:
            from config import DATABASE
        except ImportError:
            parser.error("Không đọc được config.DATABASE. Hãy truyền --db.")
        args.db = Path(DATABASE)

    db_path = args.db.resolve()
    database_step = "đọc danh mục và nguồn TOPCV"
    saved = partial_count = failures = 0
    seen = set()
    cache = {}
    try:
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True, timeout=args.db_timeout)) as db:
            source_id, roles, provinces = prepare_database(db, "TOPCV")
            with requests.Session(
                impersonate="chrome",
                headers={"Accept-Language": "vi-VN,vi;q=0.9"},
            ) as session:
                for summary in job_summaries(args, session):
                    job_id = summary["source_job_id"]
                    if job_id in seen:
                        continue
                    seen.add(job_id)
                    raw, profile, stop, partial = enrich(summary, session, args, cache)
                    partial_count += bool(partial)
                    if raw.get("title"):
                        job, province_ids, skills = normalize_job(raw, roles, provinces)
                        database_step = f"lưu tin TopCV {job_id}"
                        try:
                            posting_id = save_job(
                                db, source_id, job, province_ids, skills, profile,
                                has_detail_location=raw.get("has_detail_location", False),
                            )
                            if raw.get("posted_estimate") and job["published_at"] is None:
                                with db:
                                    db.execute(
                                        """
                                        UPDATE job_postings
                                        SET published_at = ?
                                        WHERE id = ? AND published_at IS NULL
                                        """,
                                        (raw["posted_estimate"], posting_id),
                                    )
                        except (sqlite3.Error, ValueError) as exc:
                            if is_database_locked(exc):
                                raise
                            failures += 1
                            print(f"Không lưu được tin {job_id}: {exc}", file=sys.stderr)
                        else:
                            saved += 1
                            print(f"Đã lưu TopCV {job_id} vào job_postings.id={posting_id}")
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

    print(f"Đã lưu {saved} tin, {partial_count} tin thiếu trang bổ sung, {failures} lỗi ghi hoặc chạy.")
    return 1 if failures or partial_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
