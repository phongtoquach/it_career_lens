"""Trích xuất kỹ năng riêng cho ITviec và JobsGo từ tag và nội dung tin."""

import re
import unicodedata

from .normalize import extract_technologies, normalize_skills


# Tên đầu tiên là nhãn chuẩn. Giữ dấu để tránh nhầm từ tiếng Việt với tên công cụ.
LABELS = (
    "Microsoft 365|M365", "Office 365|O365", "Microsoft Office|MS Office|MS-Office",
    "Excel", "PowerPoint", "Tin học văn phòng|vi tính văn phòng", "Google Workspace", "Google Sheets",
    "Microsoft Cloud", "Microsoft Security", "Bảo trì thiết bị CNTT", "Định vị GPS",
    "Quản lý chất lượng", "Kiểm soát chất lượng", "Đấu thầu", "Quản lý kho",
    "Chăm sóc khách hàng|CSKH|customer service", "Phân tích nhu cầu",
    "Thiết kế website|thiết kế web|web design", "Kiểm thử website|test website",
    "Gán nhãn dữ liệu|gán nhãn|data labeling|data annotation", "Bảo trì định kỳ",
    "Active Directory", "Windows Server", "Windows", "Linux", "Ubuntu", "VMware",
    "IT Support|hỗ trợ IT|hỗ trợ CNTT|IT hỗ trợ", "Technical Support|hỗ trợ kỹ thuật",
    "IT Helpdesk|helpdesk|help desk", "Phần cứng|hardware", "Quản trị hệ thống",
    "Mạng máy tính|computer networks|computer networking", "Hệ thống mạng",
    "Quản trị mạng", "Thiết bị mạng", "Hạ tầng mạng", "LAN", "WAN", "VLAN",
    "WiFi|wi-fi", "TCP/IP", "DNS", "DHCP", "VPN", "Firewall|tường lửa",
    "Router", "Switch mạng", "Cisco", "Fortinet", "MikroTik", "CCNA",
    "Camera giám sát|CCTV|lắp đặt camera", "Cáp quang", "Mạng viễn thông",
    "Xử lý sự cố|khắc phục sự cố|troubleshooting", "An ninh mạng|cybersecurity|cyber security",
    "An toàn thông tin|information security", "Bảo mật", "Pentest|penetration testing",
    "SIEM", "ISO 27001", "SAP", "ERP", "CRM", "Odoo", "Oracle", "Power BI|PowerBI",
    "Tableau", "ETL", "Data Warehouse", "Big Data", "Phân tích dữ liệu|data analysis",
    "Machine Learning|học máy", "Deep Learning", "ChatGPT", "n8n", "AI Agent",
    "LLM|LLMs|large language model|large language models", "Computer Vision",
    "Generative AI|GenAI", "NLP|natural language processing", "MLOps", "OpenCV",
    "GCP|Google Cloud Platform", "Kafka|Apache Kafka", "Spark|Apache Spark", "PySpark",
    "Airflow|Apache Airflow", "Terraform", "Ansible", "GitHub Actions", "Grafana",
    "Prometheus", "RabbitMQ", "Elasticsearch", "Kibana", "Nginx", "VBA",
    "Android", "iOS", "macOS", "OOP|object-oriented programming|lập trình hướng đối tượng", "MVC", "ORM",
    "VB.NET", "JUnit", "Jest", "Pytest", "WebSocket|websockets", "NoSQL",
    "Cấu trúc dữ liệu|data structures", "Thuật toán|algorithms", "Data Lake",
    "UI/UX|UX/UI", "Unit Test|unit tests|unit testing", "IoT|internet of things",
    "Integration Testing|kiểm thử tích hợp", "Regression Testing|kiểm thử hồi quy",
    "Functional Testing|kiểm thử chức năng", "API Testing|kiểm thử API", "Trello",
    "DevOps", "OWASP", "Burp Suite", "Wireshark", "RAG|retrieval-augmented generation",
    "API", "Postman", "Swagger", "HTML|HTML5", "CSS|CSS3", "WordPress", "GitHub",
    "GitLab", "CI/CD|CI-CD", "Jenkins", "Figma", "Photoshop", "Illustrator", "AutoCAD",
    "Jira", "Confluence", "Agile", "Scrum", "Kanban", "UML", "BPMN", "Visio",
    "Phân tích nghiệp vụ|business analysis", "Phân tích yêu cầu|requirements analysis",
    "Phân tích hệ thống", "Thiết kế hệ thống", "Quản lý dự án|project management|quản lý các dự án",
    "Triển khai phần mềm", "Triển khai hệ thống", "Triển khai ERP", "Tư vấn giải pháp",
    "Kiểm thử phần mềm|software testing|kiểm thử và đánh giá phần mềm|software tester",
    "Manual Testing|manual test|test manual|kiểm thử thủ công",
    "Automation Testing|automation test|kiểm thử tự động", "Test Case|test cases|testcase",
    "Test Plan|kế hoạch kiểm thử", "UAT", "PCB", "SMT", "Auto Insert|automatic insertion", "PLC",
    "Tiếng Nhật|Japanese", "Tiếng Trung|tiếng Hoa|Chinese", "Tiếng Anh|English",
    "Làm việc nhóm|làm việc theo nhóm|teamwork|team work", "Giải quyết vấn đề|problem solving|problem-solving",
    "Tư duy logic", "Tư duy phân tích", "Thuyết trình", "Quản lý thời gian",
    "Giao tiếp|kỹ năng giao tiếp|communication skills",
)
ALIASES = {
    alias.casefold(): group.split("|")[0]
    for group in LABELS for alias in group.split("|")
}
PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True))) + r")(?!\w)"
)
# Một số tin có danh sách gợi ý không liên quan ở cuối phần yêu cầu.
FOOTER = re.compile(r"\nKỹ năng:[ \t]*\r?\n(?P<tags>[^\n]+)\s*\Z")

# Ưu tiên slug đã có trong tag của ITviec nếu hai nhãn cùng nghĩa.
EQUIVALENTS = {
    "tieng-anh": "english", "tieng-nhat": "japanese", "tieng-trung": "chinese",
    "an-ninh-mang": "cybersecurity", "an-toan-thong-tin": "information-security",
    "phan-tich-nghiep-vu": "business-analysis", "phan-tich-du-lieu": "data-analysis",
    "quan-ly-du-an": "project-management", "automation-testing": "automation-test",
    "photoshop": "adobe-photoshop", "illustrator": "adobe-illustrator",
    "pentest": "penetration-testing", "html": "html5", "data-warehouse": "data-warehousing",
}


def posting_skills(raw_skills, title, description, requirements):
    skills = normalize_skills(raw_skills)
    auto_insert = re.search(r"\bauto(?:matic)? insert(?:ion)?\b", description or "", re.I)
    for value in (title, description, requirements):
        text = unicodedata.normalize("NFC", " ".join((value or "").split()))
        # SWIFT trong chuẩn thanh toán ngân hàng không phải ngôn ngữ Swift.
        if re.search(r"\b(?:ISO 8583|SWIFT CSP|SWIFT CSCF|banking protocols)\b", text, re.I):
            text = re.sub(r"\bSWIFT\b", " ", text)
        # Bộ dò chung bỏ dấu, khiến "lựa chọn" bị nhận nhầm là ngôn ngữ Lua.
        technologies = extract_technologies(text)
        if not re.search(r"\blua\b", text, re.I):
            technologies.pop("lua", None)
        skills.update(technologies)
        content = re.sub(r"\bkhoa học máy tính\b|\blây lan\b|\bgiao tiếp (?:giữa|api)\b"
                         r"|\bđiện thoại hệ điều hành android\b|\bkhông (?:yêu cầu|cần) tiếng anh\b",
                         " ", text.casefold())
        content = re.sub(r"\b(?:japanese|chinese|english) (?=clients?|companies|company|customers?|market\b)",
                         " ", content)
        labels = [ALIASES[m.group()] for m in PATTERN.finditer(content)]
        if "API Testing" in labels:
            labels.append("API")
        if not auto_insert and re.search(r"\bAI\b|trí tuệ nhân tạo|artificial intelligence", text):
            labels.append("AI")
        skills.update(normalize_skills(labels))
    for alias, tag in EQUIVALENTS.items():
        if tag in skills:
            skills.pop(alias, None)
    return skills


def jobsgo_skills(raw_skills, title, description, requirements):
    body = FOOTER.sub("", requirements or "")
    skills = posting_skills(raw_skills, title, description, body)
    footer = FOOTER.search(requirements or "")
    if footer:
        # Chỉ bổ sung nhãn gợi ý khi công việc có nội dung tương ứng.
        context = " ".join((title or "", description or "", body)).casefold()
        evidence = {
            "it-support": r"helpdesk|hỗ trợ (?:it|cntt|kỹ thuật)|it support",
            "technical-support": r"helpdesk|hỗ trợ (?:it|cntt|kỹ thuật)|it support|it hỗ trợ",
            "tu-van-giai-phap": r"tư vấn triển khai|tư vấn phần mềm",
            "trien-khai-erp": r"\berp\b|odoo",
            "phan-tich-yeu-cau": r"đặc tả yêu cầu|phân tích .*yêu cầu",
            "manual-testing": r"test ?case|kịch bản test|kiểm thử thủ công",
            "git": r"\bgitlab\b|\bgithub\b",
            "sql": r"\bpostgresql\b|\bmysql\b|truy vấn sql|data warehouse",
            "net": r"\basp\.net\b|\.net core",
        }
        tags = posting_skills([], None, None, footer["tags"])
        for slug, pattern in evidence.items():
            if slug in tags and re.search(pattern, context):
                skills[slug] = tags[slug]
    return skills
