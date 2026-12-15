"""Lưu tin đã chuẩn hóa và các bảng liên quan trong SQLite."""

from contextlib import closing
import sqlite3


def is_database_locked(error):
    error_code = getattr(error, "sqlite_errorcode", None)
    if isinstance(error_code, int):
        return error_code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
    message = str(error).lower()
    return isinstance(error, sqlite3.OperationalError) and (
        "database is locked" in message or "database table is locked" in message
        or "database schema is locked" in message
    )


def prepare_database(connection, source_code):
    """Tra ID nguồn đã được khai báo và đọc các danh mục dùng chung."""
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.execute("""
            SELECT job_role_code, company_name_raw, company_website_url_raw,
                   company_address_raw, work_schedule_raw, overtime_raw
            FROM job_postings LIMIT 0
        """)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(job_postings)")}
        if not {"education_raw", "education_level_code"} <= columns:
            raise ValueError("Bảng job_postings thiếu cột học vấn. Hãy chạy add_job_posting_education.sql.")
        roles = dict(connection.execute("SELECT code, name FROM job_roles"))
        provinces = connection.execute("SELECT id, name, short_name FROM provinces").fetchall()
        for table in ("skills", "job_posting_skills", "job_posting_provinces",
                      "companies", "company_source_profiles"):
            connection.execute(f"SELECT 1 FROM {table} LIMIT 0")
        source = connection.execute(
            "SELECT id FROM job_sources WHERE code = ?", (source_code,)
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if is_database_locked(exc):
            raise
        raise ValueError("DB cần được tạo hoặc nâng cấp theo it_career_lens_schema.sql mới nhất.") from exc
    if not roles or not provinces:
        raise ValueError("Hãy chạy seed_job_roles.sql và seed_provinces.sql trước khi crawl.")

    if source is None:
        raise ValueError(f"Chưa có nguồn mã {source_code} trong job_sources. Hãy kiểm tra DB và dữ liệu seed.")
    return source[0], roles, provinces


def save_company(connection, source_id, job, profile):
    source_company_id = job["source_company_id"]
    profile_url = job["source_company_profile_url"]
    if not (source_company_id or profile_url):
        return None

    mappings = connection.execute("""
        SELECT id, company_id, source_company_id FROM company_source_profiles
        WHERE source_id = ? AND (source_company_id = ? OR source_profile_url = ?)
    """, (source_id, source_company_id, profile_url)).fetchall()
    if len(mappings) > 1 or (
        mappings and source_company_id and mappings[0][2] not in (None, source_company_id)
    ):
        raise ValueError("Mã và URL hồ sơ nguồn đang trỏ đến các ánh xạ công ty khác nhau.")

    if mappings:
        mapping_id, company_id, _ = mappings[0]
        connection.execute("""
            UPDATE company_source_profiles
            SET source_company_id = COALESCE(?, source_company_id),
                source_profile_url = COALESCE(?, source_profile_url)
            WHERE id = ?
        """, (source_company_id, profile_url, mapping_id))
        if profile:
            connection.execute("""
                UPDATE companies
                SET website_url = COALESCE(website_url, ?), address = COALESCE(address, ?)
                WHERE id = ?
            """, (profile["website"], profile["address"], company_id))
        return company_id

    if not profile:
        return None

    with closing(connection.execute(
        "INSERT INTO companies (name, website_url, address) VALUES (?, ?, ?)",
        (profile["name"], profile["website"], profile["address"]),
    )) as cursor:
        company_id = cursor.lastrowid
    connection.execute("""
        INSERT INTO company_source_profiles (
            company_id, source_id, source_company_id, source_profile_url
        ) VALUES (?, ?, ?, ?)
    """, (company_id, source_id, source_company_id, profile_url))
    return company_id


def save_job(connection, source_id, job, province_ids, skills, profile,
             has_detail_location=False):
    # Giữ giao dịch ngắn. Crawler tải các trang xong rồi mới gọi hàm này.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute("""
            SELECT id, salary_raw, description FROM job_postings
            WHERE source_id = ? AND (source_job_id = ? OR source_url = ?)
        """, (source_id, job["source_job_id"], job["source_url"])).fetchall()
        if len(existing) > 1:
            raise ValueError("Mã tin và URL đang trỏ đến hai bản ghi khác nhau trong DB.")

        company_id = save_company(connection, source_id, job, profile)
        job = {**job, "company_id": company_id, "source_id": source_id}
        if existing:
            posting_id, old_salary_raw, old_description = existing[0]
            changed = {key: value for key, value in job.items() if value is not None and key != "source_id"}
            # Lương gốc đổi thì cập nhật trọn cụm. Nếu lương gốc giữ nguyên,
            # dữ liệu chỉ đọc được từ danh sách có thể thiếu đơn vị đã lấy trước đó.
            if job["salary_raw"] and job["salary_raw"] != old_salary_raw:
                changed.update({key: job[key] for key in (
                    "salary_min", "salary_max", "salary_currency", "salary_period",
                )})
            if job.get("education_raw") is not None:
                changed["education_level_code"] = job.get("education_level_code")
            if old_description and not has_detail_location:
                changed.pop("location_raw", None)
            if changed.get("experience_min_years") is not None or changed.get("experience_max_years") is not None:
                changed.update({key: job[key] for key in ("experience_min_years", "experience_max_years")})
            assignments = [
                "job_role_code = COALESCE(job_role_code, ?)" if key == "job_role_code" else f"{key} = ?"
                for key in changed
            ]
            connection.execute(f"""
                UPDATE job_postings SET {', '.join(assignments)},
                    last_seen_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ?
            """, (*changed.values(), posting_id))
        else:
            columns = ", ".join(job)
            placeholders = ", ".join("?" for _ in job)
            with closing(connection.execute(
                f"INSERT INTO job_postings ({columns}) VALUES ({placeholders})",
                tuple(job.values()),
            )) as cursor:
                posting_id = cursor.lastrowid

        if province_ids:
            if has_detail_location:
                connection.execute("DELETE FROM job_posting_provinces WHERE job_posting_id = ?", (posting_id,))
            connection.executemany("""
                INSERT INTO job_posting_provinces (job_posting_id, province_id) VALUES (?, ?)
                ON CONFLICT (job_posting_id, province_id) DO NOTHING
            """, ((posting_id, province_id) for province_id in province_ids))

        for slug, name in skills.items():
            connection.execute("""
                INSERT INTO skills (name, slug) VALUES (?, ?) ON CONFLICT (slug) DO NOTHING
            """, (name, slug))
            connection.execute("""
                INSERT INTO job_posting_skills (job_posting_id, skill_id)
                SELECT ?, id FROM skills WHERE slug = ?
                ON CONFLICT (job_posting_id, skill_id) DO NOTHING
            """, (posting_id, slug))
    return posting_id
