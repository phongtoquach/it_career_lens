(() => {
    "use strict";

    const byId = (id) => document.getElementById(id);
    const form = byId("salary-form");
    const submitButton = form.querySelector('button[type="submit"]');
    const role = byId("salary-role");
    const roleError = byId("salary-role-error");
    const province = byId("salary-province");
    const skillPicker = byId("salary-skill-picker");
    const skillInput = byId("salary-skill-input");
    const skillOptions = byId("salary-skill-options");
    const skillStatus = byId("salary-skill-status");
    const chips = byId("salary-skill-chips");
    const result = byId("salary-result");
    const experienceContent = byId("salary-experience-content");
    const provinceList = byId("salary-provinces-list");
    const canvas = byId("exp-line-canvas");
    const readout = byId("exp-chart-readout");
    const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });
    const moneyFormat = new Intl.NumberFormat("vi-VN", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 2,
    });
    const money = (vnd) => moneyFormat.format(vnd / 1000000);

    let skills = [];
    const selectedSkills = new Map();
    let visibleSkills = [];
    let activeOption = -1;
    let skillRequest;
    let predictionRequest;
    let series;
    let hoverIndex = -1;

    function element(tag, className, label) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (label !== undefined) node.textContent = label;
        return node;
    }

    async function fetchData(url, options) {
        const response = await fetch(url, {
            ...options,
            cache: "no-store",
            headers: { Accept: "application/json", ...options.headers },
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) {
            throw new Error(data?.error || "Không tải được dữ liệu. Vui lòng thử lại.");
        }
        return data;
    }

    function normalizeSearch(text) {
        return text.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");
    }

    function closeSkills() {
        skillOptions.classList.add("hidden");
        skillInput.setAttribute("aria-expanded", "false");
        skillInput.removeAttribute("aria-activedescendant");
        activeOption = -1;
    }

    function renderChips() {
        chips.replaceChildren();
        for (const skill of selectedSkills.values()) {
            const button = element("button", "salary-skill-chip", skill.name + " ×");
            button.type = "button";
            button.setAttribute("aria-label", "Bỏ kỹ năng " + skill.name);
            button.addEventListener("click", () => {
                selectedSkills.delete(skill.slug);
                renderChips();
                skillInput.focus();
                showSkills();
            });
            chips.append(button);
        }
    }

    function chooseSkill(skill) {
        selectedSkills.set(skill.slug, skill);
        renderChips();
        skillInput.value = "";
        skillInput.focus();
        showSkills();
    }

    function showSkills() {
        const query = normalizeSearch(skillInput.value.trim());
        visibleSkills = skills.filter((skill) => {
            return !selectedSkills.has(skill.slug) &&
                (normalizeSearch(skill.name).includes(query) || normalizeSearch(skill.slug).includes(query));
        }).slice(0, 10);
        closeSkills();
        skillOptions.replaceChildren();
        if (visibleSkills.length === 0) {
            skillStatus.textContent = query ? "Không tìm thấy kỹ năng phù hợp." : "Không còn kỹ năng để gợi ý.";
            return;
        }
        skillStatus.textContent = query ? "" : "Kỹ năng được nhắc đến nhiều nhất cho vị trí này.";
        visibleSkills.forEach((skill, index) => {
            const option = element("li", "salary-skill-option", skill.name);
            option.id = "salary-skill-option-" + index;
            option.setAttribute("role", "option");
            option.setAttribute("aria-selected", "false");
            option.addEventListener("pointerdown", (event) => event.preventDefault());
            option.addEventListener("click", () => chooseSkill(skill));
            skillOptions.append(option);
        });
        skillOptions.classList.remove("hidden");
        skillInput.setAttribute("aria-expanded", "true");
    }

    async function loadSkills() {
        skillRequest?.abort();
        const controller = new AbortController();
        skillRequest = controller;
        closeSkills();
        skills = [];
        skillInput.disabled = true;
        skillInput.value = "";
        if (!role.value) {
            selectedSkills.clear();
            renderChips();
            skillInput.placeholder = "Chọn vị trí công việc trước";
            skillStatus.textContent = "";
            submitButton.disabled = false;
            return;
        }

        submitButton.disabled = true;
        skillInput.placeholder = "Đang tải kỹ năng…";
        skillStatus.textContent = "Đang tải kỹ năng…";
        try {
            const url = new URL(form.dataset.skillsUrl, window.location.href);
            url.searchParams.set("job_role_code", role.value);
            const data = await fetchData(url, { signal: controller.signal });
            if (controller.signal.aborted) return;
            skills = data.items;
            const allowed = new Map(skills.map((skill) => [skill.slug, skill]));
            for (const slug of selectedSkills.keys()) {
                if (allowed.has(slug)) selectedSkills.set(slug, allowed.get(slug));
                else selectedSkills.delete(slug);
            }
            renderChips();
            skillInput.disabled = skills.length === 0;
            skillInput.placeholder = skills.length ? "Tìm và chọn kỹ năng" : "Chưa có kỹ năng phù hợp";
            skillStatus.textContent = skills.length ? "Có thể chọn nhiều kỹ năng." : "";
        } catch (error) {
            if (controller.signal.aborted) return;
            selectedSkills.clear();
            renderChips();
            skillInput.placeholder = "Không tải được kỹ năng";
            skillStatus.replaceChildren(document.createTextNode(error.message + " "));
            const retry = element("button", "btn", "Tải lại kỹ năng");
            retry.type = "button";
            retry.addEventListener("click", loadSkills);
            skillStatus.append(retry);
        } finally {
            if (!controller.signal.aborted) submitButton.disabled = false;
        }
    }

    skillInput.addEventListener("focus", showSkills);
    skillInput.addEventListener("click", showSkills);
    skillInput.addEventListener("input", showSkills);
    skillInput.addEventListener("blur", closeSkills);
    skillInput.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeSkills();
        if (event.key === "Enter") {
            event.preventDefault();
            if (activeOption >= 0) chooseSkill(visibleSkills[activeOption]);
        }
        if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
        event.preventDefault();
        if (skillOptions.classList.contains("hidden")) showSkills();
        if (!visibleSkills.length) return;
        const step = event.key === "ArrowDown" ? 1 : -1;
        activeOption = activeOption === -1 && step === -1
            ? visibleSkills.length - 1
            : (activeOption + step + visibleSkills.length) % visibleSkills.length;
        Array.from(skillOptions.children).forEach((option, index) => {
            option.setAttribute("aria-selected", String(index === activeOption));
        });
        const option = skillOptions.children[activeOption];
        skillInput.setAttribute("aria-activedescendant", option.id);
        option.scrollIntoView({ block: "nearest" });
    });
    document.addEventListener("pointerdown", (event) => {
        if (!skillPicker.contains(event.target)) closeSkills();
    });
    function setRoleError(show) {
        roleError.classList.toggle("hidden", !show);
        role.classList.toggle("is-invalid", show);
        if (show) role.setAttribute("aria-invalid", "true");
        else role.removeAttribute("aria-invalid");
    }

    role.addEventListener("change", () => {
        if (role.value) setRoleError(false);
        loadSkills();
    });

    function renderPrediction(data, labels) {
        byId("predicted-salary-value").textContent = money(data.salary_vnd_month);
        byId("predicted-salary-range").textContent =
            money(data.range_min_vnd_month) + " – " + money(data.range_max_vnd_month) + " triệu đồng/tháng";
        const capped = data.submitted_years !== data.effective_years;
        const capNotice = byId("salary-cap-notice");
        capNotice.classList.toggle("hidden", !capped);
        if (capped) {
            capNotice.textContent = "Đã dùng mốc " + number.format(data.effective_years) +
                " năm cho giá trị bạn nhập (" + number.format(data.submitted_years) + " năm).";
        }
        const description = [
            ["Vị trí công việc", data.role_name],
            ["Tỉnh/thành", data.province_name],
            ["Kinh nghiệm", data.effective_years === null ? "Để trống" : number.format(data.effective_years) + " năm"],
            ["Cấp bậc", labels.level],
            ["Trình độ học vấn", labels.education],
            ["Kỹ năng", labels.skills],
        ];
        byId("salary-result-filters").replaceChildren(...description.map(([label, value]) => {
            const row = element("div");
            row.append(element("dt", "", label), element("dd", "", value));
            return row;
        }));
        result.classList.remove("hidden");
    }

    function drawExperience() {
        if (!series || !canvas.clientWidth) return;
        const width = canvas.clientWidth;
        const height = 290;
        const dpr = window.devicePixelRatio || 1;
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
        const ctx = canvas.getContext("2d");
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        const left = 47;
        const right = width - 17;
        const top = 24;
        const bottom = height - 45;
        const maxYears = series.max_experience_years || 1;
        const maxSalary = Math.max(...series.points.map((point) => point.salary_vnd_month)) / 1000000;
        const yStep = Math.max(1, Math.ceil(maxSalary * 1.1 / 4));
        const x = (years) => left + years / maxYears * (right - left);
        const y = (vnd) => bottom - vnd / 1000000 / (4 * yStep) * (bottom - top);

        ctx.font = "12px system-ui, sans-serif";
        ctx.textBaseline = "middle";
        ctx.textAlign = "right";
        ctx.fillStyle = "#52616f";
        for (let i = 0; i <= 4; i++) {
            const value = i * yStep;
            const line = y(value * 1000000);
            ctx.strokeStyle = "#e3ddd1";
            ctx.beginPath();
            ctx.moveTo(left, line);
            ctx.lineTo(right, line);
            ctx.stroke();
            ctx.fillText(number.format(value), left - 7, line);
        }
        ctx.textAlign = "center";
        const xStep = Math.max(1, Math.ceil(maxYears / (width < 420 ? 5 : 10)));
        for (let year = 0; year < maxYears - xStep / 2; year += xStep) {
            ctx.fillText(number.format(year), x(year), bottom + 16);
        }
        ctx.fillText(number.format(series.max_experience_years), x(series.max_experience_years), bottom + 16);
        ctx.fillText("Năm kinh nghiệm", (left + right) / 2, height - 8);

        ctx.beginPath();
        ctx.strokeStyle = "#355c7d";
        ctx.lineJoin = "round";
        ctx.lineWidth = 2.5;
        series.points.forEach((point, index) => {
            const px = x(point.years);
            const py = y(point.salary_vnd_month);
            if (index === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
        });
        ctx.stroke();
        series.points.forEach((point, index) => {
            const selected = point.years === series.effective_years;
            ctx.beginPath();
            ctx.fillStyle = selected ? "#9b422b" : "#355c7d";
            ctx.arc(x(point.years), y(point.salary_vnd_month), selected || index === hoverIndex ? 5 : 3, 0, Math.PI * 2);
            ctx.fill();
        });
    }

    function renderExperience(data) {
        series = data;
        hoverIndex = -1;
        byId("salary-experience-scope").textContent = data.role_name + " · " + data.province_name +
            " · Lương theo từng mốc kinh nghiệm (triệu đồng/tháng).";
        byId("exp-table-body").replaceChildren(...data.points.map((point) => {
            const row = element("tr");
            row.append(
                element("td", "", number.format(point.years) + " năm" +
                    (point.years === data.effective_years ? " (mốc tra cứu)" : "")),
                element("td", "col-num", money(point.salary_vnd_month)),
            );
            return row;
        }));
        experienceContent.classList.remove("hidden");
        canvas.dispatchEvent(new Event("pointerleave"));
    }

    canvas.addEventListener("pointermove", (event) => {
        if (!series) return;
        const plotWidth = canvas.clientWidth - 64;
        const years = (event.offsetX - 47) / plotWidth * series.max_experience_years;
        let closest = 0;
        series.points.forEach((point, index) => {
            if (Math.abs(point.years - years) < Math.abs(series.points[closest].years - years)) closest = index;
        });
        if (hoverIndex === closest) return;
        hoverIndex = closest;
        const point = series.points[hoverIndex];
        readout.textContent = number.format(point.years) + " năm · " + money(point.salary_vnd_month) + " triệu đồng/tháng";
        drawExperience();
    });
    canvas.addEventListener("pointerleave", () => {
        if (!series) return;
        hoverIndex = -1;
        const selected = series.points.find((point) => point.years === series.effective_years);
        readout.textContent = selected
            ? "Mốc tra cứu " + number.format(selected.years) + " năm · " + money(selected.salary_vnd_month) + " triệu đồng/tháng"
            : "Xem mức lương tại từng mốc trong bảng số liệu.";
        drawExperience();
    });
    new ResizeObserver(drawExperience).observe(experienceContent);

    function renderProvinces(data, selectedProvince) {
        const years = data.effective_years;
        byId("salary-provinces-scope").textContent = data.role_name +
            (years === null ? "" : " · " + number.format(years) + " năm kinh nghiệm") +
            ". Xếp hạng theo số tin trên toàn quốc. Lương dự đoán dùng các thông tin tra cứu tại từng tỉnh/thành.";
        const highestCount = data.items[0]?.posting_count;
        for (const item of data.items) {
            const selected = String(item.id) === selectedProvince;
            const row = element("li", "salary-prov-row" + (selected ? " is-selected-province" : ""));
            const header = element("div", "salary-prov-top");
            const track = element("div", "bar-track");
            track.setAttribute("aria-hidden", "true");
            const bar = element("div", "bar-fill");
            bar.style.width = item.posting_count / highestCount * 100 + "%";
            track.append(bar);
            const name = element("span", "salary-prov-name", item.name);
            name.title = item.name;
            header.append(
                name,
                track,
                element("span", "salary-prov-count", number.format(item.posting_count) + " tin"),
            );
            row.append(header, element("div", "salary-prov-meta",
                item.salary_vnd_month === null ? "Mô hình chưa hỗ trợ tỉnh/thành này." :
                    "Lương dự đoán: " + money(item.salary_vnd_month) + " triệu đồng/tháng"));
            provinceList.append(row);
        }
        if (!data.items.length) {
            byId("salary-provinces-status").textContent = "Chưa có tin tuyển dụng phù hợp để xếp hạng.";
        }
    }

    async function updatePanel(url, payload, signal, status, render) {
        status.textContent = "Đang tải…";
        try {
            const data = await fetchData(url, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
                signal,
            });
            if (signal.aborted) return;
            status.textContent = "";
            render(data);
        } catch (error) {
            if (!signal.aborted) status.textContent = error.message;
        }
    }

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        if (submitButton.disabled) return;
        if (!role.value) {
            setRoleError(true);
            role.focus();
            return;
        }
        setRoleError(false);
        closeSkills();
        predictionRequest?.abort();
        predictionRequest = new AbortController();
        const { signal } = predictionRequest;
        const currentProvince = province.value;
        const experience = byId("salary-experience");
        const level = byId("salary-level");
        const education = byId("salary-education");
        const submittedSkills = Array.from(selectedSkills.values());
        const payload = {
            job_role_code: role.value,
            province_id: currentProvince === "" ? null : Number(currentProvince),
            experience_years: experience.value === "" ? null : experience.valueAsNumber,
            job_level: level.value || null,
            education_level_code: education.value || null,
            skill_slugs: submittedSkills.map((skill) => skill.slug),
        };
        const labels = {
            level: level.selectedOptions[0].textContent,
            education: education.selectedOptions[0].textContent,
            skills: submittedSkills.map((skill) => skill.name).join(", ") || "Không chọn kỹ năng",
        };

        result.classList.add("hidden");
        series = null;
        experienceContent.classList.add("hidden");
        byId("salary-experience-scope").textContent = "";
        byId("salary-provinces-scope").textContent = "";
        provinceList.replaceChildren();
        byId("salary-charts-wrapper").classList.remove("hidden");
        updatePanel(form.dataset.predictionUrl, payload, signal, byId("salary-result-status"),
            (data) => renderPrediction(data, labels));
        updatePanel(form.dataset.experienceUrl, payload, signal, byId("salary-experience-status"), renderExperience);
        updatePanel(form.dataset.provincesUrl, payload, signal, byId("salary-provinces-status"),
            (data) => renderProvinces(data, currentProvince));
    });

    if (role.value) loadSkills();
})();
