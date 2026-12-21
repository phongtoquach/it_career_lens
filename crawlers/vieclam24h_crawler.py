"""Thu thập tin IT từ trang tìm kiếm Việc Làm 24h và lưu SQLite."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import education_code, folded, normalize_date, normalize_job
from .repository import prepare_database, save_job

SOURCE_CODE = "VIECLAM24H"
BASE_URL = "https://vieclam24h.vn"
SEARCH_URL = BASE_URL + "/tim-kiem-viec-lam-nhanh"
HOSTS = {"vieclam24h.vn", "www.vieclam24h.vn"}
JOB_PATH = re.compile(r"/[^/]+/[^/]+-c\d+p\d+id(?P<id>\d+)\.html")
COMPANY_PATH = re.compile(r"/danh-sach-tin-tuyen-dung-[^/]+-ntd(?P<id>\d+)p\d+\.html")
IT_CATEGORIES = ("7", "8")


def job_identity(url):
    parts = urlsplit(url)
    match = JOB_PATH.fullmatch(parts.path)
    if parts.scheme != "https" or parts.netloc.lower() not in HOSTS or not match:
        raise ValueError(f"URL chi tiết Việc Làm 24h không hợp lệ: {url}")
    canonical = urlunsplit(("https", "vieclam24h.vn", parts.path, "", ""))
    return canonical, match["id"]


def company_identity(link):
    if not isinstance(link, str) or not link.strip():
        return None
    parts = urlsplit(urljoin(BASE_URL, link))
    match = COMPANY_PATH.fullmatch(parts.path)
    if parts.scheme == "https" and parts.netloc.lower() in HOSTS and match:
        return BASE_URL + parts.path, match["id"]
    return None


class PageGone(Exception):
    pass


class FetchBlocked(Exception):
    pass


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=25)
    if response.status_code in {401, 403, 429} or response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"Việc Làm 24h từ chối truy cập (HTTP {response.status_code}): {url}")
    if response.status_code in {404, 410}:
        raise PageGone(f"HTTP {response.status_code}: {url}")
    response.raise_for_status()
    if urlsplit(response.url).netloc.lower() not in HOSTS:
        raise ValueError(f"Trang chuyển hướng ra ngoài Việc Làm 24h: {url}")
    return response.content


def search_url(page):
    params = [("occupation_ids[]", category) for category in IT_CATEGORIES]

    # gan them param sort theo moi nhat
    params.append(("sort_q", "actived_at_by_box,desc"))

    # params.append(("q", "java"))

    # check de gan them param page
    if page > 1:
        params.append(("page", page))
    return SEARCH_URL + "?" + urlencode(params)


def parse_search_page(html, expected_page):
    soup = BeautifulSoup(html, "html.parser")
    script = soup.select_one("script#__NEXT_DATA__")
    try:
        data = json.loads(script.string if script else "")
        jobs = data["props"]["initialProps"]["pageProps"]["jobsResponse"]
        items = jobs["items"]
        if not isinstance(items, list) or int(jobs["current"]) != expected_page:
            raise ValueError("Trang trả về sai số trang hoặc danh sách tin không hợp lệ.")
        last_page = int(jobs["total_pages"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Không đọc được dữ liệu danh sách ở trang {expected_page}.") from exc

    links = {}
    for anchor in soup.select("a[data-job-id][href]"):
        try:
            url, job_id = job_identity(urljoin(BASE_URL, anchor["href"]))
        except ValueError:
            continue
        if job_id == anchor["data-job-id"]:
            links.setdefault(job_id, url)

    eligible = [
        str(item["id"]) for item in items
        if isinstance(item, dict) and item.get("id") is not None
        and {str(category) for category in item.get("occupation_ids_main") or []} & set(IT_CATEGORIES)
    ]
    if any(job_id not in links for job_id in eligible):
        missing = sum(job_id not in links for job_id in eligible)
        if missing == len(eligible):
            raise ValueError(f"Không đọc được URL của {missing} tin IT ở trang {expected_page}.")
        print(f"Bỏ qua {missing} tin IT thiếu URL ở trang {expected_page}.", file=sys.stderr)
    return [links[job_id] for job_id in eligible if job_id in links], last_page


def discover_jobs(session, delay, pages, *, page_no=None):
    page = page_no if page_no is not None else 1
    while True:
        url = search_url(page)
        print("[discover_jobs] URL chuan bi load de lay data : ", url)

        urls, last_page = parse_search_page(fetch(session, url, delay), page)
        yield from urls
        if page_no is not None or page >= last_page or (pages and page >= pages):
            return
        page += 1


def job_posting(soup):
    def walk(value):
        if isinstance(value, list):
            for item in value:
                yield from walk(item)
        elif isinstance(value, dict):
            kinds = value.get("@type") or []
            if kinds == "JobPosting" or isinstance(kinds, list) and "JobPosting" in kinds:
                yield value
            yield from walk(value.get("@graph"))
            yield from walk(value.get("mainEntity"))

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            continue
        posting = next(walk(data), None)
        if posting:
            return posting
    return {}


def text(value):
    if not isinstance(value, str) or not value.strip():
        return None
    return BeautifulSoup(value, "html.parser").get_text(" ", strip=True) or None


def section(soup, *labels):
    wanted = {folded(label) for label in labels}
    for heading in soup.select("h2,h3,h4,h5,h6"):
        if folded(heading.get_text(" ", strip=True)).rstrip(":") not in wanted:
            continue
        parts = []
        for sibling in heading.find_next_siblings():
            if sibling.name in {"h2", "h3", "h4", "h5", "h6"}:
                break
            value = sibling.get_text("\n", strip=True)
            if value:
                parts.append(value)
        if parts:
            return "\n".join(parts)
    return None


def locations(posting):
    entries = posting.get("jobLocation")
    entries = entries if isinstance(entries, list) else [entries]
    values = []
    for entry in entries:
        address = entry.get("address") if isinstance(entry, dict) else entry
        if isinstance(address, dict):
            parts = [text(address.get(key)) for key in ("streetAddress", "addressLocality", "addressRegion")]
            value = ", ".join(dict.fromkeys(part for part in parts if part))
        else:
            value = text(address)
        if value and value not in values:
            values.append(value)
    return "; ".join(values) or None


def field_value(soup, *labels):
    wanted = {folded(label) for label in labels}
    for label in soup.find_all(string=lambda value: value and folded(value).strip().rstrip(":") in wanted):
        sibling = label.parent.find_next_sibling()
        if sibling:
            return sibling.get_text(" ", strip=True) or None
    return None


def posted_date(soup, posting):
    for label in soup.find_all(
        string=lambda value: value and folded(value).strip().rstrip(":").strip() == "ngay dang"
    ):
        label_tag = label.parent
        # Có giao diện bọc nội dung của nhãn trong span bên trong một div.
        for tag in (label_tag, label_tag.parent):
            sibling = tag.find_next_sibling() if tag is not None else None
            if sibling is None:
                continue
            time_tag = sibling if sibling.name == "time" else sibling.find("time")
            datetime_value = time_tag.get("datetime") if time_tag else None
            visible_value = re.sub(r"\s*/\s*", "/", sibling.get_text(" ", strip=True))
            date = normalize_date(datetime_value) or normalize_date(visible_value)
            if date:
                return date
    return normalize_date(text(posting.get("datePosted")))


def employer_link(soup, organization):
    same_as = organization.get("sameAs")
    links = same_as if isinstance(same_as, list) else [same_as]
    for link in links:
        identity = company_identity(link)
        if identity:
            return identity
    for anchor in soup.select("a[href]"):
        if folded(anchor.get_text(" ", strip=True)) == "xem trang cong ty":
            identity = company_identity(anchor["href"])
            if identity:
                return identity
    return None, None


def parse_company(html):
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    name = heading.get_text(" ", strip=True) if heading else None
    if not name:
        return None
    address = None
    website = None
    for label in soup.select("h3"):
        value = label.get_text(" ", strip=True)
        key, _, value = value.partition(":")
        if folded(key).strip() == "dia chi":
            address = value.strip() or None
        if folded(key).strip() in {"website", "trang web"}:
            link = label.select_one("a[href]")
            candidate = link["href"] if link else value.strip()
            if urlsplit(candidate).scheme in {"http", "https"} and urlsplit(candidate).hostname:
                website = candidate
    return {"name": name, "website": website, "address": address}


def parse_job_detail(html, url):
    canonical, source_id = job_identity(url)
    encoding = "utf-8" if isinstance(html, bytes) else None
    soup = BeautifulSoup(html, "html.parser", from_encoding=encoding)
    posting = job_posting(soup)
    heading = soup.find("h1")
    description = section(soup, "Mô tả công việc") or text(posting.get("description"))
    qualifications = text(posting.get("qualifications"))
    requirements = section(soup, "Yêu cầu công việc", "Yêu cầu ứng viên") or qualifications
    education = field_value(soup, "Yêu cầu bằng cấp", "Bằng cấp", "Trình độ học vấn")
    title = text(posting.get("title")) or (heading.get_text(" ", strip=True) if heading else None)
    if not title or not (posting or description or requirements):
        raise ValueError(f"HTML không có nội dung chi tiết tin tuyển dụng: {canonical}")
    organization = posting.get("hiringOrganization")
    organization = organization if isinstance(organization, dict) else {}
    employment = posting.get("employmentType")
    if isinstance(employment, list):
        employment = employment[0] if len(employment) == 1 else None
    company_url, company_id = employer_link(soup, organization)
    salary_heading = soup.find("h2")
    salary_label = salary_heading.get_text(" ", strip=True) if salary_heading else None
    if not salary_label or not re.search(r"\b(trieu|vnd|usd|thoa thuan|thuong luong)\b", folded(salary_label)):
        salary_label = None
    skills = posting.get("skills") or section(soup, "Kỹ năng cần thiết")
    if isinstance(skills, str):
        skills = re.split(r"[,;•\n]", skills)
    if not isinstance(skills, list):
        skills = []
    return {
        "source_job_id": source_id,
        "source_url": canonical,
        "title": title,
        "company_name_raw": text(organization.get("name")),
        "source_company_id": company_id,
        "source_company_profile_url": company_url,
        "description": description,
        "requirements": requirements,
        "education_raw": education or (qualifications if education_code(qualifications) else None),
        "location_raw": locations(posting) or section(soup, "Địa điểm làm việc"),
        "experience": field_value(soup, "Yêu cầu kinh nghiệm", "Kinh nghiệm làm việc", "Kinh nghiệm"),
        "level": field_value(soup, "Cấp bậc"),
        "employment": text(employment) or field_value(soup, "Hình thức làm việc"),
        "work_mode": "REMOTE" if posting.get("jobLocationType") == "TELECOMMUTE" else None,
        "salary_raw": salary_label or field_value(soup, "Mức lương"),
        "structured_salary": posting.get("baseSalary"),
        "posted": posted_date(soup, posting),
        "skills": [value for skill in skills if (value := text(skill))],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="Đường dẫn SQLite. Mặc định dùng config.DATABASE.")
    parser.add_argument("--job-url", help="Chỉ xử lý một tin Việc Làm 24h.")
    parser.add_argument("--html", type=Path, help="Đọc chi tiết tin từ HTML cục bộ, dùng cùng --job-url.")
    parser.add_argument("--company-html", type=Path, help="Trang công ty đã lưu, dùng cùng --html.")
    pagination = parser.add_mutually_exclusive_group()
    pagination.add_argument("--pages", type=int, default=3, help="Số trang từ trang 1. 0 để đọc tới trang cuối.")
    pagination.add_argument("--pageNo", dest="page_no", type=int, help="Chỉ lấy trang có số thứ tự này, bắt đầu từ 1.")
    parser.add_argument(
        "--limit", type=int,
        help="Số tin tối đa. 0 để xử lý toàn bộ trang đã chọn. Mặc định 0 với --pageNo, nếu không là 20.",
    )
    parser.add_argument("--delay", type=float, default=2, help="Số giây giữa các request. Mặc định 2.")
    args = parser.parse_args()
    if args.page_no is not None:
        if args.page_no < 1:
            parser.error("--pageNo phải lớn hơn hoặc bằng 1.")
        if args.job_url:
            parser.error("--pageNo dùng cho trang danh sách, hãy bỏ --job-url.")
    if args.limit is None:
        args.limit = 0 if args.page_no is not None else 20
    if args.limit < 0 or args.pages < 0 or not 0 <= args.delay < float("inf"):
        parser.error("--limit, --pages và --delay phải là số hữu hạn không âm.")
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

    saved = failed = 0
    seen = set()
    try:
        db_uri = args.db.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(db_uri, uri=True, timeout=30)) as db, requests.Session(
            impersonate="chrome", headers={"Accept-Language": "vi-VN,vi;q=0.9"},
        ) as session:
            source_id, roles, provinces = prepare_database(db, SOURCE_CODE)
            urls = [args.job_url] if args.job_url else discover_jobs(
                session, args.delay, args.pages, page_no=args.page_no
            )
            company_cache = {}
            for url in urls:
                url, source_job_id = job_identity(url)
                if source_job_id in seen:
                    continue
                seen.add(source_job_id)
                try:
                    html = args.html.read_bytes() if args.html else fetch(session, url, args.delay)
                    raw = parse_job_detail(html, url)
                except PageGone as exc:
                    failed += 1
                    print(f"Bỏ qua tin {source_job_id}: {exc}", file=sys.stderr)
                else:
                    profile = None
                    stop = None
                    company_id = raw["source_company_id"]
                    company_url = raw["source_company_profile_url"]
                    if company_url and (not args.html or args.company_html):
                        if company_id not in company_cache:
                            try:
                                company_html = (args.company_html.read_bytes() if args.company_html
                                                else fetch(session, company_url, args.delay))
                                company_cache[company_id] = parse_company(company_html)
                            except PageGone as exc:
                                print(f"Không đọc được hồ sơ công ty: {exc}", file=sys.stderr)
                                company_cache[company_id] = None
                            except FetchBlocked as exc:
                                stop = exc
                        profile = company_cache.get(company_id)
                    if profile:
                        raw["company_website_url_raw"] = profile["website"]
                        raw["company_address_raw"] = profile["address"]
                    elif raw["company_name_raw"] and company_id:
                        profile = {"name": raw["company_name_raw"], "website": None, "address": None}
                    job, province_ids, skills = normalize_job(raw, roles, provinces)
                    posting_id = save_job(
                        db, source_id, job, province_ids, skills, profile,
                        has_detail_location=bool(raw["location_raw"]),
                    )
                    saved += 1
                    print(f"Đã lưu Việc Làm 24h {source_job_id} vào job_postings.id={posting_id}")
                    if stop:
                        raise stop
                if args.limit and len(seen) >= args.limit:
                    break
    except (OSError, sqlite3.Error, ValueError, RequestException, FetchBlocked, PageGone) as exc:
        print(f"Dừng crawl sau khi lưu {saved} tin: {exc}", file=sys.stderr)
        return 1

    print(f"Đã lưu {saved} tin, bỏ qua {failed} tin.")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
