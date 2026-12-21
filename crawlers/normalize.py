"""Chuẩn hóa dữ liệu thô theo cấu trúc chung của các crawler.

Mỗi crawler tự đọc HTML và trả về các trường như title, posted, experience,
salary_raw, structured_salary và skills trước khi gọi normalize_job.
"""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal


def folded(text):
    value = unicodedata.normalize("NFD", (text or "").casefold()).replace("đ", "d")
    return "".join(char for char in value if not unicodedata.combining(char))


def normalize_date(value):
    if not value:
        return None

    value = re.sub(r"^\s*(?:ngày đăng|đăng ngày)\s*:?\s*", "", value, flags=re.I).strip()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value).replace(",", "."))
    except ArithmeticError:
        return None
    if not amount.is_finite() or not 0 <= amount < 10**15:
        return None
    return float(amount)


def salary_fields(raw, structured):
    structured = structured if isinstance(structured, dict) else {}
    value = structured.get("value")
    value = value if isinstance(value, dict) else {}
    fixed = number(value.get("value"))
    minimum = number(value.get("minValue", fixed))
    maximum = number(value.get("maxValue", fixed))
    if minimum is not None and maximum is not None and minimum > maximum:
        minimum = maximum = None
    currency = str(structured.get("currency") or "").upper()
    currency = currency if re.fullmatch(r"[A-Z]{3}", currency) else None
    period = str(value.get("unitText") or "").upper()
    period = period if period in {"HOUR", "DAY", "WEEK", "MONTH", "YEAR"} else None
    text = folded(raw)
    if period is None:
        period = next((code for word, code in (
            ("gio", "HOUR"), ("ngay", "DAY"), ("tuan", "WEEK"), ("thang", "MONTH"), ("nam", "YEAR"),
        ) if re.search(rf"(?:/|moi\s+)\s*{word}\b", text)), None)
    if minimum is not None or maximum is not None:
        return minimum, maximum, currency, period

    match = re.fullmatch(
        r"\s*(tu\s+|tren\s+|toi da\s+|den\s+|duoi\s+)?"
        r"(\d+(?:[.,]\d{1,2})?)\s*(trieu|usd|vnd|\$)?"
        r"(?:\s*[-–—]\s*(\d+(?:[.,]\d{1,2})?)\s*(trieu|usd|vnd|\$)?)?"
        r"\s*(?:/\s*(?:gio|ngay|tuan|thang|nam))?\s*",
        text,
    )
    if not match:
        return None, None, None, None

    qualifier, first, first_unit, second, second_unit = match.groups()
    units = {"trieu": (1_000_000, "VND"), "vnd": (1, "VND"), "usd": (1, "USD"), "$": (1, "USD")}
    if first_unit is None and second_unit is None:
        return None, None, None, None
    first_scale, currency = units[first_unit or second_unit]
    second_scale, second_currency = units[second_unit or first_unit]
    first = number(first)
    second = number(second)
    if first is None or currency != second_currency:
        return None, None, None, None
    first *= first_scale
    if second is not None:
        second *= second_scale
        return (first, second, currency, period) if first <= second else (None, None, None, None)
    if qualifier and qualifier.strip() in {"toi da", "den", "duoi"}:
        return None, first, currency, period
    if qualifier:
        return first, None, currency, period
    return first, first, currency, period


def experience_fields(value):
    text = folded(value).strip()
    if text in {"khong yeu cau kinh nghiem", "khong yeu cau", "chua co kinh nghiem", "khong can kinh nghiem"}:
        return 0, None
    match = re.fullmatch(
        r"(?:it nhat\s+|toi thieu\s+|tu\s+|tren\s+|duoi\s+|toi da\s+)?"
        r"(\d+(?:[.,]\d+)?)\s*(?:(?:[-–—]|den)\s*(\d+(?:[.,]\d+)?)\s*)?(nam|thang)"
        r"(?:\s+(?:kinh nghiem(?: chuyen mon)?|tro len))?",
        text,
    )
    if not match:
        return None, None
    first, second, unit = match.groups()
    minimum, maximum = number(first), number(second)
    factor = 12 if unit == "thang" else 1
    if minimum is None or (maximum is not None and maximum < minimum):
        return None, None
    if text.startswith(("duoi ", "toi da ")):
        return None, minimum / factor
    return minimum / factor, maximum / factor if maximum is not None else None


BRSE_ROLE = "BRIDGE_SYSTEM_ENGINEER"
BRSE_TITLE = re.compile(
    r"\b(?:br ?se|bridge systems? engineer|bridge software engineer|bridge se|"
    r"ky su cau noi|ky su phan mem cau noi|ky su he thong cau noi|lap trinh vien cau noi)\b"
)


def is_brse_title(value):
    return bool(
        BRSE_TITLE.search(value)
        or re.fullmatch(r"(?:(?:senior|junior|lead) )?bse", value)
        or (
            re.search(r"\bbse\b", value)
            and re.search(r"\b(?:tieng nhat|japanese|jlpt|n[1-5])\b", value)
        )
    )


ROLE_DUTIES = {
    BRSE_ROLE: (
        r"\b(?:tuyen(?: dung)?|vi tri|hiring|looking for(?: an?)?) (?:\w+ ){0,2}" + BRSE_TITLE.pattern,
        r"\b(?:lam|dong vai tro) cau noi giua (?:\w+ ){0,5}(?:khach hang|doi tac) nhat(?: ban)?"
        r" va (?:\w+ ){0,6}(?:phat trien|lap trinh|ky thuat)\b",
    ),
    "GAME_DEVELOPER": (
        r"\b(?:lap trinh|phat trien|xay dung|trien khai|develop|build|implement|program)"
        r"(?:(?! (?:servers?|may chu|backend|back end)\b) \w+){0,4} "
        r"(?:gameplay|game mechanics|game systems|games?|tro choi|co che game|co che tro choi)\b"
        r"(?! (?:servers?|backend|back end|apis?|testing|test|qa|content)\b)",
    ),
    "EMBEDDED_SOFTWARE_ENGINEER": (
        r"\b(?:lap trinh|phat trien|xay dung|viet|develop|build|write|implement|maintain)"
        r"(?: \w+){0,4} (?:firmware|phan mem nhung|embedded software)\b",
    ),
    "AI_ML_ENGINEER": (
        r"\b(?:xay dung|phat trien|trien khai|huan luyen|develop|build|deploy|train)"
        r"(?: \w+){0,4} (?:rag pipelines?|mo hinh (?:llm|ai|machine learning)|"
        r"machine learning models?|large language models?)\b",
    ),
    "BACKEND_DEVELOPER": (
        r"\b(?:xay dung|phat trien|lap trinh|develop|build|implement|maintain)"
        r"(?: \w+){0,4} (?:game servers?|servers? game|may chu game)\b",
        r"\b(?:tuyen(?: dung)?|vi tri|hiring|looking for(?: an?)?) (?:\w+ ){0,3}back ?end (?:developers?|engineers?)\b",
        r"\b(?:xay dung|phat trien|thiet ke|duy tri|develop|build|design|maintain)"
        r"(?: \w+){0,5} (?:back ?end|rest(?:ful)? apis?|server side)\b",
    ),
    "FRONTEND_DEVELOPER": (
        r"\b(?:tuyen(?: dung)?|vi tri|hiring|looking for(?: an?)?) "
        r"(?:\w+ ){0,3}front ?end (?:developers?|engineers?)\b",

        r"\b(?:xay dung|phat trien|lap trinh|develop|build|implement)"
        r"(?: \w+){0,5} (?:front ?end|giao dien web|web user interfaces?)\b",

        r"\b(?:xay dung|phat trien|lap trinh|develop|build|implement)"
        r"(?: \w+){0,5} (?:giao dien(?: nguoi dung)?|user interfaces?)"
        r"(?: \w+){0,5} (?:react|vue|angular|html|css)\b",
    ),
    "FULLSTACK_DEVELOPER": (
        r"\b(?:tuyen(?: dung)?|vi tri|hiring|looking for(?: an?)?) (?:\w+ ){0,3}full ?stack (?:developers?|engineers?)\b",
        r"\b(?:xay dung|phat trien|lap trinh|develop|build|implement)"
        r"(?: \w+){0,5} full ?stack\b",
    ),
    "MOBILE_DEVELOPER": (
        r"\b(?:xay dung|phat trien|lap trinh|develop|build)"
        r"(?: \w+){0,4} (?:ung dung (?:di dong|ios|android)|(?:mobile|ios|android) (?:apps?|applications?))\b",
    ),
    "QA_TESTER": (
        r"\b(?:viet|thiet ke|thuc hien|write|design|execute)(?: \w+){0,4} test cases?\b",
    ),
    "IT_HELPDESK": (
        r"\b(?:tiep nhan|phan loai|xu ly)(?: \w+){0,5} ticket(?:s)?(?: \w+){0,3} (?:ho tro|nguoi dung)\b",
    ),
    "IT_SUPPORT_SPECIALIST": (
        r"\b(?:cai dat|sua chua|bao tri|xu ly su co)(?: \w+){0,3} (?:may tinh|may in)\b",
    ),
    "SYSTEM_ADMINISTRATOR": (
        r"\b(?:quan tri|van hanh|administer)(?: \w+){0,3} (?:may chu|servers?|active directory|he dieu hanh may chu)\b",
    ),
    "NETWORK_ENGINEER": (
        r"\b(?:thiet ke|cau hinh|van hanh)(?: \w+){0,3} (?:ha tang mang|thiet bi mang|routers?|switches?)\b",
    ),
    "SOFTWARE_IMPLEMENTATION_SPECIALIST": (
        r"\b(?:dao tao|huong dan)(?: \w+){0,3} (?:khach hang|nguoi dung)(?: \w+){0,4} su dung phan mem\b",
    ),
    "BUSINESS_ANALYST": (
        r"\b(?:thu thap|phan tich|lam ro)(?: \w+){0,4} yeu cau nghiep vu\b",
    ),
}


def role_from_duties(details, roles):
    matches = set()
    for detail in details:
        for clause in re.split(r"[\n.!?;]+", folded(detail)):
            clause = " ".join(re.sub(r"[^a-z0-9]+", " ", clause).split())
            if not clause or re.search(r"\b(?:khong yeu cau|khong can|uu tien|loi the|nice to have)\b", clause):
                continue
            for code, patterns in ROLE_DUTIES.items():
                if code in roles and any(re.search(pattern, clause) for pattern in patterns):
                    matches.add(code)
    if "FULLSTACK_DEVELOPER" in matches:
        matches.difference_update({"BACKEND_DEVELOPER", "FRONTEND_DEVELOPER"})
    elif matches == {"BACKEND_DEVELOPER", "FRONTEND_DEVELOPER"} and "FULLSTACK_DEVELOPER" in roles:
        return "FULLSTACK_DEVELOPER"
    return next(iter(matches)) if len(matches) == 1 else None


def role_code(title, specialty, roles, description=None, requirements=None):
    aliases = {
        "BACKEND_DEVELOPER": (
            "backend", "back end", "nodejs developer", "node js developer",
            "game server developer", "game server engineer", "game server programmer",
            "lap trinh may chu game", "lap trinh server game",
        ),
        "GAME_DEVELOPER": (
            "game developer", "game dev", "game programmer", "game engineer", "game software engineer",
            "gameplay developer", "gameplay programmer", "gameplay engineer",
            "game client developer", "game client programmer", "game engine developer",
            "game engine programmer", "gameplay programming", "game development",
            "lap trinh game", "lap trinh vien game", "phat trien game", "lap trinh tro choi",
            "lap trinh vien tro choi", "phat trien tro choi",
        ),
        "FRONTEND_DEVELOPER": ("frontend", "front end", "react developer", "nextjs developer", "next js developer", "angular developer"),
        "FULLSTACK_DEVELOPER": ("fullstack", "full stack"),
        "MOBILE_DEVELOPER": ("android developer", "ios developer", "flutter developer",
                             "react native developer", "lap trinh vien di dong"),
        "QA_TESTER": (
            "qa", "tester", "sdet", "kiem thu phan mem", "qa automation engineer",
            "kiem thu game", "kiem thu tro choi", "game testing", "game quality assurance",
        ),
        "IT_HELPDESK": ("it helpdesk", "it help desk", "service desk", "ky thuat helpdesk"),
        "IT_SUPPORT_SPECIALIST": ("it support", "ho tro ky thuat it", "ky thuat may tinh may in"),
        "SOFTWARE_IMPLEMENTATION_SPECIALIST": ("trien khai phan mem", "software implementation"),
        "SOFTWARE_DEVELOPER": ("software engineer", 'ky su phan mem', "lap trinh vien phan mem", "lap trinh vien",
                               "net developer", "nhan vien phat trien web", "developer phat trien phan mem"),
        "ERP_DEVELOPER": ("sap abap developer", "odoo developer"),
        "ERP_CONSULTANT": ("sap functional consultant", "odoo functional consultant"),
        "EMBEDDED_SOFTWARE_ENGINEER": (
            "embedded engineer", "embedded developer", "embedded software developer",
            "embedded iot engineer", "embedded iot developer", "iot embedded engineer",
            "firmware engineer", "firmware developer", "lap trinh nhung",
            "ky su phan mem nhung",
        ),
        "IOT_ENGINEER": (
            "iot engineer", "iot developer", "iot software engineer", "iot solution engineer",
            "iot integration engineer", "ky su iot", "lap trinh vien iot", "ky su giai phap iot",
        ),
        "CLOUD_ENGINEER": ("iot cloud engineer", "cloud iot engineer"),
        "CYBERSECURITY_ENGINEER": (
            "iot security", "embedded security", "security of embedded systems",
            "bao mat iot", "bao mat he thong nhung", "kiem thu va danh gia bao mat",
        ),
        "SECURITY_ANALYST": ("soc analyst", "security analyst"),
        "DEVOPS_ENGINEER": ("devops", "devops engineer"),
        "SITE_RELIABILITY_ENGINEER": ("sre",),
        "AI_ML_ENGINEER": (
            "machine learning engineer", "ai engineer", "ml engineer", "ai developer",
            "ai software engineer", "lap trinh ai", "lap trinh vien ai",
            "ky su ai", "ky su tri tue nhan tao",
        ),
        "BUSINESS_ANALYST": ("it business analyst", "business analyst", "it business analysis", "business analysis",
                             "phan tich nghiep vu", "busines analyst", "BA", "ba"),
        "IT_PROJECT_MANAGER": ("quan ly trien khai du an ha tang cntt", "quan ly du an cntt", "project manager" "quan ly du an"),
        "SYSTEM_ADMINISTRATOR": ("system admin", "quan tri he thong"),
        "NETWORK_ENGINEER": ("ky su ha tang vien thong", "ky su mang"),
        "ROBOTICS_ENGINEER": ("robotics engineer", "ky su robot", "ky su robotics"),
        "SOFTWARE_ENGINEERING_MANAGER": ("software engineering manager", "truong phong ky thuat phan mem", "truong phong phan mem"),
        "INDUSTRIAL_AUTOMATION_ENGINEER": ("ky su lap trinh plc", "ky su tu dong hoa", "plc engineer"),
    }

    title_key = re.sub(r"[^a-z0-9]+", " ", folded(title)).strip()
    if re.search(r"\bphan tich nghiep vu\b.*\bva kiem thu\b", title_key):
        return None
    if "IT_PROJECT_MANAGER" in roles and re.fullmatch(
        r"project manager(?: (?:tu )?\d+ nam(?: kn| kinh nghiem)?)?", title_key
    ):
        return "IT_PROJECT_MANAGER"

    generic_match = None
    generic_iot = False
    specialty_key = re.sub(r"[^a-z0-9]+", " ", folded(specialty)).strip()
    for search in (title_key, specialty_key):
        if not search:
            continue
        if BRSE_ROLE in roles and is_brse_title(search):
            return BRSE_ROLE
        if re.search(r"\bfull\s?stack\b", search) and "FULLSTACK_DEVELOPER" in roles:
            return "FULLSTACK_DEVELOPER"
        matches = set()
        for code, name in roles.items():
            label = re.sub(r"[^a-z0-9]+", " ", folded(name)).strip()
            phrases = (label, *aliases.get(code, ()))
            if any(phrase and f" {phrase} " in f" {search} " for phrase in phrases):
                matches.add(code)
        if "SOFTWARE_DEVELOPER" in matches:
            generic_match = "SOFTWARE_DEVELOPER"
            matches.remove("SOFTWARE_DEVELOPER")
        if "IOT_ENGINEER" in matches:
            generic_iot = True
            matches.remove("IOT_ENGINEER")
        if matches == {"GAME_DEVELOPER", "BACKEND_DEVELOPER"}:
            return "BACKEND_DEVELOPER"
        if matches:
            return matches.pop() if len(matches) == 1 else None
    if "SOFTWARE_DEVELOPER" in roles and re.search(
        r"\b(?:developer|programmer|dev|lap trinh|ky su phan mem|phat trien phan mem)\b", title_key
    ) and extract_technologies(title):
        generic_match = "SOFTWARE_DEVELOPER"
    duties_role = role_from_duties((description, requirements), roles)
    if generic_iot:
        if duties_role == "EMBEDDED_SOFTWARE_ENGINEER":
            return duties_role
        return "IOT_ENGINEER"
    if duties_role == "GAME_DEVELOPER" and re.search(
        r"\b(?:game designer|game artist|level designer|thiet ke game|hoa si game)\b",
        title_key,
    ):
        return generic_match
    if duties_role is None and "GAME_DEVELOPER" in roles:
        engine_role = re.search(
            r"\b(?:unity(?: 3d)?|unreal(?: engine)?|ue[45]|godot|cocos(?: creator)?)"
            r" (?:developers?|programmers?|engineers?)\b",
            title_key,
        )
        if engine_role and re.search(r"\b(?:mobile games?|video games?|gameplay|tro choi)\b", title_key):
            return "GAME_DEVELOPER"
    return duties_role or generic_match


def normalize_provinces(location, provinces):
    def location_key(value):
        return " ".join(re.sub(r"[^a-z0-9]+", " ", folded(value)).split())

    search = f" {location_key(location)} "
    links = {
        province_id for province_id, full, short in provinces
        if any(key and f" {key} " in search for key in (location_key(full), location_key(short)))
    }
    if any(f" {alias} " in search for alias in ("hcm", "tphcm", "tp hcm", "sai gon")):
        links.update(province_id for province_id, _, short in provinces if location_key(short) == "ho chi minh")
    return sorted(links)


# Dùng slug sẵn có khi trùng với danh mục skills.
AI_TECHNOLOGIES = {
    "llm": ("LLM", "llms", "large language model", "large language models", "mô hình ngôn ngữ lớn"),
    "rag": ("RAG", "rag pipeline", "rag pipelines", "retrieval-augmented generation", "retrieval augmented generation"),
    "embedding": ("Embedding", "embeddings", "vector embedding", "vector embeddings"),
    "vector-database": ("Vector Database", "vector databases", "vector db", "cơ sở dữ liệu vector"),
    "weaviate": ("Weaviate",),
    "qdrant": ("Qdrant",),
    "pinecone": ("Pinecone",),
    "tool-calling": ("Tool Calling", "function calling"),
    "reranking": ("Reranking", "re-ranking"),
    "prompt-engineering": ("Prompt Engineering",),
    "context-engineering": ("Context Engineering",),
    "model-evaluation": ("Model Evaluation", "llm evaluation", "rag evaluation", "đánh giá mô hình"),
    "mcp": ("MCP", "model context protocol", "mcp server"),
    "ai-platform": ("AI Platform", "nền tảng ai"),
    "machine-learning": ("Machine Learning", "học máy"),
    "deep-learning": ("Deep Learning", "học sâu"),
    "generative-ai": ("Generative AI", "genai", "gen ai", "ai tạo sinh"),
    "fine-tuning": ("Fine-tuning", "fine tuning", "finetuning"),
    "nlp": ("NLP", "natural language processing", "xử lý ngôn ngữ tự nhiên"),
    "computer-vision": ("Computer Vision", "thị giác máy tính"),
    "hugging-face": ("Hugging Face", "huggingface"),
    "langchain": ("LangChain", "lang chain"),
    "langgraph": ("LangGraph", "lang graph"),
}
AI_SKILL_SLUGS = AI_TECHNOLOGIES.keys() | {"pytorch", "tensorflow", "scikit-learn"}

EMBEDDED_TECHNOLOGIES = {
    "iot": ("IoT", "internet of things", "internet vạn vật"),
    "embedded": ("Embedded Systems", "embedded", "embedded system", "hệ thống nhúng", "lập trình nhúng"),
    "firmware": ("Firmware",),
    "iot-security": ("IoT Security", "bảo mật iot"),
    "embedded-security": ("Embedded Security", "bảo mật hệ thống nhúng"),
    "embedded-linux": ("Embedded Linux", "linux nhúng"),
    "mqtt": ("MQTT",),
    "coap": ("CoAP",),
    "zigbee": ("Zigbee",),
    "lorawan": ("LoRaWAN", "lora wan"),
    "esp32": ("ESP32",),
    "stm32": ("STM32",),
    "arduino": ("Arduino",),
    "raspberry-pi": ("Raspberry Pi",),
    "rtos": ("RTOS", "real-time operating system"),
    "freertos": ("FreeRTOS", "free rtos"),
    "uart": ("UART",),
    "jtag": ("JTAG",),
    "swd": ("SWD", "serial wire debug"),
    "can-bus": ("CAN Bus", "controller area network"),
    "lin-bus": ("LIN Bus", "local interconnect network"),
    "modbus": ("Modbus",),
}
GAME_TECHNOLOGIES = {
    "unity": ("Unity", "unity3d", "unity 3d", "unity 2d"),
    "unreal-engine": ("Unreal Engine", "unreal engine 4", "unreal engine 5", "ue4", "ue5", "ue 4", "ue 5"),
    "godot": ("Godot", "godot engine"),
    "cocos-creator": ("Cocos Creator", "cocoscreator"),
    "cocos2d-x": ("Cocos2d-x", "cocos2dx", "cocos2d x", "cocos 2d-x"),
    "gamemaker": ("GameMaker", "gamemaker studio", "gamemaker studio 2", "game maker studio"),
    "defold": ("Defold",),
    "monogame": ("MonoGame",),
    "libgdx": ("libGDX",),
    "phaser": ("Phaser", "phaser.js", "phaserjs"),
    "pygame": ("Pygame", "py game"),
    "gdscript": ("GDScript", "gd script"),
    "unreal-blueprints": ("Unreal Blueprints", "unreal blueprint", "blueprint visual scripting"),
    "shader-graph": ("Shader Graph", "unity shader graph"),
    "hlsl": ("HLSL",),
    "glsl": ("GLSL",),
    "unity-dots": ("Unity DOTS", "unity data-oriented technology stack"),
    "gameplay-programming": ("Gameplay Programming", "gameplay programmer", "lập trình gameplay"),
    "game-networking": ("Game Networking", "multiplayer networking", "multiplayer netcode", "netcode for gameobjects"),
}
GAME_LANGUAGE_SLUGS = {"c-sharp", "c-plus-plus", "lua"}
JLPT_SKILLS = {
    f"jlpt-n{level}": (f"JLPT N{level}", f"jlpt-n{level}", f"tiếng Nhật N{level}", f"Japanese N{level}")
    for level in range(1, 6)
}
BRSE_SKILLS = {
    "tieng-nhat": ("Tiếng Nhật", "Japanese language", "giao tiếp tiếng Nhật", "tiếng Nhật giao tiếp"),
    "phan-tich-yeu-cau": ("Phân tích yêu cầu", "requirements analysis", "requirement analysis"),
    "requirements-elicitation": ("Requirements Elicitation", "thu thập yêu cầu", "khai thác yêu cầu"),
    "doc-hieu-tai-lieu-ky-thuat": ("Đọc hiểu tài liệu kỹ thuật", "reading technical documentation"),
    "technical-documentation": ("Technical Documentation", "viết tài liệu kỹ thuật", "soạn tài liệu kỹ thuật"),
    "quan-ly-du-an": ("Quản lý dự án", "project management"),
    "basic-design": ("Basic Design", "thiết kế cơ bản", "thiết kế tổng thể", "基本設計"),
    "detailed-design": ("Detailed Design", "detail design", "thiết kế chi tiết", "詳細設計"),
    "technical-translation": ("Technical Translation", "biên dịch tài liệu kỹ thuật", "dịch tài liệu kỹ thuật"),
    **JLPT_SKILLS,
}
DETAIL_SKILL_SLUGS = (
    AI_SKILL_SLUGS | EMBEDDED_TECHNOLOGIES.keys() | GAME_TECHNOLOGIES.keys() | BRSE_SKILLS.keys()
)

# Slug chuẩn khớp danh mục skills hiện tại.
TECHNOLOGIES = {
    **AI_TECHNOLOGIES,
    **EMBEDDED_TECHNOLOGIES,
    **GAME_TECHNOLOGIES,
    **BRSE_SKILLS,
    "python": ("Python", "python3"),
    "php": ("PHP",),
    "java": ("Java",),
    "javascript": ("JavaScript", "java script", "ecmascript"),
    "typescript": ("TypeScript", "type script"),
    "c-language": ("C", "c language", "ngôn ngữ c"),
    "c-plus-plus": ("C++", "c plus plus"),
    "c-sharp": ("C#", "c sharp", "csharp"),
    "f-sharp": ("F#", "f sharp", "fsharp"),
    "golang": ("Go", "golang"),
    "rust": ("Rust",),
    "ruby": ("Ruby",),
    "kotlin": ("Kotlin",),
    "swift": ("Swift",),
    "objective-c": ("Objective-C", "objective c"),
    "dart": ("Dart",),
    "scala": ("Scala",),
    "r": ("R", "r language", "ngôn ngữ r"),
    "perl": ("Perl",),
    "lua": ("Lua",),
    "elixir": ("Elixir",),
    "groovy": ("Groovy",),
    "abap": ("ABAP", "sap abap"),
    "solidity": ("Solidity",),
    "bash": ("Bash",),
    "powershell": ("PowerShell", "power shell"),
    "laravel": ("Laravel",),
    "symfony": ("Symfony",),
    "codeigniter": ("CodeIgniter", "code igniter"),
    "cakephp": ("CakePHP", "cake php"),
    "yii": ("Yii", "yii2"),
    "django": ("Django",),
    "django-rest-framework": ("Django REST Framework",),
    "flask": ("Flask",),
    "fastapi": ("FastAPI", "fast api"),
    "spring": ("Spring", "spring framework"),
    "spring-boot": ("Spring Boot", "springboot"),
    "spring-mvc": ("Spring MVC",),
    "spring-data": ("Spring Data",),
    "spring-security": ("Spring Security",),
    "hibernate": ("Hibernate",),
    "mybatis": ("MyBatis",),
    "react": ("React", "react.js", "reactjs", "react js"),
    "react-native": ("React Native", "react-native"),
    "react-query": ("React Query", "tanstack query"),
    "next-js": ("Next.js", "nextjs", "next js", "next-js"),
    "vue-js": ("Vue.js", "vuejs", "vue js", "vue-js", "vue"),
    "nuxt": ("Nuxt", "nuxt.js", "nuxtjs"),
    "angular": ("Angular",),
    "angularjs": ("AngularJS", "angular.js", "angular js"),
    "svelte": ("Svelte", "svelte.js"),
    "sveltekit": ("SvelteKit", "svelte kit"),
    "tailwind-css": ("Tailwind CSS", "tailwind"),
    "bootstrap": ("Bootstrap",),
    "jquery": ("jQuery",),
    "redux": ("Redux", "redux toolkit"),
    "zustand": ("Zustand",),
    "nodejs": ("Node.js", "nodejs", "node js", "node-js"),
    "express-js": ("Express.js", "expressjs", "express js"),
    "nestjs": ("NestJS", "nest.js", "nest js"),
    "deno": ("Deno",),
    "net": (".NET", "dotnet", "dot net"),
    "net-core": (".NET Core", "dotnet core", "dot net core"),
    "asp-net-core": ("ASP.NET Core", "aspnet core", "aspnetcore"),
    "asp-net": ("ASP.NET", "aspnet"),
    "entity-framework-core": ("Entity Framework Core", "ef core"),
    "flutter": ("Flutter",),
    "jetpack-compose": ("Jetpack Compose",),
    "swiftui": ("SwiftUI", "swift ui"),
    "microservices": ("Microservices", "microservice", "micro-services"),
    "graphql": ("GraphQL",),
    "restful-apis": ("RESTful APIs", "REST API", "restful api", "rest apis"),
    "sql": ("SQL",),
    "sql-server": ("SQL Server", "mssql", "ms sql server"),
    "mysql": ("MySQL",),
    "postgresql": ("PostgreSQL", "postgres"),
    "mongodb": ("MongoDB", "mongo db"),
    "redis": ("Redis",),
    "sqlite": ("SQLite",),
    "docker": ("Docker",),
    "kubernetes": ("Kubernetes", "k8s"),
    "git": ("Git",),
    "aws": ("AWS", "amazon web services"),
    "azure": ("Azure", "microsoft azure"),
    "pytorch": ("PyTorch",),
    "tensorflow": ("TensorFlow",),
    "pandas": ("pandas",),
    "numpy": ("NumPy",),
    "scikit-learn": ("scikit-learn", "sklearn", "scikit learn"),
    "playwright": ("Playwright",),
    "selenium-webdriver": ("Selenium WebDriver", "selenium"),
    "cypress": ("Cypress",),
}

TECHNOLOGY_ALIASES = {
    folded(label): (slug, labels[0])
    for slug, labels in TECHNOLOGIES.items()
    for label in labels
}
# Các tên ngắn dễ trùng từ thông thường chỉ được đọc từ tag hoặc mẫu có ngữ cảnh.
TECHNOLOGY_PATTERN = re.compile(
    r"(?<![a-z0-9_])(?:"
    + "|".join(
        re.escape(alias)
        for alias in sorted(TECHNOLOGY_ALIASES, key=len, reverse=True)
        if alias not in {"c", "r", "go"}
    )
    + r")(?![a-z0-9_+#])"
)
SHORT_LANGUAGE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    r"(?P<before>C|R|Go)(?=\s+(?:Developer|Programmer|Engineer|Backend|Full[- ]?Stack)\b)"
    r"|\b(?:with|using|in|bằng|với|ngôn ngữ|ngon ngu)\s+"
    r"(?P<after>C|R|Go)(?![A-Za-z0-9_+#])"
    r"|/\s*(?P<listed>C|R|Go)(?=\s*(?:[/,;)]|$))"
    r"|(?P<combined>C)(?=\s*/\s*C\+\+)"
    r")"
)


def extract_technologies(text):
    normalized = re.sub(
        r"\bprompt\s*/\s*context engineering\b",
        "prompt engineering / context engineering",
        folded(text),
    )
    normalized = re.sub(r"\bcan\s*/\s*lin\b", "can bus / lin bus", normalized)
    technologies = dict(
        TECHNOLOGY_ALIASES[match.group()]
        for match in TECHNOLOGY_PATTERN.finditer(normalized)
    )
    for match in SHORT_LANGUAGE_PATTERN.finditer(text or ""):
        language = next(value for value in match.groups() if value is not None)
        slug, name = TECHNOLOGY_ALIASES[language.casefold()]
        technologies.setdefault(slug, name)
    if "unreal-engine" in technologies and re.search(r"\bblueprints?\b", normalized):
        technologies.setdefault("unreal-blueprints", GAME_TECHNOLOGIES["unreal-blueprints"][0])
    if "iot-security" in technologies:
        technologies.setdefault("iot", TECHNOLOGIES["iot"][0])
    if "embedded-security" in technologies:
        technologies.setdefault("embedded", TECHNOLOGIES["embedded"][0])
    if JLPT_SKILLS.keys() & technologies.keys():
        technologies.setdefault("tieng-nhat", BRSE_SKILLS["tieng-nhat"][0])
    return technologies


def normalize_skills(raw_skills):
    aliases = {
        "js": ("javascript", "JavaScript"),
        "ts": ("typescript", "TypeScript"),
        "reactjs": ("react", "React"),
        "react-js": ("react", "React"),
        "graphql": ("graphql", "GraphQL"),
        "tailwind-css": ("tailwind-css", "Tailwind CSS"),
        "bse": ("brse", "BrSE"),
        "brse": ("brse", "BrSE"),
        "bridge-system-engineer": ("brse", "BrSE"),
        "bridge-systems-engineer": ("brse", "BrSE"),
    }
    skills = {}
    labels = [raw_skills] if isinstance(raw_skills, str) else raw_skills or ()
    for label in labels:
        if not isinstance(label, str):
            continue
        slug_text = folded(label).replace("++", "-plus-plus").replace("#", "-sharp")
        slug = re.sub(r"[^a-z0-9]+", "-", slug_text).strip("-")
        if slug:
            slug, label = TECHNOLOGY_ALIASES.get(folded(label).strip(), aliases.get(slug, (slug, label)))
            skills.setdefault(slug, label)
    return skills


def job_skills(raw_skills, title, description, requirements):
    skills = normalize_skills(raw_skills)
    skills.update(extract_technologies(title))
    general_slugs = TECHNOLOGIES.keys() - DETAIL_SKILL_SLUGS
    needs_fallback = not (skills.keys() & general_slugs)

    detail_skills = extract_technologies(description)
    detail_skills.update(extract_technologies(requirements))
    if needs_fallback:
        skills.update(detail_skills)
    else:
        selected_slugs = DETAIL_SKILL_SLUGS
        if GAME_TECHNOLOGIES.keys() & (skills.keys() | detail_skills.keys()):
            selected_slugs = selected_slugs | GAME_LANGUAGE_SLUGS
        skills.update((slug, name) for slug, name in detail_skills.items() if slug in selected_slugs)
    title_key = re.sub(r"[^a-z0-9]+", " ", folded(title)).strip()
    if is_brse_title(title_key) or "brse" in skills or "tieng-nhat" in skills or JLPT_SKILLS.keys() & skills.keys():
        tag_levels = [slug for slug in skills if re.fullmatch(r"n[1-5]", slug)]
        title_levels = re.findall(r"\bn[1-5]\b", title_key)
        for level in dict.fromkeys(tag_levels + title_levels):
            slug = f"jlpt-{level}"
            skills[slug] = JLPT_SKILLS[slug][0]
            skills.pop(level, None)
    if JLPT_SKILLS.keys() & skills.keys():
        skills.setdefault("tieng-nhat", BRSE_SKILLS["tieng-nhat"][0])
    return skills


EDUCATION_CODES = {
    "khong yeu cau": "NO_REQUIREMENT",
    "khong yeu cau bang cap": "NO_REQUIREMENT",
    "khong yeu cau trinh do": "NO_REQUIREMENT",
    "khong yeu cau trinh do hoc van": "NO_REQUIREMENT",
    "no degree required": "NO_REQUIREMENT",
    "thpt": "HIGH_SCHOOL",
    "ptth": "HIGH_SCHOOL",
    "trung hoc": "HIGH_SCHOOL",
    "pho thong": "HIGH_SCHOOL",
    "trung hoc pho thong": "HIGH_SCHOOL",
    "high school": "HIGH_SCHOOL",
    "trung cap": "INTERMEDIATE",
    "trung cap nghe": "INTERMEDIATE",
    "cao dang": "COLLEGE",
    "cao dang nghe": "COLLEGE",
    "associate degree": "COLLEGE",
    "dai hoc": "BACHELOR",
    "cu nhan": "BACHELOR",
    "bachelor": "BACHELOR",
    "bachelor s degree": "BACHELOR",
    "thac si": "MASTER",
    "master": "MASTER",
    "master s degree": "MASTER",
    "tien si": "DOCTORATE",
    "phd": "DOCTORATE",
    "doctorate": "DOCTORATE",
}


def education_code(value):
    if not isinstance(value, str):
        return None
    label = " ".join(re.sub(r"[^a-z0-9]+", " ", folded(value)).split())
    label = re.sub(r"^(?:(?:yeu cau|tot nghiep|toi thieu|tu|bang) )+", "", label)
    label = re.sub(r" (?:tro len|hoac cao hon)$", "", label)
    return EDUCATION_CODES.get(label)


def normalize_job(raw, roles, provinces):
    job = {key: raw.get(key) or None for key in (
        "source_job_id", "source_url", "title", "company_name_raw",
        "company_website_url_raw", "company_address_raw", "source_company_id",
        "source_company_profile_url", "description", "requirements", "location_raw",
        "work_schedule_raw", "overtime_raw", "salary_raw",
    )}
    education = raw.get("education_raw")
    job["education_raw"] = (education.strip() or None) if isinstance(education, str) else None
    job["education_level_code"] = education_code(job["education_raw"])
    job["published_at"] = normalize_date(raw.get("posted"))
    job["job_role_code"] = role_code(
        job["title"], raw.get("specialty"), roles, job["description"], job["requirements"]
    )

    level_text = folded(raw.get("level"))
    title_text = folded(job["title"])
    level = None
    for text in (title_text, level_text):
        matches = re.findall(
            r"\b(intern|internship|fresher|junior|middle|mid[- ]level|senior|lead|leader|manager|"
            r"director|c[- ]level|thuc tap sinh|truong nhom|quan ly|nhan vien)\b",
            text,
        )
        if matches:
            level = next((match for match in matches if match != "nhan vien"), "nhan vien")
            if level != "nhan vien":
                break
    level_alias = {
        "thuc tap sinh": "INTERN", "internship": "INTERN",
        "truong nhom": "LEAD", "leader": "LEAD",
        "quan ly": "MANAGER", "nhan vien": "STAFF",
        "mid-level": "MIDDLE", "mid level": "MIDDLE",
        "c-level": "C_LEVEL", "c level": "C_LEVEL",
    }

    if re.search(r"\b(?:thuc[\s-]+tap|intern(?:ship)?s?)\b", title_text):
        level = "intern"
    elif re.search(
        r"\b(?:truong phong|pho phong|truong bo phan|pho bo phan|"
        r"truong khoi|pho khoi|head of engineering|head of it|"
        r"head of software engineering|head of software development)\b",
        title_text,
    ) and not re.search(r"\b(?:tro ly|thu ky)\b", title_text):
        level = "manager"

    job["job_level"] = level_alias.get(level, level.upper() if level else None)

    employment = re.sub(r"[_-]+", " ", folded(raw.get("employment"))).strip()
    job["employment_type"] = {
        "full time": "FULL_TIME", "toan thoi gian": "FULL_TIME",
        "toan thoi gian co dinh": "FULL_TIME",
        "part time": "PART_TIME", "ban thoi gian": "PART_TIME",
        "intern": "INTERNSHIP", "internship": "INTERNSHIP", "thuc tap": "INTERNSHIP",
        "contractor": "CONTRACT", "contract": "CONTRACT", "hop dong": "CONTRACT",
    }.get(employment)
    mode = folded(raw.get("work_mode"))
    modes = set()
    if re.search(r"\b(?:hybrid|ket hop)\b", mode):
        modes.add("HYBRID")
        # Chỉ thêm lựa chọn khác khi nguồn liệt kê các lựa chọn riêng.
        mode = " ".join(part for part in re.split(r"\s*(?:;|,|\bhoac\b)\s*", mode)
                        if not re.search(r"\b(?:hybrid|ket hop)\b", part))
    if re.search(r"\b(?:office|van phong)\b", mode):
        modes.add("OFFICE")
    if re.search(r"\b(?:remote|tu xa)\b", mode):
        modes.add("REMOTE")
    if re.search(r"\b(?:client site|dia diem (?:cua )?khach hang|van phong (?:cua )?khach hang)\b", mode):
        if re.search(r"\bvan phong (?:cua )?khach hang\b", mode) and not re.search(r"\bvan phong (?:cua )?cong ty\b|\boffice\b", mode):
            modes.discard("OFFICE")
        modes.add("ONSITE")
    job["work_modes"] = ",".join(sorted(modes)) or None

    job["experience_min_years"], job["experience_max_years"] = experience_fields(raw.get("experience"))
    for key, value in zip(
        ("salary_min", "salary_max", "salary_currency", "salary_period"),
        salary_fields(job["salary_raw"], raw.get("structured_salary")),
    ):
        job[key] = value
    skills = job_skills(raw.get("skills"), job["title"], job["description"], job["requirements"])
    print("[normalize_job()] Data cua skills : ", skills)

    return job, normalize_provinces(job["location_raw"], provinces), skills
