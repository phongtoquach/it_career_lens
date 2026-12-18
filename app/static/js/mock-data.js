/**
 * IT Career Lens — Mock Dataset & Data Access Layer
 *
 * Future Flask integration note:
 * Replace the mock query functions in this file with either:
 *   1) Server-rendered JSON embedded in Jinja templates (e.g. window.__INITIAL_DATA__), or
 *   2) Asynchronous fetch() calls to Flask API endpoints backed by SQLite and the trained ML model.
 *
 * Plain vanilla JavaScript (classic script, no bundler or server required).
 */
(function (global) {
    "use strict";

    var REFERENCE_DATE = "2026-12-16";

    /* --------------------------------------------------------------------------
       Master reference lists
       -------------------------------------------------------------------------- */
    var SOURCES = [
        { id: "itviec", name: "ITviec" },
        { id: "topdev", name: "TopDev" },
        { id: "vietnamworks", name: "VietnamWorks" },
        { id: "careerviet", name: "CareerViet" }
    ];

    var PROVINCES = [
        { id: "hcm", name: "TP.HCM" },
        { id: "hn", name: "Hà Nội" },
        { id: "dn", name: "Đà Nẵng" },
        { id: "bd", name: "Bình Dương" },
        { id: "ct", name: "Cần Thơ" },
        { id: "hp", name: "Hải Phòng" },
        { id: "dna", name: "Đồng Nai" },
        { id: "bn", name: "Bắc Ninh" },
        { id: "hue", name: "Thừa Thiên Huế" },
        { id: "kh", name: "Khánh Hòa" },
        { id: "na", name: "Nghệ An" },
        { id: "qn", name: "Quảng Ninh" }
    ];

    var JOB_ROLES = [
        { code: "backend", name: "Backend Developer" },
        { code: "frontend", name: "Frontend Developer" },
        { code: "fullstack", name: "Fullstack Developer" },
        { code: "mobile", name: "Mobile Developer" },
        { code: "data_engineer", name: "Data Engineer" },
        { code: "data_analyst", name: "Data Analyst" },
        { code: "devops", name: "DevOps Engineer" },
        { code: "qa_tester", name: "QA / QC Engineer" },
        { code: "ai_ml", name: "AI / ML Engineer" },
        { code: "ba", name: "Business Analyst" }
    ];

    /**
     * Mock skill catalog.
     * Note: `mock_skill_kind` is a prototype-only classification flag used to
     * filter programming languages in the Compare page selectors without coupling
     * to a specific future SQLite column name.
     */
    var SKILLS = [
        { id: "sk_python", name: "Python", mock_skill_kind: "programming_language" },
        { id: "sk_php", name: "PHP", mock_skill_kind: "programming_language" },
        { id: "sk_java", name: "Java", mock_skill_kind: "programming_language" },
        { id: "sk_js", name: "JavaScript", mock_skill_kind: "programming_language" },
        { id: "sk_ts", name: "TypeScript", mock_skill_kind: "programming_language" },
        { id: "sk_csharp", name: "C#", mock_skill_kind: "programming_language" },
        { id: "sk_go", name: "Go", mock_skill_kind: "programming_language" },
        { id: "sk_kotlin", name: "Kotlin", mock_skill_kind: "programming_language" },
        { id: "sk_swift", name: "Swift", mock_skill_kind: "programming_language" },
        { id: "sk_cpp", name: "C++", mock_skill_kind: "programming_language" },

        { id: "sk_sql", name: "SQL", mock_skill_kind: "other" },
        { id: "sk_docker", name: "Docker", mock_skill_kind: "other" },
        { id: "sk_aws", name: "AWS", mock_skill_kind: "other" },
        { id: "sk_react", name: "React", mock_skill_kind: "other" },
        { id: "sk_nodejs", name: "Node.js", mock_skill_kind: "other" },
        { id: "sk_spring", name: "Spring Boot", mock_skill_kind: "other" },
        { id: "sk_laravel", name: "Laravel", mock_skill_kind: "other" },
        { id: "sk_postgres", name: "PostgreSQL", mock_skill_kind: "other" },
        { id: "sk_redis", name: "Redis", mock_skill_kind: "other" },
        { id: "sk_k8s", name: "Kubernetes", mock_skill_kind: "other" },
        { id: "sk_git", name: "Git", mock_skill_kind: "other" },
        { id: "sk_linux", name: "Linux", mock_skill_kind: "other" },
        { id: "sk_spark", name: "Apache Spark", mock_skill_kind: "other" },
        { id: "sk_flutter", name: "Flutter", mock_skill_kind: "other" },
        { id: "sk_dotnet", name: ".NET", mock_skill_kind: "other" },
        { id: "sk_powerbi", name: "Power BI", mock_skill_kind: "other" },
        { id: "sk_selenium", name: "Selenium", mock_skill_kind: "other" },
        { id: "sk_pytorch", name: "PyTorch", mock_skill_kind: "other" },
        { id: "sk_kafka", name: "Kafka", mock_skill_kind: "other" },
        { id: "sk_nextjs", name: "Next.js", mock_skill_kind: "other" }
    ];

    /**
     * Mock education level catalog.
     * Future SQLite integration: populate from `education_levels` lookup table.
     * Code "NOT_REQUIRED" maps strictly to postings whose education_level_code = 'NOT_REQUIRED'
     * (distinct from NULL / missing education data).
     */
    var EDUCATION_LEVELS = [
        { code: "NOT_REQUIRED", name: "Không yêu cầu trình độ học vấn" },
        { code: "HIGH_SCHOOL", name: "Trung học phổ thông / Trung cấp" },
        { code: "COLLEGE", name: "Cao đẳng" },
        { code: "BACHELOR", name: "Đại học" },
        { code: "MASTER", name: "Thạc sĩ" }
    ];

    /**
     * Monthly VND salary band radio options for /jobs in required display order.
     * Future Flask/SQLite integration: apply identical half-open/closed numeric bounds
     * against the monthly VND midpoint (or exact fixed monthly VND salary).
     */
    var SALARY_BANDS = [
        { id: "all", label: "Tất cả" },
        { id: "under_5", label: "Dưới 5 triệu" },
        { id: "under_10", label: "Dưới 10 triệu" },
        { id: "10_15", label: "10 – 15 triệu" },
        { id: "15_20", label: "15 – 20 triệu" },
        { id: "20_25", label: "20 – 25 triệu" },
        { id: "25_30", label: "25 – 30 triệu" },
        { id: "30_35", label: "30 – 35 triệu" },
        { id: "35_40", label: "35 – 40 triệu" },
        { id: "40_45", label: "40 – 45 triệu" },
        { id: "45_50", label: "45 – 50 triệu" },
        { id: "over_50", label: "Trên 50 triệu" },
        { id: "negotiable", label: "Thỏa thuận" }
    ];

    var JOB_SORT_OPTIONS = [
        { id: "salary_desc", label: "Mức lương từ cao đến thấp" },
        { id: "salary_asc", label: "Mức lương từ thấp đến cao" }
    ];

    var SALARY_BAND_MAP = {};
    SALARY_BANDS.forEach(function (b) {
        SALARY_BAND_MAP[b.id] = b.label;
    });

    /**
     * Configurable experience validation bounds and salary prediction model cap.
     * Future Flask integration: inject model-specific max_experience_years from the
     * trained model metadata / configuration so the frontend cap stays synchronized.
     */
    var EXPERIENCE_VALID_MIN = 0;
    var EXPERIENCE_VALID_MAX = 40;
    var SALARY_MODEL_CONFIG = {
        max_experience_years: 15
    };

    var PROVINCE_MAP = {};
    PROVINCES.forEach(function (p) {
        PROVINCE_MAP[p.id] = p.name;
    });

    var ROLE_MAP = {};
    JOB_ROLES.forEach(function (r) {
        ROLE_MAP[r.code] = r.name;
    });

    var SKILL_MAP = {};
    SKILLS.forEach(function (s) {
        SKILL_MAP[s.id] = s;
    });

    var SOURCE_MAP = {};
    SOURCES.forEach(function (src) {
        SOURCE_MAP[src.id] = src.name;
    });

    var EDUCATION_MAP = {};
    EDUCATION_LEVELS.forEach(function (edu) {
        EDUCATION_MAP[edu.code] = edu.name;
    });

    /* --------------------------------------------------------------------------
       Date & formatting helpers
       -------------------------------------------------------------------------- */
    function parseIsoDate(isoStr) {
        var parts = isoStr.split("-");
        return new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
    }

    function toIsoDate(dateObj) {
        var y = dateObj.getUTCFullYear();
        var m = String(dateObj.getUTCMonth() + 1).padStart(2, "0");
        var d = String(dateObj.getUTCDate()).padStart(2, "0");
        return y + "-" + m + "-" + d;
    }

    function addDays(isoStr, deltaDays) {
        var d = parseIsoDate(isoStr);
        d.setUTCDate(d.getUTCDate() + deltaDays);
        return toIsoDate(d);
    }

    function getMondayIso(isoStr) {
        var d = parseIsoDate(isoStr);
        var day = d.getUTCDay(); // 0 Sun .. 6 Sat
        var diff = day === 0 ? -6 : 1 - day;
        d.setUTCDate(d.getUTCDate() + diff);
        return toIsoDate(d);
    }

    function formatDateVN(isoStr) {
        var parts = isoStr.split("-");
        return parts[2] + "/" + parts[1] + "/" + parts[0];
    }

    function formatShortDateVN(isoStr) {
        var parts = isoStr.split("-");
        return parts[2] + "/" + parts[1];
    }

    function formatInt(num) {
        return new Intl.NumberFormat("vi-VN").format(Math.round(num));
    }

    function formatDecimal(num, fractionDigits) {
        var digits = typeof fractionDigits === "number" ? fractionDigits : 1;
        return new Intl.NumberFormat("vi-VN", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits
        }).format(num);
    }

    function formatPercent(ratio) {
        return formatDecimal(ratio * 100, 1) + "%";
    }

    /**
     * Formats raw monthly VND into millions of VND ONLY at display time.
     * Example: 24500000 -> "24,5"
     */
    function formatVndToMillions(vndAmount) {
        return formatDecimal(vndAmount / 1000000, 1);
    }

    function uniqueArray(arr) {
        var seen = {};
        var out = [];
        for (var i = 0; i < arr.length; i++) {
            if (!seen[arr[i]]) {
                seen[arr[i]] = true;
                out.push(arr[i]);
            }
        }
        return out;
    }

    /* --------------------------------------------------------------------------
       Deterministic Coherent Mock Job Postings Dataset
       Includes explicit showcase records covering every edge case plus a
       deterministic market distribution across 90 days and 12 provinces.
       -------------------------------------------------------------------------- */
    var MOCK_COMPANIES = [
        "FPT Software",
        "VNG Corporation",
        "Viettel Solutions",
        "MoMo (M_Service)",
        "Tiki Technology",
        "KMS Technology",
        "NashTech Vietnam",
        "NAB Innovation Centre Vietnam",
        "Bosch Global Software Vietnam",
        "ZaloPay",
        "VNPT IT",
        "Techcombank Digital",
        "MB Bank Digital",
        "Shopee Vietnam",
        "MISA JSC",
        "Base.vn",
        "Haravan",
        "VNPAY",
        "CMC Global",
        "TMA Solutions",
        "Rikkeisoft",
        "Axon Active Vietnam",
        "NFQ Asia",
        "One Mount Group"
    ];

    function slugifyAscii(text) {
        return String(text || "")
            .toLowerCase()
            .replace(/[àáạảãâầấậẩẫăằắặẳẵ]/g, "a")
            .replace(/[èéẹẻẽêềếệểễ]/g, "e")
            .replace(/[ìíịỉĩ]/g, "i")
            .replace(/[òóọỏõôồốộổỗơờớợởỡ]/g, "o")
            .replace(/[ùúụủũưừứựửữ]/g, "u")
            .replace(/[ỳýỵỷỹ]/g, "y")
            .replace(/đ/g, "d")
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "");
    }

    function buildPostingTitle(roleCode, skillIds, eMin, eMax, noExpRequired, seqNum) {
        var roleName = ROLE_MAP[roleCode] || roleCode;
        var primarySkill = skillIds && skillIds.length > 0 && SKILL_MAP[skillIds[0]] ? SKILL_MAP[skillIds[0]].name : "";
        var secondarySkill = skillIds && skillIds.length > 1 && SKILL_MAP[skillIds[1]] ? SKILL_MAP[skillIds[1]].name : "";
        var prefix = "";

        if (noExpRequired) {
            prefix = seqNum % 2 === 0 ? "Fresher " : "Thực tập / Fresher ";
        } else if (eMin !== null && eMin >= 5) {
            prefix = "Lead / Senior ";
        } else if (eMin !== null && eMin >= 3) {
            prefix = "Senior ";
        } else if (eMin !== null && eMin >= 2) {
            prefix = seqNum % 3 === 0 ? "Middle / Senior " : "Middle ";
        } else if (eMin === 0 && eMax !== null && eMax <= 2) {
            prefix = "Junior ";
        }

        var techSuffix = primarySkill
            ? secondarySkill && seqNum % 2 === 1
                ? " (" + primarySkill + " / " + secondarySkill + ")"
                : " (" + primarySkill + ")"
            : "";

        return prefix + roleName + techSuffix;
    }

    function buildPostingUrl(sourceId, title, id) {
        var slug = slugifyAscii(title) || "viec-lam-it";
        var idSlug = String(id).toLowerCase();
        if (sourceId === "itviec") {
            return "https://itviec.com/viec-lam-it/" + slug + "-" + idSlug;
        }
        if (sourceId === "topdev") {
            return "https://topdev.vn/detail-jobs/" + slug + "-" + idSlug;
        }
        if (sourceId === "vietnamworks") {
            return "https://www.vietnamworks.com/" + slug + "-" + idSlug + "-jv";
        }
        return "https://careerviet.vn/vi/tim-viec-lam/" + slug + "." + idSlug + ".html";
    }

    function buildMockPostings() {
        var postings = [];
        var seq = 1;

        function addPosting(rec) {
            var idNum = seq++;
            var id = "JP-" + String(idNum).padStart(4, "0");
            var uniqueProvs = uniqueArray(rec.province_ids);
            var uniqueSkills = uniqueArray(rec.skill_ids);
            var eMin = typeof rec.exp_min_years === "number" ? rec.exp_min_years : null;
            var eMax = typeof rec.exp_max_years === "number" ? rec.exp_max_years : null;

            /**
             * Prototype-only explicit flag for postings stating "Không yêu cầu kinh nghiệm".
             * Never inferred from missing experience (null/null) or from exp_min_years === 0 alone.
             * Future Flask/SQLite integration: replace with explicit database column/condition
             * (e.g. `job_postings.no_experience_required = 1`).
             */
            var noExpRequired = rec.no_experience_required === true;

            var title = rec.title || buildPostingTitle(rec.job_role_code, uniqueSkills, eMin, eMax, noExpRequired, idNum);
            var company = rec.company || MOCK_COMPANIES[(idNum * 7 + rec.source_id.length) % MOCK_COMPANIES.length];
            var url = rec.hasOwnProperty("url")
                ? rec.url
                : id === "JP-0233"
                    ? null
                    : buildPostingUrl(rec.source_id, title, id);

            // Education level code: explicit code or null (missing). Keep deterministic variety.
            var eduCode;
            if (rec.hasOwnProperty("education_level_code")) {
                eduCode = rec.education_level_code;
            } else {
                var eduMod = idNum % 12;
                if (eduMod === 0 || eduMod === 1) eduCode = "NOT_REQUIRED";
                else if (eduMod === 2 || eduMod === 3) eduCode = null;
                else if (eduMod === 4 || eduMod === 5) eduCode = "COLLEGE";
                else if (eduMod === 6) eduCode = "MASTER";
                else if (eduMod === 7) eduCode = "HIGH_SCHOOL";
                else eduCode = "BACHELOR";
            }

            var incompatibleDisplay = null;
            if (rec.salary_status === "incompatible") {
                var usdBase = 1200 + (idNum % 8) * 200;
                if (rec.salary_period === "year") {
                    incompatibleDisplay =
                        formatInt(usdBase * 12) + " – " + formatInt((usdBase + 600) * 12) + " USD/năm";
                } else {
                    incompatibleDisplay =
                        formatInt(usdBase) + " – " + formatInt(usdBase + 600) + " USD/tháng";
                }
            }

            var roleDisplayName = ROLE_MAP[rec.job_role_code] || rec.job_role_code;
            var skillNamesList = uniqueSkills.map(function (sid) {
                return SKILL_MAP[sid] ? SKILL_MAP[sid].name : sid;
            });
            var primarySkillsText =
                skillNamesList.length > 0 ? skillNamesList.slice(0, 4).join(", ") : "công nghệ liên quan";

            // Work schedule is strictly separate from work mode (remote/hybrid/onsite).
            // Future SQLite integration: read directly from job_postings.work_schedule.
            var workSchedule;
            if (rec.hasOwnProperty("work_schedule")) {
                workSchedule = rec.work_schedule;
            } else if (id === "JP-0233") {
                // Explicit top-of-listing demo posting with missing work_schedule, description, and requirements
                workSchedule = null;
            } else {
                var schedMod = idNum % 10;
                if (schedMod === 0) workSchedule = null;
                else if (schedMod === 1 || schedMod === 4 || schedMod === 7) workSchedule = "Thứ 2 – Thứ 6 (08:30 – 17:30)";
                else if (schedMod === 2 || schedMod === 5) workSchedule = "Thứ 2 – Thứ 6 (09:00 – 18:00)";
                else if (schedMod === 3) workSchedule = "Thứ 2 – Thứ 6";
                else if (schedMod === 6) workSchedule = "Thứ 2 – Thứ 7 (08:00 – 17:00, nghỉ chiều Thứ 7)";
                else if (schedMod === 8) workSchedule = "Thứ 2 – Thứ 7 (08:30 – 17:30)";
                else workSchedule = "Thứ 2 – Thứ 7";
            }

            // Future SQLite integration: read raw crawler text/HTML from job_postings.description
            // and sanitize/render safely on the server or client.
            var description;
            if (rec.hasOwnProperty("description")) {
                description = rec.description;
            } else if (id === "JP-0233" || idNum % 13 === 0) {
                description = null;
            } else {
                description =
                    "Tham gia đội ngũ kỹ thuật của " +
                    company +
                    " ở vị trí " +
                    roleDisplayName +
                    ", trực tiếp phát triển và tối ưu các hệ thống phần mềm phục vụ người dùng doanh nghiệp.\n\n" +
                    "- Thiết kế, xây dựng và duy trì các thành phần cốt lõi sử dụng " +
                    primarySkillsText +
                    ".\n" +
                    "- Phối hợp với Product, QA và các nhóm liên quan để làm rõ yêu cầu nghiệp vụ và đảm bảo tiến độ phát hành.\n" +
                    "- Đánh giá chất lượng mã nguồn, viết kiểm thử tự động và theo dõi hiệu năng hệ thống trên môi trường vận hành.\n" +
                    "- Đề xuất cải tiến kỹ thuật nhằm nâng cao độ ổn định và khả năng mở rộng của sản phẩm.";
            }

            // Future SQLite integration: read raw crawler text/HTML from job_postings.requirements
            var requirements;
            if (rec.hasOwnProperty("requirements")) {
                requirements = rec.requirements;
            } else if (id === "JP-0233" || idNum % 13 === 0) {
                requirements = null;
            } else {
                var expReqLine = noExpRequired
                    ? "- Không yêu cầu kinh nghiệm làm việc trước đó; có nền tảng tốt qua đồ án hoặc thực tập."
                    : eMin !== null && eMax !== null
                        ? "- Có từ " + eMin + " đến " + eMax + " năm kinh nghiệm ở vị trí " + roleDisplayName + " hoặc tương đương."
                        : eMin !== null
                            ? "- Có tối thiểu " + eMin + " năm kinh nghiệm thực tế ở vị trí " + roleDisplayName + "."
                            : "- Có kinh nghiệm triển khai sản phẩm thực tế với các công nghệ liên quan.";

                requirements =
                    "Ứng viên phù hợp cần có nền tảng kỹ thuật vững và khả năng phối hợp tốt trong môi trường sản phẩm.\n\n" +
                    expReqLine +
                    "\n" +
                    "- Thành thạo hoặc có kinh nghiệm làm việc với " +
                    primarySkillsText +
                    ".\n" +
                    "- Có tư duy giải quyết vấn đề rõ ràng, quen thuộc với quy trình quản lý mã nguồn và review code.\n" +
                    "- Chủ động trao đổi, đọc hiểu tài liệu kỹ thuật tiếng Anh ở mức phục vụ công việc.";
            }

            postings.push({
                id: id,
                title: title,
                company: company,
                url: url,
                posted_date: rec.posted_date,
                source_id: rec.source_id,
                job_role_code: rec.job_role_code,
                province_ids: uniqueProvs,
                skill_ids: uniqueSkills,
                salary_status: rec.salary_status, // "numeric" | "negotiable" | "missing" | "incompatible"
                salary_currency: rec.salary_currency || null,
                salary_period: rec.salary_period || null,
                salary_min_vnd_month: typeof rec.salary_min_vnd_month === "number" ? rec.salary_min_vnd_month : null,
                salary_max_vnd_month: typeof rec.salary_max_vnd_month === "number" ? rec.salary_max_vnd_month : null,
                salary_display_raw: incompatibleDisplay,
                exp_min_years: eMin,
                exp_max_years: eMax,
                no_experience_required: noExpRequired,
                education_level_code: eduCode,
                work_schedule: workSchedule,
                description: description,
                requirements: requirements
            });
        }

        /* --- 1. Explicit curated records for Backend Developer Python vs PHP --- */
        var curatedBackendPythonPhp = [
            // Python-only in TP.HCM (JP-0001: Monday–Friday schedule; JP-0002: Monday–Saturday schedule; JP-0003: missing fields)
            {
                d: -3, src: "itviec", prov: ["hcm"], skills: ["sk_python", "sk_sql", "sk_postgres", "sk_docker", "sk_aws"],
                st: "numeric", min: 26000000, max: 36000000, eMin: 2, eMax: 5, edu: "BACHELOR",
                work_schedule: "Thứ 2 – Thứ 6 (08:30 – 17:30)",
                description: "Đội ngũ nền tảng dữ liệu và API đang tìm kiếm Backend Developer (Python) để phát triển các dịch vụ xử lý giao dịch có độ tin cậy cao.\n\n- Thiết kế và triển khai RESTful API, tác vụ bất đồng bộ bằng Python và PostgreSQL.\n- Tối ưu truy vấn SQL, cơ chế bộ nhớ đệm và giám sát độ trễ dịch vụ trên AWS.\n- Đóng gói ứng dụng với Docker và phối hợp triển khai CI/CD cùng nhóm hạ tầng.",
                requirements: "Ứng viên cần có tư duy hệ thống rõ ràng và kinh nghiệm thực tế với hệ thống backend phục vụ tải lớn.\n\n- Có từ 2 đến 5 năm kinh nghiệm phát triển backend bằng Python.\n- Thành thạo SQL, PostgreSQL, Docker và có kinh nghiệm vận hành trên AWS.\n- Biết viết unit test, integration test và tuân thủ chuẩn review mã nguồn."
            },
            {
                d: -6, src: "topdev", prov: ["hcm"], skills: ["sk_python", "sk_docker", "sk_redis", "sk_postgres", "sk_git"],
                st: "numeric", min: 22000000, max: 30000000, eMin: 1, eMax: 3, edu: "NOT_REQUIRED",
                work_schedule: "Thứ 2 – Thứ 7 (08:00 – 17:00, nghỉ chiều Thứ 7)",
                description: "<p>Tham gia phát triển hệ thống quản lý vận hành và cổng kết nối đối tác cho khối doanh nghiệp.</p><ul><li>Phát triển các dịch vụ backend bằng <strong>Python</strong>, PostgreSQL và Redis.</li><li>Xây dựng tài liệu API và phối hợp tích hợp cùng đội Frontend và Mobile.</li><li>Theo dõi log hệ thống, xử lý sự cố phát sinh và tối ưu hiệu năng truy vấn.</li></ul>",
                requirements: "<p>Ưu tiên ứng viên chủ động, cẩn thận và quen thuộc với sản phẩm có lượng truy cập ổn định.</p><ul><li>Từ 1 đến 3 năm kinh nghiệm lập trình Python backend.</li><li>Hiểu biết vững về PostgreSQL, Redis, Docker và Git.</li><li>Có khả năng phân tích yêu cầu nghiệp vụ và làm việc nhóm hiệu quả.</li></ul>"
            },
            {
                d: -9, src: "itviec", prov: ["hcm", "hn"], skills: ["sk_python", "sk_aws", "sk_k8s", "sk_postgres", "sk_linux"],
                st: "numeric", min: 32000000, max: 44000000, eMin: 3, eMax: null, edu: "BACHELOR",
                url: null,
                work_schedule: null,
                description: null,
                requirements: null
            },
            { d: -12, src: "vietnamworks", prov: ["hcm"], skills: ["sk_python", "sk_sql", "sk_git", "sk_docker"], st: "numeric", min: 13000000, max: 18000000, eMin: 0, eMax: 1, noExp: true, edu: "NOT_REQUIRED", title: "Fresher Backend Developer (Python / SQL) — Không yêu cầu kinh nghiệm" },
            { d: -15, src: "topdev", prov: ["hcm"], skills: ["sk_python", "sk_sql", "sk_postgres", "sk_redis"], st: "numeric", min: 16000000, max: 22000000, eMin: null, eMax: 2, edu: null },
            { d: -21, src: "itviec", prov: ["hcm"], skills: ["sk_python", "sk_kafka", "sk_docker", "sk_aws", "sk_sql"], st: "numeric", min: 28000000, max: 38000000, eMin: 2, eMax: 4, edu: "BACHELOR" },
            { d: -27, src: "careerviet", prov: ["hcm"], skills: ["sk_python", "sk_sql", "sk_linux", "sk_git"], st: "negotiable", eMin: 1, eMax: 3, edu: "COLLEGE" },
            { d: -34, src: "itviec", prov: ["hcm"], skills: ["sk_python", "sk_aws", "sk_docker", "sk_postgres"], st: "incompatible", cur: "USD", per: "month", eMin: 2, eMax: 5, edu: "BACHELOR" },
            { d: -42, src: "topdev", prov: ["hcm"], skills: ["sk_python", "sk_sql", "sk_docker"], st: "numeric", min: 24000000, max: 32000000, eMin: null, eMax: null, noExp: false, edu: null },
            { d: -55, src: "vietnamworks", prov: ["hcm"], skills: ["sk_python", "sk_postgres", "sk_redis", "sk_git"], st: "numeric", min: 14000000, max: 20000000, eMin: 0, eMax: 2, noExp: false, edu: "BACHELOR", title: "Junior Backend Developer (Python / PostgreSQL)" },

            // Python-only in Hà Nội & Đà Nẵng
            { d: -5, src: "itviec", prov: ["hn"], skills: ["sk_python", "sk_sql", "sk_docker", "sk_postgres", "sk_aws"], st: "numeric", min: 24000000, max: 34000000, eMin: 2, eMax: 4, edu: "BACHELOR" },
            { d: -18, src: "topdev", prov: ["hn"], skills: ["sk_python", "sk_redis", "sk_linux", "sk_git"], st: "numeric", min: 12000000, max: 17000000, eMin: 0, eMax: 1, noExp: true, edu: "NOT_REQUIRED" },
            { d: -38, src: "vietnamworks", prov: ["hn"], skills: ["sk_python", "sk_sql", "sk_k8s", "sk_aws"], st: "numeric", min: 30000000, max: 40000000, eMin: 4, eMax: null, edu: "BACHELOR" },
            { d: -24, src: "topdev", prov: ["dn"], skills: ["sk_python", "sk_sql", "sk_docker", "sk_postgres"], st: "numeric", min: 18000000, max: 24000000, eMin: 1, eMax: 3, edu: "COLLEGE" },

            // PHP-only in TP.HCM (varied experience including explicit no-exp, 0-2 years, min-only, max-only, unknown, Thỏa thuận)
            { d: -2, src: "topdev", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_git", "sk_redis"], st: "numeric", min: 18000000, max: 25000000, eMin: 1, eMax: 3, edu: "COLLEGE" },
            { d: -7, src: "vietnamworks", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_docker"], st: "numeric", min: 21000000, max: 29000000, eMin: 2, eMax: 5, edu: "BACHELOR" },
            { d: -11, src: "careerviet", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_js", "sk_sql"], st: "numeric", min: 11000000, max: 15000000, eMin: 0, eMax: 1, noExp: true, edu: "NOT_REQUIRED" },
            { d: -16, src: "topdev", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_redis", "sk_aws", "sk_docker"], st: "numeric", min: 24000000, max: 32000000, eMin: 3, eMax: null, edu: "BACHELOR" },
            { d: -20, src: "itviec", prov: ["hcm"], skills: ["sk_php", "sk_sql", "sk_git", "sk_linux"], st: "numeric", min: 14000000, max: 19000000, eMin: null, eMax: 2, edu: null },
            { d: -29, src: "vietnamworks", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_git"], st: "negotiable", eMin: 1, eMax: 4, edu: "NOT_REQUIRED" },
            { d: -36, src: "careerviet", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_docker"], st: "missing", eMin: 2, eMax: 4, edu: null },
            { d: -48, src: "topdev", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_redis"], st: "numeric", min: 19000000, max: 26000000, eMin: null, eMax: null, noExp: false, edu: null },
            { d: -62, src: "vietnamworks", prov: ["hcm"], skills: ["sk_php", "sk_laravel", "sk_js", "sk_git"], st: "numeric", min: 12000000, max: 16000000, eMin: 0, eMax: 2, noExp: false, edu: "COLLEGE" },

            // PHP-only in Hà Nội & Đà Nẵng
            { d: -8, src: "topdev", prov: ["hn"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_git"], st: "numeric", min: 17000000, max: 24000000, eMin: 1, eMax: 3, edu: "BACHELOR" },
            { d: -26, src: "careerviet", prov: ["hn"], skills: ["sk_php", "sk_laravel", "sk_docker", "sk_sql"], st: "numeric", min: 10000000, max: 15000000, eMin: 0, eMax: 1, noExp: true, edu: "NOT_REQUIRED" },
            { d: -44, src: "vietnamworks", prov: ["dn"], skills: ["sk_php", "sk_laravel", "sk_sql", "sk_git"], st: "numeric", min: 14000000, max: 20000000, eMin: 1, eMax: 3, edu: "COLLEGE" },

            // Postings mentioning BOTH Python AND PHP under Backend Developer in TP.HCM (tests overlap note!)
            { d: -4, src: "itviec", prov: ["hcm"], skills: ["sk_python", "sk_php", "sk_sql", "sk_docker", "sk_aws"], st: "numeric", min: 23000000, max: 31000000, eMin: 2, eMax: 5, edu: "BACHELOR" },
            { d: -19, src: "topdev", prov: ["hcm"], skills: ["sk_python", "sk_php", "sk_laravel", "sk_postgres", "sk_git"], st: "numeric", min: 15000000, max: 21000000, eMin: 0, eMax: 2, noExp: false, edu: "BACHELOR" },
            { d: -33, src: "vietnamworks", prov: ["hcm", "hn"], skills: ["sk_python", "sk_php", "sk_sql", "sk_redis", "sk_linux"], st: "negotiable", eMin: 1, eMax: 4, edu: null }
        ];

        curatedBackendPythonPhp.forEach(function (item) {
            var rec = {
                posted_date: addDays(REFERENCE_DATE, item.d),
                source_id: item.src,
                job_role_code: "backend",
                province_ids: item.prov,
                skill_ids: item.skills,
                salary_status: item.st,
                salary_currency: item.st === "numeric" ? "VND" : item.cur || null,
                salary_period: item.st === "numeric" ? "month" : item.per || null,
                salary_min_vnd_month: item.min,
                salary_max_vnd_month: item.max,
                exp_min_years: item.eMin,
                exp_max_years: item.eMax,
                no_experience_required: item.noExp === true,
                title: item.title
            };
            if (item.hasOwnProperty("edu")) {
                rec.education_level_code = item.edu;
            }
            if (item.hasOwnProperty("url")) {
                rec.url = item.url;
            }
            if (item.hasOwnProperty("work_schedule")) {
                rec.work_schedule = item.work_schedule;
            }
            if (item.hasOwnProperty("description")) {
                rec.description = item.description;
            }
            if (item.hasOwnProperty("requirements")) {
                rec.requirements = item.requirements;
            }
            addPosting(rec);
        });

        /* --- 2. Explicit curated combinations with NO usable numeric VND salary --- */
        // AI / ML Engineer in Đà Nẵng: postings exist with skills, all negotiable/missing
        [
            { d: -10, src: "itviec", skills: ["sk_python", "sk_pytorch", "sk_docker", "sk_linux"], st: "negotiable", eMin: 1, eMax: 3 },
            { d: -28, src: "topdev", skills: ["sk_python", "sk_pytorch", "sk_sql", "sk_aws"], st: "negotiable", eMin: 2, eMax: 5 },
            { d: -51, src: "vietnamworks", skills: ["sk_python", "sk_sql", "sk_git", "sk_docker"], st: "missing", eMin: 0, eMax: 2 }
        ].forEach(function (item) {
            addPosting({
                posted_date: addDays(REFERENCE_DATE, item.d),
                source_id: item.src,
                job_role_code: "ai_ml",
                province_ids: ["dn"],
                skill_ids: item.skills,
                salary_status: item.st,
                exp_min_years: item.eMin,
                exp_max_years: item.eMax
            });
        });

        // QA / QC Engineer in Cần Thơ: postings exist with skills, all negotiable
        [
            { d: -7, src: "vietnamworks", skills: ["sk_selenium", "sk_sql", "sk_git", "sk_java"], st: "negotiable", eMin: 0, eMax: 2 },
            { d: -25, src: "careerviet", skills: ["sk_selenium", "sk_sql", "sk_js", "sk_git"], st: "negotiable", eMin: 1, eMax: 3 },
            { d: -47, src: "topdev", skills: ["sk_sql", "sk_git", "sk_linux"], st: "missing", eMin: 2, eMax: 4 }
        ].forEach(function (item) {
            addPosting({
                posted_date: addDays(REFERENCE_DATE, item.d),
                source_id: item.src,
                job_role_code: "qa_tester",
                province_ids: ["ct"],
                skill_ids: item.skills,
                salary_status: item.st,
                exp_min_years: item.eMin,
                exp_max_years: item.eMax
            });
        });

        // Backend Developer mentioning Go in Đà Nẵng: postings exist, all negotiable
        [
            { d: -14, src: "itviec", skills: ["sk_go", "sk_docker", "sk_postgres", "sk_redis"], st: "negotiable", eMin: 1, eMax: 4 },
            { d: -39, src: "topdev", skills: ["sk_go", "sk_k8s", "sk_linux", "sk_sql"], st: "negotiable", eMin: 2, eMax: 5 }
        ].forEach(function (item) {
            addPosting({
                posted_date: addDays(REFERENCE_DATE, item.d),
                source_id: item.src,
                job_role_code: "backend",
                province_ids: ["dn"],
                skill_ids: item.skills,
                salary_status: item.st,
                exp_min_years: item.eMin,
                exp_max_years: item.eMax
            });
        });

        /* --- 3. Deterministic market-wide postings across 90 days & 12 provinces --- */
        var seed = 20261216;
        function rand() {
            seed = (seed * 1664525 + 1013904223) % 4294967296;
            return seed / 4294967296;
        }

        function pickWeighted(items) {
            var total = 0;
            for (var i = 0; i < items.length; i++) total += items[i].w;
            var r = rand() * total;
            var acc = 0;
            for (var j = 0; j < items.length; j++) {
                acc += items[j].w;
                if (r <= acc) return items[j].v;
            }
            return items[items.length - 1].v;
        }

        var roleTemplates = {
            backend: {
                baseMin: 17,
                baseMax: 29,
                skillSets: [
                    ["sk_java", "sk_spring", "sk_sql", "sk_docker", "sk_redis"],
                    ["sk_csharp", "sk_dotnet", "sk_sql", "sk_git", "sk_docker"],
                    ["sk_go", "sk_docker", "sk_k8s", "sk_postgres", "sk_redis"],
                    ["sk_js", "sk_ts", "sk_nodejs", "sk_postgres", "sk_aws"],
                    ["sk_java", "sk_spring", "sk_kafka", "sk_postgres", "sk_k8s"]
                ]
            },
            frontend: {
                baseMin: 15,
                baseMax: 25,
                skillSets: [
                    ["sk_js", "sk_ts", "sk_react", "sk_git", "sk_nextjs"],
                    ["sk_js", "sk_ts", "sk_react", "sk_git"],
                    ["sk_js", "sk_react", "sk_nextjs", "sk_docker", "sk_git"],
                    ["sk_ts", "sk_react", "sk_nodejs", "sk_git"]
                ]
            },
            fullstack: {
                baseMin: 18,
                baseMax: 30,
                skillSets: [
                    ["sk_js", "sk_ts", "sk_react", "sk_nodejs", "sk_sql", "sk_docker"],
                    ["sk_csharp", "sk_dotnet", "sk_ts", "sk_react", "sk_sql"],
                    ["sk_java", "sk_spring", "sk_js", "sk_react", "sk_postgres"],
                    ["sk_python", "sk_ts", "sk_react", "sk_postgres", "sk_aws"]
                ]
            },
            mobile: {
                baseMin: 17,
                baseMax: 28,
                skillSets: [
                    ["sk_kotlin", "sk_java", "sk_git", "sk_sql"],
                    ["sk_swift", "sk_git", "sk_docker"],
                    ["sk_flutter", "sk_kotlin", "sk_swift", "sk_git"],
                    ["sk_ts", "sk_react", "sk_js", "sk_git"]
                ]
            },
            data_engineer: {
                baseMin: 22,
                baseMax: 36,
                skillSets: [
                    ["sk_python", "sk_sql", "sk_spark", "sk_kafka", "sk_aws"],
                    ["sk_python", "sk_sql", "sk_postgres", "sk_docker", "sk_linux"],
                    ["sk_java", "sk_python", "sk_spark", "sk_kafka", "sk_k8s"]
                ]
            },
            data_analyst: {
                baseMin: 14,
                baseMax: 23,
                skillSets: [
                    ["sk_sql", "sk_python", "sk_powerbi", "sk_postgres"],
                    ["sk_sql", "sk_powerbi", "sk_git"],
                    ["sk_sql", "sk_python", "sk_powerbi", "sk_aws"]
                ]
            },
            devops: {
                baseMin: 23,
                baseMax: 38,
                skillSets: [
                    ["sk_docker", "sk_k8s", "sk_aws", "sk_linux", "sk_python"],
                    ["sk_docker", "sk_k8s", "sk_linux", "sk_git", "sk_aws"],
                    ["sk_aws", "sk_docker", "sk_linux", "sk_go", "sk_k8s"]
                ]
            },
            qa_tester: {
                baseMin: 13,
                baseMax: 21,
                skillSets: [
                    ["sk_selenium", "sk_java", "sk_sql", "sk_git"],
                    ["sk_selenium", "sk_js", "sk_ts", "sk_git", "sk_sql"],
                    ["sk_selenium", "sk_python", "sk_sql", "sk_linux"]
                ]
            },
            ai_ml: {
                baseMin: 26,
                baseMax: 44,
                skillSets: [
                    ["sk_python", "sk_pytorch", "sk_docker", "sk_linux", "sk_aws"],
                    ["sk_python", "sk_pytorch", "sk_cpp", "sk_linux", "sk_git"],
                    ["sk_python", "sk_pytorch", "sk_sql", "sk_spark", "sk_k8s"]
                ]
            },
            ba: {
                baseMin: 15,
                baseMax: 24,
                skillSets: [
                    ["sk_sql", "sk_powerbi", "sk_git"],
                    ["sk_sql", "sk_powerbi", "sk_postgres"],
                    ["sk_sql", "sk_git"]
                ]
            }
        };

        var provinceWeights = [
            { v: "hcm", w: 42 },
            { v: "hn", w: 30 },
            { v: "dn", w: 11 },
            { v: "bd", w: 4.5 },
            { v: "ct", w: 3.0 },
            { v: "hp", w: 2.6 },
            { v: "dna", w: 2.2 },
            { v: "bn", w: 1.7 },
            { v: "hue", w: 1.2 },
            { v: "kh", w: 0.9 },
            { v: "na", w: 0.6 },
            { v: "qn", w: 0.3 }
        ];

        var provinceMultiplier = {
            hcm: 1.08,
            hn: 1.03,
            dn: 0.86,
            bd: 0.84,
            ct: 0.76,
            hp: 0.82,
            dna: 0.83,
            bn: 0.85,
            hue: 0.74,
            kh: 0.77,
            na: 0.72,
            qn: 0.78
        };

        var roleWeights = [
            { v: "backend", w: 22 },
            { v: "frontend", w: 15 },
            { v: "fullstack", w: 14 },
            { v: "mobile", w: 10 },
            { v: "qa_tester", w: 10 },
            { v: "data_engineer", w: 7 },
            { v: "data_analyst", w: 7 },
            { v: "devops", w: 6 },
            { v: "ba", w: 5 },
            { v: "ai_ml", w: 4 }
        ];

        var sourceWeights = [
            { v: "itviec", w: 32 },
            { v: "topdev", w: 28 },
            { v: "vietnamworks", w: 24 },
            { v: "careerviet", w: 16 }
        ];

        var expPatterns = [
            { min: 0, max: 1, mult: 0.68 },
            { min: 1, max: 3, mult: 0.92 },
            { min: 2, max: 4, mult: 1.05 },
            { min: 2, max: 5, mult: 1.12 },
            { min: 3, max: null, mult: 1.24 },
            { min: 5, max: null, mult: 1.42 },
            { min: null, max: 2, mult: 0.82 },
            { min: null, max: null, mult: 1.0 }
        ];

        // Generate 224 realistic postings spread across the 90-day window (with slight Q4 uptick)
        for (var i = 0; i < 224; i++) {
            // Spread across 0..89 days ago, weighted slightly toward recent weeks
            var rawDays = Math.floor(Math.pow(rand(), 0.88) * 90);
            var postedDate = addDays(REFERENCE_DATE, -rawDays);

            var roleCode = pickWeighted(roleWeights);
            var provPrimary = pickWeighted(provinceWeights);
            var sourceId = pickWeighted(sourceWeights);

            // Keep curated "no numeric salary" combinations clean
            if (
                (roleCode === "ai_ml" && provPrimary === "dn") ||
                (roleCode === "qa_tester" && provPrimary === "ct")
            ) {
                provPrimary = "hcm";
            }

            // Keep Quảng Ninh + CareerViet empty so Page 1 empty state is easily testable
            if (provPrimary === "qn" && sourceId === "careerviet") {
                sourceId = "vietnamworks";
            }
            if (provPrimary === "qn" && rawDays < 30) {
                postedDate = addDays(REFERENCE_DATE, -(35 + (i % 45)));
            }

            var provIds = [provPrimary];
            // ~14% of postings are multi-province (counts once per province in regional chart)
            if (rand() < 0.14) {
                var secondaryProv = provPrimary === "hcm" ? (rand() < 0.7 ? "hn" : "dn") : "hcm";
                if (
                    !(roleCode === "ai_ml" && secondaryProv === "dn") &&
                    !(roleCode === "qa_tester" && secondaryProv === "ct")
                ) {
                    provIds.push(secondaryProv);
                }
            }

            var tpl = roleTemplates[roleCode];
            var skillChoices = tpl.skillSets[Math.floor(rand() * tpl.skillSets.length)].slice();

            // Avoid accidentally injecting Go numeric records into Đà Nẵng Backend
            if (roleCode === "backend" && provIds.indexOf("dn") !== -1 && skillChoices.indexOf("sk_go") !== -1) {
                skillChoices = ["sk_java", "sk_spring", "sk_sql", "sk_docker"];
            }

            var expPattern = expPatterns[Math.floor(rand() * expPatterns.length)];

            // Salary distribution: ~69% usable numeric VND/month, ~22% Thỏa thuận, ~5% missing, ~4% USD/month
            var salRoll = rand();
            var salaryStatus = "numeric";
            var salaryCurrency = "VND";
            var salaryPeriod = "month";
            var minVnd = null;
            var maxVnd = null;

            if (salRoll < 0.69) {
                var mult = (provinceMultiplier[provPrimary] || 0.85) * expPattern.mult;
                var noise = 0.9 + rand() * 0.2;
                var minMil = Math.max(8, Math.round(tpl.baseMin * mult * noise));
                var spread = Math.max(4, Math.round((tpl.baseMax - tpl.baseMin) * mult * (0.85 + rand() * 0.3)));
                minVnd = minMil * 1000000;
                maxVnd = (minMil + spread) * 1000000;
            } else if (salRoll < 0.91) {
                salaryStatus = "negotiable";
                salaryCurrency = null;
                salaryPeriod = null;
            } else if (salRoll < 0.96) {
                salaryStatus = "missing";
                salaryCurrency = null;
                salaryPeriod = null;
            } else {
                salaryStatus = "incompatible";
                salaryCurrency = "USD";
                salaryPeriod = rand() < 0.7 ? "month" : "year";
            }

            // Mark roughly half of 0-1 year market-wide entries as explicit no_experience_required
            // while leaving the other half (and all 0-2 / unknown entries) as no_experience_required: false
            var explicitNoExp = expPattern.min === 0 && expPattern.max === 1 && i % 2 === 0;

            addPosting({
                posted_date: postedDate,
                source_id: sourceId,
                job_role_code: roleCode,
                province_ids: provIds,
                skill_ids: skillChoices,
                salary_status: salaryStatus,
                salary_currency: salaryCurrency,
                salary_period: salaryPeriod,
                salary_min_vnd_month: minVnd,
                salary_max_vnd_month: maxVnd,
                exp_min_years: expPattern.min,
                exp_max_years: expPattern.max,
                no_experience_required: explicitNoExp
            });
        }

        // Ensure all 12 provinces appear at least once in 90-day window so Top 10 is always full
        var guaranteedSmallProvinces = [
            { prov: "hue", d: -12, src: "vietnamworks", role: "frontend", skills: ["sk_js", "sk_react", "sk_git"], min: 12000000, max: 18000000 },
            { prov: "kh", d: -16, src: "topdev", role: "fullstack", skills: ["sk_js", "sk_nodejs", "sk_sql", "sk_react"], min: 15000000, max: 22000000 },
            { prov: "na", d: -22, src: "vietnamworks", role: "backend", skills: ["sk_java", "sk_spring", "sk_sql"], min: 13000000, max: 19000000 },
            { prov: "qn", d: -45, src: "vietnamworks", role: "ba", skills: ["sk_sql", "sk_powerbi"], min: 14000000, max: 20000000 }
        ];

        guaranteedSmallProvinces.forEach(function (g) {
            addPosting({
                posted_date: addDays(REFERENCE_DATE, g.d),
                source_id: g.src,
                job_role_code: g.role,
                province_ids: [g.prov],
                skill_ids: g.skills,
                salary_status: "numeric",
                salary_currency: "VND",
                salary_period: "month",
                salary_min_vnd_month: g.min,
                salary_max_vnd_month: g.max,
                exp_min_years: 1,
                exp_max_years: 3
            });
        });

        // Curated boundary salary records (4.9M, 5M, 10M, 15M, 50M, 50.1M VND/month)
        // Also includes explicit top-of-listing schedules: Mon–Fri (JP-0271), Mon–Sat (JP-0270), and missing fields (JP-0267)
        var curatedSalaryBoundaries = [
            {
                d: -4, src: "topdev", prov: ["hcm"], role: "frontend", skills: ["sk_js", "sk_react", "sk_git"],
                min: 4900000, max: 4900000, eMin: 0, eMax: 1, noExp: true, edu: "NOT_REQUIRED",
                title: "Thực tập sinh Frontend Developer (React)",
                work_schedule: "Thứ 2 – Thứ 6 (08:30 – 17:30)"
            },
            {
                d: -5, src: "vietnamworks", prov: ["hn"], role: "qa_tester", skills: ["sk_selenium", "sk_sql", "sk_git"],
                min: 5000000, max: 5000000, eMin: 0, eMax: 1, noExp: true, edu: "COLLEGE",
                title: "Fresher QA / QC Engineer (Manual & SQL)",
                work_schedule: null,
                description: null,
                requirements: null
            },
            {
                d: -6, src: "careerviet", prov: ["hcm"], role: "data_analyst", skills: ["sk_sql", "sk_powerbi", "sk_python"],
                min: 8000000, max: 12000000, eMin: 0, eMax: 2, noExp: false, edu: "BACHELOR",
                title: "Junior Data Analyst (SQL / Power BI)",
                work_schedule: "Thứ 2 – Thứ 6 (08:30 – 17:30)"
            },
            {
                d: -8, src: "topdev", prov: ["hn"], role: "fullstack", skills: ["sk_ts", "sk_react", "sk_nodejs", "sk_sql"],
                min: 12000000, max: 18000000, eMin: 1, eMax: 3, noExp: false, edu: "BACHELOR",
                title: "Fullstack Developer (React / Node.js)",
                work_schedule: "Thứ 2 – Thứ 7 (08:30 – 17:30, nghỉ chiều Thứ 7)"
            },
            {
                d: -2, src: "itviec", prov: ["hcm"], role: "devops", skills: ["sk_aws", "sk_k8s", "sk_docker", "sk_linux"],
                min: 50000000, max: 50000000, eMin: 5, eMax: null, noExp: false, edu: "BACHELOR",
                title: "Principal DevOps & Cloud Platform Infrastructure Engineer (AWS / Kubernetes / Multi-Region Automation)",
                work_schedule: "Thứ 2 – Thứ 7 (08:00 – 17:00, nghỉ chiều Thứ 7)",
                description: "<p>Phụ trách kiến trúc hạ tầng đám mây và vận hành tự động cho hệ thống sản phẩm quy mô lớn trên AWS và Kubernetes.</p><ul><li>Thiết kế hạ tầng đa vùng (multi-AZ), chuẩn hóa <strong>Infrastructure as Code</strong> và quy trình CI/CD.</li><li>Xây dựng hệ thống giám sát, cảnh báo và kế hoạch ứng phó sự cố nhằm duy trì SLA trên 99,9%.</li><li>Tối ưu chi phí tài nguyên đám mây và hỗ trợ các nhóm kỹ thuật chuẩn hóa quy trình triển khai container.</li></ul>",
                requirements: "<p>Ứng viên cần kinh nghiệm dẫn dắt kỹ thuật trong môi trường production có lưu lượng truy cập lớn.</p><ul><li>Tối thiểu 5 năm kinh nghiệm ở vị trí DevOps / SRE hoặc Cloud Engineer.</li><li>Thành thạo <strong>AWS</strong>, <strong>Kubernetes</strong>, Docker và quản trị hệ thống Linux.</li><li>Có kinh nghiệm xử lý sự cố thực tế, bảo mật hạ tầng và tối ưu hiệu năng mạng.</li></ul>"
            },
            {
                d: -1, src: "itviec", prov: ["hcm", "hn"], role: "ai_ml", skills: ["sk_python", "sk_pytorch", "sk_aws", "sk_k8s"],
                min: 50100000, max: 50100000, eMin: 5, eMax: null, noExp: false, edu: "MASTER",
                title: "Staff AI / ML Engineer (PyTorch / LLM)",
                work_schedule: "Thứ 2 – Thứ 6 (08:30 – 17:30)",
                description: "Dẫn dắt hướng nghiên cứu ứng dụng và triển khai mô hình ngôn ngữ lớn (LLM) vào các sản phẩm phân tích dữ liệu của doanh nghiệp.\n\n- Thiết kế pipeline huấn luyện, tinh chỉnh (fine-tuning) và đánh giá chất lượng mô hình bằng PyTorch.\n- Phối hợp cùng nhóm nền tảng triển khai inference hiệu năng cao trên Kubernetes và AWS.\n- Xây dựng bộ tiêu chuẩn đo lường độ chính xác, độ trễ và chi phí vận hành mô hình ở quy mô thực tế.",
                requirements: "Tìm kiếm kỹ sư giàu kinh nghiệm đưa mô hình học máy từ giai đoạn thử nghiệm lên vận hành ổn định.\n\n- Tối thiểu 5 năm kinh nghiệm làm việc trong lĩnh vực Machine Learning / NLP hoặc AI Engineering.\n- Thành thạo Python, PyTorch và có kinh nghiệm tối ưu mô hình trên hạ tầng GPU.\n- Am hiểu Docker, Kubernetes, AWS và có khả năng định hướng kỹ thuật cho nhóm."
            }
        ];

        curatedSalaryBoundaries.forEach(function (b) {
            var rec = {
                posted_date: addDays(REFERENCE_DATE, b.d),
                source_id: b.src,
                job_role_code: b.role,
                province_ids: b.prov,
                skill_ids: b.skills,
                salary_status: "numeric",
                salary_currency: "VND",
                salary_period: "month",
                salary_min_vnd_month: b.min,
                salary_max_vnd_month: b.max,
                exp_min_years: b.eMin,
                exp_max_years: b.eMax,
                no_experience_required: b.noExp,
                education_level_code: b.edu,
                title: b.title
            };
            if (b.hasOwnProperty("work_schedule")) rec.work_schedule = b.work_schedule;
            if (b.hasOwnProperty("description")) rec.description = b.description;
            if (b.hasOwnProperty("requirements")) rec.requirements = b.requirements;
            addPosting(rec);
        });

        return postings;
    }

    var JOB_POSTINGS = buildMockPostings();

    /* --------------------------------------------------------------------------
       Core business logic helpers (salary validity, median, experience matching)
       -------------------------------------------------------------------------- */
    function isUsableMonthlyVndSalary(posting) {
        return (
            posting.salary_status === "numeric" &&
            posting.salary_currency === "VND" &&
            posting.salary_period === "month" &&
            typeof posting.salary_min_vnd_month === "number" &&
            typeof posting.salary_max_vnd_month === "number" &&
            posting.salary_min_vnd_month > 0 &&
            posting.salary_max_vnd_month >= posting.salary_min_vnd_month
        );
    }

    /**
     * Computes comparable monthly VND numeric salary value:
     * - For a usable monthly VND range: midpoint (min + max) / 2.
     * - For an explicitly recorded fixed monthly VND salary (min === max): that exact amount.
     * - For negotiable, missing, or unsupported currency/period: null.
     */
    function getSalaryMidpointVnd(posting) {
        if (!isUsableMonthlyVndSalary(posting)) return null;
        if (posting.salary_min_vnd_month === posting.salary_max_vnd_month) {
            return posting.salary_min_vnd_month;
        }
        return (posting.salary_min_vnd_month + posting.salary_max_vnd_month) / 2;
    }

    /**
     * Checks whether a posting matches a monthly VND salary band radio selection.
     * Rules:
     * - "all": matches every posting (including negotiable, missing, incompatible).
     * - "negotiable": matches ONLY explicit salary_status === "negotiable" (never missing/incompatible).
     * - "under_5": numeric < 5,000,000
     * - "under_10": numeric < 10,000,000 (includes under 5M)
     * - "10_15".."40_45": lower inclusive, upper exclusive [low, high)
     * - "45_50": [45,000,000, 50,000,000] (includes exactly 50M)
     * - "over_50": numeric > 50,000,000 (strictly above 50M)
     */
    function matchesSalaryBand(posting, bandId) {
        if (!bandId || bandId === "all") return true;
        if (bandId === "negotiable") {
            return posting.salary_status === "negotiable";
        }

        var val = getSalaryMidpointVnd(posting);
        if (val === null) return false;

        var M = 1000000;
        if (bandId === "under_5") return val < 5 * M;
        if (bandId === "under_10") return val < 10 * M;
        if (bandId === "10_15") return val >= 10 * M && val < 15 * M;
        if (bandId === "15_20") return val >= 15 * M && val < 20 * M;
        if (bandId === "20_25") return val >= 20 * M && val < 25 * M;
        if (bandId === "25_30") return val >= 25 * M && val < 30 * M;
        if (bandId === "30_35") return val >= 30 * M && val < 35 * M;
        if (bandId === "35_40") return val >= 35 * M && val < 40 * M;
        if (bandId === "40_45") return val >= 40 * M && val < 45 * M;
        if (bandId === "45_50") return val >= 45 * M && val <= 50 * M;
        if (bandId === "over_50") return val > 50 * M;
        return true;
    }

    function computeMedian(values) {
        if (!values || values.length === 0) return null;
        var sorted = values.slice().sort(function (a, b) {
            return a - b;
        });
        var mid = Math.floor(sorted.length / 2);
        if (sorted.length % 2 === 1) {
            return sorted[mid];
        }
        return (sorted[mid - 1] + sorted[mid]) / 2;
    }

    /**
     * Experience filter matching:
     * - If filterYears is null/undefined/"" -> matches all postings (including unknown).
     * - If filterYears is numeric N >= 0 (0 is valid):
     *   - unknown [null, null] -> omitted
     *   - [min, max] -> N >= min && N <= max
     *   - [min, null] -> N >= min
     *   - [null, max] -> N <= max
     */
    function matchesExperience(posting, filterYears) {
        if (filterYears === null || filterYears === undefined || filterYears === "") {
            return true;
        }
        var n = Number(filterYears);
        if (isNaN(n)) return true;

        var min = posting.exp_min_years;
        var max = posting.exp_max_years;

        if (min === null && max === null) {
            return false;
        }
        if (min !== null && max !== null) {
            return n >= min && n <= max;
        }
        if (min !== null) {
            return n >= min;
        }
        return n <= max;
    }

    /**
     * Formats posting salary for list & detail views.
     * Negotiable postings always display "Thỏa thuận".
     */
    function formatPostingSalary(posting) {
        if (isUsableMonthlyVndSalary(posting)) {
            var minStr = formatVndToMillions(posting.salary_min_vnd_month);
            var maxStr = formatVndToMillions(posting.salary_max_vnd_month);
            if (posting.salary_min_vnd_month === posting.salary_max_vnd_month) {
                return minStr + " triệu đồng/tháng";
            }
            return minStr + " – " + maxStr + " triệu đồng/tháng";
        }
        if (posting.salary_status === "negotiable") {
            return "Thỏa thuận";
        }
        if (posting.salary_status === "incompatible") {
            if (posting.salary_display_raw) {
                return posting.salary_display_raw;
            }
            return "Khác đơn vị VND/tháng";
        }
        return "Chưa công bố";
    }

    function formatYearValue(y) {
        return Number.isInteger(y) ? String(y) : formatDecimal(y, 1);
    }

    function formatPostingExperience(posting) {
        if (posting.no_experience_required === true) {
            return "Không yêu cầu kinh nghiệm";
        }
        var min = posting.exp_min_years;
        var max = posting.exp_max_years;
        if (min !== null && max !== null) {
            if (min === max) return formatYearValue(min) + " năm";
            return formatYearValue(min) + " – " + formatYearValue(max) + " năm";
        }
        if (min !== null) {
            return "Từ " + formatYearValue(min) + " năm trở lên";
        }
        if (max !== null) {
            return "Tối đa " + formatYearValue(max) + " năm";
        }
        return "Không ghi rõ";
    }

    function formatPostingEducation(posting) {
        if (posting.education_level_code && EDUCATION_MAP[posting.education_level_code]) {
            return EDUCATION_MAP[posting.education_level_code];
        }
        return "Không ghi rõ";
    }

    function formatPostingWorkSchedule(posting) {
        if (posting.work_schedule && String(posting.work_schedule).trim() !== "") {
            return String(posting.work_schedule).trim();
        }
        return "Chưa có thông tin";
    }

    function buildPostingViewModel(posting) {
        var provinceNames = posting.province_ids.map(function (pid) {
            return PROVINCE_MAP[pid] || pid;
        });
        var skills = posting.skill_ids.map(function (sid) {
            return {
                id: sid,
                name: SKILL_MAP[sid] ? SKILL_MAP[sid].name : sid
            };
        });
        return {
            id: posting.id,
            title: posting.title,
            company: posting.company,
            url: posting.url,
            posted_date: posting.posted_date,
            posted_date_vn: formatDateVN(posting.posted_date),
            source_id: posting.source_id,
            source_name: SOURCE_MAP[posting.source_id] || posting.source_id,
            job_role_code: posting.job_role_code,
            job_role_name: ROLE_MAP[posting.job_role_code] || posting.job_role_code,
            province_ids: posting.province_ids.slice(),
            province_names: provinceNames,
            location_text: provinceNames.join(", "),
            skill_ids: posting.skill_ids.slice(),
            skills: skills,
            salary_status: posting.salary_status,
            salary_eligible: isUsableMonthlyVndSalary(posting),
            salary_display: formatPostingSalary(posting),
            exp_min_years: posting.exp_min_years,
            exp_max_years: posting.exp_max_years,
            no_experience_required: posting.no_experience_required === true,
            experience_display: formatPostingExperience(posting),
            education_level_code: posting.education_level_code,
            education_display: formatPostingEducation(posting),
            work_schedule: posting.work_schedule || null,
            work_schedule_display: formatPostingWorkSchedule(posting),
            description: posting.description || null,
            requirements: posting.requirements || null
        };
    }

    /* --------------------------------------------------------------------------
       Data Access API 1: Filter metadata & model config
       -------------------------------------------------------------------------- */
    function getSalaryModelConfig() {
        // Future Flask integration: supply max_experience_years per model or scope from backend config
        return {
            min_valid_experience_years: EXPERIENCE_VALID_MIN,
            max_valid_experience_years: EXPERIENCE_VALID_MAX,
            max_experience_years: SALARY_MODEL_CONFIG.max_experience_years
        };
    }

    function getFilterOptions() {
        return {
            referenceDate: REFERENCE_DATE,
            sources: SOURCES.slice(),
            provinces: PROVINCES.slice(),
            jobRoles: JOB_ROLES.slice(),
            skills: SKILLS.slice(),
            educationLevels: EDUCATION_LEVELS.slice(),
            salaryBands: SALARY_BANDS.slice(),
            jobSortOptions: JOB_SORT_OPTIONS.slice(),
            programmingLanguages: SKILLS.filter(function (s) {
                return s.mock_skill_kind === "programming_language";
            }),
            experienceBounds: {
                min: EXPERIENCE_VALID_MIN,
                max: EXPERIENCE_VALID_MAX,
                modelCap: SALARY_MODEL_CONFIG.max_experience_years
            }
        };
    }

    /* --------------------------------------------------------------------------
       Data Access API 2: Page 1 — Market Overview Dashboard
       Integration point: Replace with Flask SSR payload or GET /api/dashboard
       querying SQLite job_postings, job_posting_provinces, job_posting_skills.
       -------------------------------------------------------------------------- */
    function getDashboardData(params) {
        var periodDays = params.periodDays === 30 ? 30 : 90;
        var sourceId = params.sourceId || "all";
        var provinceId = params.provinceId || "all";
        var skillRoleCode = params.skillRoleCode || "all";
        var provinceLimit = params.provinceLimit === 10 ? 10 : 5;

        var startDate = addDays(REFERENCE_DATE, -(periodDays - 1));
        var endDate = REFERENCE_DATE;

        // 1) Postings filtered by period + source (used for regional province ranking)
        var periodSourcePostings = JOB_POSTINGS.filter(function (p) {
            if (p.posted_date < startDate || p.posted_date > endDate) return false;
            if (sourceId !== "all" && p.source_id !== sourceId) return false;
            return true;
        });

        // 2) Postings filtered by period + source + province (used for KPIs, trend, skills, roles)
        var filteredPostings = periodSourcePostings.filter(function (p) {
            if (provinceId !== "all" && p.province_ids.indexOf(provinceId) === -1) return false;
            return true;
        });

        // Summary metrics
        var totalPostings = filteredPostings.length;
        var distinctRoleSet = {};
        var numericSalaryCount = 0;
        for (var i = 0; i < filteredPostings.length; i++) {
            var item = filteredPostings[i];
            distinctRoleSet[item.job_role_code] = true;
            if (isUsableMonthlyVndSalary(item)) {
                numericSalaryCount++;
            }
        }
        var distinctRolesCount = Object.keys(distinctRoleSet).length;
        var numericSalaryRate = totalPostings > 0 ? numericSalaryCount / totalPostings : 0;

        // Weekly trend (grouped by Monday of each posting week)
        var weekBuckets = {};
        var firstWeekStart = getMondayIso(startDate);
        var lastWeekStart = getMondayIso(endDate);
        var cursor = firstWeekStart;
        while (cursor <= lastWeekStart) {
            weekBuckets[cursor] = 0;
            cursor = addDays(cursor, 7);
        }

        for (var t = 0; t < filteredPostings.length; t++) {
            var wk = getMondayIso(filteredPostings[t].posted_date);
            if (typeof weekBuckets[wk] === "number") {
                weekBuckets[wk] += 1;
            }
        }

        var weeklyTrend = Object.keys(weekBuckets)
            .sort()
            .map(function (weekStartIso) {
                var weekEndIso = addDays(weekStartIso, 6);
                var clippedStart = weekStartIso < startDate ? startDate : weekStartIso;
                var clippedEnd = weekEndIso > endDate ? endDate : weekEndIso;
                return {
                    weekStart: weekStartIso,
                    label: formatShortDateVN(clippedStart),
                    rangeLabel: formatDateVN(clippedStart) + " – " + formatDateVN(clippedEnd),
                    count: weekBuckets[weekStartIso]
                };
            });

        // Province ranking (follows period + source, retains all provinces; 1 count max per posting per province)
        var provinceCounts = {};
        for (var r = 0; r < periodSourcePostings.length; r++) {
            var uniqueProvs = uniqueArray(periodSourcePostings[r].province_ids);
            for (var up = 0; up < uniqueProvs.length; up++) {
                var pid = uniqueProvs[up];
                provinceCounts[pid] = (provinceCounts[pid] || 0) + 1;
            }
        }

        var provinceRankingAll = Object.keys(provinceCounts)
            .map(function (pid) {
                return {
                    id: pid,
                    name: PROVINCE_MAP[pid] || pid,
                    count: provinceCounts[pid]
                };
            })
            .sort(function (a, b) {
                return b.count - a.count || a.name.localeCompare(b.name, "vi");
            });

        var topProvinces = provinceRankingAll.slice(0, provinceLimit);

        // Top skills (local job-role filter applied on top of filteredPostings)
        var skillGroupPostings =
            skillRoleCode === "all"
                ? filteredPostings
                : filteredPostings.filter(function (p) {
                        return p.job_role_code === skillRoleCode;
                    });

        var skillCounts = {};
        for (var s = 0; s < skillGroupPostings.length; s++) {
            var uniqueSkills = uniqueArray(skillGroupPostings[s].skill_ids);
            for (var us = 0; us < uniqueSkills.length; us++) {
                var sid = uniqueSkills[us];
                skillCounts[sid] = (skillCounts[sid] || 0) + 1;
            }
        }

        var skillGroupTotal = skillGroupPostings.length;
        var topSkills = Object.keys(skillCounts)
            .map(function (sid) {
                var cnt = skillCounts[sid];
                return {
                    id: sid,
                    name: SKILL_MAP[sid] ? SKILL_MAP[sid].name : sid,
                    count: cnt,
                    share: skillGroupTotal > 0 ? cnt / skillGroupTotal : 0
                };
            })
            .sort(function (a, b) {
                return b.count - a.count || a.name.localeCompare(b.name, "en");
            })
            .slice(0, 10);

        // Top roles (distinct posting count within filteredPostings)
        var roleCounts = {};
        for (var j = 0; j < filteredPostings.length; j++) {
            var rCode = filteredPostings[j].job_role_code;
            roleCounts[rCode] = (roleCounts[rCode] || 0) + 1;
        }

        var topRoles = Object.keys(roleCounts)
            .map(function (code) {
                var cnt = roleCounts[code];
                return {
                    code: code,
                    name: ROLE_MAP[code] || code,
                    count: cnt,
                    share: totalPostings > 0 ? cnt / totalPostings : 0
                };
            })
            .sort(function (a, b) {
                return b.count - a.count || a.name.localeCompare(b.name, "en");
            });

        return {
            dateRange: {
                startDate: startDate,
                endDate: endDate,
                label: formatDateVN(startDate) + " – " + formatDateVN(endDate),
                periodDays: periodDays
            },
            summary: {
                totalPostings: totalPostings,
                distinctRolesCount: distinctRolesCount,
                numericSalaryCount: numericSalaryCount,
                numericSalaryRate: numericSalaryRate
            },
            weeklyTrend: weeklyTrend,
            provinceRanking: {
                items: topProvinces,
                totalProvincesWithData: provinceRankingAll.length,
                totalPostingsInPeriodSource: periodSourcePostings.length
            },
            skillRanking: {
                roleCode: skillRoleCode,
                roleName: skillRoleCode === "all" ? "Tất cả vị trí" : ROLE_MAP[skillRoleCode] || skillRoleCode,
                groupTotalPostings: skillGroupTotal,
                items: topSkills
            },
            roleRanking: {
                totalPostings: totalPostings,
                items: topRoles
            }
        };
    }

    /* --------------------------------------------------------------------------
       Data Access API 3: Page 2 — Salary Prediction & Supporting Chart Adapters
       Integration point example (not a required existing backend contract):
         Future request: POST /api/salary/predict
           Body: {
             job_role_code: string,             // required
             province_id: string | null,        // null when "Tất cả tỉnh/thành"
             experience_years: number | null    // null when blank; 0 is a valid number
           }
         Note: A future ML model trained on all features needs explicit backend
         support for omitted fields (province_id === null or experience_years === null).
         Future response:
           { supported: true, salary_midpoint_vnd_month: 26500000 } // raw VND/month
       -------------------------------------------------------------------------- */
    var ROLE_BASE_VND = {
        backend: 15500000,
        frontend: 14000000,
        fullstack: 16200000,
        mobile: 15800000,
        data_engineer: 18500000,
        data_analyst: 13200000,
        devops: 19200000,
        qa_tester: 11800000,
        ai_ml: 21500000,
        ba: 13500000
    };

    // Weighted aggregate factor for the all-provinces scope (when province_id is null)
    var ALL_PROVINCES_FACTOR = 1.02;

    var PROVINCE_FACTOR = {
        hcm: 1.12,
        hn: 1.07,
        dn: 0.90,
        bd: 0.87,
        ct: 0.80,
        hp: 0.85,
        dna: 0.86,
        bn: 0.88,
        hue: 0.78,
        kh: 0.81,
        na: 0.76,
        qn: 0.82
    };

    // Typical market aggregate experience weight when experience_years is omitted (null)
    // Computed explicitly in the adapter rather than substituting a user-facing year value.
    var ROLE_ALL_EXP_AGGREGATE_OFFSET_VND = {
        backend: 8500000,
        frontend: 7200000,
        fullstack: 8800000,
        mobile: 8000000,
        data_engineer: 9800000,
        data_analyst: 6400000,
        devops: 10500000,
        qa_tester: 5800000,
        ai_ml: 10200000,
        ba: 6800000
    };

    function isPredictionSupported(roleCode, provinceId, expYears) {
        if (!ROLE_BASE_VND[roleCode]) return false;
        if (provinceId !== null && !PROVINCE_FACTOR[provinceId]) return false;

        // Sparse regional combinations without model support
        var sparseProvinces = ["qn", "na", "kh", "hue"];
        var specializedRoles = ["ai_ml", "data_engineer", "devops"];
        if (
            provinceId !== null &&
            ((sparseProvinces.indexOf(provinceId) !== -1 && specializedRoles.indexOf(roleCode) !== -1) ||
                (provinceId === "qn" && roleCode === "mobile"))
        ) {
            return false;
        }

        // Specific experience-point gaps to reflect sparse training buckets
        if (expYears !== null) {
            if (roleCode === "ai_ml" && (provinceId === "dn" || provinceId === "bd") && (expYears === 0 || expYears >= 9)) {
                return false;
            }
            if (roleCode === "qa_tester" && provinceId === "dn" && (expYears === 6 || expYears >= 9)) {
                return false;
            }
            if (roleCode === "devops" && (provinceId === "ct" || provinceId === "hp") && (expYears === 0 || expYears === 5 || expYears >= 8)) {
                return false;
            }
            if (provinceId !== null && provinceId !== "hcm" && provinceId !== "hn" && expYears > 15) {
                return false;
            }
        }

        return true;
    }

    function predictSalaryMock(payload) {
        var roleCode = payload.job_role_code ? String(payload.job_role_code).trim() : "";
        var provinceId =
            payload.province_id === null || payload.province_id === undefined || String(payload.province_id).trim() === ""
                ? null
                : String(payload.province_id).trim();
        var expYears =
            payload.experience_years === null ||
            payload.experience_years === undefined ||
            String(payload.experience_years).trim() === ""
                ? null
                : Number(payload.experience_years);

        // Configurable experience cap for the prediction model (mock default: 15 years).
        // Future Flask integration: server should validate 0..40 and apply the active model's cap.
        var modelCap =
            typeof payload.max_experience_years === "number" && isFinite(payload.max_experience_years)
                ? payload.max_experience_years
                : SALARY_MODEL_CONFIG.max_experience_years;

        if (
            expYears !== null &&
            (isNaN(expYears) ||
                !isFinite(expYears) ||
                expYears < EXPERIENCE_VALID_MIN ||
                expYears > EXPERIENCE_VALID_MAX)
        ) {
            return {
                supported: false,
                message: "Chưa có dự đoán cho lựa chọn này",
                reason: "Vui lòng nhập số năm kinh nghiệm từ 0 đến 40."
            };
        }

        var isCapped = expYears !== null && expYears > modelCap;
        var effectiveExpYears = isCapped ? modelCap : expYears;

        if (!isPredictionSupported(roleCode, provinceId, effectiveExpYears)) {
            return {
                supported: false,
                message: "Chưa có dự đoán cho lựa chọn này",
                reason: "Tổ hợp vị trí, tỉnh/thành và số năm kinh nghiệm này chưa có đủ mẫu huấn luyện trong dữ liệu minh họa.",
                submitted_experience_years: expYears,
                effective_experience_years: effectiveExpYears,
                experience_cap_years: modelCap,
                is_capped: isCapped
            };
        }

        var factor = provinceId === null ? ALL_PROVINCES_FACTOR : PROVINCE_FACTOR[provinceId];
        var expIncrement;
        if (effectiveExpYears === null) {
            expIncrement = ROLE_ALL_EXP_AGGREGATE_OFFSET_VND[roleCode] || 7500000;
        } else {
            expIncrement =
                effectiveExpYears <= 5
                    ? effectiveExpYears * 3400000
                    : 5 * 3400000 +
                        Math.min(effectiveExpYears - 5, 10) * 2100000 +
                        Math.max(effectiveExpYears - 15, 0) * 800000;
        }

        var rawVnd = (ROLE_BASE_VND[roleCode] + expIncrement) * factor;
        var midpointVndMonth = Math.round(rawVnd / 500000) * 500000;

        return {
            supported: true,
            salary_midpoint_vnd_month: midpointVndMonth,
            job_role_code: roleCode,
            job_role_name: ROLE_MAP[roleCode],
            province_id: provinceId,
            province_name: provinceId === null ? "Tất cả tỉnh/thành" : PROVINCE_MAP[provinceId],
            experience_years: effectiveExpYears,
            submitted_experience_years: expYears,
            effective_experience_years: effectiveExpYears,
            experience_cap_years: modelCap,
            is_capped: isCapped
        };
    }

    /**
     * Page 2 Chart A adapter: Predicted monthly salary across experience years (0..modelCap).
     * Future Flask integration: GET /api/salary/experience-series?job_role_code=...&province_id=...
     */
    function getSalaryExperienceSeries(params) {
        var roleCode = params.job_role_code;
        var provinceId =
            params.province_id === null || params.province_id === undefined || String(params.province_id).trim() === ""
                ? null
                : String(params.province_id).trim();
        var selectedExp =
            params.selected_experience_years === null ||
            params.selected_experience_years === undefined ||
            String(params.selected_experience_years).trim() === ""
                ? null
                : Number(params.selected_experience_years);

        var modelCap =
            typeof params.max_experience_years === "number" && isFinite(params.max_experience_years)
                ? params.max_experience_years
                : SALARY_MODEL_CONFIG.max_experience_years;

        var points = [];
        var supportedCount = 0;
        var unavailableCount = 0;

        for (var y = 0; y <= modelCap; y++) {
            var res = predictSalaryMock({
                job_role_code: roleCode,
                province_id: provinceId,
                experience_years: y,
                max_experience_years: modelCap
            });
            if (res.supported) {
                supportedCount++;
                points.push({
                    years: y,
                    supported: true,
                    salary_midpoint_vnd_month: res.salary_midpoint_vnd_month
                });
            } else {
                unavailableCount++;
                points.push({
                    years: y,
                    supported: false,
                    salary_midpoint_vnd_month: null
                });
            }
        }

        var highlightedPoint = null;
        if (selectedExp !== null && !isNaN(selectedExp) && isFinite(selectedExp)) {
            var selRes = predictSalaryMock({
                job_role_code: roleCode,
                province_id: provinceId,
                experience_years: selectedExp,
                max_experience_years: modelCap
            });
            highlightedPoint = {
                years: selRes.effective_experience_years,
                submittedYears: selectedExp,
                isCapped: Boolean(selRes.is_capped),
                capYears: modelCap,
                supported: selRes.supported,
                salary_midpoint_vnd_month: selRes.supported ? selRes.salary_midpoint_vnd_month : null
            };
        }

        return {
            job_role_code: roleCode,
            job_role_name: ROLE_MAP[roleCode] || roleCode,
            province_id: provinceId,
            province_name: provinceId === null ? "Tất cả tỉnh/thành" : PROVINCE_MAP[provinceId] || provinceId,
            maxExperienceYears: modelCap,
            points: points,
            highlightedPoint: highlightedPoint,
            hasAnySupported: supportedCount > 0,
            hasGaps: supportedCount > 0 && unavailableCount > 0
        };
    }

    /**
     * Page 2 Chart B adapter: Top 5 provinces by distinct posting count for the selected job role.
     * Always ranks across ALL provinces (ignores selected province filter).
     * Applies optional experience filter with the exact same matching rules as Page 3.
     * Multi-province postings count once per matching province.
     * Future Flask integration: GET /api/salary/top-provinces?job_role_code=...&experience_years=...
     */
    function getSalaryTopProvinces(params) {
        var roleCode = params.job_role_code;
        var expYears =
            params.experience_years === null ||
            params.experience_years === undefined ||
            String(params.experience_years).trim() === ""
                ? null
                : Number(params.experience_years);

        var startDate = addDays(REFERENCE_DATE, -89);
        var matchingPostings = JOB_POSTINGS.filter(function (p) {
            if (p.posted_date < startDate || p.posted_date > REFERENCE_DATE) return false;
            if (p.job_role_code !== roleCode) return false;
            if (!matchesExperience(p, expYears)) return false;
            return true;
        });

        var byProvince = {};
        for (var i = 0; i < matchingPostings.length; i++) {
            var post = matchingPostings[i];
            var uniqueProvs = uniqueArray(post.province_ids);
            var midpoint = getSalaryMidpointVnd(post);

            for (var j = 0; j < uniqueProvs.length; j++) {
                var pid = uniqueProvs[j];
                if (!byProvince[pid]) {
                    byProvince[pid] = {
                        id: pid,
                        name: PROVINCE_MAP[pid] || pid,
                        totalPostings: 0,
                        midpoints: []
                    };
                }
                byProvince[pid].totalPostings += 1;
                if (midpoint !== null) {
                    byProvince[pid].midpoints.push(midpoint);
                }
            }
        }

        var ranked = Object.keys(byProvince)
            .map(function (pid) {
                var entry = byProvince[pid];
                return {
                    id: entry.id,
                    name: entry.name,
                    totalPostings: entry.totalPostings,
                    salarySampleCount: entry.midpoints.length,
                    medianSalaryVndMonth: computeMedian(entry.midpoints)
                };
            })
            .sort(function (a, b) {
                return b.totalPostings - a.totalPostings || a.name.localeCompare(b.name, "vi");
            });

        return {
            job_role_code: roleCode,
            job_role_name: ROLE_MAP[roleCode] || roleCode,
            experience_years: expYears,
            dateRangeLabel: formatDateVN(startDate) + " – " + formatDateVN(REFERENCE_DATE),
            totalMatchingPostings: matchingPostings.length,
            items: ranked.slice(0, 5)
        };
    }

    /* --------------------------------------------------------------------------
       Data Access API 4: Page 3 — Observed Salary Comparison (3 Modes)
       Integration point:
         Future Flask backend will query SQLite directly for observed salaries:
         - Join `job_postings` to `job_posting_provinces` for province filtering.
         - For Mode C (programming languages), join `job_postings` to `skills`
           through `job_posting_skills` (`job_postings.id = job_posting_skills.job_posting_id`
           AND `job_posting_skills.skill_id = skills.id`), using COUNT(DISTINCT job_postings.id)
           within each comparison side so each posting counts at most once per side.
       -------------------------------------------------------------------------- */
    function buildSideStats(label, matchedPostings, excludedSkillId) {
        // Deduplicate postings by id so each distinct posting is counted once within this side
        var seenIds = {};
        var uniquePostings = [];
        for (var i = 0; i < matchedPostings.length; i++) {
            var p = matchedPostings[i];
            if (!seenIds[p.id]) {
                seenIds[p.id] = true;
                uniquePostings.push(p);
            }
        }

        var salaryMidpoints = [];
        var skillCounts = {};

        for (var j = 0; j < uniquePostings.length; j++) {
            var post = uniquePostings[j];
            var midpoint = getSalaryMidpointVnd(post);
            if (midpoint !== null) {
                salaryMidpoints.push(midpoint);
            }

            var uniqueSkills = uniqueArray(post.skill_ids);
            for (var k = 0; k < uniqueSkills.length; k++) {
                var sid = uniqueSkills[k];
                if (excludedSkillId && sid === excludedSkillId) {
                    continue;
                }
                skillCounts[sid] = (skillCounts[sid] || 0) + 1;
            }
        }

        var medianVnd = computeMedian(salaryMidpoints);

        var topSkills = Object.keys(skillCounts)
            .map(function (sid) {
                return {
                    id: sid,
                    name: SKILL_MAP[sid] ? SKILL_MAP[sid].name : sid,
                    count: skillCounts[sid]
                };
            })
            .sort(function (a, b) {
                return b.count - a.count || a.name.localeCompare(b.name, "en");
            })
            .slice(0, 5);

        return {
            label: label,
            totalPostings: uniquePostings.length,
            salarySampleCount: salaryMidpoints.length,
            medianSalaryVndMonth: medianVnd,
            topSkills: topSkills,
            postingIds: seenIds
        };
    }

    function getComparisonData(params) {
        var mode = params.mode;
        var expYears =
            params.experienceYears === "" || params.experienceYears === null || params.experienceYears === undefined
                ? null
                : Number(params.experienceYears);

        var startDate = addDays(REFERENCE_DATE, -89);
        var basePostings = JOB_POSTINGS.filter(function (p) {
            return p.posted_date >= startDate && p.posted_date <= REFERENCE_DATE && matchesExperience(p, expYears);
        });

        var sideA;
        var sideB;
        var sharedPostingCount = 0;
        var contextSummary = "";
        var languageExplanation = null;

        if (mode === "roles") {
            var provName = PROVINCE_MAP[params.provinceShared] || params.provinceShared;
            var matchesA = basePostings.filter(function (p) {
                return p.job_role_code === params.roleA && p.province_ids.indexOf(params.provinceShared) !== -1;
            });
            var matchesB = basePostings.filter(function (p) {
                return p.job_role_code === params.roleB && p.province_ids.indexOf(params.provinceShared) !== -1;
            });
            sideA = buildSideStats(ROLE_MAP[params.roleA] || params.roleA, matchesA, null);
            sideB = buildSideStats(ROLE_MAP[params.roleB] || params.roleB, matchesB, null);
            contextSummary = "Hai vị trí tại " + provName;
        } else if (mode === "provinces") {
            var roleName = ROLE_MAP[params.roleShared] || params.roleShared;
            var matchesProvA = basePostings.filter(function (p) {
                return p.job_role_code === params.roleShared && p.province_ids.indexOf(params.provinceA) !== -1;
            });
            var matchesProvB = basePostings.filter(function (p) {
                return p.job_role_code === params.roleShared && p.province_ids.indexOf(params.provinceB) !== -1;
            });
            sideA = buildSideStats(roleName + " · " + (PROVINCE_MAP[params.provinceA] || params.provinceA), matchesProvA, null);
            sideB = buildSideStats(roleName + " · " + (PROVINCE_MAP[params.provinceB] || params.provinceB), matchesProvB, null);
            contextSummary = roleName + " tại hai tỉnh/thành";

            // Check multi-province postings appearing in both provinces
            Object.keys(sideA.postingIds).forEach(function (id) {
                if (sideB.postingIds[id]) sharedPostingCount++;
            });
        } else {
            // Mode C: Hai ngôn ngữ lập trình
            // Future SQLite integration: JOIN job_postings -> job_posting_skills -> skills
            var sharedRoleName = ROLE_MAP[params.roleShared] || params.roleShared;
            var sharedProvId = params.provinceShared || "all";
            var sharedProvLabel =
                sharedProvId === "all" ? "Tất cả tỉnh/thành" : PROVINCE_MAP[sharedProvId] || sharedProvId;

            var langNameA = SKILL_MAP[params.langA] ? SKILL_MAP[params.langA].name : params.langA;
            var langNameB = SKILL_MAP[params.langB] ? SKILL_MAP[params.langB].name : params.langB;

            var roleProvPool = basePostings.filter(function (p) {
                if (p.job_role_code !== params.roleShared) return false;
                if (sharedProvId !== "all" && p.province_ids.indexOf(sharedProvId) === -1) return false;
                return true;
            });

            var matchesLangA = roleProvPool.filter(function (p) {
                return p.skill_ids.indexOf(params.langA) !== -1;
            });
            var matchesLangB = roleProvPool.filter(function (p) {
                return p.skill_ids.indexOf(params.langB) !== -1;
            });

            // Omit each side's selected language from its own Top 5 companion skills
            sideA = buildSideStats(sharedRoleName + " · " + langNameA, matchesLangA, params.langA);
            sideB = buildSideStats(sharedRoleName + " · " + langNameB, matchesLangB, params.langB);
            sideA.excludedSkillName = langNameA;
            sideB.excludedSkillName = langNameB;

            Object.keys(sideA.postingIds).forEach(function (id) {
                if (sideB.postingIds[id]) sharedPostingCount++;
            });

            contextSummary = sharedRoleName + " · " + sharedProvLabel;
            languageExplanation =
                "Thống kê lương được tính từ các tin tuyển dụng có nhắc đến từng ngôn ngữ lập trình tương ứng.";
        }

        var canCompareSalary =
            sideA.medianSalaryVndMonth !== null && sideB.medianSalaryVndMonth !== null;
        var absoluteDiffVnd = canCompareSalary
            ? Math.abs(sideA.medianSalaryVndMonth - sideB.medianSalaryVndMonth)
            : null;

        return {
            mode: mode,
            dateRangeLabel: formatDateVN(startDate) + " – " + formatDateVN(REFERENCE_DATE),
            contextSummary: contextSummary,
            experienceYears: expYears,
            languageExplanation: languageExplanation,
            sharedPostingCount: sharedPostingCount,
            canCompareSalary: canCompareSalary,
            absoluteDiffVnd: absoluteDiffVnd,
            sideA: {
                label: sideA.label,
                totalPostings: sideA.totalPostings,
                salarySampleCount: sideA.salarySampleCount,
                medianSalaryVndMonth: sideA.medianSalaryVndMonth,
                topSkills: sideA.topSkills,
                excludedSkillName: sideA.excludedSkillName || null
            },
            sideB: {
                label: sideB.label,
                totalPostings: sideB.totalPostings,
                salarySampleCount: sideB.salarySampleCount,
                medianSalaryVndMonth: sideB.medianSalaryVndMonth,
                topSkills: sideB.topSkills,
                excludedSkillName: sideB.excludedSkillName || null
            }
        };
    }

    /* --------------------------------------------------------------------------
       Data Access API 5: Job Listing (/jobs) & Job Detail (/jobs/<id>)
       Future Flask / SQLite Integration Points:
         - Replace getJobsList(params) with Flask route /jobs (SSR) or GET /api/jobs
           querying `job_postings` joined with `job_posting_provinces`,
           `job_posting_skills`, `skills`, `sources`, and `education_levels`.
         - Deduplicate with DISTINCT job_postings.id so multi-province / multi-skill
           postings are counted and listed once per result set.
         - Experience filter "no_experience" must check an explicit no-experience flag
           in SQLite (not NULL experience and not exp_min_years = 0 alone).
         - Education filter "NOT_REQUIRED" must match education_level_code = 'NOT_REQUIRED'
           only (must NOT match education_level_code IS NULL).
         - Salary-eligible checkbox must apply the exact same monthly VND salary
           validity predicate used by dashboard metrics and observed salary comparisons.
         - Replace getJobById(id) with Flask route /jobs/<id> querying job_postings
           including its external `url` column for the original posting link.
       -------------------------------------------------------------------------- */
    function getJobsList(params) {
        var p = params || {};
        var periodDays = p.periodDays === 30 || p.periodDays === "30" ? 30 : p.periodDays === 90 || p.periodDays === "90" ? 90 : "all";
        var sourceId = p.sourceId && p.sourceId !== "all" ? String(p.sourceId) : "all";
        var provinceId = p.provinceId && p.provinceId !== "all" ? String(p.provinceId) : "all";
        var roleCode = p.roleCode && p.roleCode !== "all" ? String(p.roleCode) : "all";
        var skillId = p.skillId && p.skillId !== "all" ? String(p.skillId) : "all";
        var expMode = p.expMode === "no_experience" || p.expMode === "years" ? p.expMode : "all";
        var expYears =
            expMode === "years" &&
            p.expYears !== null &&
            p.expYears !== undefined &&
            String(p.expYears).trim() !== ""
                ? Number(p.expYears)
                : null;
        var educationCode = p.educationCode && p.educationCode !== "all" ? String(p.educationCode) : "all";
        var salaryBand = p.salaryBand && SALARY_BAND_MAP[p.salaryBand] ? String(p.salaryBand) : "all";
        var salaryEligibleOnly = Boolean(p.salaryEligibleOnly);
        var sortBy = p.sortBy === "salary_asc" ? "salary_asc" : "salary_desc";
        var pageSize = typeof p.pageSize === "number" && p.pageSize > 0 ? Math.floor(p.pageSize) : 15;
        var requestedPage = typeof p.page === "number" && p.page >= 1 ? Math.floor(p.page) : 1;

        var startDate = null;
        if (periodDays === 30 || periodDays === 90) {
            startDate = addDays(REFERENCE_DATE, -(periodDays - 1));
        }

        var seenIds = {};
        var matched = [];

        // Step 1: Apply all filters first
        for (var i = 0; i < JOB_POSTINGS.length; i++) {
            var item = JOB_POSTINGS[i];
            if (seenIds[item.id]) continue;

            if (startDate !== null && (item.posted_date < startDate || item.posted_date > REFERENCE_DATE)) {
                continue;
            }
            if (sourceId !== "all" && item.source_id !== sourceId) continue;
            if (provinceId !== "all" && item.province_ids.indexOf(provinceId) === -1) continue;
            if (roleCode !== "all" && item.job_role_code !== roleCode) continue;
            if (skillId !== "all" && item.skill_ids.indexOf(skillId) === -1) continue;

            // Experience filter: explicit 3-mode logic
            if (expMode === "no_experience") {
                // Match ONLY postings explicitly flagged as requiring no experience
                if (item.no_experience_required !== true) continue;
            } else if (expMode === "years" && expYears !== null && !isNaN(expYears)) {
                // Numeric experience matching with inclusive bounds; excludes unknown [null, null]
                if (!matchesExperience(item, expYears)) continue;
            }

            // Education filter: strict match against education_level_code (NULL never matches NOT_REQUIRED)
            if (educationCode !== "all") {
                if (item.education_level_code !== educationCode) continue;
            }

            // Salary band radio filter (monthly VND midpoint / exact fixed salary, or explicit negotiable)
            if (salaryBand !== "all" && !matchesSalaryBand(item, salaryBand)) {
                continue;
            }

            // Salary eligibility filter: exact same monthly VND numeric salary rule
            if (salaryEligibleOnly && !isUsableMonthlyVndSalary(item)) {
                continue;
            }

            seenIds[item.id] = true;
            matched.push(item);
        }

        // Step 2: Sort second using comparable numeric monthly VND salary.
        // Postings with no comparable numeric salary ALWAYS come after numeric postings in both directions.
        // Tie-breakers: newest posted_date first, then posting ID ascending for stable pagination.
        matched.sort(function (a, b) {
            var valA = getSalaryMidpointVnd(a);
            var valB = getSalaryMidpointVnd(b);
            var hasA = valA !== null;
            var hasB = valB !== null;

            if (hasA && !hasB) return -1;
            if (!hasA && hasB) return 1;

            if (hasA && hasB && valA !== valB) {
                return sortBy === "salary_asc" ? valA - valB : valB - valA;
            }

            if (a.posted_date !== b.posted_date) {
                return a.posted_date < b.posted_date ? 1 : -1;
            }
            return a.id.localeCompare(b.id);
        });

        // Step 3: Paginate last
        var totalCount = matched.length;
        var totalPages = totalCount === 0 ? 1 : Math.ceil(totalCount / pageSize);
        var safePage = Math.min(Math.max(1, requestedPage), totalPages);
        var startOffset = (safePage - 1) * pageSize;
        var pageSlice = matched.slice(startOffset, startOffset + pageSize).map(buildPostingViewModel);

        return {
            items: pageSlice,
            totalCount: totalCount,
            page: safePage,
            pageSize: pageSize,
            totalPages: totalPages,
            startIndex: totalCount === 0 ? 0 : startOffset + 1,
            endIndex: totalCount === 0 ? 0 : startOffset + pageSlice.length,
            sortBy: sortBy,
            salaryBand: salaryBand,
            dateRange: startDate
                ? {
                        startDate: startDate,
                        endDate: REFERENCE_DATE,
                        label: formatDateVN(startDate) + " – " + formatDateVN(REFERENCE_DATE),
                        periodDays: periodDays
                    }
                : {
                        startDate: addDays(REFERENCE_DATE, -89),
                        endDate: REFERENCE_DATE,
                        label: formatDateVN(addDays(REFERENCE_DATE, -89)) + " – " + formatDateVN(REFERENCE_DATE),
                        periodDays: "all"
                    }
        };
    }

    function getJobById(id) {
        if (!id) return null;
        var normalized = String(id).trim().toUpperCase();
        for (var i = 0; i < JOB_POSTINGS.length; i++) {
            if (JOB_POSTINGS[i].id.toUpperCase() === normalized) {
                return buildPostingViewModel(JOB_POSTINGS[i]);
            }
        }
        return null;
    }

    /* --------------------------------------------------------------------------
       Export public namespace on window
       -------------------------------------------------------------------------- */
    global.ITCareerLensData = {
        getFilterOptions: getFilterOptions,
        getSalaryModelConfig: getSalaryModelConfig,
        getDashboardData: getDashboardData,
        predictSalaryMock: predictSalaryMock,
        getSalaryExperienceSeries: getSalaryExperienceSeries,
        getSalaryTopProvinces: getSalaryTopProvinces,
        getComparisonData: getComparisonData,
        getJobsList: getJobsList,
        getJobById: getJobById,
        matchesSalaryBand: matchesSalaryBand,
        getSalaryMidpointVnd: getSalaryMidpointVnd,
        formatInt: formatInt,
        formatDecimal: formatDecimal,
        formatPercent: formatPercent,
        formatVndToMillions: formatVndToMillions,
        formatDateVN: formatDateVN
    };
})(window);
