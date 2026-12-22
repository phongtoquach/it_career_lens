from datetime import date
from urllib.parse import urlsplit

from flask import render_template, request, url_for

from ...services.job_posting_services import (
    EXP_MODES,
    PAGE_SIZE,
    SALARY_BANDS,
    SORT_OPTIONS,
    get_job_filter_options,
    get_job_posting,
    list_job_postings,
)


def positive_id(value):
    if value and value.isascii() and value.isdecimal() and len(value) <= 19:
        number = int(value)
        if 0 < number <= 2**63 - 1:
            return number
    return None


def read_filters(args):
    filters = {}
    for name in ("source", "province"):
        value = positive_id(args.get(name))
        if value is not None:
            filters[name] = value
    for name in ("role", "education"):
        value = args.get(name, "").strip()
        if value and value != "all":
            filters[name] = value

    skills = [positive_id(value) for value in args.getlist("skill")]
    skills = list(dict.fromkeys(value for value in skills if value is not None))
    if skills:
        filters["skill"] = skills
        if args.get("skill_mode") == "all":
            filters["skill_mode"] = "all"

    mode = args.get("exp_mode")
    if mode == "no_experience":
        filters["exp_mode"] = mode
    elif mode == "years":
        try:
            years = float(args.get("exp_years", ""))
        except ValueError:
            years = -1
        if 0 <= years <= 40:
            filters.update(exp_mode=mode, exp_years=years)

    band = args.get("salary_band", "all")
    if band != "all" and band in SALARY_BANDS:
        filters["salary_band"] = band
    if args.get("salary_eligible") == "1" and band != "negotiable":
        filters["salary_eligible"] = 1

    if args.get("period") in ("30", "90"):
        filters["period"] = int(args["period"])
    if args.get("sort") == "salary_asc":
        filters["sort"] = "salary_asc"
    return filters


def safe_source_url(value):
    if not value or any(char.isspace() or ord(char) < 32 or char == "\\" for char in value):
        return None
    try:
        url = urlsplit(value)
        if url.scheme in ("http", "https") and url.hostname and url.username is None and url.password is None:
            return value
    except ValueError:
        pass
    return None


def display_number(number):
    return f"{number:,.2f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,"))


def display_salary(job):
    if job["salary_raw"] and job["salary_raw"].strip():
        return job["salary_raw"].strip()
    low, high = job["salary_min"], job["salary_max"]
    low = low if low and low > 0 else None
    high = high if high and high > 0 else None
    if low is None and high is None:
        return "Chưa công bố"
    if low == high:
        amount = display_number(low)
    elif low is None:
        amount = f"Đến {display_number(high)}"
    elif high is None:
        amount = f"Từ {display_number(low)}"
    else:
        amount = f"{display_number(low)} – {display_number(high)}"
    periods = {"HOUR": "/giờ", "DAY": "/ngày", "MONTH": "/tháng", "YEAR": "/năm"}
    currency = job["salary_currency"] or ""
    return f"{amount} {currency}{periods.get(job['salary_period'], '')}".strip()


def display_experience(job):
    low, high = job["experience_min_years"], job["experience_max_years"]
    if low is None and high is None:
        return "Chưa ghi rõ"
    if low == 0 and high in (0, None):
        return "Không yêu cầu kinh nghiệm"
    if low == high:
        return f"{display_number(low)} năm"
    if low is None:
        return f"Đến {display_number(high)} năm"
    if high is None:
        return f"Từ {display_number(low)} năm"
    return f"{display_number(low)} – {display_number(high)} năm"


def prepare_posting(job):
    job["source_link"] = safe_source_url(job["source_url"])
    job["company"] = (job["company_name_raw"] or "").strip() or "Chưa rõ công ty"
    job["location"] = ", ".join(job["provinces"]) or (job["location_raw"] or "").strip() or "Chưa ghi rõ"
    job["salary"] = display_salary(job)
    job["experience"] = display_experience(job)
    try:
        job["posted_date"] = date.fromisoformat(job["published_at"]).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        job["posted_date"] = "Chưa rõ ngày đăng"
    return job


def filter_tags(filters, options):
    tags = []
    for field, title in (("source", "Nguồn"), ("province", "Tỉnh/thành"), ("role", "Vị trí"), ("education", "Học vấn")):
        if field in filters:
            label = options[field].get(filters[field], filters[field])
            tags.append((f"{title}: {label}", (field,)))
    if filters.get("skill"):
        names = [str(options["skill"].get(value, value)) for value in filters["skill"]]
        prefix = "Tất cả kỹ năng" if filters.get("skill_mode") == "all" else "Kỹ năng"
        tags.append((f"{prefix}: {', '.join(names)}", ("skill", "skill_mode")))
    if filters.get("exp_mode") == "no_experience":
        tags.append(("Không yêu cầu kinh nghiệm", ("exp_mode",)))
    if filters.get("exp_mode") == "years":
        tags.append((f"Kinh nghiệm: {display_number(filters['exp_years'])} năm", ("exp_mode", "exp_years")))
    if "salary_band" in filters:
        tags.append((f"Lương: {SALARY_BANDS[filters['salary_band']]}", ("salary_band",)))
    if "salary_eligible" in filters:
        tags.append(("Chỉ tin được dùng để tính lương", ("salary_eligible",)))
    if "period" in filters:
        tags.append((f"{filters['period']} ngày gần nhất", ("period",)))
    return [
        (label, url_for("pages.jobsListPage", **{key: value for key, value in filters.items() if key not in fields}))
        for label, fields in tags
    ]


def jobsListPage():
    filters = read_filters(request.args)
    options = get_job_filter_options()
    page = positive_id(request.args.get("page")) or 1
    jobs, total, page, total_pages = list_job_postings(filters, page)
    return_args = {**filters, "page": page} if page > 1 else filters
    for job in jobs:
        prepare_posting(job)
        job["detail_link"] = url_for("pages.jobDetailPage", id=job["id"], **return_args)
        picked = filters.get("skill", [])
        job["skills"].sort(key=lambda skill: skill["id"] not in picked)

    pages = sorted({1, total_pages, *range(max(1, page - 2), min(total_pages, page + 2) + 1)})
    return render_template(
        "jobs/list.html",
        jobs=jobs,
        options=options,
        filters=filters,
        tags=filter_tags(filters, options),
        salary_bands=SALARY_BANDS,
        exp_modes=EXP_MODES,
        sort_options=SORT_OPTIONS,
        total=total,
        page=page,
        pages=pages,
        total_pages=total_pages,
        first=(page - 1) * PAGE_SIZE + 1 if total else 0,
        last=(page - 1) * PAGE_SIZE + len(jobs),
    )


def jobDetailPage():
    filters = read_filters(request.args)
    page = positive_id(request.args.get("page"))
    if page and page > 1:
        filters["page"] = page
    back_url = url_for("pages.jobsListPage", **filters)
    job_id = positive_id(request.args.get("id"))
    job = get_job_posting(job_id) if job_id is not None else None
    if job is None:
        return render_template("jobs/detail.html", job=None, back_url=back_url), 404
    return render_template("jobs/detail.html", job=prepare_posting(job), back_url=back_url)
