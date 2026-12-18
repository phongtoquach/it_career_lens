/**
 * IT Career Lens — Page 3: Observed Salary Comparison Controller
 *
 * Supports three comparison modes:
 *   - "roles":     Hai vị trí cùng tỉnh/thành
 *   - "provinces": Một vị trí ở hai tỉnh/thành
 *   - "languages": Hai ngôn ngữ lập trình (joined via job_posting_skills -> skills in SQLite)
 *
 * Future Flask integration point:
 *   Replace Data.getComparisonData(query) with server-rendered data or
 *   GET /api/compare?mode=... backed by SQLite queries.
 */
(function (global) {
    "use strict";

    var Data = global.ITCareerLensData;
    var activeMode = "roles";
    var els = {};

    function cacheElements() {
        els.dateMeta = document.getElementById("compare-date-meta");
        els.tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"][data-mode]'));
        els.formPanel = document.getElementById("compare-form-panel");
        els.form = document.getElementById("compare-form");
        els.formError = document.getElementById("compare-form-error");
        els.modeNote = document.getElementById("compare-mode-note");

        els.gridRoles = document.getElementById("fields-mode-roles");
        els.gridProvinces = document.getElementById("fields-mode-provinces");
        els.gridLanguages = document.getElementById("fields-mode-languages");

        els.expSlotRoles = document.getElementById("exp-slot-roles");
        els.expSlotProvinces = document.getElementById("exp-slot-provinces");
        els.expSlotLanguages = document.getElementById("exp-slot-languages");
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

        // Results elements
        els.resultsSection = document.getElementById("compare-results");
        els.contextScope = document.getElementById("compare-context-scope");
        els.contextExp = document.getElementById("compare-context-exp");
        els.languageNote = document.getElementById("compare-language-note");
        els.overlapNote = document.getElementById("compare-overlap-note");
        els.insufficientNote = document.getElementById("compare-insufficient-note");
        els.insufficientDetail = document.getElementById("compare-insufficient-detail");

        els.chartPanel = document.getElementById("compare-chart-panel");
        els.diffText = document.getElementById("compare-diff-text");
        els.abBars = document.getElementById("compare-ab-bars");
        els.scaleTicks = document.getElementById("compare-scale-ticks");
        els.chartCaption = document.getElementById("compare-chart-caption");

        els.sideATitle = document.getElementById("side-a-title");
        els.sideASalary = document.getElementById("side-a-salary");
        els.sideATotal = document.getElementById("side-a-total");
        els.sideASamples = document.getElementById("side-a-samples");
        els.sideASkillsNote = document.getElementById("side-a-skills-note");
        els.sideASkills = document.getElementById("side-a-skills");

        els.sideBTitle = document.getElementById("side-b-title");
        els.sideBSalary = document.getElementById("side-b-salary");
        els.sideBTotal = document.getElementById("side-b-total");
        els.sideBSamples = document.getElementById("side-b-samples");
        els.sideBSkillsNote = document.getElementById("side-b-skills-note");
        els.sideBSkills = document.getElementById("side-b-skills");
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function fillSelect(selectEl, items, valueKey, labelKey, keepFirstOption) {
        if (!keepFirstOption) {
            selectEl.innerHTML = "";
        }
        items.forEach(function (item) {
            var opt = document.createElement("option");
            opt.value = item[valueKey];
            opt.textContent = item[labelKey];
            selectEl.appendChild(opt);
        });
    }

    function populateAllSelectors() {
        var options = Data.getFilterOptions();

        // Mode A: Two roles in one province
        fillSelect(els.modeARoleA, options.jobRoles, "code", "name", false);
        fillSelect(els.modeARoleB, options.jobRoles, "code", "name", false);
        fillSelect(els.modeAProvince, options.provinces, "id", "name", false);
        els.modeARoleA.value = "backend";
        els.modeARoleB.value = "frontend";
        els.modeAProvince.value = "hcm";

        // Mode B: One role across two provinces
        fillSelect(els.modeBRole, options.jobRoles, "code", "name", false);
        fillSelect(els.modeBProvA, options.provinces, "id", "name", false);
        fillSelect(els.modeBProvB, options.provinces, "id", "name", false);
        els.modeBRole.value = "backend";
        els.modeBProvA.value = "hcm";
        els.modeBProvB.value = "dn";

        // Mode C: Two programming languages (skill IDs as option values, programming languages only)
        fillSelect(els.modeCLangA, options.programmingLanguages, "id", "name", false);
        fillSelect(els.modeCLangB, options.programmingLanguages, "id", "name", false);
        fillSelect(els.modeCRole, options.jobRoles, "code", "name", false);
        fillSelect(els.modeCProvince, options.provinces, "id", "name", true); // keeps "Tất cả tỉnh/thành"
        els.modeCLangA.value = "sk_python";
        els.modeCLangB.value = "sk_php";
        els.modeCRole.value = "backend";
        els.modeCProvince.value = "all";
    }

    function mountExperienceFieldIntoActiveGrid() {
        var targetSlot =
            activeMode === "roles"
                ? els.expSlotRoles
                : activeMode === "provinces"
                ? els.expSlotProvinces
                : els.expSlotLanguages;

        // Move children of sharedExpWrapper directly into the target grid cell
        var expChildren = document.getElementById("compare-exp-nodes");
        if (!expChildren) {
            expChildren = document.createElement("div");
            expChildren.id = "compare-exp-nodes";
            expChildren.className = "field";
            while (els.sharedExpWrapper.firstChild) {
                expChildren.appendChild(els.sharedExpWrapper.firstChild);
            }
        }
        targetSlot.appendChild(expChildren);
    }

    function setFormError(message) {
        if (message) {
            els.formError.textContent = message;
            els.formError.classList.remove("hidden");
        } else {
            els.formError.textContent = "";
            els.formError.classList.add("hidden");
        }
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

    function setMode(nextMode, runImmediately) {
        activeMode = nextMode;
        setFormError("");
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

        mountExperienceFieldIntoActiveGrid();

        if (activeMode === "languages") {
            els.modeNote.textContent =
                "Mỗi nhóm lọc theo vị trí công việc, tỉnh/thành chung và tin tuyển dụng có nhắc đến ngôn ngữ lập trình tương ứng.";
        } else {
            els.modeNote.textContent =
                "Bộ lọc số năm kinh nghiệm (nếu nhập) được áp dụng đồng đều cho cả hai nhóm A và B.";
        }

        if (runImmediately) {
            executeComparison();
        }
    }

    function validateAndBuildQuery() {
        setFormError("");
        setExperienceError("");

        // Validate shared optional experience input (0..40 inclusive, 0 is valid, blank means all).
        // Future Flask integration: server must validate the same 0..40 range and pass the original
        // submitted experience (uncapped) to SQLite posting queries.
        var expRaw = els.expInput.value.trim();
        var expVal = "";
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
            experienceYears: expVal
        };
    }

    function renderSideSkills(containerEl, skills, isSeriesB) {
        if (!skills || skills.length === 0) {
            containerEl.innerHTML =
                '<p class="field-hint">Chưa có dữ liệu kỹ năng trong nhóm lọc này.</p>';
            return;
        }

        var maxCount = 0;
        for (var m = 0; m < skills.length; m++) {
            if (skills[m].count > maxCount) maxCount = skills[m].count;
        }

        var rows = "";
        for (var i = 0; i < skills.length; i++) {
            var sk = skills[i];
            var pct = sk.count > 0 && maxCount > 0 ? Math.min(100, Math.max(3, (sk.count / maxCount) * 100)) : 0;
            rows +=
                "<tr>" +
                "<td>" +
                '<div class="inline-bar-cell">' +
                '<span class="inline-bar-name">' +
                escapeHtml(sk.name) +
                "</span>" +
                '<div class="inline-bar-track" aria-hidden="true">' +
                '<div class="inline-bar-fill ' +
                (isSeriesB ? "inline-bar-fill--blue" : "inline-bar-fill--accent") +
                '" style="width:' +
                pct.toFixed(1) +
                '%"></div>' +
                "</div>" +
                "</div>" +
                "</td>" +
                '<td class="col-num">' +
                Data.formatInt(sk.count) +
                " tin</td>" +
                "</tr>";
        }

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

    function renderABChart(result) {
        var medA = result.sideA.medianSalaryVndMonth;
        var medB = result.sideB.medianSalaryVndMonth;

        var maxVnd = Math.max(medA, medB);
        // Round common scale ceiling cleanly to multiples of 5 or 10 million VND
        var maxMillions = maxVnd / 1000000;
        var stepMil = maxMillions <= 20 ? 5 : 10;
        var scaleMaxMil = Math.max(stepMil * 2, Math.ceil((maxMillions * 1.12) / stepMil) * stepMil);
        var scaleMaxVnd = scaleMaxMil * 1000000;

        var pctA = Math.max(2, (medA / scaleMaxVnd) * 100);
        var pctB = Math.max(2, (medB / scaleMaxVnd) * 100);

        var labelA = result.sideA.label;
        var labelB = result.sideB.label;
        var valTextA = Data.formatVndToMillions(medA) + " triệu đồng/tháng";
        var valTextB = Data.formatVndToMillions(medB) + " triệu đồng/tháng";

        // Absolute difference statement
        var diffText = Data.formatVndToMillions(result.absoluteDiffVnd);
        if (result.absoluteDiffVnd === 0) {
            els.diffText.innerHTML =
                "Chênh lệch tuyệt đối: <strong>0,0 triệu đồng/tháng</strong> (hai nhóm bằng nhau)";
        } else {
            var higherLabel = medA > medB ? labelA : labelB;
            els.diffText.innerHTML =
                "Chênh lệch tuyệt đối: <strong>" +
                diffText +
                " triệu đồng/tháng</strong> (" +
                escapeHtml(higherLabel) +
                " cao hơn)";
        }

        els.abBars.innerHTML =
            '<div class="ab-bar-row">' +
            '<div class="ab-bar-label" title="' +
            escapeHtml(labelA) +
            '">' +
            '<span class="series-key series-key--a" aria-hidden="true">A</span>' +
            '<span class="ab-bar-label-text">' +
            escapeHtml(labelA) +
            "</span>" +
            "</div>" +
            '<div class="ab-bar-track" aria-hidden="true">' +
            '<div class="ab-bar-fill ab-bar-fill--a" style="width:' +
            pctA.toFixed(1) +
            '%"></div>' +
            "</div>" +
            '<div class="ab-bar-value">' +
            valTextA +
            "</div>" +
            "</div>" +
            '<div class="ab-bar-row">' +
            '<div class="ab-bar-label" title="' +
            escapeHtml(labelB) +
            '">' +
            '<span class="series-key series-key--b" aria-hidden="true">B</span>' +
            '<span class="ab-bar-label-text">' +
            escapeHtml(labelB) +
            "</span>" +
            "</div>" +
            '<div class="ab-bar-track" aria-hidden="true">' +
            '<div class="ab-bar-fill ab-bar-fill--b" style="width:' +
            pctB.toFixed(1) +
            '%"></div>' +
            "</div>" +
            '<div class="ab-bar-value">' +
            valTextB +
            "</div>" +
            "</div>";

        // Common horizontal axis ticks
        var tickCount = 4;
        var ticksHtml = "";
        for (var i = 0; i <= tickCount; i++) {
            var tickVal = (scaleMaxMil / tickCount) * i;
            var tickLabel = Number.isInteger(tickVal) ? String(tickVal) : Data.formatDecimal(tickVal, 1);
            ticksHtml += "<span>" + tickLabel + (i === tickCount ? " triệu" : "") + "</span>";
        }
        els.scaleTicks.innerHTML = ticksHtml;

        els.chartCaption.textContent =
            "So sánh trung vị điểm giữa lương công bố: Nhóm A (" +
            labelA +
            ") đạt " +
            valTextA +
            "; Nhóm B (" +
            labelB +
            ") đạt " +
            valTextB +
            "; chênh lệch tuyệt đối " +
            diffText +
            " triệu đồng/tháng.";
    }

    function renderSidePanel(side, isSeriesB) {
        var titleEl = isSeriesB ? els.sideBTitle : els.sideATitle;
        var salaryEl = isSeriesB ? els.sideBSalary : els.sideASalary;
        var totalEl = isSeriesB ? els.sideBTotal : els.sideATotal;
        var samplesEl = isSeriesB ? els.sideBSamples : els.sideASamples;
        var skillsNoteEl = isSeriesB ? els.sideBSkillsNote : els.sideASkillsNote;
        var skillsEl = isSeriesB ? els.sideBSkills : els.sideASkills;

        titleEl.textContent = side.label;
        totalEl.textContent = Data.formatInt(side.totalPostings) + " tin";
        samplesEl.textContent = Data.formatInt(side.salarySampleCount) + " tin";

        salaryEl.classList.remove("side-salary-value--a", "side-salary-value--b", "side-salary-value--missing");
        if (side.medianSalaryVndMonth === null) {
            salaryEl.textContent = "Chưa có dữ liệu lương hợp lệ";
            salaryEl.classList.add("side-salary-value--missing");
        } else {
            salaryEl.textContent = Data.formatVndToMillions(side.medianSalaryVndMonth) + " triệu đồng/tháng";
            salaryEl.classList.add(isSeriesB ? "side-salary-value--b" : "side-salary-value--a");
        }

        if (side.excludedSkillName) {
            skillsNoteEl.textContent =
                "Kỹ năng xuất hiện cùng nhiều nhất (không tính " + side.excludedSkillName + ")";
        } else {
            skillsNoteEl.textContent = "Số tin tuyển dụng duy nhất nhắc đến kỹ năng";
        }

        renderSideSkills(skillsEl, side.topSkills, isSeriesB);
    }

    function renderResults(result) {
        els.dateMeta.textContent =
            "Lương công bố trong tin tuyển dụng · Dữ liệu " + result.dateRangeLabel;
        els.contextScope.textContent = result.contextSummary;

        if (result.experienceYears === null) {
            els.contextExp.textContent = "Kinh nghiệm: Tất cả mức (bao gồm tin không ghi rõ)";
        } else {
            var expStr = Number.isInteger(result.experienceYears)
                ? String(result.experienceYears)
                : Data.formatDecimal(result.experienceYears, 1);
            els.contextExp.textContent =
                "Kinh nghiệm lọc: " + expStr + " năm (loại tin không ghi rõ yêu cầu kinh nghiệm)";
        }

        // Language mode explanation
        if (result.languageExplanation) {
            els.languageNote.textContent = result.languageExplanation;
            els.languageNote.classList.remove("hidden");
        } else {
            els.languageNote.classList.add("hidden");
        }

        // Overlap note when both groups share postings
        if (result.sharedPostingCount > 0) {
            var overlapMsg =
                result.mode === "languages"
                    ? "Lưu ý dữ liệu trùng lặp: Có " +
                        Data.formatInt(result.sharedPostingCount) +
                        " tin tuyển dụng đồng thời nhắc đến cả hai ngôn ngữ lập trình nên được tính một lần ở mỗi nhóm."
                    : "Lưu ý dữ liệu trùng lặp: Có " +
                        Data.formatInt(result.sharedPostingCount) +
                        " tin tuyển dụng đăng tại cả hai tỉnh/thành nên được tính một lần ở mỗi nhóm.";
            els.overlapNote.textContent = overlapMsg;
            els.overlapNote.classList.remove("hidden");
        } else {
            els.overlapNote.classList.add("hidden");
        }

        // Insufficient salary notice vs A/B chart
        if (result.canCompareSalary) {
            els.insufficientNote.classList.add("hidden");
            els.chartPanel.classList.remove("hidden");
            renderABChart(result);
        } else {
            els.chartPanel.classList.add("hidden");
            els.insufficientNote.classList.remove("hidden");

            var missingSides = [];
            if (result.sideA.medianSalaryVndMonth === null) missingSides.push(result.sideA.label);
            if (result.sideB.medianSalaryVndMonth === null) missingSides.push(result.sideB.label);
            els.insufficientDetail.textContent =
                " Không có tin tuyển dụng công bố lương VND/tháng bằng số cho: " +
                missingSides.join(" và ") +
                ". Số lượng tin phù hợp và xếp hạng kỹ năng bên dưới vẫn được giữ nguyên.";
        }

        renderSidePanel(result.sideA, false);
        renderSidePanel(result.sideB, true);
    }

    function executeComparison() {
        var query = validateAndBuildQuery();
        if (!query) return;

        // Future Flask integration: replace with fetch('/api/compare?...') or SSR payload
        var result = Data.getComparisonData(query);
        renderResults(result);
    }

    function bindEvents() {
        els.tabs.forEach(function (tab, index) {
            tab.addEventListener("click", function () {
                var mode = tab.getAttribute("data-mode");
                if (mode !== activeMode) {
                    setMode(mode, true);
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
                    setMode(targetTab.getAttribute("data-mode"), true);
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
        populateAllSelectors();
        bindEvents();
        setMode("roles", true);
    });
})(window);
