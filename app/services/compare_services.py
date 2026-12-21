from collections import Counter
from functools import lru_cache

from ..db import get_db
from .salary_lookup_services import JOB_LEVELS


@lru_cache(maxsize=1)
def load_salary_range_model():
    import joblib
    from ml_models.random_forest.train_random_forest_salary_range import MODEL_PATH

    return joblib.load(MODEL_PATH)


def comparison_options():
    db = get_db()
    return {
        "roles": dict(db.execute("SELECT code, name FROM job_roles ORDER BY name")),
        "levels": JOB_LEVELS,
        "provinces": dict(db.execute("SELECT CAST(id AS TEXT), short_name FROM provinces")),
        "languages": dict(db.execute(
            "SELECT slug, name FROM skills WHERE skill_type='PROGRAMMING_LANGUAGE' ORDER BY name"
        )),
    }


def matching_postings(role, province, language, years, level):
    rows = get_db().execute("""
        SELECT j.id, j.job_role_code, NULLIF(UPPER(TRIM(j.job_level)), '') AS job_level,
               j.experience_min_years,
               NULLIF(UPPER(TRIM(j.education_level_code)), '') AS education_level_code,
               COALESCE((SELECT GROUP_CONCAT(p.province_id)
                         FROM job_posting_provinces p WHERE p.job_posting_id = j.id), '') AS province_ids,
               j.salary_min IS NOT NULL OR j.salary_max IS NOT NULL AS has_salary,
               s.slug, s.name
        FROM job_postings j
        LEFT JOIN job_posting_skills js ON js.job_posting_id = j.id
        LEFT JOIN skills s ON s.id = js.skill_id
        WHERE j.job_role_code = :role
          AND (:level = '' OR UPPER(TRIM(j.job_level)) = :level)
          AND (:years IS NULL OR (
              (j.experience_min_years IS NOT NULL OR j.experience_max_years IS NOT NULL)
              AND COALESCE(j.experience_min_years, 0) <= :years
              AND COALESCE(j.experience_max_years, 40) >= :years))
          AND (:province = '' OR EXISTS (
              SELECT 1 FROM job_posting_provinces p
              WHERE p.job_posting_id = j.id AND p.province_id = :province))
          AND (:language = '' OR EXISTS (
              SELECT 1 FROM job_posting_skills x JOIN skills l ON l.id = x.skill_id
              WHERE x.job_posting_id = j.id AND l.slug = :language))
    """, dict(role=role, province=province, language=language, years=years, level=level))
    postings = {}
    skills = Counter()
    salary_count = 0
    for row in rows:
        posting_id = row["id"]
        if posting_id not in postings:
            postings[posting_id] = dict(
                job_role_code=row["job_role_code"],
                job_level=row["job_level"],
                experience_min_years=row["experience_min_years"],
                province_ids=row["province_ids"],
                education_level_code=row["education_level_code"],
                skill_slugs=[],
            )
            salary_count += row["has_salary"]
        slug = row["slug"]
        if slug:
            postings[posting_id]["skill_slugs"].append(slug)
            if slug != language:
                skills[row["name"]] += 1

    for posting in postings.values():
        posting["skill_slugs"] = ",".join(posting["skill_slugs"])
    return postings, {
        "totalPostings": len(postings),
        "salarySampleCount": salary_count,
        "topSkills": [dict(name=name, count=count) for name, count in skills.most_common(5)],
    }


def predict_ranges(groups, years):
    import pandas as pd

    model = load_salary_range_model()
    # Predict each unique posting once, even when it belongs to both groups.
    inputs = pd.DataFrame.from_dict(groups[0] | groups[1], orient="index")
    if years is not None:
        inputs["experience_min_years"] = years
    predictions = pd.DataFrame(model.predict(inputs), index=inputs.index)
    ranges = []
    for group in groups:
        low, high = predictions.loc[list(group)].mean()
        ranges.append(dict(low=round(low), high=round(high)))
    return ranges
