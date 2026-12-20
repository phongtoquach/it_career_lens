"""Dự đoán khoảng lương tháng từ 6 thông tin của tin tuyển dụng.

Đọc hàm main() ở cuối file trước để xem thứ tự các bước.
Đặt USD_TO_VND_RATE trong .env nếu dữ liệu có lương USD.
Chạy từ thư mục dự án bằng python -m ml_models.random_forest.train_random_forest_salary_range
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import RepeatedKFold, train_test_split


from .salary_range_data import MODEL_FEATURES, TARGETS, SalaryRangeRegressor, dataset

# Đầu vào gồm vị trí công việc, cấp bậc, kinh nghiệm, tỉnh thành, học vấn và kỹ năng.
# Đầu ra gồm hai số theo đúng thứ tự bên dưới.
MODEL_PATH = Path(__file__).resolve().parent / "artifacts" / "models" / "salary_random_forest_range.joblib"

TREE_COUNT = 100       # Đổi thành 50 hoặc 200 để thử số cây khác.
TEST_SIZE = 0.2        # Giữ riêng 20% số tin để kiểm tra cuối cùng.
FOLD_COUNT = 5         # Chia phần còn lại thành 5 nhóm.
REPEAT_COUNT = 5       # Chia lại theo 5 cách khác nhau.
RANDOM_SEED = 42       # Giúp tái hiện kết quả khi dữ liệu và cấu hình giữ nguyên.


def forest(max_depth=None, min_samples_leaf=1, max_features=0.5):
    return RandomForestRegressor(
        n_estimators=TREE_COUNT,
        max_depth=max_depth,                # None cho phép cây tự phát triển đến khi dừng.
        min_samples_leaf=min_samples_leaf,  # Số mẫu tối thiểu ở cuối mỗi nhánh.
        max_features=max_features,          # Xét khoảng 50% số cột đã mã hóa mỗi lần chia.
        random_state=RANDOM_SEED,
    )


def split_jobs(data):
    """Chia theo tin trong từng nhóm để giữ nguyên tập test đủ hai mốc của bản cũ."""
    if not data["id"].is_unique:
        raise ValueError("Mỗi tin tuyển dụng phải có một id duy nhất")
    train, test = [], []
    for _, group in data.groupby([data.salary_min.notna(), data.salary_max.notna()], sort=False):
        if len(group) == 1:
            train.append(group)
            continue
        learning, held_out = train_test_split(group, test_size=TEST_SIZE, random_state=RANDOM_SEED)
        train.append(learning)
        test.append(held_out)
    if not test:
        raise ValueError("Không đủ tin để chia tập kiểm tra")
    return pd.concat(train), pd.concat(test)


def train_model(train):
    return SalaryRangeRegressor(forest()).fit(train[MODEL_FEATURES], train[TARGETS])


def save_model(model):
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH, compress=3)
    print(f"Đã lưu mô hình tại {MODEL_PATH}")


def endpoint_mae(y, predictions):
    """Chỉ chấm những mốc mà nhà tuyển dụng công bố."""
    errors = []
    for i, target in enumerate(TARGETS):
        known = y[target].notna()
        errors.append(mean_absolute_error(y.loc[known, target], predictions[known, i])
                      if known.any() else np.nan)
    return np.array(errors)


def evaluate(model, test):
    return endpoint_mae(test[TARGETS], model.predict(test[MODEL_FEATURES]))


def cross_validate(train):
    """Luân phiên giữ một nhóm để chấm điểm và dùng các nhóm còn lại để học."""
    splits = RepeatedKFold(
        n_splits=FOLD_COUNT,
        n_repeats=REPEAT_COUNT,
        random_state=RANDOM_SEED,
    )

    fold_errors = []
    for learning_rows, validation_rows in splits.split(train):
        learning_data = train.iloc[learning_rows]
        validation_data = train.iloc[validation_rows]

        # Mỗi lượt học lại từ đầu, kể cả bước mã hóa, để tránh nhìn trước đề.
        model = train_model(learning_data)
        errors = evaluate(model, validation_data)
        fold_errors.append(errors)

    # Mỗi lượt có hai sai số. Tính trung bình từng cột qua tất cả các lượt.
    return np.nanmean(fold_errors, axis=0)


def print_mae(label, errors):
    min_error, max_error = errors
    print(f"{label} | MAE (VND/tháng)")
    print(f"  Lương tối thiểu  {min_error:,.0f}")
    print(f"  Lương tối đa     {max_error:,.0f}")
    print(f"  Trung bình       {errors.mean():,.0f}")


def negative_mae(model, X, y):
    """Scikit-learn coi điểm cao hơn là tốt hơn, nên dùng điểm bằng âm MAE."""
    predictions = model.predict(X)
    errors = endpoint_mae(y, predictions)
    return {"min": -errors[0], "max": -errors[1], "mean": -errors.mean()}


def report_importance(model, test, n_repeats=30):
    """Đo mức tăng MAE khi xáo trộn từng thông tin giữa các tin tuyển dụng."""
    # Ví dụ, tráo số năm kinh nghiệm giữa các tin, giữ nguyên các cột khác.
    # Dùng lại rừng đã học. Xáo trộn trước khi mã hóa để cả nhóm kỹ năng đi cùng nhau.
    results = permutation_importance(
        model,
        test[list(MODEL_FEATURES)],
        test[TARGETS],
        scoring=negative_mae,
        n_repeats=n_repeats,
        random_state=RANDOM_SEED,
    )

    min_increase = results["min"].importances_mean
    max_increase = results["max"].importances_mean
    mean_increase = results["mean"].importances_mean
    spread = results["mean"].importances_std

    print(f"Mức tăng MAE trên tập test sau {n_repeats} lần xáo trộn mỗi cột (VND/tháng)")
    print(f"{'Thông tin':<24} {'Lương min':>12} {'Lương max':>12} {'Trung bình':>12} {'Độ lệch chuẩn':>15}")
    for i in np.argsort(mean_increase)[::-1]:
        print(
            f"{MODEL_FEATURES[i]:<24} {min_increase[i]:12,.0f} {max_increase[i]:12,.0f} "
            f"{mean_increase[i]:12,.0f} {spread[i]:15,.0f}"
        )


def main():
    train, test = split_jobs(dataset())
    print(f"Hai rừng, mỗi rừng {TREE_COUNT} cây | Train {len(train)} | Test {len(test)}")
    print(pd.DataFrame({"train": train[TARGETS].count(), "test": test[TARGETS].count()}))
    cv_errors = cross_validate(train)
    print_mae(f"Đánh giá chéo ({FOLD_COUNT} nhóm × {REPEAT_COUNT} lần)", cv_errors)

    model = train_model(train)
    print_mae("Kiểm tra cuối cùng", evaluate(model, test))
    raw = model.predict_raw(test[MODEL_FEATURES])
    print(f"Số khoảng bị đảo trước hiệu chỉnh: {(raw[:, 0] > raw[:, 1]).sum()}")
    save_model(model)
    report_importance(model, test)


if __name__ == "__main__":
    main()
