/**
 * IT Career Lens — Page 2: Salary Lookup & Supporting Charts Controller
 *
 * Future Flask Integration Point (example contract, not a required existing backend contract):
 *   1) POST /api/salary/predict
 *      Request JSON: {
 *        job_role_code: string,           // required
 *        province_id: string | null,      // null when "Tất cả tỉnh/thành" (unspecified)
 *        experience_years: number | null  // null when blank; 0 is a valid value
 *      }
 *      Response JSON: { supported: boolean, salary_midpoint_vnd_month: number }
 *   2) GET /api/salary/experience-series?job_role_code=...&province_id=...
 *   3) GET /api/salary/top-provinces?job_role_code=...&experience_years=...
 *
 * Note: A future ML model requiring all features needs explicit backend support
 * for omitted province_id or experience_years. This frontend preserves null
 * without substituting a default province or year count.
 */
(function (global) {
    "use strict";

    var Data = global.ITCareerLensData;
    var els = {};

    var chartState = {
        seriesData: null,
        geometry: [],
        hoveredIdx: -1
    };

    function cacheElements() {
        els.form = document.getElementById("salary-form");
        els.roleSelect = document.getElementById("salary-role");
        els.provinceSelect = document.getElementById("salary-province");
        els.expInput = document.getElementById("salary-experience");

        els.errRole = document.getElementById("error-salary-role");
        els.errExp = document.getElementById("error-salary-experience");

        els.stateInitial = document.getElementById("salary-state-initial");
        els.stateResult = document.getElementById("salary-state-result");
        els.stateUnsupported = document.getElementById("salary-state-unsupported");

        els.predictedValue = document.getElementById("predicted-salary-value");
        els.capNotice = document.getElementById("salary-cap-notice");
        els.resultRole = document.getElementById("result-role");
        els.resultProvince = document.getElementById("result-province");
        els.resultExperience = document.getElementById("result-experience");

        els.unsupportedHeading = document.getElementById("unsupported-heading");
        els.unsupportedReason = document.getElementById("unsupported-reason");
        els.unsupportedRole = document.getElementById("unsupported-role");
        els.unsupportedProvince = document.getElementById("unsupported-province");
        els.unsupportedExperience = document.getElementById("unsupported-experience");

        // Charts below result
        els.chartsWrapper = document.getElementById("salary-charts-wrapper");
        els.chartsContext = document.getElementById("salary-charts-context");

        // Chart A: Line chart
        els.expChartScope = document.getElementById("exp-chart-scope");
        els.expChartEmpty = document.getElementById("exp-chart-empty");
        els.expChartEmptyText = document.getElementById("exp-chart-empty-text");
        els.expChartContent = document.getElementById("exp-chart-content");
        els.expLegendMarker = document.getElementById("exp-legend-marker");
        els.expLegendMarkerText = document.getElementById("exp-legend-marker-text");
        els.expChartNote = document.getElementById("exp-chart-note");
        els.expCanvas = document.getElementById("exp-line-canvas");
        els.expReadout = document.getElementById("exp-chart-readout");
        els.expCaption = document.getElementById("exp-chart-caption");
        els.expTableBody = document.getElementById("exp-table-body");

        // Chart B: Top 5 Provinces horizontal bar chart
        els.provChartScope = document.getElementById("prov-chart-scope");
        els.provChartEmpty = document.getElementById("prov-chart-empty");
        els.provChartEmptyText = document.getElementById("prov-chart-empty-text");
        els.provChartContent = document.getElementById("prov-chart-content");
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function populateSelects() {
        var options = Data.getFilterOptions();

        options.jobRoles.forEach(function (role) {
            var opt = document.createElement("option");
            opt.value = role.code;
            opt.textContent = role.name;
            els.roleSelect.appendChild(opt);
        });

        options.provinces.forEach(function (prov) {
            var opt = document.createElement("option");
            opt.value = prov.id;
            opt.textContent = prov.name;
            els.provinceSelect.appendChild(opt);
        });
    }

    function setFieldError(inputEl, errorEl, message) {
        if (message) {
            inputEl.classList.add("is-invalid");
            inputEl.setAttribute("aria-invalid", "true");
            errorEl.textContent = message;
            errorEl.classList.remove("hidden");
        } else {
            inputEl.classList.remove("is-invalid");
            inputEl.removeAttribute("aria-invalid");
            errorEl.textContent = "";
            errorEl.classList.add("hidden");
        }
    }

    function formatYearsNumber(years) {
        return Number.isInteger(years) ? String(years) : Data.formatDecimal(years, 1);
    }

    function formatExperienceDisplay(years) {
        if (years === null || years === undefined) {
            return "Không lọc theo kinh nghiệm";
        }
        if (years === 0) {
            return "0 năm (Chưa có kinh nghiệm)";
        }
        return formatYearsNumber(years) + " năm";
    }

    function showSummaryState(which) {
        els.stateInitial.classList.toggle("hidden", which !== "initial");
        els.stateResult.classList.toggle("hidden", which !== "result");
        els.stateUnsupported.classList.toggle("hidden", which !== "unsupported");
    }

    /**
     * Validates the lookup form.
     * - job_role_code: required
     * - province_id: optional ("" -> null, meaning "Tất cả tỉnh/thành")
     * - experience_years: optional ("" -> null; validated 0..40 ONLY when filled; 0 is valid)
     *
     * Future Flask integration: server-side form/API validation must enforce the exact same
     * 0 to 40 inclusive years-of-experience range before running prediction or SQLite queries.
     */
    function validateForm() {
        var valid = true;
        var firstInvalid = null;
        var modelConfig = Data.getSalaryModelConfig();
        var minExp = modelConfig.min_valid_experience_years;
        var maxExp = modelConfig.max_valid_experience_years;

        var roleCode = els.roleSelect.value.trim();
        if (!roleCode) {
            setFieldError(els.roleSelect, els.errRole, "Vui lòng chọn vị trí công việc.");
            valid = false;
            firstInvalid = firstInvalid || els.roleSelect;
        } else {
            setFieldError(els.roleSelect, els.errRole, "");
        }

        var provinceRaw = els.provinceSelect.value.trim();
        var provinceId = provinceRaw === "" ? null : provinceRaw;

        var expRaw = els.expInput.value.trim();
        var expYears = null;
        if (expRaw !== "") {
            var parsed = Number(expRaw);
            if (isNaN(parsed) || !isFinite(parsed) || parsed < minExp || parsed > maxExp) {
                setFieldError(
                    els.expInput,
                    els.errExp,
                    "Vui lòng nhập số năm kinh nghiệm từ 0 đến 40"
                );
                valid = false;
                firstInvalid = firstInvalid || els.expInput;
            } else {
                setFieldError(els.expInput, els.errExp, "");
                expYears = parsed;
            }
        } else {
            setFieldError(els.expInput, els.errExp, "");
        }

        if (!valid && firstInvalid) {
            firstInvalid.focus();
            return null;
        }

        return {
            job_role_code: roleCode,
            province_id: provinceId,
            experience_years: expYears
        };
    }

    /* --------------------------------------------------------------------------
       Chart A: Native Canvas Line Chart — "Lương dự đoán theo kinh nghiệm"
       Plots only supported experience points, breaks line across unavailable gaps,
       and highlights the user-entered year when provided and supported.
       -------------------------------------------------------------------------- */
    function drawExperienceLineChart() {
        var seriesData = chartState.seriesData;
        var canvas = els.expCanvas;
        if (!seriesData || !seriesData.hasAnySupported || !canvas) return;

        var ctx = canvas.getContext("2d");
        var dpr = global.devicePixelRatio || 1;
        var cssWidth = canvas.clientWidth || 580;
        var cssHeight = 290;

        canvas.width = Math.round(cssWidth * dpr);
        canvas.height = Math.round(cssHeight * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, cssWidth, cssHeight);

        var padLeft = 48;
        var padRight = 22;
        var padTop = 26;
        var padBottom = 42;
        var plotW = Math.max(80, cssWidth - padLeft - padRight);
        var plotH = cssHeight - padTop - padBottom;

        var points = seriesData.points;
        var hl = seriesData.highlightedPoint;

        // Determine X-axis max from configured model cap (default 15 years)
        var xMax = seriesData.maxExperienceYears || 15;
        if (hl && hl.supported && hl.years > xMax) {
            xMax = Math.ceil(hl.years);
        }

        // Determine Y-axis max in millions of VND
        var maxMil = 0;
        for (var i = 0; i < points.length; i++) {
            if (points[i].supported) {
                var mil = points[i].salary_midpoint_vnd_month / 1000000;
                if (mil > maxMil) maxMil = mil;
            }
        }
        if (hl && hl.supported) {
            var hlMil = hl.salary_midpoint_vnd_month / 1000000;
            if (hlMil > maxMil) maxMil = hlMil;
        }

        var yStep = maxMil <= 30 ? 5 : maxMil <= 60 ? 10 : 15;
        var yMax = Math.max(yStep * 2, Math.ceil((maxMil * 1.12) / yStep) * yStep);
        var gridLines = Math.round(yMax / yStep);
        if (gridLines > 6) {
            yStep = Math.ceil(yMax / 4 / 5) * 5;
            yMax = yStep * 4;
            gridLines = 4;
        }

        function xForYear(yr) {
            return padLeft + (yr / xMax) * plotW;
        }

        function yForVnd(vnd) {
            var m = vnd / 1000000;
            return padTop + plotH - (m / yMax) * plotH;
        }

        ctx.font = '12px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
        ctx.textBaseline = "middle";

        // Horizontal grid lines & Y-axis numeric labels (triệu đồng/tháng)
        for (var g = 0; g <= gridLines; g++) {
            var yVal = g * yStep;
            var yPos = padTop + plotH - (yVal / yMax) * plotH;

            ctx.beginPath();
            ctx.strokeStyle = g === 0 ? "#C6BFB1" : "#EAE5DB";
            ctx.lineWidth = 1;
            ctx.moveTo(padLeft, Math.round(yPos) + 0.5);
            ctx.lineTo(padLeft + plotW, Math.round(yPos) + 0.5);
            ctx.stroke();

            ctx.fillStyle = "#52616F";
            ctx.textAlign = "right";
            ctx.fillText(Data.formatInt(yVal), padLeft - 10, yPos);
        }

        // X-axis numeric ticks (years); always show 0 and xMax cleanly
        var xTickStep = cssWidth < 460 && xMax > 10 ? 3 : xMax > 12 ? 3 : 1;
        var drawnTicks = {};
        for (var tx = 0; tx <= xMax; tx += xTickStep) {
            drawnTicks[tx] = true;
        }
        drawnTicks[xMax] = true;
        Object.keys(drawnTicks)
            .map(Number)
            .sort(function (a, b) {
                return a - b;
            })
            .forEach(function (tickYr) {
                var xPos = xForYear(tickYr);
                ctx.fillStyle = "#52616F";
                ctx.font = '11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
                ctx.textAlign = tickYr === 0 ? "left" : tickYr === xMax ? "right" : "center";
                ctx.textBaseline = "top";
                ctx.fillText(String(tickYr), xPos, padTop + plotH + 10);
            });

        // Axis unit label at bottom right
        ctx.fillStyle = "#52616F";
        ctx.font = '11px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
        ctx.textAlign = "right";
        ctx.textBaseline = "bottom";
        ctx.fillText("năm", padLeft + plotW, cssHeight - 2);

        // Build geometry array for supported points (plus hovered hit targets)
        chartState.geometry = [];
        for (var pIdx = 0; pIdx < points.length; pIdx++) {
            var pt = points[pIdx];
            var px = xForYear(pt.years);
            var py = pt.supported ? yForVnd(pt.salary_midpoint_vnd_month) : null;
            chartState.geometry.push({
                years: pt.years,
                supported: pt.supported,
                salary_midpoint_vnd_month: pt.salary_midpoint_vnd_month,
                x: px,
                y: py
            });
        }

        // Draw line segments ONLY across consecutive supported points (leaves gaps where unavailable)
        ctx.strokeStyle = "#355C7D";
        ctx.lineWidth = 2.25;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";

        var inSegment = false;
        ctx.beginPath();
        for (var s = 0; s < chartState.geometry.length; s++) {
            var gPt = chartState.geometry[s];
            if (gPt.supported) {
                if (!inSegment) {
                    ctx.moveTo(gPt.x, gPt.y);
                    inSegment = true;
                } else {
                    ctx.lineTo(gPt.x, gPt.y);
                }
            } else {
                inSegment = false;
            }
        }
        ctx.stroke();

        // Vertical reference guide for highlighted user-entered year (if supported)
        var hasHighlightedMarker = Boolean(hl && hl.supported);
        var hlX = hasHighlightedMarker ? xForYear(hl.years) : null;
        var hlY = hasHighlightedMarker ? yForVnd(hl.salary_midpoint_vnd_month) : null;

        if (hasHighlightedMarker) {
            ctx.beginPath();
            ctx.setLineDash([4, 3]);
            ctx.strokeStyle = "#9B422B";
            ctx.lineWidth = 1.25;
            ctx.moveTo(Math.round(hlX) + 0.5, padTop);
            ctx.lineTo(Math.round(hlX) + 0.5, padTop + plotH);
            ctx.stroke();
            ctx.setLineDash([]);
        }

        // Hover guide if hovering a point
        if (chartState.hoveredIdx >= 0 && chartState.hoveredIdx < chartState.geometry.length) {
            var hov = chartState.geometry[chartState.hoveredIdx];
            if (hov.supported) {
                ctx.beginPath();
                ctx.setLineDash([2, 3]);
                ctx.strokeStyle = "#B0A798";
                ctx.lineWidth = 1;
                ctx.moveTo(Math.round(hov.x) + 0.5, padTop);
                ctx.lineTo(Math.round(hov.x) + 0.5, padTop + plotH);
                ctx.stroke();
                ctx.setLineDash([]);
            }
        }

        // Draw markers & readable point labels for supported series points
        var labelEvery = cssWidth < 460 ? 3 : xMax > 12 ? 3 : 2;
        for (var k = 0; k < chartState.geometry.length; k++) {
            var item = chartState.geometry[k];
            if (!item.supported) continue;

            var isHovered = k === chartState.hoveredIdx;
            var matchesHighlighted = hasHighlightedMarker && Math.abs(item.years - hl.years) < 0.001;

            if (!matchesHighlighted) {
                ctx.beginPath();
                ctx.arc(item.x, item.y, isHovered ? 5 : 3.5, 0, Math.PI * 2);
                ctx.fillStyle = isHovered ? "#355C7D" : "#FFFEFB";
                ctx.fill();
                ctx.lineWidth = 2;
                ctx.strokeStyle = "#355C7D";
                ctx.stroke();

                // Show readable point values at clean intervals or on hover (avoid colliding with highlighted marker)
                var nearHighlight = hasHighlightedMarker && Math.abs(item.x - hlX) < 38;
                if ((isHovered || k % labelEvery === 0 || k === chartState.geometry.length - 1) && !nearHighlight) {
                    ctx.fillStyle = isHovered ? "#182C42" : "#52616F";
                    ctx.font = isHovered
                        ? '600 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif'
                        : '500 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
                    ctx.textAlign = "center";
                    ctx.textBaseline = "bottom";
                    ctx.fillText(Data.formatVndToMillions(item.salary_midpoint_vnd_month), item.x, item.y - 7);
                }
            }
        }

        // Draw prominent accent marker for user-entered experience point
        if (hasHighlightedMarker) {
            ctx.beginPath();
            ctx.arc(hlX, hlY, 7.5, 0, Math.PI * 2);
            ctx.fillStyle = "#FFFEFB";
            ctx.fill();

            ctx.beginPath();
            ctx.arc(hlX, hlY, 5.5, 0, Math.PI * 2);
            ctx.fillStyle = "#9B422B";
            ctx.fill();

            ctx.fillStyle = "#9B422B";
            ctx.font = '700 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
            ctx.textAlign = hlX < padLeft + 36 ? "left" : hlX > padLeft + plotW - 36 ? "right" : "center";
            ctx.textBaseline = "bottom";
            ctx.fillText(
                Data.formatVndToMillions(hl.salary_midpoint_vnd_month) + " tr",
                hlX,
                hlY - 10
            );
        }

        updateExperienceReadout();
    }

    function updateExperienceReadout() {
        var seriesData = chartState.seriesData;
        if (!seriesData || !seriesData.hasAnySupported) return;

        if (chartState.hoveredIdx >= 0 && chartState.hoveredIdx < chartState.geometry.length) {
            var hov = chartState.geometry[chartState.hoveredIdx];
            if (hov.supported) {
                els.expReadout.innerHTML =
                    "<span>Mốc <strong>" +
                    hov.years +
                    " năm kinh nghiệm</strong></span><span>Lương dự đoán: <strong>" +
                    Data.formatVndToMillions(hov.salary_midpoint_vnd_month) +
                    " triệu đồng/tháng</strong></span>";
            } else {
                els.expReadout.innerHTML =
                    "<span>Mốc <strong>" +
                    hov.years +
                    " năm kinh nghiệm</strong></span><span><strong>Chưa có dự đoán</strong></span>";
            }
            return;
        }

        var hl = seriesData.highlightedPoint;
        if (hl && hl.supported) {
            var pointLabel = hl.isCapped
                ? "Mốc ước tính áp dụng: <strong>" +
                    formatYearsNumber(hl.years) +
                    " năm</strong> (nhập " +
                    formatYearsNumber(hl.submittedYears) +
                    " năm)"
                : "Điểm đã chọn: <strong>" + formatYearsNumber(hl.years) + " năm</strong>";
            els.expReadout.innerHTML =
                "<span>" +
                pointLabel +
                "</span><span>Lương dự đoán: <strong>" +
                Data.formatVndToMillions(hl.salary_midpoint_vnd_month) +
                " triệu đồng/tháng</strong></span>";
            return;
        }

        // Summarize first and last supported point
        var firstSup = null;
        var lastSup = null;
        for (var i = 0; i < seriesData.points.length; i++) {
            if (seriesData.points[i].supported) {
                if (!firstSup) firstSup = seriesData.points[i];
                lastSup = seriesData.points[i];
            }
        }
        if (firstSup && lastSup) {
            els.expReadout.innerHTML =
                "<span>Mốc " +
                firstSup.years +
                " năm: <strong>" +
                Data.formatVndToMillions(firstSup.salary_midpoint_vnd_month) +
                " triệu đồng/tháng</strong></span><span>Mốc " +
                lastSup.years +
                " năm: <strong>" +
                Data.formatVndToMillions(lastSup.salary_midpoint_vnd_month) +
                " triệu đồng/tháng</strong></span>";
        }
    }

    function renderExperienceChartSection(seriesData) {
        chartState.seriesData = seriesData;
        chartState.hoveredIdx = -1;

        els.expChartScope.textContent =
            seriesData.job_role_name +
            " · " +
            seriesData.province_name +
            " · Trục ngang: số năm kinh nghiệm, trục dọc: triệu đồng/tháng (Dữ liệu minh họa)";

        if (!seriesData.hasAnySupported) {
            els.expChartEmpty.classList.remove("hidden");
            els.expChartContent.classList.add("hidden");
            els.expChartEmptyText.textContent =
                "Chưa có dự đoán theo các mốc kinh nghiệm cho " +
                seriesData.job_role_name +
                " tại " +
                seriesData.province_name +
                ". Bạn vẫn có thể xem xếp hạng tỉnh/thành tuyển dụng bên cạnh.";
            return;
        }

        els.expChartEmpty.classList.add("hidden");
        els.expChartContent.classList.remove("hidden");

        // Highlighted point legend visibility
        var hl = seriesData.highlightedPoint;
        if (hl && hl.supported) {
            els.expLegendMarker.classList.remove("hidden");
            els.expLegendMarkerText.textContent = hl.isCapped
                ? "Mốc ước tính áp dụng (" + formatYearsNumber(hl.years) + " năm)"
                : "Điểm bạn nhập (" + formatYearsNumber(hl.years) + " năm)";
        } else {
            els.expLegendMarker.classList.add("hidden");
        }

        // Gap / unavailable point / cap notes
        var notes = [];
        if (hl && hl.supported && hl.isCapped) {
            notes.push(
                "Điểm đánh dấu trên biểu đồ đặt tại mốc " +
                    formatYearsNumber(hl.years) +
                    " năm (giới hạn ước tính của mô hình cho giá trị " +
                    formatYearsNumber(hl.submittedYears) +
                    " năm bạn đã nhập)."
            );
        }
        if (seriesData.hasGaps) {
            notes.push("Đoạn ngắt trên đường biểu diễn thể hiện các mốc kinh nghiệm chưa có dự đoán.");
        }
        if (hl && !hl.supported) {
            notes.push(
                "Mốc " + formatYearsNumber(hl.years) + " năm chưa có dự đoán nên không đánh dấu trên đường."
            );
        }
        if (notes.length > 0) {
            els.expChartNote.textContent = notes.join(" ");
            els.expChartNote.classList.remove("hidden");
        } else {
            els.expChartNote.classList.add("hidden");
        }

        // Accessible table & figcaption text equivalent
        var tableRows = "";
        var summaryParts = [];
        var capYears = seriesData.maxExperienceYears || 15;
        for (var i = 0; i < seriesData.points.length; i++) {
            var pt = seriesData.points[i];
            var salText = pt.supported
                ? Data.formatVndToMillions(pt.salary_midpoint_vnd_month)
                : "Chưa có dự đoán";
            var isMarkedRow = Boolean(hl && hl.supported && Math.abs(pt.years - hl.years) < 0.001);
            var rowLabel = pt.years + " năm" + (isMarkedRow && hl.isCapped ? " (mốc ước tính áp dụng)" : "");
            tableRows +=
                "<tr><td>" +
                (isMarkedRow ? "<strong>" + escapeHtml(rowLabel) + "</strong>" : escapeHtml(rowLabel)) +
                '</td><td class="col-num">' +
                (isMarkedRow ? "<strong>" + escapeHtml(salText) + "</strong>" : escapeHtml(salText)) +
                "</td></tr>";
            summaryParts.push(
                pt.years + " năm: " + (pt.supported ? salText + " triệu đồng/tháng" : "chưa có dự đoán")
            );
        }

        // Append user-entered non-integer or out-of-range point to table if supported
        if (hl && hl.supported && (!Number.isInteger(hl.years) || hl.years > capYears)) {
            var hlSalText = Data.formatVndToMillions(hl.salary_midpoint_vnd_month);
            tableRows +=
                "<tr><td><strong>" +
                formatYearsNumber(hl.years) +
                ' năm (đã nhập)</strong></td><td class="col-num"><strong>' +
                escapeHtml(hlSalText) +
                "</strong></td></tr>";
            summaryParts.push(
                "Mốc đã nhập " + formatYearsNumber(hl.years) + " năm: " + hlSalText + " triệu đồng/tháng"
            );
        }

        els.expTableBody.innerHTML = tableRows;
        els.expCaption.textContent =
            "Biểu đồ đường lương dự đoán theo kinh nghiệm cho " +
            seriesData.job_role_name +
            " tại " +
            seriesData.province_name +
            ". " +
            summaryParts.join("; ") +
            ".";
        els.expCanvas.setAttribute(
            "aria-label",
            "Biểu đồ đường lương dự đoán theo kinh nghiệm cho " +
                seriesData.job_role_name +
                " tại " +
                seriesData.province_name +
                "."
        );

        drawExperienceLineChart();
    }

    /* --------------------------------------------------------------------------
       Chart B: Horizontal Bar Chart — "Top 5 tỉnh/thành theo số tin tuyển dụng"
       Ranks across all provinces; applies optional experience filter.
       -------------------------------------------------------------------------- */
    function renderTopProvincesSection(provData, selectedProvinceId) {
        var expText =
            provData.experience_years === null
                ? "tất cả mức kinh nghiệm"
                : formatYearsNumber(provData.experience_years) + " năm kinh nghiệm";

        els.provChartScope.textContent =
            "Vị trí " +
            provData.job_role_name +
            " (" +
            expText +
            ") · Xếp hạng trên toàn bộ tỉnh/thành dù có chọn tỉnh/thành cụ thể ở bộ lọc (" +
            provData.dateRangeLabel +
            ").";

        if (!provData.items || provData.items.length === 0) {
            els.provChartEmpty.classList.remove("hidden");
            els.provChartContent.innerHTML = "";
            els.provChartEmptyText.textContent =
                "Không có tin tuyển dụng nào cho vị trí " +
                provData.job_role_name +
                " với điều kiện " +
                expText +
                " trong kỳ dữ liệu.";
            return;
        }

        els.provChartEmpty.classList.add("hidden");

        var maxCount = 0;
        for (var m = 0; m < provData.items.length; m++) {
            if (provData.items[m].totalPostings > maxCount) maxCount = provData.items[m].totalPostings;
        }

        var html =
            '<ol class="salary-prov-list" aria-label="Top tỉnh/thành có nhiều tin tuyển dụng nhất cho vị trí ' +
            escapeHtml(provData.job_role_name) +
            '">';

        for (var i = 0; i < provData.items.length; i++) {
            var row = provData.items[i];
            var pct =
                row.totalPostings > 0 && maxCount > 0
                    ? Math.min(100, Math.max(2, (row.totalPostings / maxCount) * 100))
                    : 0;
            var isSelectedProv = selectedProvinceId !== null && selectedProvinceId === row.id;

            var salaryHtml;
            if (row.medianSalaryVndMonth === null || row.salarySampleCount === 0) {
                salaryHtml =
                    '<span class="salary-prov-median--missing">Lương công bố trung vị: Chưa có dữ liệu lương</span>' +
                    "<span>0 tin có lương</span>";
            } else {
                salaryHtml =
                    '<span>Lương công bố trung vị: <span class="salary-prov-median">' +
                    Data.formatVndToMillions(row.medianSalaryVndMonth) +
                    " triệu đồng/tháng</span></span>" +
                    "<span>" +
                    Data.formatInt(row.salarySampleCount) +
                    " tin có lương</span>";
            }

            html +=
                '<li class="salary-prov-row' +
                (isSelectedProv ? " is-selected-province" : "") +
                '">' +
                '<div class="salary-prov-top">' +
                '<span class="salary-prov-name" title="' +
                escapeHtml(row.name) +
                '">' +
                escapeHtml(row.name) +
                (isSelectedProv ? ' <span class="bar-filter-note">(đang chọn)</span>' : "") +
                "</span>" +
                '<div class="bar-track" aria-hidden="true">' +
                '<div class="bar-fill' +
                (isSelectedProv ? " bar-fill--accent" : "") +
                '" style="width:' +
                pct.toFixed(1) +
                '%"></div>' +
                "</div>" +
                '<span class="salary-prov-count">' +
                Data.formatInt(row.totalPostings) +
                " tin</span>" +
                "</div>" +
                '<div class="salary-prov-meta">' +
                salaryHtml +
                "</div>" +
                "</li>";
        }

        html += "</ol>";
        els.provChartContent.innerHTML = html;
    }

    /* --------------------------------------------------------------------------
       Form Submission: Refresh summary + both charts from the same filters
       -------------------------------------------------------------------------- */
    function handleSubmit(evt) {
        evt.preventDefault();
        var payload = validateForm();
        if (!payload) return;

        var selectedRoleLabel = els.roleSelect.options[els.roleSelect.selectedIndex].textContent;
        var provinceDisplay =
            payload.province_id === null
                ? "Tất cả tỉnh/thành"
                : els.provinceSelect.options[els.provinceSelect.selectedIndex].textContent;
        var expDisplay = formatExperienceDisplay(payload.experience_years);

        // Configurable model experience cap (mock default: 15 years).
        // Future Flask integration: read cap from backend config for the selected model/scope.
        var modelConfig = Data.getSalaryModelConfig();
        var modelCap = modelConfig.max_experience_years;
        var submittedExp = payload.experience_years;
        var isCapped = submittedExp !== null && submittedExp > modelCap;
        var effectiveExpForModel = isCapped ? modelCap : submittedExp;

        // 1. Primary predicted salary summary (uses capped experience for model prediction;
        //    preserves original input value in the form and preserves null when blank)
        // Future Flask integration: replace with fetch('/api/salary/predict', { method: 'POST', ... })
        var response = Data.predictSalaryMock({
            job_role_code: payload.job_role_code,
            province_id: payload.province_id,
            experience_years: effectiveExpForModel,
            max_experience_years: modelCap
        });

        if (!response.supported) {
            els.capNotice.classList.add("hidden");
            els.capNotice.textContent = "";
            els.unsupportedHeading.textContent = response.message || "Chưa có dự đoán cho lựa chọn này";
            els.unsupportedReason.textContent = response.reason ? " — " + response.reason : "";
            els.unsupportedRole.textContent = selectedRoleLabel;
            els.unsupportedProvince.textContent = provinceDisplay;
            els.unsupportedExperience.textContent = expDisplay;
            showSummaryState("unsupported");
        } else {
            els.predictedValue.textContent = Data.formatVndToMillions(response.salary_midpoint_vnd_month);
            els.resultRole.textContent = response.job_role_name || selectedRoleLabel;
            els.resultProvince.textContent = response.province_name || provinceDisplay;
            els.resultExperience.textContent = expDisplay;

            if (isCapped) {
                els.capNotice.textContent =
                    "Bạn nhập " +
                    formatYearsNumber(submittedExp) +
                    " năm kinh nghiệm. Mức lương tham khảo được ước tính tại mốc " +
                    formatYearsNumber(modelCap) +
                    " năm.";
                els.capNotice.classList.remove("hidden");
            } else {
                els.capNotice.textContent = "";
                els.capNotice.classList.add("hidden");
            }

            showSummaryState("result");
        }

        // 2. Refresh both supporting charts:
        //    - Chart A (model line chart) marks the effective capped prediction point (e.g. 15 years)
        //    - Chart B (Top 5 provinces from job postings) uses the ORIGINAL submitted experience (e.g. 25 years)
        els.chartsWrapper.classList.remove("hidden");
        els.chartsContext.textContent =
            selectedRoleLabel + " · " + provinceDisplay + " · " + expDisplay;

        var seriesData = Data.getSalaryExperienceSeries({
            job_role_code: payload.job_role_code,
            province_id: payload.province_id,
            selected_experience_years: submittedExp,
            max_experience_years: modelCap
        });
        renderExperienceChartSection(seriesData);

        var topProvincesData = Data.getSalaryTopProvinces({
            job_role_code: payload.job_role_code,
            experience_years: submittedExp
        });
        renderTopProvincesSection(topProvincesData, payload.province_id);
    }

    function bindEvents() {
        els.form.addEventListener("submit", handleSubmit);

        els.roleSelect.addEventListener("change", function () {
            if (els.roleSelect.value) setFieldError(els.roleSelect, els.errRole, "");
        });

        els.expInput.addEventListener("input", function () {
            setFieldError(els.expInput, els.errExp, "");
        });

        // Interactive pointer hover on experience line chart
        els.expCanvas.addEventListener("mousemove", function (evt) {
            if (!chartState.geometry.length) return;
            var rect = els.expCanvas.getBoundingClientRect();
            var x = evt.clientX - rect.left;
            var closestIdx = -1;
            var minDist = Infinity;
            for (var i = 0; i < chartState.geometry.length; i++) {
                var dist = Math.abs(chartState.geometry[i].x - x);
                if (dist < minDist) {
                    minDist = dist;
                    closestIdx = i;
                }
            }
            if (closestIdx !== chartState.hoveredIdx) {
                chartState.hoveredIdx = closestIdx;
                drawExperienceLineChart();
            }
        });

        els.expCanvas.addEventListener("mouseleave", function () {
            if (chartState.hoveredIdx !== -1) {
                chartState.hoveredIdx = -1;
                drawExperienceLineChart();
            }
        });

        var resizeTimer = null;
        global.addEventListener("resize", function () {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(function () {
                if (chartState.seriesData && chartState.seriesData.hasAnySupported) {
                    drawExperienceLineChart();
                }
            }, 120);
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        cacheElements();
        populateSelects();
        bindEvents();
    });
})(window);
