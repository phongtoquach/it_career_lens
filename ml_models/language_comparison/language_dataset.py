import os
import sqlite3

from contextlib import closing
from pathlib import Path
from math import isfinite

import pandas as pd
from dotenv import dotenv_values

# Duong dan thu muc hien tai
MODULE_DIR = Path(__file__).resolve().parent

# Duong dan thu muc goc project
PROJECT_ROOT = MODULE_DIR.parent.parent

# Duong dan database
DB_PATH = PROJECT_ROOT / "data" / "it_career_lens_db.db"

LANGUAGE_DATASET_QUERY = """
WITH provinces_list AS (

    SELECT
        jpp.job_posting_id,

        GROUP_CONCAT(p.id, ', ') AS province_ids,

        GROUP_CONCAT(p.short_name, ', ') AS province_names

    FROM job_posting_provinces AS jpp

    JOIN provinces AS p
        ON p.id = jpp.province_id

    GROUP BY jpp.job_posting_id
)

SELECT
    jp.id AS job_posting_id,

    jp.job_role_code,
    jp.title AS job_title,

    jp.job_level,

    jp.experience_min_years,
    jp.experience_max_years,

    jp.employment_type,

    jp.salary_min,
    jp.salary_max,
    jp.salary_currency,
    jp.salary_period,

    jp.education_level_code,

    s.id AS language_id,
    s.name AS programming_language,
    s.slug AS programming_language_slug,

    COALESCE(provinces_list.province_ids, '') AS province_ids,

    COALESCE(provinces_list.province_names, '') AS province_names

FROM job_postings AS jp

JOIN job_posting_skills AS jps
    ON jps.job_posting_id = jp.id

JOIN skills AS s
    ON s.id = jps.skill_id

LEFT JOIN provinces_list
    ON provinces_list.job_posting_id = jp.id

WHERE

    NULLIF(TRIM(jp.job_role_code), '') IS NOT NULL

    AND (jp.salary_min > 0 OR jp.salary_max > 0)

    AND s.skill_type = 'PROGRAMMING_LANGUAGE'

ORDER BY jp.id ASC
"""

def load_language_postings():
    """
    Lay du lieu tin tuyen dung tu SQLite
    """

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay database: {DB_PATH}"
        )

    database_uri = f"{DB_PATH.as_uri()}?mode=ro"

    with closing(sqlite3.connect(database_uri, uri=True)) as conn:

        df = pd.read_sql_query(
            LANGUAGE_DATASET_QUERY,
            conn
        )

    return df

def clean_language_dataset(df):
    """
    Lam sach du lieu luong de chuan bi train model
    """

    df = df.copy()

    # Chuyen cac cot luong ve dang so
    df["salary_min"] = pd.to_numeric(
        df["salary_min"],
        errors="coerce"
    )

    df["salary_max"] = pd.to_numeric(
        df["salary_max"],
        errors="coerce"
    )

    # Chuan hoa tien te
    df["salary_currency"] = (
        df["salary_currency"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    # Chuan hoa ky luong
    df["salary_period"] = (
        df["salary_period"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    # Chi giu luong VND va USD
    df = df[
        df["salary_currency"].isin(["VND", "USD"])
    ]

    # Chi giu luong theo thang
    df = df[
        df["salary_period"] == "MONTH"
    ]

    # Chi giu khoang luong hop le
    df = df[
        (df["salary_min"] > 0)
        & (df["salary_max"] >= df["salary_min"])
    ]

    # Luu lai don vi tien te ban dau
    df["salary_currency_original"] = df["salary_currency"]

    # Quy doi USD sang VND
    usd_rate = load_usd_to_vnd_rate()

    usd_rows = df["salary_currency"] == "USD"

    df.loc[usd_rows, "salary_min"] *= usd_rate
    df.loc[usd_rows, "salary_max"] *= usd_rate

    # Cap nhat don vi tien te sau quy doi
    df["salary_currency"] = "VND"

    # Tao cot luong trung diem
    df["salary_midpoint"] = (
        df["salary_min"] + df["salary_max"]
    ) / 2

    # Chuyen chuoi rong thanh NaN
    columns_to_clean = [
        "province_names",
        "job_level",
        "employment_type"
    ]

    for column in columns_to_clean:

        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    return df.reset_index(drop=True)

def save_language_dataset(df):
    """
    Luu Dataset da lam sach thanh file CSV
    """

    output_dir = (
        MODULE_DIR
        / "artifacts"
        / "datasets"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = (
        output_dir / "language_salary_training.csv"
    )

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nDa luu Dataset tai:")
    print(output_file)

    return output_file

# Duong dan file .env
ENV_PATH = PROJECT_ROOT / ".env"

def load_usd_to_vnd_rate():
    """
    Doc ty gia USD sang VND tu file .env
    """

    env_data = dotenv_values(ENV_PATH)

    rate = env_data.get("USD_TO_VND_RATE")

    if rate is None:
        raise ValueError("Khong tim thay USD_TO_VND_RATE trong file .env")

    try:
        rate = float(rate)
    except ValueError:
        raise ValueError("Ty gia USD_TO_VND_RATE khong hop le")

    if not isfinite(rate) or rate <= 0:
        raise ValueError("Ty gia phai lon hon 0")

    return rate

if __name__ == "__main__":

    df = load_language_postings()

    print("So dong ban dau:", len(df))

    clean_df = clean_language_dataset(df)
    save_language_dataset(clean_df)

    print("So dong sau khi lam sach:", len(clean_df))

    print("\nThong ke luong:")

    print(
        clean_df.groupby("programming_language")
        ["salary_midpoint"]
        .agg(["count", "median", "min", "max"])
        .sort_values("count", ascending=False)
        .head(10)
    )

    print("\nDon vi tien te sau xu ly:")

    print(clean_df["salary_currency"].value_counts())

    print("\nKy luong sau xu ly:")

    print(clean_df["salary_period"].value_counts())

    print("\nKiem tra du lieu thieu:")

    print(
        clean_df[
            [
                "programming_language",
                "job_role_code",
                "job_level",
                "experience_min_years",
                "experience_max_years",
                "province_names",
                "employment_type",
                "salary_midpoint"
            ]
        ].isnull().sum()
    )

    print("\nSo luong gia tri khac nhau:")

    print(
        clean_df[
            [
                "programming_language",
                "job_role_code",
                "job_level",
                "province_names"
            ]
        ].nunique()
    )

    print("\nCHI TIET KINH NGHIEM:")

    print("\nKinh nghiem toi thieu:")

    print(
        clean_df["experience_min_years"]
        .value_counts(dropna=False)
        .sort_index()
    )

    print("\nKinh nghiem toi da:")

    print(
        clean_df["experience_max_years"]
        .value_counts(dropna=False)
        .sort_index()
    )

    print("\nCAC DONG THIEU KINH NGHIEM TOI DA:")

    print(
        clean_df[
            clean_df["experience_max_years"].isna()
        ][
            [
                "programming_language",
                "job_role_code",
                "experience_min_years",
                "experience_max_years",
                "salary_midpoint"
            ]
        ].head(10).to_string(index=False)
    )

    print("\nKIEM TRA CHUOI RONG:")

    columns_check = [
        "province_names",
        "job_level",
        "employment_type"
    ]

    for column in columns_check:

        empty_count = (
            clean_df[column]
            .astype("string")
            .str.strip()
            .eq("")
            .sum()
        )

        print(f"{column}: {empty_count} dong rong")