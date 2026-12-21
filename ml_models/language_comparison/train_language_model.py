from pathlib import Path

import joblib
import pandas as pd

from sklearn.model_selection import GroupShuffleSplit

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder

from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor

from sklearn.dummy import DummyRegressor

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

# Duong dan thu muc hien tai
MODULE_DIR = Path(__file__).resolve().parent

# Duong dan thu muc luu Model
MODEL_DIR = (
    MODULE_DIR
    / "artifacts"
    / "models"
)

# Duong dan file Random Forest
MODEL_PATH = (
    MODEL_DIR
    / "random_forest_salary.pkl"
)

# Duong dan file Preprocessor
PREPROCESSOR_PATH = (
    MODEL_DIR
    / "salary_preprocessor.pkl"
)

# Duong dan file Dataset
DATASET_PATH = (
    MODULE_DIR
    / "artifacts"
    / "datasets"
    / "language_salary_training.csv"
)

# Cac cot dau vao cua Machine Learning
FEATURE_COLUMNS = [
    "programming_language",
    "job_role_code",
    "job_level",
    "experience_min_years",
    "province_names",
    "employment_type"
]

# Cac cot du lieu dang chu
CATEGORICAL_FEATURES = [
    "programming_language",
    "job_role_code",
    "job_level",
    "province_names",
    "employment_type"
]

# Cac cot du lieu dang so
NUMERIC_FEATURES = [
    "experience_min_years"
]

# Cot muc tieu can du doan
TARGET_COLUMN = "salary_midpoint"

# Cot dung de chia Train/Test
GROUP_COLUMN = "job_posting_id"

def load_dataset():
    """
    Doc Dataset luong tu file CSV
    """

    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay Dataset: {DATASET_PATH}"
        )

    df = pd.read_csv(DATASET_PATH)

    return df

def prepare_features_target(df):
    """
    Tach Features (X) va Target (y)
    """

    # Lay cac cot dau vao
    X = df[FEATURE_COLUMNS].copy()

    # Lay cot muc tieu
    y = df[TARGET_COLUMN].copy()

    # Lay ID tin tuyen dung
    groups = df[GROUP_COLUMN].copy()

    return X, y, groups

def split_dataset(X, y, groups):
    """
    Chia du lieu Train va Test theo job_posting_id
    """

    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.2,
        random_state=42
    )

    train_idx, test_idx = next(
        splitter.split(X, y, groups=groups)
    )

    X_train = X.iloc[train_idx]
    X_test = X.iloc[test_idx]

    y_train = y.iloc[train_idx]
    y_test = y.iloc[test_idx]

    groups_train = groups.iloc[train_idx]
    groups_test = groups.iloc[test_idx]

    return (
        X_train,
        X_test,
        y_train,
        y_test,
        groups_train,
        groups_test
    )

def create_preprocessor():
    """
    Tao Pipeline tien xu ly du lieu
    """

    # Xu ly du lieu dang so
    numeric_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(strategy="median")
            )
        ]
    )

    # Xu ly du lieu dang chu
    categorical_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(
                    strategy="constant",
                    fill_value="Unknown"
                )
            ),
            (
                "encoder",
                OneHotEncoder(
                    handle_unknown="ignore"
                )
            )
        ]
    )

    # Ket hop hai Pipeline
    preprocessor = ColumnTransformer(
        transformers=[
            (
                "numeric",
                numeric_pipeline,
                NUMERIC_FEATURES
            ),
            (
                "categorical",
                categorical_pipeline,
                CATEGORICAL_FEATURES
            )
        ]
    )

    # QUAN TRONG: Tra ve Preprocessor
    return preprocessor

def train_linear_regression(
    X_train_processed,
    X_test_processed,
    y_train,
    y_test
):
    """
    Huan luyen Linear Regression
    """

    # Tao model
    model = LinearRegression()

    # Huan luyen model
    model.fit(
        X_train_processed,
        y_train
    )

    # Du doan luong tren tap Test
    y_pred = model.predict(
        X_test_processed
    )

    # Tinh cac chi so danh gia
    mae = mean_absolute_error(
        y_test,
        y_pred
    )

    rmse = mean_squared_error(
        y_test,
        y_pred
    ) ** 0.5

    r2 = r2_score(
        y_test,
        y_pred
    )

    print("\nKET QUA LINEAR REGRESSION:")

    print(f"MAE: {mae:,.0f} VND")
    print(f"RMSE: {rmse:,.0f} VND")
    print(f"R2: {r2:.4f}")

    return model

def train_random_forest(
    X_train_processed,
    X_test_processed,
    y_train,
    y_test
):
    """
    Huan luyen Random Forest Regressor
    """

    # Tao model
    model = RandomForestRegressor(
        n_estimators=200,
        max_depth=10,
        min_samples_split=5,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1
    )

    # Huan luyen model
    model.fit(
        X_train_processed,
        y_train
    )

    # Du doan luong tren tap Test
    y_pred = model.predict(
        X_test_processed
    )

    # Tinh cac chi so danh gia
    mae = mean_absolute_error(
        y_test,
        y_pred
    )

    rmse = mean_squared_error(
        y_test,
        y_pred
    ) ** 0.5

    r2 = r2_score(
        y_test,
        y_pred
    )

    print("\nKET QUA RANDOM FOREST:")

    print(f"MAE: {mae:,.0f} VND")
    print(f"RMSE: {rmse:,.0f} VND")
    print(f"R2: {r2:.4f}")

    return model

def evaluate_language_accuracy(
    X_test,
    y_test,
    y_pred
):
    """
    Danh gia sai so du doan theo tung ngon ngu
    """

    # Tao DataFrame ket qua
    results = X_test[
        ["programming_language"]
    ].copy()

    # Them luong thuc te
    results["actual_salary"] = y_test

    # Them luong du doan
    results["predicted_salary"] = y_pred

    # Tinh sai so tuyet doi
    results["absolute_error"] = (
        results["actual_salary"]
        - results["predicted_salary"]
    ).abs()

    # Nhom theo ngon ngu lap trinh
    language_results = (
        results
        .groupby("programming_language")
        .agg(
            count=("actual_salary", "count"),
            actual_median=("actual_salary", "median"),
            predicted_median=("predicted_salary", "median"),
            mae=("absolute_error", "mean")
        )
        .sort_values("mae")
    )

    print("\nDO CHINH XAC THEO NGON NGU:")

    print(
        language_results.to_string(
            formatters={
                "actual_median": "{:,.0f}".format,
                "predicted_median": "{:,.0f}".format,
                "mae": "{:,.0f}".format
            }
        )
    )

    return language_results

def evaluate_feature_importance(
    model,
    preprocessor
):
    """
    Danh gia muc do quan trong cua Features
    """

    # Lay ten cac cot sau tien xu ly
    feature_names = preprocessor.get_feature_names_out()

    # Lay Importance tu Random Forest
    importances = model.feature_importances_

    # Tao DataFrame
    importance_df = pd.DataFrame({
        "feature": feature_names,
        "importance": importances
    })

    # Danh sach Features goc
    original_features = [
        "programming_language",
        "job_role_code",
        "job_level",
        "experience_min_years",
        "province_names",
        "employment_type"
    ]

    # Tong hop Importance theo Features goc
    grouped_importance = []

    for feature in original_features:

        if feature == "experience_min_years":

            total = importance_df.loc[
                importance_df["feature"]
                == "numeric__experience_min_years",
                "importance"
            ].sum()

        else:

            total = importance_df.loc[
                importance_df["feature"].str.startswith(
                    f"categorical__{feature}_"
                ),
                "importance"
            ].sum()

        grouped_importance.append({
            "feature": feature,
            "importance": total
        })

    grouped_df = pd.DataFrame(grouped_importance)

    # Sap xep tu cao xuong thap
    grouped_df = grouped_df.sort_values(
        "importance",
        ascending=False
    )

    print("\nFEATURE IMPORTANCE THEO NHOM:")

    print(
        grouped_df.to_string(index=False)
    )

    # In top 10 Features chi tiet
    print("\nTOP 10 FEATURES CHI TIET:")

    print(
        importance_df.sort_values(
            "importance",
            ascending=False
        ).head(10).to_string(index=False)
    )

    return grouped_df

def analyze_level_experience(df):
    """
    Phan tich kinh nghiem theo cap bac
    """

    result = (
        df.groupby("job_level")
        .agg(
            count=("job_posting_id", "count"),
            median_experience=("experience_min_years", "median"),
            min_experience=("experience_min_years", "min"),
            max_experience=("experience_min_years", "max"),
            median_salary=("salary_midpoint", "median")
        )
        .sort_values("median_experience")
    )

    print("\nPHAN TICH KINH NGHIEM THEO CAP BAC:")

    print(result.to_string())

    print("\nTUONG QUAN KINH NGHIEM VA LUONG:")

    print(
        df[
            [
                "experience_min_years",
                "salary_midpoint"
            ]
        ].corr()
    )

def analyze_data_quality(df):

    print("\nKIEM TRA LUONG FRESHER VA INTERN:")

    result = (
        df[df["job_level"].isin(["FRESHER", "INTERN"])]
        .groupby("job_level")
        .agg(
            count=("job_posting_id", "count"),
            min_salary=("salary_midpoint", "min"),
            median_salary=("salary_midpoint", "median"),
            max_salary=("salary_midpoint", "max")
        )
    )

    print(result.to_string())

    print("\nKIEM TRA EXPERIENCE_MAX_YEARS THEO CAP BAC:")

    missing_experience = (
        df.assign(
            is_missing=df["experience_max_years"].isna()
        )
        .groupby("job_level")
        .agg(
            total=("job_posting_id", "count"),
            missing=("is_missing", "sum")
        )
    )

    missing_experience["missing_percent"] = (
        missing_experience["missing"]
        / missing_experience["total"]
        * 100
    )

    print(missing_experience.to_string())

def evaluate_baseline(
    y_train,
    y_test
):
    """
    Tao mo hinh doi chung Baseline
    """

    # Tao model du doan bang trung vi
    model = DummyRegressor(
        strategy="median"
    )

    # Huan luyen model
    model.fit(
        [[0]] * len(y_train),
        y_train
    )

    # Du doan
    y_pred = model.predict(
        [[0]] * len(y_test)
    )

    # Tinh sai so
    mae = mean_absolute_error(
        y_test,
        y_pred
    )

    rmse = mean_squared_error(
        y_test,
        y_pred
    ) ** 0.5

    r2 = r2_score(
        y_test,
        y_pred
    )

    print("\nKET QUA BASELINE:")

    print(f"MAE: {mae:,.0f} VND")
    print(f"RMSE: {rmse:,.0f} VND")
    print(f"R2: {r2:.4f}")
    
def save_model(model, preprocessor):
    """
    Luu Model va Preprocessor
    """

    # Tao thu muc neu chua ton tai
    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Luu Random Forest
    joblib.dump(
        model,
        MODEL_PATH
    )

    # Luu Preprocessor
    joblib.dump(
        preprocessor,
        PREPROCESSOR_PATH
    )

    print("\nDA LUU MODEL:")

    print(MODEL_PATH)

    print("\nDA LUU PREPROCESSOR:")

    print(PREPROCESSOR_PATH)

def evaluate_language_level_accuracy(
    X_test,
    y_test,
    y_pred
):
    """
    Danh gia Model theo ngon ngu va cap bac
    """

    result = X_test[
        [
            "programming_language",
            "job_level"
        ]
    ].copy()

    result["actual_salary"] = y_test.values
    result["predicted_salary"] = y_pred

    result["absolute_error"] = (
        result["actual_salary"]
        - result["predicted_salary"]
    ).abs()

    stats = (
        result.groupby(
            [
                "programming_language",
                "job_level"
            ]
        )
        .agg(
            count=("actual_salary", "count"),
            actual_median=("actual_salary", "median"),
            predicted_median=("predicted_salary", "median"),
            mae=("absolute_error", "mean")
        )
        .sort_values(
            "count",
            ascending=False
        )
    )

    print("\nDO CHINH XAC THEO NGON NGU VA CAP BAC:")

    print(stats.to_string())

def inspect_job_postings(df):

    posting_ids = [60, 63, 96, 1409]

    print("\nKIEM TRA JOB POSTING BAT THUONG:")

    result = df[
        df["job_posting_id"].isin(posting_ids)
    ][
        [
            "job_posting_id",
            "job_title",
            "job_role_code",
            "job_level",
            "experience_min_years",
            "experience_max_years",
            "salary_min",
            "salary_max",
            "salary_midpoint",
            "programming_language"
        ]
    ]

    print(
        result.sort_values(
            "job_posting_id"
        ).to_string(index=False)
    )

if __name__ == "__main__":

    df = load_dataset()
    analyze_level_experience(df)
    analyze_data_quality(df)
    inspect_job_postings(df)

    print("\nCHI TIET DU LIEU FRESHER VA INTERN:")

    check_df = df[
        df["job_level"].isin(["FRESHER", "INTERN"])
    ][
        [
            "job_posting_id",
            "job_title",
            "job_role_code",
            "programming_language",
            "job_level",
            "experience_min_years",
            "experience_max_years",
            "salary_midpoint"
        ]
    ]

    print(
        check_df.sort_values(
            ["job_level", "salary_midpoint"]
        ).to_string(index=False)
    )

    print("\nKIEM TRA SO LUONG DU LIEU THEO CAP BAC:")

    print(
        df["job_level"].value_counts(dropna=False)
    )

    print("\nKIEM TRA PYTHON - FULLSTACK_DEVELOPER:")

    filtered_df = df[
        (df["programming_language"] == "Python")
        & (df["job_role_code"] == "FULLSTACK_DEVELOPER")
    ]

    print(
        filtered_df.groupby("job_level")
        .agg(
            count=("salary_midpoint", "count"),

            median_salary=("salary_midpoint", "median"),

            min_salary=("salary_midpoint", "min"),

            max_salary=("salary_midpoint", "max"),

            median_experience=("experience_min_years", "median"),

            min_experience=("experience_min_years", "min"),

            max_experience=("experience_min_years", "max")
        )
    )

    print("Tong so dong:", len(df))

    print("\nDanh sach cot:")

    print(df.columns.tolist())

    print("\n5 dong dau tien:")

    print(df.head())

    X, y, groups = prepare_features_target(df)

    (
        X_train,
        X_test,
        y_train,
        y_test,
        groups_train,
        groups_test
    ) = split_dataset(X, y, groups)

    print("\nKET QUA CHIA TRAIN TEST:")

    # Tao Preprocessor
    preprocessor = create_preprocessor()

    # Hoc cach xu ly tu Train
    X_train_processed = preprocessor.fit_transform(
        X_train
    )

    # Ap dung cach xu ly len Test
    X_test_processed = preprocessor.transform(
        X_test
    )

     # Huan luyen Linear Regression
    linear_model = train_linear_regression(
        X_train_processed,
        X_test_processed,
        y_train,
        y_test
    )

    # Huan luyen Random Forest
    random_forest_model = train_random_forest(
        X_train_processed,
        X_test_processed,
        y_train,
        y_test
    )

    # Danh gia muc do quan trong cua Features
    feature_importance = evaluate_feature_importance(
        random_forest_model,
        preprocessor
    )

    # Du doan lai tren tap Test
    rf_predictions = random_forest_model.predict(
        X_test_processed
    )

    evaluate_language_level_accuracy(
        X_test,
        y_test,
        rf_predictions
    )

    # Danh gia theo tung ngon ngu
    language_accuracy = evaluate_language_accuracy(
        X_test,
        y_test,
        rf_predictions
    )

    # Kiem tra Baseline
    evaluate_baseline(
        y_train,
        y_test
    )

    # Luu Model va Preprocessor
    save_model(
        random_forest_model,
        preprocessor
)

    print("\nKET QUA TIEN XU LY:")

    print(
        "Train sau xu ly:",
        X_train_processed.shape
    )

    print(
        "Test sau xu ly:",
        X_test_processed.shape
    )

    print("Train Features:", X_train.shape)
    print("Test Features:", X_test.shape)

    print("Train Target:", y_train.shape)
    print("Test Target:", y_test.shape)

    print("\nSo Job Posting Train:", groups_train.nunique())
    print("So Job Posting Test:", groups_test.nunique())

    print(
        "\nSo Job Posting trung lap:",
        len(set(groups_train) & set(groups_test))
    )

    print("\nSO LUONG FEATURES:")
    print(X.shape)

    print("\nSO LUONG TARGET:")
    print(y.shape)

    print("\nSO LUONG JOB POSTING:")
    print(groups.nunique())

    print("\nCAC FEATURES:")
    print(X.head())

    print("\nTARGET:")
    print(y.head())

    print("\nTHONG KE KINH NGHIEM THEO NGON NGU VA CAP BAC:")

    experience_stats = (
        df.groupby(
            ["programming_language", "job_level"]
        )
        .agg(
            count=("salary_midpoint", "count"),
            median_salary=("salary_midpoint", "median"),
            median_experience=("experience_min_years", "median")
        )
        .sort_values(
            ["programming_language", "job_level"]
        )
    )

    print(experience_stats.to_string())