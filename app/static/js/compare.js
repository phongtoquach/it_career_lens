(function () {
    "use strict";

    var options = JSON.parse(document.getElementById("comparison-options").textContent);
    var pending;
    function formatDecimal(value, digits) {
        return value.toLocaleString("vi-VN", { maximumFractionDigits: digits === undefined ? 0 : digits });
    }

    function millions(value) {
        return formatDecimal(value / 1000000, 2);
    }

    var activeMode = "roles";
    var els = {};

    function cacheElements() {
        els.tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"][data-mode]'));
        els.formPanel = document.getElementById("compare-form-panel");
        els.form = document.getElementById("compare-form");
        els.formError = document.getElementById("compare-form-error");

        els.gridRoles = document.getElementById("fields-mode-roles");
        els.gridProvinces = document.getElementById("fields-mode-provinces");
        els.gridLanguages = document.getElementById("fields-mode-languages");

        els.level = document.getElementById("compare-level");
        els.sampleNote = document.getElementById("compare-sample-note");
        els.sharedExpWrapper = document.getElementById("shared-exp-wrapper");
        els.expInput = document.getElementById("compare-experience");
        els.expError = document.getElementById("error-compare-experience");

        // Mode A inputs
        els.modeARoleA = document.getElementById("mode-a-role-a");
        els.modeARoleB = document.getElementById("mode-a-role-b");
        els.modeAProvince = document.getElementById("mode-a-province");

        // Mode B inputs
        els.modeBRole = document.getElementById("mode-b-role");
        els.modeBProvA = document.getElementById("mode-b-prov-a");
        els.modeBProvB = document.getElementById("mode-b-prov-b");

        // Mode C inputs
        els.modeCLangA = document.getElementById("mode-c-lang-a");
        els.modeCLangB = document.getElementById("mode-c-lang-b");
        els.modeCRole = document.getElementById("mode-c-role");
        els.modeCProvince = document.getElementById("mode-c-province");
        els.modeCEmployment = document.getElementById("mode-c-employment");

        // Results elements
        els.resultsSection = document.getElementById("compare-results");
        els.contextScope = document.getElementById("compare-context-scope");
        els.contextExp = document.getElementById("compare-context-exp");
        els.overlapNote = document.getElementById("compare-overlap-note");

        els.diffText = document.getElementById("compare-diff-text");
        els.abBars = document.getElementById("compare-ab-bars");
        els.scaleTicks = document.getElementById("compare-scale-ticks");
        els.chartCaption = document.getElementById("compare-chart-caption");

        els.sideA = sideElements("a");
        els.sideB = sideElements("b");
    }

    function sideElements(key) {
        var prefix = "side-" + key + "-";

        var total = document.getElementById(prefix + "total");
        var skillsNote = document.getElementById(prefix + "skills-note");

        return {
            title: document.getElementById(prefix + "title"),
            salary: document.getElementById(prefix + "salary"),
            total: total,
            samples: document.getElementById(prefix + "samples"),
            skillsNote: skillsNote,
            skills: document.getElementById(prefix + "skills"),

            countGroup: total.closest(".side-counts"),
            skillsGroup: skillsNote.parentElement
        };
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function fillSelect(select, items, preferred) {
        Object.entries(items).forEach(function (entry) {
            select.add(new Option(entry[1], entry[0]));
            if (entry[0] === preferred || entry[1] === preferred) select.value = entry[0];
        });
    }

    function populateAllSelectors() {
        [els.modeARoleA, els.modeBRole, els.modeCRole].forEach(function (select) {
            fillSelect(select, options.roles, "BACKEND_DEVELOPER");
        });
        fillSelect(els.modeARoleB, options.roles, "FRONTEND_DEVELOPER");
        fillSelect(els.modeAProvince, options.provinces, "Hồ Chí Minh");
        fillSelect(els.modeBProvA, options.provinces, "Hồ Chí Minh");
        fillSelect(els.modeBProvB, options.provinces, "Đà Nẵng");
        fillSelect(els.modeCProvince, options.provinces, "all");
        // Mode C: Chỉ hiển thị 23 ngôn ngữ có trong CSV
        var csvLanguageSlugs = [
            "abap",
            "bash",
            "c-language",
            "c-plus-plus",
            "c-sharp",
            "golang",
            "groovy",
            "java",
            "javascript",
            "kotlin",
            "lua",
            "objective-c",
            "php",
            "powershell",
            "python",
            "r",
            "ruby",
            "rust",
            "scala",
            "solidity",
            "swift",
            "typescript",
            "vba"
        ];

        var languageOptions = {};

        csvLanguageSlugs.forEach(function (slug) {
            if (Object.prototype.hasOwnProperty.call(options.languages, slug)) {
                languageOptions[slug] = options.languages[slug];
            }
        });

fillSelect(els.modeCLangA, languageOptions, "python");
fillSelect(els.modeCLangB, languageOptions, "php");
    }

    function setFormError(message) {
        els.formError.textContent = message;
        els.formError.classList.toggle("hidden", !message);
    }

    function setExperienceError(message) {
        if (message) {
            els.expInput.classList.add("is-invalid");
            els.expInput.setAttribute("aria-invalid", "true");
            els.expError.textContent = message;
            els.expError.classList.remove("hidden");
        } else {
            els.expInput.classList.remove("is-invalid");
            els.expInput.removeAttribute("aria-invalid");
            els.expError.textContent = "";
            els.expError.classList.add("hidden");
        }
    }

    function setMode(nextMode) {
        activeMode = nextMode;
        setExperienceError("");

        els.tabs.forEach(function (tab) {
            var isSelected = tab.getAttribute("data-mode") === activeMode;
            tab.classList.toggle("is-active", isSelected);
            tab.setAttribute("aria-selected", String(isSelected));
            tab.setAttribute("tabindex", isSelected ? "0" : "-1");
            if (isSelected) {
                els.formPanel.setAttribute("aria-labelledby", tab.id);
            }
        });

        els.gridRoles.classList.toggle("hidden", activeMode !== "roles");
        els.gridProvinces.classList.toggle("hidden", activeMode !== "provinces");
        els.gridLanguages.classList.toggle("hidden", activeMode !== "languages");

        var grid = document.getElementById("fields-mode-" + activeMode);
        grid.append(els.sharedExpWrapper, els.level.parentElement);
        resetComparison();
    }

    function validateAndBuildQuery() {
        setExperienceError("");

        var expRaw = els.expInput.value.trim();
        var expVal = "";
        if (els.expInput.validity.badInput) {
            setExperienceError("Vui lòng nhập số năm kinh nghiệm hợp lệ.");
            return null;
        }
        if (expRaw !== "") {
            var parsed = Number(expRaw);
            if (isNaN(parsed) || !isFinite(parsed) || parsed < 0 || parsed > 40) {
                setExperienceError("Vui lòng nhập số năm kinh nghiệm từ 0 đến 40");
                els.expInput.focus();
                return null;
            }
            expVal = parsed;
        }

        if (activeMode === "roles") {
            var roleA = els.modeARoleA.value;
            var roleB = els.modeARoleB.value;
            if (roleA === roleB) {
                setFormError("Vui lòng chọn hai vị trí công việc khác nhau để so sánh.");
                els.modeARoleB.focus();
                return null;
            }
            return {
                mode: "roles",
                roleA: roleA,
                roleB: roleB,
                provinceShared: els.modeAProvince.value,
                experienceYears: expVal
            };
        }

        if (activeMode === "provinces") {
            var provA = els.modeBProvA.value;
            var provB = els.modeBProvB.value;
            if (provA === provB) {
                setFormError("Vui lòng chọn hai tỉnh/thành khác nhau để so sánh.");
                els.modeBProvB.focus();
                return null;
            }
            return {
                mode: "provinces",
                roleShared: els.modeBRole.value,
                provinceA: provA,
                provinceB: provB,
                experienceYears: expVal
            };
        }

        // Mode C: languages
        var langA = els.modeCLangA.value;
        var langB = els.modeCLangB.value;
        if (langA === langB) {
            setFormError("Vui lòng chọn hai ngôn ngữ lập trình khác nhau để so sánh.");
            els.modeCLangB.focus();
            return null;
        }
        return {
            mode: "languages",
            langA: langA,
            langB: langB,
            roleShared: els.modeCRole.value,
            provinceShared: els.modeCProvince.value,
            experienceYears: expVal,
            employmentType: els.modeCEmployment.value
        };
    }

    function renderSideSkills(containerEl, skills, isSeriesB) {
        if (!skills || skills.length === 0) {
            containerEl.innerHTML =
                '<p class="field-hint">Chưa có dữ liệu kỹ năng trong nhóm lọc này.</p>';
            return;
        }

        var maxCount = Math.max(...skills.map(skill => skill.count));
        var color = isSeriesB ? "blue" : "accent";
        var rows = skills.map(function (skill) {
            var pct = skill.count > 0 ? Math.max(3, 100 * skill.count / maxCount) : 0;
            return `<tr>
                <td><div class="inline-bar-cell">
                    <span class="inline-bar-name">${escapeHtml(skill.name)}</span>
                    <div class="inline-bar-track" aria-hidden="true">
                        <div class="inline-bar-fill inline-bar-fill--${color}" style="width:${pct.toFixed(1)}%"></div>
                    </div>
                </div></td>
                <td class="col-num">${formatDecimal(skill.count)} tin</td>
            </tr>`;
        }).join("");

        containerEl.innerHTML =
            '<table class="data-table">' +
            "<thead><tr>" +
            '<th scope="col">Kỹ năng</th>' +
            '<th scope="col" class="col-num">Số tin</th>' +
            "</tr></thead>" +
            "<tbody>" +
            rows +
            "</tbody></table>";
    }

    function salaryRange(side) {
        return millions(side.low) + " – " + millions(side.high);
    }

    function compareEndpoint(a, b) {
        if (a === b) return "hai nhóm bằng nhau";
        var diff = Math.abs(a - b);
        var amount = diff < 10000 ? "dưới 0,01" : millions(diff);
        return (a > b ? "A" : "B") + " cao hơn " + amount + " triệu";
    }

    function renderABChart(result) {
        var a = result.sideA;
        var b = result.sideB;
        var step = Math.max(1, Math.ceil(Math.max(a.high, b.high) / 4000000));
        var ceiling = 4 * step * 1000000;

        els.diffText.innerHTML =
            "Tối thiểu · <strong>" + compareEndpoint(a.low, b.low) + "</strong><br>" +
            "Tối đa · <strong>" + compareEndpoint(a.high, b.high) + "</strong>";

        els.abBars.innerHTML = [a, b].map(function (side, index) {
            var key = index === 0 ? "a" : "b";
            var start = 100 * side.low / ceiling;
            var width = 100 * (side.high - side.low) / ceiling;
            return `<div class="ab-bar-row">
                <div class="ab-bar-label" title="${escapeHtml(side.label)}">
                    <span class="series-key series-key--${key}">${key.toUpperCase()}</span>
                    <span class="ab-bar-label-text">${escapeHtml(side.label)}</span>
                </div>
                <div class="ab-bar-track" aria-hidden="true">
                    <div class="ab-bar-fill ab-bar-fill--${key}"
                         style="left:min(${start}%, calc(100% - 2px)); width:${width}%"></div>
                </div>
                <div class="ab-bar-value">${salaryRange(side)} triệu</div>
            </div>`;
        }).join("");

        els.scaleTicks.innerHTML = [0, 1, 2, 3, 4].map(function (i) {
            return "<span>" + i * step + "</span>";
        }).join("");
        els.chartCaption.textContent = "Mỗi mốc là trung bình dự đoán của các tin phù hợp, tính bằng triệu đồng/tháng.";
    }

    function renderSidePanel(panel, side, isSeriesB) {
        panel.countGroup.classList.remove("hidden");
        panel.skillsGroup.classList.remove("hidden");
        panel.title.textContent = side.label;
        panel.total.textContent = formatDecimal(side.totalPostings) + " tin";
        panel.samples.textContent = formatDecimal(side.salarySampleCount) + " tin";
        panel.salary.textContent = salaryRange(side) + " triệu đồng/tháng";
        panel.skillsNote.textContent = side.excludedSkillName
            ? "Kỹ năng xuất hiện cùng nhiều nhất (không tính " + side.excludedSkillName + ")"
            : "Số tin tuyển dụng duy nhất nhắc đến kỹ năng";

        renderSideSkills(panel.skills, side.topSkills, isSeriesB);
    }

    function renderResults(result) {
        els.contextScope.textContent = result.contextSummary;
        els.contextExp.textContent = result.experienceYears === null
            ? "Mọi mức kinh nghiệm · Dùng số năm của từng tin"
            : "Dự đoán với " + formatDecimal(result.experienceYears, 2) + " năm kinh nghiệm";

        if (result.jobLevel) els.contextExp.textContent += " · " + options.levels[result.jobLevel];
        var missing = [result.sideA, result.sideB].filter(function (side) {
            return side.salarySampleCount === 0;
        });
        els.sampleNote.classList.toggle("hidden", !missing.length);
        els.sampleNote.textContent = missing.length
            ? "Không có tin phù hợp công bố lương cho " + missing.map(function (side) {
                return side.label;
            }).join(" và ") + ". Khoảng lương là ước tính của mô hình."
            : "";

        // Overlap note when both groups share postings
        if (result.sharedPostingCount > 0) {
            var overlapMsg =
                result.mode === "languages"
                    ? "Lưu ý dữ liệu trùng lặp: Có " +
                    formatDecimal(result.sharedPostingCount) +
                    " tin tuyển dụng đồng thời nhắc đến cả hai ngôn ngữ lập trình nên được tính một lần ở mỗi nhóm."
                    : "Lưu ý dữ liệu trùng lặp: Có " +
                    formatDecimal(result.sharedPostingCount) +
                    " tin tuyển dụng đăng tại cả hai tỉnh/thành nên được tính một lần ở mỗi nhóm.";
            els.overlapNote.textContent = overlapMsg;
            els.overlapNote.classList.remove("hidden");
        } else {
            els.overlapNote.classList.add("hidden");
        }

        renderABChart(result);
        renderSidePanel(els.sideA, result.sideA, false);
        renderSidePanel(els.sideB, result.sideB, true);
        els.resultsSection.classList.remove("hidden");
    }

    function renderLanguageResults(result) {
        var sideA = {
            label: result.language_a,
            low: result.salary_low_a,
            high: result.salary_high_a,
            mean: result.predicted_salary_a
        };

        var sideB = {
            label: result.language_b,
            low: result.salary_low_b,
            high: result.salary_high_b,
            mean: result.predicted_salary_b
        };

        els.contextScope.textContent =
            "So sánh ngôn ngữ lập trình theo Machine Learning";

        var experienceText =
            result.input_context.experience_years === null
                ? "Không giới hạn"
                : formatDecimal(result.input_context.experience_years, 2) + " năm";

        var levelText =
            result.input_context.job_level
                ? options.levels[result.input_context.job_level]
                : "Không chỉ định";

        els.contextExp.textContent =
            "Kinh nghiệm: " + experienceText +
            " · Cấp bậc: " + levelText;

        els.sampleNote.classList.add("hidden");
        els.overlapNote.classList.add("hidden");

        // Xac dinh gioi han lon nhat cua hai khoang luong
        var maxSalary = Math.max(sideA.high, sideB.high);
        var ceiling = Math.ceil(maxSalary / 1000000) * 1000000;

        if (ceiling === 0) ceiling = 1000000;

        // Hien thi khoang luong tren bieu do
        els.abBars.innerHTML = [sideA, sideB].map(function (side, index) {
            var key = index === 0 ? "a" : "b";

            var left = 100 * side.low / ceiling;
            var width = 100 * (side.high - side.low) / ceiling;

            return `<div class="ab-bar-row">
                <div class="ab-bar-label" title="${escapeHtml(side.label)}">
                    <span class="series-key series-key--${key}">${key.toUpperCase()}</span>
                    <span class="ab-bar-label-text">${escapeHtml(side.label)}</span>
                </div>

                <div class="ab-bar-track" aria-hidden="true">
                    <div class="ab-bar-fill ab-bar-fill--${key}"
                        style="left:${left}%; width:${width}%"></div>
                </div>

                <div class="ab-bar-value">${salaryRange(side)} triệu</div>
            </div>`;
        }).join("");

        // Cac moc tren truc bieu do
        els.scaleTicks.innerHTML = [0, 1, 2, 3, 4].map(function (i) {
            return "<span>" +
                formatDecimal(ceiling * i / 4 / 1000000) +
                "</span>";
        }).join("");

        els.chartCaption.textContent =
            "Khoảng lương thấp nhất – cao nhất dự đoán bằng Machine Learning, tính bằng triệu đồng/tháng.";

        // So sanh muc luong du doan trung binh
        els.diffText.textContent =
            result.higher_language
                ? result.higher_language + " có mức lương dự đoán trung bình cao hơn " +
                millions(result.difference) + " triệu đồng (" +
                formatDecimal(result.percentage_difference, 2) + "%)."
                : "Hai ngôn ngữ có mức lương dự đoán trung bình bằng nhau.";

        // An thong tin thong ke khong ap dung cho Mode C
        [els.sideA, els.sideB].forEach(function (panel, index) {
            var side = index === 0 ? sideA : sideB;

            panel.title.textContent = side.label;

            panel.salary.textContent =
                salaryRange(side) + " triệu đồng/tháng";

            // An tong so tin va so tin co luong
            panel.countGroup.classList.add("hidden");

            // An thong tin ky nang
            panel.skillsGroup.classList.add("hidden");
        });

        if (result.province_note) {
            els.contextScope.textContent += " · " + result.province_note;
        }

        els.resultsSection.classList.remove("hidden");
    }
    
    function resetComparison() {
        if (pending) pending.abort();
        pending = null;
        els.resultsSection.classList.add("hidden");
        els.submit.disabled = false;
        els.submit.textContent = "So sánh";
        setFormError("");
    }

    function toApiLanguage(value) {
        var languageMap = {
            "python": "sk_python",
            "java": "sk_java",
            "javascript": "sk_js",
            "typescript": "sk_ts",
            "c-sharp": "sk_csharp",
            "php": "sk_php",
            "c-plus-plus": "sk_cpp",
            "lua": "sk_lua",
            "c-language": "sk_c",
            "golang": "sk_go",
            "rust": "sk_rust",
            "bash": "sk_bash",
            "scala": "sk_scala",
            "powershell": "sk_powershell",
            "kotlin": "sk_kotlin",
            "swift": "sk_swift",
            "ruby": "sk_ruby",
            "objective-c": "sk_objectivec",
            "vba": "sk_vba",
            "abap": "sk_abap",
            "r": "sk_r",
            "solidity": "sk_solidity",
            "groovy": "sk_groovy"
        };

        var language = String(value || "").trim().toLowerCase();

        if (language.startsWith("sk_")) {
            return language;
        }

        return languageMap[language] || null;
    }

    function buildLanguagePayload(query) {
        var roleMap = {
            "BACKEND_DEVELOPER": "backend",
            "FRONTEND_DEVELOPER": "frontend",
            "FULLSTACK_DEVELOPER": "fullstack",
            "MOBILE_DEVELOPER": "mobile",
            "DATA_ENGINEER": "data_engineer",
            "DATA_ANALYST": "data_analyst",
            "DEVOPS_ENGINEER": "devops",
            "QA_TESTER": "qa_tester",
            "AI_ML_ENGINEER": "ai_ml",
            "BUSINESS_ANALYST": "ba"
        };

        var provinceMap = {
            "Hồ Chí Minh": "hcm",
            "Hà Nội": "hn",
            "Đà Nẵng": "dn",
            "Bình Dương": "bd",
            "Cần Thơ": "ct",
            "Hải Phòng": "hp",
            "Đồng Nai": "dna",
            "Bắc Ninh": "bn",
            "Huế": "hue",
            "Khánh Hòa": "kh",
            "Nghệ An": "na",
            "Quảng Ninh": "qn"
        };

        var provinceName = els.modeCProvince.selectedOptions[0].textContent.trim();

        // Chuyen doi ma ngôn ngu
        var langA = toApiLanguage(query.langA);
        var langB = toApiLanguage(query.langB);

        // Kiem tra ma ngôn ngu
        if (!langA || !langB) {
            return null;
        }

        return {
            lang_a: langA,
            lang_b: langB,
            role: roleMap[query.roleShared],
            province: query.provinceShared === "all"
                ? "all"
                : provinceMap[provinceName],

            // Neu bo trong thi gui null
            experience_years: query.experienceYears === ""
                ? null
                : query.experienceYears,

            // Neu khong chon cap bac thi gui null
            job_level: els.level.value || null,

            employment_type: query.employmentType
        };
    }

    async function executeComparison() {
        resetComparison();

        var query = validateAndBuildQuery();
        if (!query) return;


        if (els.level.value) query.jobLevel = els.level.value;

        var controller = new AbortController();
        pending = controller;

        els.submit.disabled = true;
        els.submit.textContent = "Đang dự đoán…";

        try {
            var response;

            if (query.mode === "languages") {
                var payload = buildLanguagePayload(query);

                if (!payload) {
                    setFormError("Không thể chuyển đổi ngôn ngữ đã chọn. Vui lòng kiểm tra lại.");
                    return;
                }

                if (!payload.role || (payload.province === undefined)) {
                    setFormError("Không thể chuyển đổi vị trí hoặc tỉnh/thành. Vui lòng kiểm tra dữ liệu lựa chọn.");
                    return;
                }

                response = await fetch("/api/language-comparison/predict", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify(payload),
                    signal: controller.signal
                });
            } else {
                response = await fetch(
                    els.form.action + "?" + new URLSearchParams(query),
                    {
                        signal: controller.signal
                    }
                );
            }

            var result = await response.json();

            if (pending !== controller) return;

            if (!response.ok) {
                setFormError(
                    result.message ||
                    result.error ||
                    "Không thể dự đoán lương."
                );
                return;
            }

            if (query.mode === "languages") {
                renderLanguageResults(result);
            } else {
                renderResults(result);
            }

            els.resultsSection.scrollIntoView({ block: "start" });

        } catch (error) {
            if (pending === controller) {
                setFormError("Không thể dự đoán lương. Vui lòng thử lại.");
            }
        } finally {
            if (pending === controller) {
                pending = null;
                els.submit.disabled = false;
                els.submit.textContent = "So sánh";
            }
        }
    }

    function bindEvents() {
        els.tabs.forEach(function (tab, index) {
            tab.addEventListener("click", function () {
                var mode = tab.getAttribute("data-mode");
                if (mode !== activeMode) {
                    setMode(mode);
                }
            });

            tab.addEventListener("keydown", function (evt) {
                var nextIndex = null;
                if (evt.key === "ArrowRight") nextIndex = (index + 1) % els.tabs.length;
                else if (evt.key === "ArrowLeft") nextIndex = (index - 1 + els.tabs.length) % els.tabs.length;
                else if (evt.key === "Home") nextIndex = 0;
                else if (evt.key === "End") nextIndex = els.tabs.length - 1;

                if (nextIndex !== null) {
                    evt.preventDefault();
                    var targetTab = els.tabs[nextIndex];
                    targetTab.focus();
                    setMode(targetTab.getAttribute("data-mode"));
                }
            });
        });

        els.expInput.addEventListener("input", function () {
            setExperienceError("");
        });

        els.form.addEventListener("submit", function (evt) {
            evt.preventDefault();
            executeComparison();
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        cacheElements();
        els.submit = els.form.querySelector('[type="submit"]');
        if (!options) {
            els.submit.disabled = true;
            setFormError("Không tải được danh sách lựa chọn. Vui lòng tải lại trang.");
            return;
        }
        els.form.addEventListener("input", resetComparison);
        populateAllSelectors();
        bindEvents();
        setMode("roles");
    });
})();
