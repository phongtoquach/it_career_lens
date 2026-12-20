"""Thu thập tin IT từ ITviec, chuẩn hóa và lưu SQLite của IT Career Lens.

Chỉ tin có công bố khoảng lương được lưu vào job_postings; tin ẩn lương
(không có số) bị bỏ qua.
"""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from .normalize import folded, normalize_job, number
from .posting_skills import posting_skills
from .repository import is_database_locked, prepare_database, save_job

SOURCE_CODE = "ITVIEC"
BASE_URL = "https://itviec.com"
LIST_URL = BASE_URL + "/it-jobs"
HOSTS = {"itviec.com", "www.itviec.com"}
JOB_PATH = re.compile(r"^/it-jobs/(?P<slug>[a-z0-9][a-z0-9_-]*-[0-9]+)/?$")
COMPANY_PATH = re.compile(r"^/companies/(?P<slug>[a-z0-9][a-z0-9-]*)/?$")

SECTION_KEYS = {
    "job description": "description",
    "mo ta cong viec": "description",
    "your skills and experience": "requirements",
    "yeu cau ung vien": "requirements",
    "yeu cau cong viec": "requirements",
}

DURATION = r"\d{1,3}(?:[.,]\d{1,2})?"
EXPERIENCE = re.compile(
    rf"(?<![\w.,])(?P<low>{DURATION})\s*\+?"
    rf"(?:\s*(?:[-–—]|to|den)\s*(?P<high>{DURATION}))?"
    r"\s*(?P<unit>years?|yrs?|nam|months?|thang)\b"
)
EXP_PREFIX = re.compile(
    r"\b(?:at least|minimum(?: of)?|min\.?|more than|from|toi thieu|it nhat|tu|tren|hon)\s*$"
    r"|\b(?:experience|kinh nghiem)[^.\n;]{0,45}$"
)
EXP_SUFFIX = re.compile(
    r"^\s*(?:of\s+)?(?:in\b|as\b|required\b|working\b|kinh nghiem\b|(?:[\w/-]+[ \t]+){0,4}experienced?\b)"
)
EXP_EXCLUDE = re.compile(
    r"\b(?:less than|fewer than|under|up to|duoi|khong qua|toi da)\s*$"
    r"|\b(?:preferred|nice to have|optional|uu tien)[^.;\n]*$"
)
EXP_OPTIONAL = re.compile(
    r"^[^,.;\n\d]{0,60}\b(?:preferred|optional|a plus|nice to have|la loi the|duoc uu tien)\b"
)
NO_EXP = re.compile(
    r"no experience (?:is )?(?:required|necessary)|khong yeu cau kinh nghiem|"
    r"chua can kinh nghiem|fresh graduates?\b"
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
    # Nhiều tin khác nhau có cùng đuôi số. save_job khớp tin cũ theo URL
    # chuẩn và cập nhật mã sang slug ngay trong giao dịch lưu tin đó.
    return f"{BASE_URL}/it-jobs/{slug}", slug


def company_identity(link):
    if not isinstance(link, str) or not link.strip():
        return None
    parts = urlsplit(urljoin(BASE_URL, link))
    match = COMPANY_PATH.fullmatch(parts.path)
    if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in HOSTS or not match:
        return None
    slug = match["slug"]
    return f"{BASE_URL}/companies/{slug}", slug


def configure_cookie(session, env_path):
    """Ưu tiên biến môi trường. Chỉ đọc dòng ITVIEC_COOKIE trong .env."""
    raw = os.getenv("ITVIEC_COOKIE")
    if raw is None and env_path.is_file():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "ITVIEC_COOKIE":
                raw = value.strip()
                if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
                    raw = raw[1:-1]
                break
    if not raw:
        return
    for part in raw.split(";"):
        if not part.strip():
            continue
        name, sep, value = part.strip().partition("=")
        if not sep or not name or re.search(r"[\s:]", name) or re.search(r"[\r\n]", value):
            raise ValueError("ITVIEC_COOKIE phải có dạng name=value; name2=value2.")
        session.cookies.set(name, value, domain="itviec.com", secure=True)


def fetch(session, url, delay):
    time.sleep(delay)
    response = session.get(url, timeout=15)
    if response.status_code in {401, 403, 429} or response.headers.get("cf-mitigated") == "challenge":
        raise FetchBlocked(f"ITviec từ chối truy cập (HTTP {response.status_code}): {url}")
    if response.status_code in {404, 410}:
        raise PageGone(f"HTTP {response.status_code}: {url}")
    response.raise_for_status()
    if urlsplit(response.url).netloc.lower() not in HOSTS:
        raise ValueError(f"Trang chuyển hướng ra ngoài ITviec: {url}")
    return response.content


EXPERTISE_URL = BASE_URL + "/jobs-expertise-index"

# Giữ mã dùng chung khi ITviec viết khác tên hoặc gộp các tên tương đương.
EXPERTISE_ALIASES = {
    "IT_HELP_DESK": "IT_HELPDESK",
    "SRE": "SITE_RELIABILITY_ENGINEER",
    "FULL_STACK_DEVELOPER": "FULLSTACK_DEVELOPER",
    "MOBILE_APPLICATION_DEVELOPER": "MOBILE_DEVELOPER",
    "SOFTWARE_TECHNICAL_ARCHITECT": "SOFTWARE_ARCHITECT",
    "TECHNICAL_ARCHITECT": "SOFTWARE_ARCHITECT",
    "BI_ANALYST_BI_DEVELOPER": "BI_DEVELOPER",
    "AI_MACHINE_LEARNING_ENGINEER": "AI_ML_ENGINEER",
    "SITE_RELIABILITY_ENGINEER_SRE": "SITE_RELIABILITY_ENGINEER",
    "IT_ADMINISTRATOR": "SYSTEM_ADMINISTRATOR",
    "IT_SUPPORT": "IT_SUPPORT_SPECIALIST",
    "SECURITY_ENGINEER": "CYBERSECURITY_ENGINEER",
    "EMBEDDED_ENGINEER": "EMBEDDED_SOFTWARE_ENGINEER",
    "BRIDGE_SYSTEM_ENGINEER_BRSE": "BRIDGE_SYSTEM_ENGINEER",
    "BRSE": "BRIDGE_SYSTEM_ENGINEER",
    "PROJECT_MANAGER": "IT_PROJECT_MANAGER",
    "SCRUM_MASTER_AGILE_COACH": "SCRUM_MASTER",
    "UX_UI_DESIGNER": "UI_UX_DESIGNER",
    "MANAGER": "IT_MANAGER",
    "C_LEVEL_CTO_CIO_CISO_CDO": "IT_EXECUTIVE",
    "ENTERPRISE_APPLICATION_CONSULTANT_CRM_HCM_SCM_AND_OTHER_ENTERPRISE_SOLUTIONS":
        "ENTERPRISE_APPLICATION_CONSULTANT",
    "SOFTWARE_ENGINEER_IN_TEST_SDET": "SOFTWARE_ENGINEER_IN_TEST",
    "SECURITY_TESTER_PENETRATION_TESTER": "PENETRATION_TESTER",
    "PROGRAM_MANAGER_PMO": "PROGRAM_MANAGER",
    "PROCESS_QUALITY_ASSURANCE_PQA": "PROCESS_QUALITY_ASSURANCE",
}


def expertise_code(label):
    key = re.sub(r"[^A-Z0-9]+", "_", folded(label).upper()).strip("_")
    return EXPERTISE_ALIASES.get(key, key)


def parse_expertises(html):
    soup = BeautifulSoup(html, "html.parser")
    labels = {}
    for link in soup.select(".jobs-by-expertise li a[href]"):
        url = urlsplit(urljoin(BASE_URL, link["href"]))
        if url.netloc.lower() not in HOSTS or not re.fullmatch(r"/it-jobs/[a-z0-9-]+/?", url.path):
            continue
        name = get_text(link)
        code = expertise_code(name)
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", code) and not JOB_PATH.fullmatch(url.path):
            labels.setdefault(code, name)
    if not labels:
        raise ValueError("Không đọc được chuyên môn từ danh mục ITviec.")
    return labels


def sync_expertises(db, labels):
    """Đọc lại danh mục trong giao dịch để hai crawler không thêm trùng."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        roles = dict(db.execute("SELECT code, name FROM job_roles"))
        known = {expertise_code(name).replace("_", "") for name in roles.values()}
        known.update(code.replace("_", "") for code in roles)
        added = 0
        for code, name in labels.items():
            if code == "SYSTEMS_ENGINEER_ADMINISTRATOR":
                # Nhãn gộp tương ứng hai mã riêng trong danh mục chung.
                continue
            key = code.replace("_", "")
            if key in known:
                continue
            # Tên "Manager" đứng riêng sẽ khớp cả Product Manager, Project Manager...
            if code == "IT_MANAGER":
                name = "IT Manager"
            db.execute("INSERT INTO job_roles(code, name) VALUES (?, ?)", (code, name))
            roles[code] = name
            known.add(key)
            added += 1
    return roles, added


def itviec_role(raw, roles, inferred):
    """Ưu tiên chức danh rõ ràng, chỉ dùng nhãn chuyên môn khi không mâu thuẫn."""
    title = re.sub(r"[^a-z0-9]+", " ", folded(raw.get("title"))).strip()
    labels = raw.get("expertise_labels") or [raw.get("specialty")]
    codes = {expertise_code(label) for label in labels if label}
    matches = codes.intersection(roles)
    # Ưu tiên chức danh chính trước phần liệt kê công nghệ, vai trò phụ.
    primary = folded(raw.get("title")).split("(", 1)[0]
    primary = re.sub(r"[^a-z0-9]+", " ", primary).strip()
    if re.search(r"\bit (?:team lead|manager)\b", primary) and "IT_MANAGER" in matches:
        return "IT_MANAGER"
    for pattern, code in (
        (r"brse|bridge (?:system )?engineer|ky su cau noi", "BRIDGE_SYSTEM_ENGINEER"),
        (r"it communicator", "IT_COMMUNICATOR"),
        (r"technical architect", "SOFTWARE_ARCHITECT"),
        (r"project manager|product delivery manager|quan ly du an (?:it|cntt)", "IT_PROJECT_MANAGER"),
        (r"(?:low code|no code|outsystems) developer", "LOW_CODE_NO_CODE_DEVELOPER"),
        (r"embedded android", "EMBEDDED_SOFTWARE_ENGINEER"),
        (r"(?:android|ios) (?:native )?(?:developer|engineer)", "MOBILE_DEVELOPER"),
        (r"qa automation|qa test automation|automation tester", "AUTOMATION_TESTER"),
        (r"penetration tester|kiem thu an toan thong tin", "PENETRATION_TESTER"),
        (r"test lead|ai quality engineer", "QA_TESTER"),
        (r"site reliability", "SITE_RELIABILITY_ENGINEER"),
        (r"data engineering", "DATA_ENGINEER"),
        (r"ky su ai|ai software engineer|agentic (?:ai )?engineer|ai agents? engineer", "AI_ML_ENGINEER"),
        (r"project portfolio manager", "PROGRAM_MANAGER"),
        (r"head of ai|cyber ?security manager", "IT_MANAGER"),
        (r"technical support specialist", "TECHNICAL_CUSTOMER_SUPPORT"),
        (r"quan tri rui ro va tuan thu|governance risk (?:and )?compliance", "GRC_SPECIALIST"),
        (r"(?:cyber |mobile |iot )?security researcher|an toan thong tin", "CYBERSECURITY_ENGINEER"),
        (r"network data center", "NETWORK_ENGINEER"),
    ):
        if code in roles and re.search(rf"\b(?:{pattern})\b", primary or title):
            return code
    if not codes:
        return inferred
    if codes == {"SYSTEMS_ENGINEER_ADMINISTRATOR"}:
        return inferred if inferred in {"SYSTEMS_ENGINEER", "SYSTEM_ADMINISTRATOR"} else None
    # Nhiều nhãn có thể cùng xuất hiện, chỉ chọn khi tiêu đề xác nhận một nghề.
    title_key = f"_{primary.upper().replace(' ', '_')}_"
    confirmed = {code for code in matches if f"_{code}_" in title_key}
    if len(confirmed) == 1:
        return confirmed.pop()
    if inferred in matches:
        return inferred
    if len(codes) > 1:
        return None
    if not matches:
        return inferred
    candidate = next(iter(matches))
    if inferred is None or inferred == "SOFTWARE_DEVELOPER":
        return candidate
    if inferred == "QA_TESTER" and candidate in {
        "AUTOMATION_TESTER", "MANUAL_TESTER", "PERFORMANCE_LOAD_TESTER",
        "SOFTWARE_ENGINEER_IN_TEST", "GAME_TESTER", "PENETRATION_TESTER",
    }:
        return candidate
    # Không ép nhãn của trang vào một chức danh mâu thuẫn.
    return inferred if expertise_code(title) == inferred else None


class SalaryLoginRequired(Exception):
    """ITviec yêu cầu đăng nhập để xem lương."""


def check_salary_login(value):
    if isinstance(value, str) and re.search(r"\bsign\s+in\s+to\s+view\s+salary\b", value, re.I):
        raise SalaryLoginRequired(
            'ITviec yêu cầu đăng nhập ("Sign in to view salary"). '
            "Hãy đăng nhập lại ITviec, cập nhật ITVIEC_COOKIE trong file .env rồi chạy lại crawler."
        )


def parse_listing(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("div.job-card"):
        salary_raw = get_text(card.select_one(".salary")) or None
        check_salary_login(salary_raw)
        slug = (card.get("data-search--job-selection-job-slug-value") or "").strip()
        link = card.select_one("h3 a[href]")
        if link is None:
            continue
        try:
            job_url, job_id = job_identity(link["href"])
        except ValueError:
            if not JOB_PATH.fullmatch(f"/it-jobs/{slug}"):
                continue
            job_url, job_id = job_identity(f"/it-jobs/{slug}")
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
        jobs.append({
            "source_job_id": job_id,
            "source_url": job_url,
            "title": title,
            "company_name_raw": get_text(name_link) or None,
            "source_company_id": profile[1] if profile else None,
            "source_company_profile_url": profile[0] if profile else None,
            "specialty": get_text(position) or None,
            "location_raw": " ".join(location_node["title"].split()) if location_node else None,
            "work_mode": ", ".join(modes) or None,
            "skills": [get_text(a) for a in card.select("a[data-responsive-tag-list-target='tag']") if get_text(a)],
            "salary_raw": salary_raw,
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


def extract_experience(text):
    text = folded(text)
    if NO_EXP.search(text):
        return 0.0, None
    candidates = []
    for match in EXPERIENCE.finditer(text):
        before = text[max(0, match.start() - 80):match.start()]
        after = text[match.end():match.end() + 90]
        if EXP_EXCLUDE.search(before) or EXP_OPTIONAL.search(after):
            continue
        if re.match(r"\s*(?:old|tuoi|contract|probation|thu viec)\b", after):
            continue
        if not (EXP_PREFIX.search(before) or EXP_SUFFIX.search(after)):
            continue
        divisor = 12 if match["unit"] in {"month", "months", "thang"} else 1
        low = float(match["low"].replace(",", ".")) / divisor
        high = float(match["high"].replace(",", ".")) / divisor if match["high"] else None
        if low > 30 or (high is not None and not low <= high <= 30):
            continue
        # Hai ngạch tuyển dụng thay thế nhau khác với nhiều yêu cầu bắt buộc.
        if candidates and re.search(r"\b(?:or|hoac)\s+(?:tu |from |at least )?$", before):
            candidates[-1] = min(candidates[-1], (low, high), key=lambda item: item[0])
        else:
            candidates.append((low, high))
    if candidates:
        # 8 năm tổng cộng, trong đó 2 năm AI, vẫn yêu cầu ít nhất 8 năm.
        return max(candidates, key=lambda item: item[0])
    return None


def format_experience(low, high):
    if low == 0 and high is None:
        return "không yêu cầu kinh nghiệm"
    low_text = str(int(low)) if low.is_integer() else str(low)
    if high is None:
        return f"{low_text} năm"
    high_text = str(int(high)) if high.is_integer() else str(high)
    return f"{low_text}-{high_text} năm"


def experience_phrase(requirements, description, months_raw):
    found = extract_experience(requirements)
    if found is not None:
        return format_experience(*found)
    months = number(months_raw)
    if months is not None and 0 < months <= 360:
        return f"{months:g} tháng"
    found = extract_experience(description)
    if found is not None:
        return format_experience(*found)
    if months == 0 or (isinstance(months_raw, str) and "no requirement" in folded(months_raw)):
        return "không yêu cầu kinh nghiệm"
    return None


EMPTY = (None, None, None, None)
HIDDEN_ITVIEC = re.compile(
    r"\b(?:you\s*['’]\s*ll\s+love\s+it|let\s*['’]\s*s\s+discuss)\b", re.I
)
HIDDEN = re.compile(
    HIDDEN_ITVIEC.pattern + r"|" +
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
    """Giữ nhãn ẩn lương ITviec ngay cả khi trang chi tiết trả về số."""
    check_salary_login(listing)
    if HIDDEN_ITVIEC.search(listing or ""):
        return listing
    value = base.get("value") if isinstance(base, dict) else base
    if isinstance(value, dict):
        value = value.get("value")
    check_salary_login(value)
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
    label = get_text(soup.select_one(".job-show-header .salary") or soup.select_one(".salary"))
    check_salary_login(label)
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
    structured_salary = posting.get("baseSalary")
    salary_raw = salary_label(label, structured_salary, summary.get("salary_raw"))
    expertise_labels = label_values(soup, "job expertise")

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
        "expertise_labels": expertise_labels,
        "specialty": ", ".join(expertise_labels) or None,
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


def unique_summaries(args, session):
    """Tính giới hạn theo số tin khác nhau đã xét, kể cả tin bỏ qua."""
    seen = set()
    for summary in job_summaries(args, session):
        job_id = summary["source_job_id"]
        if job_id in seen:
            continue
        seen.add(job_id)
        yield summary
        if args.limit and len(seen) >= args.limit:
            break


def recent_jobs(db, source_id):
    # URL vẫn ổn định khi bản ghi cũ còn dùng mã số.
    return {
        url: (title, salary)
        for url, title, salary in db.execute("""
            SELECT source_url, title, salary_raw FROM job_postings
            WHERE source_id = ?
              AND last_seen_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-24 hours')
        """, (source_id,))
    }


def cached_companies(db, source_id):
    """Lịch làm việc và chính sách tăng ca nằm trên các tin ITviec đã lưu."""
    cache = {}
    for company_id, name, website, address, schedule, overtime in db.execute("""
        SELECT p.source_company_id, c.name, c.website_url, c.address,
               j.work_schedule_raw, j.overtime_raw
        FROM company_source_profiles AS p
        JOIN companies AS c ON c.id = p.company_id
        JOIN job_postings AS j ON j.company_id = p.company_id
            AND j.source_id = p.source_id AND j.source_company_id = p.source_company_id
        WHERE p.source_id = ? AND p.source_company_id IS NOT NULL
          AND trim(c.website_url) <> '' AND trim(c.address) <> ''
          AND trim(j.work_schedule_raw) <> '' AND trim(j.overtime_raw) <> ''
        ORDER BY j.last_seen_at DESC, j.id DESC
    """, (source_id,)):
        if company_id not in cache:
            cache[company_id] = {
                "name": name, "website": website, "website_raw": website,
                "address": address, "work_schedule_raw": schedule, "overtime_raw": overtime,
            }
    return cache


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
            raw["company_name_raw"] = raw.get("company_name_raw") or profile["name"]
            raw["company_website_url_raw"] = profile["website_raw"]
            raw["company_address_raw"] = profile["address"]
            raw["work_schedule_raw"] = profile.get("work_schedule_raw")
            raw["overtime_raw"] = profile.get("overtime_raw")
    return profile, stop, partial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="DB đã tạo schema và nạp seed. Mặc định dùng config.DATABASE.")
    parser.add_argument("--db-timeout", type=int, default=30,
                        help="Số giây tối đa chờ SQLite nhả khóa cho mỗi thao tác, mặc định 30.")
    parser.add_argument("--sync-roles-only", action="store_true", help="Chỉ đồng bộ danh mục nghề ITviec.")
    parser.add_argument("--pages", type=int, default=0, help="Số trang danh sách. Mặc định 0 để đi tới trang cuối.")
    parser.add_argument("--limit", type=int, default=0, help="Số tin tối đa. 0 để xử lý toàn bộ.")
    parser.add_argument("--delay", type=float, default=1, help="Giây chờ trước mỗi request (mặc định 1).")
    parser.add_argument("--skip-recent", action="store_true",
                        help="Bỏ qua tin đã lưu trong 24 giờ qua nếu tiêu đề và lương không đổi.")
    parser.add_argument("--job-url", help="Chỉ xử lý URL chi tiết của một tin ITviec.")
    parser.add_argument("--html", type=Path, help="Đọc chi tiết tin từ HTML cục bộ, dùng cùng --job-url.")
    parser.add_argument("--company-html", type=Path, help="Trang công ty đã lưu, dùng cùng --html.")
    args = parser.parse_args()
    if args.pages < 0 or args.limit < 0 or not 0 <= args.delay < float("inf"):
        parser.error("--pages, --limit và --delay phải là số hữu hạn không âm.")
    if args.db_timeout < 0 or args.db_timeout > 2_147_483:
        parser.error("--db-timeout phải từ 0 đến 2147483 giây.")
    if args.sync_roles_only and args.job_url:
        parser.error("--sync-roles-only không dùng cùng --job-url.")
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
    database_step = "đọc danh mục và nguồn ITVIEC"
    saved = no_salary = skipped = partial_count = failures = 0
    recent_count = 0
    try:
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True, timeout=args.db_timeout)) as db:
            source_id, roles, provinces = prepare_database(db, SOURCE_CODE)
            with requests.Session(
                impersonate="chrome",
                headers={"Accept-Language": "vi-VN,vi;q=0.9"},
            ) as session:
                if not args.html:
                    configure_cookie(session, Path(__file__).resolve().parents[1] / ".env")
                    database_step = "đồng bộ danh mục nghề ITviec"
                    try:
                        labels = parse_expertises(fetch(session, EXPERTISE_URL, args.delay))
                    except (RequestException, ValueError, PageGone) as exc:
                        print(f"Không đồng bộ được danh mục nghề ITviec: {exc}", file=sys.stderr)
                        if args.sync_roles_only:
                            return 1
                    else:
                        roles, added = sync_expertises(db, labels)
                        print(f"Đã đọc {len(labels)} chuyên môn ITviec, thêm {added} nghề mới.")
                        if args.sync_roles_only:
                            return 0
                database_step = "đọc hồ sơ công ty và tin ITviec đã lưu"
                # Khi chỉ định một URL, luôn cho phép làm mới cả hồ sơ công ty.
                company_cache = {} if args.job_url else cached_companies(db, source_id)
                recent = recent_jobs(db, source_id) if args.skip_recent and not args.job_url else {}
                for summary in unique_summaries(args, session):
                    job_id = summary["source_job_id"]
                    salary = summary.get("salary_raw")
                    if HIDDEN_ITVIEC.search(salary or ""):
                        no_salary += 1
                        print(f"Bỏ qua tin ẩn lương ITviec {job_id} ({salary})")
                        continue
                    if salary and recent.get(summary["source_url"]) == (summary.get("title"), salary):
                        recent_count += 1
                        continue
                    raw = load_detail(summary, session, args)
                    if raw is None:
                        skipped += 1
                    elif raw.get("title"):
                        low, high, currency, period = public_salary(raw.get("salary_raw"), raw.get("structured_salary"))
                        if low is None and high is None:
                            no_salary += 1
                            print(f"Bỏ qua tin ẩn lương ITviec {job_id} ({raw.get('salary_raw') or 'không rõ'})")
                        else:
                            profile, stop, partial = enrich_company(raw, session, args, company_cache)
                            partial_count += bool(partial)
                            raw["structured_salary"] = {
                                "currency": currency,
                                "value": {"minValue": low, "maxValue": high, "unitText": period},
                            }
                            job, province_ids, _ = normalize_job({**raw, "specialty": None}, roles, provinces)
                            skills = posting_skills(
                                raw.get("skills"), job["title"], job["description"], job["requirements"]
                            )
                            job["job_role_code"] = itviec_role(raw, roles, job["job_role_code"])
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
                                print(f"Đã lưu ITviec {job_id} vào job_postings.id={posting_id}")
                            if stop:
                                raise stop
                    else:
                        failures += 1
                        print(f"Tin {job_id} thiếu tiêu đề, không lưu được.", file=sys.stderr)
    except (SalaryLoginRequired, FetchBlocked, OSError, sqlite3.Error, RequestException, ValueError) as exc:
        failures += 1
        if is_database_locked(exc):
            print(f"Dừng crawl: SQLite đang bị khóa khi {database_step}. Tệp DB: {db_path}",
                  file=sys.stderr)
            print("Hoàn tất giao dịch đang mở trong DB Browser hoặc chờ tiến trình ghi khác "
                  "chạy xong rồi chạy lại crawler. Có thể tăng thời gian chờ bằng --db-timeout.",
                  file=sys.stderr)
        else:
            print(f"Dừng crawl: {exc}", file=sys.stderr)

    print(f"Đã lưu {saved} tin công khai lương vào DB, bỏ qua {no_salary} tin ẩn lương, "
          f"{recent_count} tin đã lưu gần đây, {skipped} tin lỗi/hết hạn, "
          f"{partial_count} tin thiếu hồ sơ công ty, {failures} lỗi.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
