"""Dự đoán khoảng lương tháng từ 6 thông tin của tin tuyển dụng.

Đọc hàm main() ở cuối file trước để xem thứ tự các bước.
Đặt USD_TO_VND_RATE trong .env nếu dữ liệu có lương USD.
Chạy từ thư mục dự án bằng python -m ml_models.random_forest.train_random_forest_salary_range
"""

from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import RepeatedKFold, train_test_split
from sklearn.pipeline import make_pipeline

from .salary_range_data import MODEL_FEATURES, dataset, preprocessor

# Đầu vào gồm vị trí công việc, cấp bậc, kinh nghiệm, tỉnh thành, học vấn và kỹ năng.
# Đầu ra gồm hai số theo đúng thứ tự bên dưới.
TARGETS = ["salary_min", "salary_max"]
MODEL_PATH = Path(__file__).resolve().parent / "artifacts" / "models" / "salary_random_forest_range.joblib"

TREE_COUNT = 100       # Đổi thành 50 hoặc 200 để thử số cây khác.
TEST_SIZE = 0.2        # Giữ riêng 20% số tin để kiểm tra cuối cùng.
FOLD_COUNT = 5         # Chia phần còn lại thành 5 nhóm.
REPEAT_COUNT = 5       # Chia lại theo 5 cách khác nhau.
RANDOM_SEED = 42       # Giúp tái hiện kết quả khi dữ liệu và cấu hình giữ nguyên.


def forest(max_depth=None, min_samples_leaf=1, max_features=0.5):
    """Mỗi cây học một chuỗi câu hỏi và dự đoán cả hai mức lương."""
    # Mỗi cây học từ các tin được lấy ngẫu nhiên, có thể lấy trùng một tin.
    # Rừng lấy trung bình dự đoán của các cây, riêng cho từng mức lương.
    return RandomForestRegressor(
        n_estimators=TREE_COUNT,
        max_depth=max_depth,                # None cho phép cây tự phát triển đến khi dừng.
        min_samples_leaf=min_samples_leaf,  # Số mẫu tối thiểu ở cuối mỗi nhánh.
        max_features=max_features,          # Xét khoảng 50% số cột đã mã hóa mỗi lần chia.
        random_state=RANDOM_SEED,
    )


def train_model(train):
    """Học cách dự đoán lương từ những tin đã biết lương."""
    features = train[list(MODEL_FEATURES)]
    salaries = train[TARGETS]

    # Pipeline chạy lần lượt hai bước. Ví dụ, bộ mã hóa đổi kỹ năng Java
    # thành cột có/không, sau đó rừng học từ các cột số này.
    model = make_pipeline(preprocessor(), forest())
    model.fit(features, salaries)
    return model


def save_model(model, train_samples):
    """Lưu cả bộ mã hóa và rừng đã học trong thư mục riêng của Random Forest."""
    model.target_names_ = tuple(TARGETS)
    model.salary_unit_ = "VND/month"
    model.train_samples_ = train_samples
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH, compress=3)
    print(f"Đã lưu mô hình tại {MODEL_PATH}")


def evaluate(model, test):
    """Trả về hai MAE, lần lượt cho lương thấp nhất và cao nhất."""
    predictions = model.predict(test[list(MODEL_FEATURES)])
    predicted_min = predictions[:, 0]
    predicted_max = predictions[:, 1]
    assert np.all(predicted_min <= predicted_max), "Khoảng lương dự đoán bị đảo"

    # MAE là trung bình độ lệch tuyệt đối. Dự đoán 12 triệu thay vì 10 triệu
    # hay 8 triệu thay vì 10 triệu đều tính là lệch 2 triệu.
    return mean_absolute_error(test[TARGETS], predictions, multioutput="raw_values")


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
    return np.mean(fold_errors, axis=0)


def print_mae(label, errors):
    min_error, max_error = errors
    print(f"{label} | MAE (VND/tháng)")
    print(f"  Lương tối thiểu  {min_error:,.0f}")
    print(f"  Lương tối đa     {max_error:,.0f}")
    print(f"  Trung bình       {errors.mean():,.0f}")


def negative_mae(model, X, y):
    """Scikit-learn coi điểm cao hơn là tốt hơn, nên dùng điểm bằng âm MAE."""
    predictions = model.predict(X)
    errors = mean_absolute_error(y, predictions, multioutput="raw_values")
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
    # 1. Chỉ học từ tin có đủ hai đầu của khoảng lương.
    data = dataset()
    complete_ranges = data.dropna(subset=TARGETS)
    train, test = train_test_split(complete_ranges, test_size=TEST_SIZE, random_state=RANDOM_SEED)
    print(f"Random Forest gồm {TREE_COUNT} cây, dùng {len(MODEL_FEATURES)} thông tin đầu vào")
    print(f"{len(complete_ranges)} tin đủ khoảng lương | Train {len(train)} | Test {len(test)}")

    # 2. Đánh giá chéo trên tập train. Tập test vẫn được giữ riêng.
    cv_errors = cross_validate(train)
    print_mae(f"Đánh giá chéo ({FOLD_COUNT} nhóm × {REPEAT_COUNT} lần)", cv_errors)

    # 3. Học lại từ toàn bộ tập train rồi chấm điểm trên tập test.
    final_model = train_model(train)
    test_errors = evaluate(final_model, test)
    print_mae("Kiểm tra cuối cùng", test_errors)
    save_model(final_model, len(train))

    # 4. Xem mô hình dựa vào thông tin nào nhiều nhất.
    report_importance(final_model, test)


if __name__ == "__main__":
    main()
