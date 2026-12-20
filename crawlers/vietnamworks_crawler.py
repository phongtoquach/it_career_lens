"""Tin phát triển phần mềm, AI/ML, DevOps, SRE và kiểm thử tự động công khai lương.

Chạy từ thư mục dự án: python -m crawlers.vietnamworks_crawler [--dry-run]
Thêm --refresh-existing để chuẩn hóa lại các tin đã lưu, không thêm tin mới.
"""

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time

from bs4 import BeautifulSoup
from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from config import DATABASE
from .normalize import extract_technologies, folded, normalize_job, normalize_skills
from .repository import prepare_database, save_job


API = "https://ms.vietnamworks.com/job-search/v1.0/search"
# childrenIds = [-1] chọn tất cả chuyên ngành của nhóm CNTT/Viễn thông.
GROUP = [{"parentId": 5, "childrenIds": [-1]}]

EXCLUDED = re.compile(
    r"\b(?:sales?|pre ?sales?|kinh doanh|business develop(?:ment|ers?)|telesales|ban hang|"
    r"may in|printer|sua chua|sua may|bao tri may tinh|phan cung|hardware technician|"
    r"help ?desk|support|ho tro ky thuat|ky thuat vien|quan tri mang|"
    r"business analyst|product owner|project manager|"
    r"tuyen dung|recruiter|plc|cnc)\b"
)
TEST_ROLE = re.compile(r"\b(?:testers?|testing|test|qa|qc|kiem thu)\b")
AUTOMATED = re.compile(r"\b(?:automation|automated|tu dong(?: hoa)?)\b")
TEACHING = re.compile(r"\b(?:teaching|teacher|lecturer|giang vien|tro giang)\b")
RESEARCH = re.compile(
    r"\b(?:research(?:ers?)?|nghien cuu|r\s*&\s*d|applied scientist|ai scientist|ml scientist)\b"
)
AI_FIELD = re.compile(
    r"\b(?:ai|ml|genai|generative ai|artificial intelligence|machine learning|deep learning|"
    r"computer vision|natural language processing|nlp|llms?|large language models?|"
    r"tri tue nhan tao|hoc may|may hoc|hoc sau|thi giac may tinh|xu ly ngon ngu tu nhien)\b"
)
# Ưu tiên chuyên môn ghi trong chức danh trước khi phân tích mô tả chung.
ROLES = (
    (r"full ?stack", "FULLSTACK_DEVELOPER"),
    (r"back ?end|ruby on rails", "BACKEND_DEVELOPER"),
    (r"front ?end", "FRONTEND_DEVELOPER"),
    (r"mobile|android|ios|flutter|react native|di dong", "MOBILE_DEVELOPER"),
    (r"embedded|phan mem nhung|lap trinh nhung", "EMBEDDED_SOFTWARE_ENGINEER"),
    (r"firmware", "FIRMWARE_ENGINEER"),
    (r"game|unity|unreal", "GAME_DEVELOPER"),
    (r"abap|erp|odoo", "ERP_DEVELOPER"),
    (r"blockchain", "BLOCKCHAIN_DEVELOPER"),
    (r"ai|machine learning|ml", "AI_ML_ENGINEER"),
    (r"data engineers?|ky su du lieu", "DATA_ENGINEER"),
)
DEV = re.compile(
    r"\b(?:developers?|dev|programmers?|lap trinh|ky su phan mem|"
    r"phat trien (?:phan mem|ung dung|web|app|he thong thanh toan)|"
    r"software (?:design |development )?engineers?|software development|software engineering manager|"
    r"full ?stack|front ?end|back ?end|data engineers?|ky su du lieu|"
    r"(?:mobile|android|ios|embedded|firmware|ai|ml|machine learning|"
    r"java|python|golang|net|web|application|platform) engineers?)\b"
)


def developer_role(title, functions, skills=()):
    text = re.sub(r"[-_/\s]+", " ", folded(title))
    if EXCLUDED.search(text):
        return None
    if TEST_ROLE.search(text):
        if AUTOMATED.search(text) and not TEACHING.search(text):
            return "AUTOMATION_TESTER"
        return None
    # Cho phép kiêm trợ giảng khi chức danh có nghiên cứu và chuyên môn AI/ML rõ ràng.
    if RESEARCH.search(text) and not re.search(r"\b(?:(?:market|user|ux) research|nghien cuu thi truong)\b", text):
        if AI_FIELD.search(text) or any(AI_FIELD.search(folded(skill)) for skill in skills):
            return "AI_RESEARCHER"
    if TEACHING.search(text):
        return None
    if re.search(r"\b(?:solutions? architect|kien truc su giai phap)\b", text):
        return "SOLUTION_ARCHITECT"
    if re.search(r"\b(?:site reliability|sre)\b", text):
        return "SITE_RELIABILITY_ENGINEER"
    if re.search(r"\bdev ?ops\b", text):
        return "DEVOPS_ENGINEER"
    if re.search(r"\b(?:protocol (?:software )?engineer|ky su (?:phat trien )?giao thuc)\b", text):
        return "EMBEDDED_SOFTWARE_ENGINEER"
    software = any(f.get("name") == "Software Developer" for f in functions)
    if not DEV.search(text) and not (software and re.search(
        r"\b(?:staff engineer|ruby on rails|java|python|react|angular|php|golang|net)\b", text
    )):
        return None
    for pattern, role in ROLES:
        if re.search(rf"\b(?:{pattern})\b", text):
            return role
    return "SOFTWARE_DEVELOPER"


def public_salary(item):
    label = folded(item.get("prettySalary"))
    if (item.get("isSalaryVisible") is not True or not re.search(r"[1-9]", label)
            or re.search(r"thuong luong|thoa thuan|negotiable|dang nhap", label)):
        return None
    currency = item.get("salaryCurrency")
    low, high = (item.get(key) or 0 for key in ("salaryMin", "salaryMax"))
    if currency not in {"USD", "VND"} or not (low or high) or min(low, high) < 0:
        return None
    if high and low > high:
        return None
    period = re.search(r"/\s*(thang|nam|month|year)\b", label)
    unit = {1: "MONTH", 2: "YEAR"}.get(item.get("salaryPeriodId"))
    if period:
        unit = "YEAR" if period[1] in {"nam", "year"} else "MONTH"
    return {"currency": currency, "value": {
        "minValue": low or None, "maxValue": high or None, "unitText": unit,
    }}


def plain(html):
    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)


def candidate_role(item):
    group = item.get("jobFunction") or {}
    if group.get("parentId") != 5 or item.get("isOnline") is False or not public_salary(item):
        return None
    return developer_role(plain(item.get("jobTitle")), group.get("children") or [],
                          (s.get("skillName") for s in item.get("skills") or []))


# Đọc yêu cầu đầu tiên về thâm niên chính. Không lấy mốc kinh nghiệm
# phụ (ví dụ 6 năm backend, trong đó 1–2 năm lead) làm khoảng tổng.
EXPERIENCE = re.compile(
    r"(?<![\d.,])(\d{1,2})(?:\s*(?:[-–—]|den|to)\s*(\d{1,2}))?\+?\s*"
    r"(?:nam|years?|yrs?)\b"
)
GRADE_YEARS = re.compile(r"\b(\d+) nam\s*\((?:chuyen gia|chuyen vien[^)]*)\)")


def experience(requirements, fallback):
    text = " ".join(folded(requirements).split())
    grades = GRADE_YEARS.findall(text)
    if len(grades) > 1:
        return min(map(int, grades)), None
    for match in EXPERIENCE.finditer(text):
        before = text[max(0, match.start() - 45):match.start()]
        after = text[match.end():match.end() + 70]
        if re.search(r"(?:trong do|including|of which|uu tien)\b[^.;]*$", before):
            continue
        if not (re.search(r"(?:kinh nghiem|toi thieu|it nhat|minimum|at least|so nam kinh nghiem:)"
                          r"\s*(?:tu\s*)?$", before)
                or re.match(r" (?:kinh nghiem|tro len|kiem thu|testing|in software|java backend|"
                            r"of (?:professional |relevant )?(?:experience|full[ -]stack))", after)):
            continue
        low = int(match[1])
        high = int(match[2]) if match[2] else None
        if low > 45 or (high is not None and not low <= high <= 45):
            continue
        if re.match(r" (?:tro len|or more|and above)", after):
            high = None
        return low, high
    return fallback, None


def detailed_role(job):
    title = folded(job["title"])
    req = folded(job["requirements"])
    desc = folded(job["description"])
    role = job["job_role_code"]
    if re.search(r"\b(?:(?:pho|truong) phong phat trien phan mem|software engineering manager)\b", title):
        return "SOFTWARE_ENGINEERING_MANAGER"
    if "devops" in title and "automation" in title and re.search(
        r"vi dieu khien|microcontroller", desc
    ) and "tich hop phan mem" in desc:
        return "HARDWARE_SOFTWARE_INTEGRATION_ENGINEER"
    if "c++" in title and "automotive" in title and re.search(r"\bhmi\b|infotainment", desc):
        return "EMBEDDED_SOFTWARE_ENGINEER"
    # Giữ các chuyên môn rõ ràng trong tiêu đề trước khi xét các kỹ năng phụ.
    if role not in {"SOFTWARE_DEVELOPER", "MOBILE_DEVELOPER", "BACKEND_DEVELOPER", "FRONTEND_DEVELOPER"}:
        return role
    if re.search(r"\b(?:mobile|android|ios|front[ -]?end|back[ -]?end|ruby on rails)\b", title):
        return role
    if (re.search(r"backend\s*\+\s*frontend|full[ -]?stack (?:role|software engineering|developer)", desc + " " + req)
            or ("backend:" in req and "frontend:" in req)):
        return "FULLSTACK_DEVELOPER"
    if re.search(r"kinh nghiem phat trien backend java|strong java and backend systems experience", req):
        return "BACKEND_DEVELOPER"
    return role


def classified_level(job, source_management=False):
    """Trả cả căn cứ phân loại để kiểm tra bằng --dry-run, không đổi schema chung."""
    title = folded(job["title"])
    req = folded(job["requirements"])
    years = job["experience_min_years"]
    if (len(GRADE_YEARS.findall(req)) > 1
            or re.search(r"\b(?:middle|mid|junior|lead|engineer)\s*[/–-]\s*(?:senior|middle|leader)\b", title)):
        return None, "nhiều cấp"
    if re.search(r"\bstaff engineer\b", title):
        return "STAFF", "chức danh Staff Engineer"
    if re.search(r"\b(?:pho|truong) phong phat trien phan mem\b", title):
        return "MANAGER", "chức danh"
    if re.search(r"\b(?:sr|cap cao|cao cap|principal)\b", title):
        return "SENIOR", "chức danh"
    if re.search(r"\bjr\b", title):
        return "JUNIOR", "chức danh"
    if re.search(r"\bmid\b", title):
        return "MIDDLE", "chức danh"
    if re.search(r"\b(?:junior|middle|senior|lead|leader|manager|intern|internship|fresher|truong nhom|thuc tap)\b", title):
        return job["job_level"], "chức danh"
    if (job["job_role_code"] in {"AI_RESEARCHER", "SOLUTION_ARCHITECT"}
            or ("quan ly du an" in req and "technical leader" in req)
            or (source_management is None and job["job_level"] is None)
            or (source_management and years and years <= 2)):
        return None, "thiếu căn cứ hoặc nguồn mâu thuẫn"
    if years and years > 0:
        return ("SENIOR" if years >= 5 else "MIDDLE" if years >= 3 else "JUNIOR"), "suy từ kinh nghiệm"
    return job["job_level"], "nguồn"


# Dùng lại slug của danh mục chung. Không sửa tên kỹ năng đã được các nguồn khác dùng.
EXTRA_SKILLS = """
MCU|RTOS|UART|SPI|I2C|Jira|Oracle|HTML|CSS|HSMS|TCP/IP|Jenkins|Grafana|Prometheus|
RabbitMQ|Keycloak|TCP|UDP|Power BI|Azure DevOps|UML|Redmine|Razor Pages|Gerrit|Qt|QML|
SAP S/4HANA|BAPI|BAdI|ETL|ELT|S3|Lambda|Redshift|BigQuery|Snowflake|RAG|ALM|SRE|
LLM|VLM|LoRA|OCR|Milvus|Neo4j|LangChain|JPA|OAuth2|OIDC|Data Pipeline|IoT|Microsoft Fabric|
Delta Lake|Iceberg|Hudi|Android|iOS|SQS|MCP|Linux|JSP|VB.NET|Reinforcement Learning|
Claude Code|Postman|Appium|TestNG|JUnit|JMeter|Terraform|ArgoCD|UiPath|Power Automate|
CheckMK|Zabbix|5G|3GPP|ELK Stack|OpenAI|Katalon|GitHub Copilot|NLP|CI/CD
""".replace("\n", "").split("|")
SKILL_NAMES = {label.lower(): label for label in EXTRA_SKILLS}
SKILL_NAMES.update({
    "kafka": "Kafka", "airflow": "Apache Airflow", "google cloud platform": "GCP",
    "gcp": "GCP", "ci/cd": "CI/CD", "cicd": "CI/CD", "go": "Golang",
    "vi điều khiển": "Microcontroller", "microcontroller": "Microcontroller",
    "language processing": "NLP", "llms": "LLM", "razor page": "Razor Pages",
})
SKILL_PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(SKILL_NAMES, key=len, reverse=True))) + r")(?!\w)",
    re.I,
)
ALIASES = {
    "reactnative": "React Native", "reatjs": "React", "typescripts": "TypeScript",
    "sqlserver": "SQL Server", "sveltejs": "Svelte", "apache-kafka": "Kafka",
    "ci-cd-methodologies": "CI/CD",
}


def refine_skills(job, skills):
    text = " ".join(job[key] or "" for key in ("title", "description", "requirements"))
    for old, label in ALIASES.items():
        if old in skills:
            skills.pop(old)
            skills.update(normalize_skills([label]))
    # Không bỏ dấu trước khi kiểm tra Lua. C# và C++ không tự chứng minh kỹ năng C.
    if not re.search(r"\blua\b", text, re.I):
        skills.pop("lua", None)
    if not re.search(r"(?<![\w+])C(?![\w+#])", text):
        skills.pop("c-language", None)
    labels = set()
    for match in SKILL_PATTERN.finditer(text):
        token = match[0]
        if token.lower() == "go" and token != "Go":
            continue
        if token.lower() == "iot" and re.search(
            r"(?:chuyen nganh|khoa hoc du lieu)[^.]{0,120}$", folded(text[max(0, match.start()-120):match.start()])
        ):
            continue
        labels.add(SKILL_NAMES[token.lower()])
    skills.update(normalize_skills(sorted(labels)))


def refine_job(job, skills, source_management=False):
    job["job_role_code"] = detailed_role(job)
    job["experience_min_years"], job["experience_max_years"] = experience(
        job["requirements"], job["experience_min_years"]
    )
    job["job_level"], basis = classified_level(job, source_management)
    refine_skills(job, skills)
    # Dataset huấn luyện dùng lương tháng và tự quy đổi USD. Giữ nguyên salary_raw.
    if job["salary_period"] == "YEAR":
        for field in ("salary_min", "salary_max"):
            if job[field] is not None:
                job[field] = round(job[field] / 12, 0 if job["salary_currency"] == "VND" else 2)
        job["salary_period"] = "MONTH"
    return basis


def parse_job(item, roles, provinces):
    title = plain(item.get("jobTitle"))
    role = candidate_role(item)
    if not role:
        return None
    locations = [loc.get("cityNameVI") or loc.get("cityName") or loc.get("address")
                 for loc in item.get("workingLocations") or []]
    years = item.get("yearsOfExperience")
    company_id = item.get("companyId") if not item.get("isAnonymous") else None
    raw = {
        "title": title, "source_job_id": str(item["jobId"]), "source_url": item["jobUrl"],
        "company_name_raw": item.get("companyName"),
        "source_company_id": str(company_id) if company_id else None,
        "location_raw": ", ".join(dict.fromkeys(filter(None, locations))),
        "description": plain(item.get("jobDescription")),
        "requirements": plain(item.get("jobRequirement")),
        "skills": [s.get("skillName") for s in item.get("skills") or []],
        "salary_raw": item["prettySalary"], "structured_salary": public_salary(item),
        "posted": item.get("approvedOn"), "level": item.get("jobLevelVI"),
        "experience": f"{years} năm" if years is not None and years >= 0 else None,
        "work_mode": title,
    }
    job, province_ids, skills = normalize_job(raw, roles, provinces)
    if role == "SOFTWARE_DEVELOPER" and job["job_role_code"] in dict(ROLES).values():
        role = job["job_role_code"]
    job["job_role_code"] = role
    for field in ("description", "requirements"):
        skills.update(extract_technologies(raw[field]))
    refine_job(job, skills, folded(raw["level"]) == "truong phong")
    return job, province_ids, skills


def fetch(session, url, payload=None):
    for attempt in range(3):
        try:
            response = (session.post(url, json=payload, timeout=30) if payload is not None
                        else session.get(url, timeout=30))
        except RequestException:
            if attempt == 2:
                raise
        else:
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                response.raise_for_status()
                return response
        time.sleep(2 ** (attempt + 1))


def complete_item(item, html):
    """Bản tìm kiếm bị rút gọn. Đọc dữ liệu React của đúng tin trên trang chi tiết."""
    prefix = "self.__next_f.push("
    scripts = BeautifulSoup(html, "html.parser").find_all("script")
    stream = "".join(json.loads(tag.string[len(prefix):-1])[1] for tag in scripts
                     if (tag.string or "").startswith(prefix + "[1,"))
    if re.search(r"NEXT_REDIRECT;[^;]+;(?:https://www\.vietnamworks\.com)?/410;", stream):
        return None
    for match in re.finditer(r'\{"jobId":', stream):
        detail, _ = json.JSONDecoder().raw_decode(stream, match.start())
        if detail.get("jobId") != item["jobId"] or "jobDescription" not in detail:
            continue
        if not public_salary(detail) or detail.get("isOnline") is False:
            return None
        result = item.copy()
        for key in ("salaryMin", "salaryMax", "salaryCurrency", "prettySalary", "salaryPeriodId"):
            result[key] = detail.get(key)
        for key in ("jobDescription", "jobRequirement"):
            value = detail.get(key) or ""
            if re.fullmatch(r"\$[0-9a-f]+", value):
                # React Flight mã hóa chiều dài khối văn bản theo số byte UTF-8, hệ 16.
                # Khối liền trước có thể kết thúc bằng chữ số, không có dấu phân cách.
                block = re.search(rf"{value[1:]}:T([0-9a-f]+),", stream)
                if not block:
                    raise ValueError(f"Thiếu nội dung {key}")
                size = int(block[1], 16)
                value = stream[block.end():].encode("utf-8")[:size].decode("utf-8")
            result[key] = value
        return result
    raise ValueError("Không tìm thấy dữ liệu chi tiết")


def listings(session, delay, pages):
    page = 0
    while True:
        if page:
            time.sleep(delay)
        result = fetch(session, API, {
            "query": "", "page": page, "hitsPerPage": 50,
            "filter": [{"field": "jobFunction", "value": json.dumps(GROUP)}],
        }).json()
        meta, rows = result.get("meta") or {}, result.get("data")
        if meta.get("code") != 200 or meta.get("page") != page or not rows:
            raise ValueError(f"Trang {page + 1} trống hoặc phản hồi sai định dạng: {meta}")
        print(f"Trang {page + 1}/{meta['nbPages']} ({meta['nbHits']} tin CNTT)", flush=True)
        yield from rows
        page += 1
        if page >= meta["nbPages"] or (pages and page >= pages):
            return


def sync_classification(db, source, posting_id, job, skills):
    """Chỉ thay các trường đã phân tích và liên kết kỹ năng của đúng tin VietnamWorks."""
    updated = db.execute("""
        UPDATE job_postings SET job_role_code=:job_role_code, job_level=:job_level,
            experience_min_years=:experience_min_years, experience_max_years=:experience_max_years,
            salary_min=:salary_min, salary_max=:salary_max, salary_currency=:salary_currency,
            salary_period=:salary_period
        WHERE id=:posting_id AND source_id=:source AND source_job_id=:source_job_id
          AND source_id=(SELECT id FROM job_sources WHERE code='VIETNAMWORKS')
    """, {**job, "posting_id": posting_id, "source": source})
    if updated.rowcount != 1:
        raise ValueError(f"Sai nguồn hoặc mã tin {posting_id}")
    current = dict(db.execute("""
        SELECT s.slug,s.id FROM skills s JOIN job_posting_skills p ON p.skill_id=s.id
        WHERE p.job_posting_id=?
    """, (posting_id,)))
    # Không xóa các nhãn khác đã được bổ sung thủ công.
    for slug in (current.keys() & (ALIASES.keys() | {"lua", "c-language"})) - skills.keys():
        db.execute("DELETE FROM job_posting_skills WHERE job_posting_id=? AND skill_id=?",
                   (posting_id, current[slug]))
    for slug in sorted(skills.keys() - current.keys()):
        db.execute("INSERT INTO skills(name,slug) VALUES (?,?) ON CONFLICT(slug) DO NOTHING",
                   (skills[slug], slug))
        db.execute("""INSERT INTO job_posting_skills(job_posting_id,skill_id)
                      SELECT ?,id FROM skills WHERE slug=?""", (posting_id, slug))


def refresh_existing(db, source, items, dry_run=False):
    """Phân tích lại nội dung đã lưu. Chỉ dùng API để đối chiếu dữ liệu biểu mẫu."""
    source_rows = {str(i["jobId"]): i for i in items}
    with db:
        if not dry_run:
            db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT * FROM job_postings WHERE source_id=? ORDER BY id", (source,))
        rows.row_factory = sqlite3.Row
        count = 0
        for row in rows.fetchall():
            job = dict(row)
            item = source_rows.get(job["source_job_id"])
            if item and (item.get("isSalaryVisible") is False or item.get("isOnline") is False):
                continue
            skills = dict(db.execute("""
                SELECT s.slug,s.name FROM skills s JOIN job_posting_skills p ON s.id=p.skill_id
                WHERE p.job_posting_id=?
            """, (job["id"],)))
            management = folded(item.get("jobLevelVI")) == "truong phong" if item else None
            basis = refine_job(job, skills, management)
            if dry_run:
                print(job["source_job_id"], job["job_role_code"], job["job_level"], basis,
                      job["experience_min_years"], job["experience_max_years"], sep=" | ")
            else:
                sync_classification(db, source, job["id"], job, skills)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATABASE)
    parser.add_argument("--delay", type=float, default=1)
    parser.add_argument("--pages", type=int, default=0, help="0 = tất cả trang")
    parser.add_argument("--limit", type=int, default=0, help="0 = tất cả tin đạt điều kiện")
    parser.add_argument("--dry-run", action="store_true", help="Xem kết quả, không ghi DB")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--only-new", action="store_true", help="Bỏ qua tin đã có theo mã hoặc URL")
    mode_group.add_argument("--refresh-existing", action="store_true", help="Chuẩn hóa lại tin VietnamWorks đã lưu")
    args = parser.parse_args()
    if args.refresh_existing and (args.pages or args.limit):
        parser.error("--refresh-existing không dùng cùng --pages hoặc --limit.")
    if min(args.pages, args.limit, args.delay) < 0 or not math.isfinite(args.delay):
        parser.error("Giới hạn và thời gian chờ phải hữu hạn, không âm.")
    mode = "ro" if args.dry_run else "rw"
    seen = set()
    count = failed = 0
    try:
        with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=" + mode,
                                     uri=True, timeout=30)) as db, requests.Session(
            impersonate="chrome", headers={"Origin": "https://www.vietnamworks.com",
                                           "Referer": "https://www.vietnamworks.com/"},
        ) as session:
            source, roles, provinces = prepare_database(db, "VIETNAMWORKS")
            if args.refresh_existing:
                count = refresh_existing(db, source, listings(session, args.delay, 0), args.dry_run)
                print(f"{'Đã kiểm tra' if args.dry_run else 'Đã cập nhật'} {count} tin VietnamWorks.")
                return 0
            for item in listings(session, args.delay, args.pages):
                if item["jobId"] in seen:
                    continue
                seen.add(item["jobId"])
                if not candidate_role(item):
                    continue
                if args.only_new and db.execute(
                    "SELECT 1 FROM job_postings WHERE source_id=? AND (source_job_id=? OR source_url=?)",
                    (source, str(item["jobId"]), item["jobUrl"]),
                ).fetchone():
                    continue
                time.sleep(args.delay)
                try:
                    item = complete_item(item, fetch(session, item["jobUrl"]).text)
                except (ValueError, RequestException) as exc:
                    if getattr(getattr(exc, "response", None), "status_code", None) in (404, 410):
                        continue
                    print(f"Bỏ qua {item['jobId']}: {exc}", file=sys.stderr)
                    failed += 1
                    continue
                parsed = parse_job(item, roles, provinces) if item else None
                if parsed is None:
                    continue
                job, ids, skills = parsed
                if args.dry_run:
                    print(job["title"], job["salary_raw"], job["job_role_code"],
                          job["job_level"], ", ".join(skills.values()), sep=" | ")
                else:
                    profile = None
                    if job["source_company_id"] and job["company_name_raw"]:
                        profile = {"name": job["company_name_raw"], "address": None, "website": None}
                    posting_id = save_job(db, source, job, ids, skills, profile, has_detail_location=bool(ids))
                    with db:
                        sync_classification(db, source, posting_id, job, skills)
                count += 1
                if args.limit and count >= args.limit:
                    break
    except (OSError, sqlite3.Error, RequestException, ValueError, KeyError, TypeError) as exc:
        print(f"Dừng sau {count} tin đạt điều kiện: {exc}", file=sys.stderr)
        return 1
    action = "Đạt điều kiện" if args.dry_run else "Đã lưu"
    print(f"{action}: {count}/{len(seen)} tin đã duyệt.")
    return 1 if failed else 0


if __name__ == "__main__":
    # Windows có thể dùng cp1252 khi chuyển hướng kết quả sang file hoặc pipe.
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure") and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
