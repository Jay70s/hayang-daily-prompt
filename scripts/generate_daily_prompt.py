#!/usr/bin/env python3
"""
매일 새로운 철학·심리 AI 프롬프트와 원전 비하인드 스토리를 한·영(KO/EN) 동시 생성해
data/prompts.json 맨 앞에 누적하고, SNS 배포 초안(data/social_drafts/)을
함께 저장하는 자동화 스크립트입니다.
Groq 무료 AI API(OpenAI 호환 엔드포인트)를 사용하며 외부 패키지 없이
Python 표준 라이브러리만 사용합니다.
"""
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.request

DATA_PATH = os.path.join("data", "prompts.json")
SOCIAL_DIR = os.path.join("data", "social_drafts")

# Groq API 설정 (환경변수로 모델 교체 가능)
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
PRIMARY_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()
FALLBACK_MODELS = (
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
)
FORCE_GENERATE = os.environ.get("FORCE_GENERATE", "false").lower() == "true"

VALID_CATEGORIES = {"psychology", "philosophy", "socratic", "narrative"}
MAX_RETRIES_PER_MODEL = 2

# 모든 에디션이 공유하는 프롬프트 형식입니다.
# AI 모델은 매일 '물음'만 새로 쓰고, 아래 틀은 코드가 입혀 형식이 흔들리지 않게 합니다.
# 독자가 복사해 붙이면, 독자를 아는 AI가 독자 대신 1인칭으로 답합니다.
PROMPT_TEMPLATES = {
    "ko": """지금까지 나와 나눈 대화와 네가 나에 대해 기억하는 것을 모두 떠올려 줘. 그리고 잠시 '나'가 되어, 아래 물음에 내가 할 법한 대답을 나 대신 써 줘.

[오늘의 물음 · {source}]
{question}

[대답하는 법]
- 나에게 되묻지 말고, 1인칭 '나'로 내 말투를 살려 바로 답해 줘.
- 철학 해설이 아니라 나의 이야기로 써 줘. 네가 실제로 아는 나의 일, 고민, 선택, 말버릇을 두 가지 이상 근거로 들어 줘.
- 모르는 일은 지어내지 말고, 짐작한 부분은 짐작이라고 밝혀 줘. 나에 대해 아는 것이 거의 없다면 그 사실부터 말해 줘.
- 다른 사람에게 보여 줘도 괜찮도록 실명과 민감한 개인정보는 빼 줘.
- 마지막 줄에는 읽는 사람의 마음에도 남을 한 문장을 적어 줘.""",
    "en": """Think back over everything we have talked about and everything you remember about me. Then, for a moment, become me and write the answer I would probably give to the questions below, so that I don't have to.

[Today's question · {source}]
{question}

[How to answer]
- Don't ask me anything back. Answer right away in the first person, in my own voice.
- Tell my story, not a philosophy lesson. Ground it in at least two things you actually know about my work, worries, choices or habits of speech.
- Don't invent what you don't know, and say so when you are guessing. If you know almost nothing about me, tell me that first.
- Leave out real names and sensitive personal details, so I can show the answer to others.
- End with one sentence that would stay with anyone who reads it.""",
}


def compose_prompt(question: str, thinker: str, book: str, lang: str) -> str:
    """그날의 물음을 '나를 아는 AI가 나 대신 답하는' 공통 형식에 담습니다."""
    # 한국어판 사상가 표기에서 괄호 속 영문 이름은 빼고 짧게 보여 줍니다.
    name = re.sub(r"\s*\([^)]*\)\s*$", "", thinker).strip() if lang == "ko" else thinker.strip()
    source = f"{name} {book.strip()}" if lang == "ko" else f"{name}, {book.strip()}"
    return PROMPT_TEMPLATES[lang].format(source=source, question=question.strip())


def get_kst_today() -> str:
    """한국 표준시(KST) 기준 오늘 날짜를 YYYY.MM.DD 형식으로 반환합니다."""
    kst = datetime.timezone(datetime.timedelta(hours=9))
    return datetime.datetime.now(kst).strftime("%Y.%m.%d")


def load_prompts() -> list:
    """기존 data/prompts.json 목록을 불러옵니다."""
    if not os.path.exists(DATA_PATH):
        return []
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_candidate_models() -> list:
    """우선순위와 중복 제거를 적용한 Groq 호출 모델 목록을 반환합니다."""
    ordered = []
    for m in (PRIMARY_MODEL, *FALLBACK_MODELS):
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def strip_json_fence(raw_text: str) -> str:
    """추론 태그(<think>) 및 마크다운 코드 펜스를 제거하고 JSON 객체만 추출합니다."""
    cleaned = raw_text.strip()
    # 추론 모델이 <think>...</think> 블록을 포함한 경우 제거합니다.
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    # 앞뒤 설명 문구가 섞여 있을 경우 가장 바깥쪽 JSON 객체를 추출합니다.
    if not (cleaned.startswith("{") and cleaned.endswith("}")):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return cleaned


def validate_edition_block(block: dict, prefix: str = "") -> None:
    """한국어 또는 영문 에디션 블록의 필수 문자열 및 배열 필드를 검증합니다."""
    required_strings = [
        "title",
        "thinker",
        "book",
        "year",
        "question",
        "storyHeadline",
        "storyQuote",
        "whyItWorks",
    ]
    for key in required_strings:
        val = block.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"생성된 JSON에 필수 문자열 필드 누락 또는 빈 값: {prefix}{key}")

    # 독자가 빈칸을 채우거나 직접 답해야 하는 물음은 새 형식에 맞지 않으므로 다시 생성합니다.
    question = block["question"]
    if re.search(r"[\[\]]|당신|여러분|AI에게|\b(?:you|your|yourself)\b|\bask (?:the|your) AI\b", question, re.IGNORECASE):
        raise ValueError(f"물음이 1인칭('나') 형식이 아니거나 빈칸을 포함합니다: {prefix}question")

    for list_key in ("storyParagraphs", "followUps"):
        items = block.get(list_key)
        if (
            not isinstance(items, list)
            or len(items) < 2
            or any(not isinstance(item, str) or not item.strip() for item in items)
        ):
            raise ValueError(
                f"생성된 JSON의 배열 필드 형식 오류(최소 2개 문장 필요): {prefix}{list_key}"
            )


def validate_entry(entry: dict) -> dict:
    """생성된 한·영 에디션 JSON 전체 구조를 검증합니다."""
    cat = entry.get("category")
    if not isinstance(cat, str) or not cat.strip():
        raise ValueError("생성된 JSON에 category 누락")

    validate_edition_block(entry)

    en_block = entry.get("en")
    if not isinstance(en_block, dict):
        raise ValueError("생성된 JSON에 영문(en) 객체가 누락되었습니다.")
    validate_edition_block(en_block, prefix="en.")

    if entry["category"] not in VALID_CATEGORIES:
        entry["category"] = "philosophy"

    return entry


def build_prompts(existing_prompts: list, today_str: str) -> tuple:
    """중복 방지 목록을 반영한 시스템/사용자 프롬프트를 구성합니다."""
    used_thinkers = [
        f"{p.get('thinker', '')} - {p.get('book', '')} ({p.get('title', '')})"
        for p in existing_prompts[:200]
    ]
    used_list_text = "\n".join(f"- {item}" for item in used_thinkers) if used_thinkers else "- (없음)"

    system_prompt = (
        "당신은 '사유하는 하양이 (Thinking Hayang)' 웹 매거진의 수석 한·영 에디터입니다. "
        "이 매거진의 독자는 프롬프트를 복사해 자신을 잘 아는 AI(ChatGPT/Gemini/Claude 등)에 붙여 넣습니다. "
        "그러면 AI가 그동안의 대화를 바탕으로 독자가 할 법한 대답을 독자 대신 1인칭으로 써 줍니다. 독자는 직접 답하지 않고, 그 물음과 대답을 읽으며 자신을 돌아봅니다. "
        "당신은 매일 그 프롬프트에 들어갈 1인칭 자기 성찰 물음 1개와, "
        "그 물음에 영감을 준 실존 철학자·심리학자·작가 및 실제 저서의 정확한 비하인드 스토리를 한국어와 영어 두 언어로 큐레이션합니다. "
        "영문판(en)은 단순 번역투가 아니라 The Daily Stoic이나 The Marginalian 같은 영미권 고급 인문 저널 문체로 원어민이 읽기에 완전히 자연스럽게 작성하세요. "
        "반드시 실존하는 인물과 실제 출간된 저서·연도만 사용하며, 거짓 일화를 지어내지 마세요. "
        "확신할 수 없는 날짜·장소·수치·권수·일화는 쓰지 말고 빼세요. 사실이 적더라도 정확한 글이 낫습니다. "
        "반드시 유효한 JSON 객체 하나만 출력하세요."
    )

    user_prompt = f"""오늘 날짜({today_str})의 새로운 에디션 1편을 한·영 동시 JSON 객체로 생성해 주세요.

[이미 다룬 사상가/주제 — 절대 중복 금지]
{used_list_text}

[요구 조건]
1. 위 목록과 겹치지 않는 새로운 철학자·심리학자·사상가·문학가와 실제 저서를 선정하세요.
2. category는 반드시 다음 4개 중 하나여야 합니다: "psychology", "philosophy", "socratic", "narrative"
3. 한국어 본문과 영문("en") 본문 모두 각각 자연스럽고 몰입감 있게 작성하세요. (영문은 번역투 금지, 영어권 원어민 인문 에세이 톤)
4. storyParagraphs는 흥미롭고 사실에 기반한 비하인드 스토리 3문단(문자열 배열)으로 작성하세요.
   - 최초 출간 연도를 쓰고 개정판 연도와 혼동하지 마세요.
   - 후대 사람들이 붙인 용어를 그 사상가가 직접 쓴 말처럼 적지 마세요.
   - 한국어 저서명은 국내에서 통용되는 번역 제목을 쓰고, 모르면 원제를 그대로 쓰세요. 직접 번역해 새 제목을 만들지 마세요.
   - storyQuote는 실제 문장이라고 확신할 때만 인용하고, 아니면 따옴표 없이 핵심 생각을 요약하세요.
5. question은 독자를 잘 아는 AI가 독자 대신 답할 물음입니다. 반드시 다음을 지키세요.
   - 주어는 '나'(영문은 I/my)입니다. '당신', '여러분', 'you', 'AI에게 물어보세요' 같은 표현을 쓰지 마세요.
   - 추상적인 개념 질문("존재란 무엇인가") 대신 나의 실제 습관, 선택, 관계, 두려움으로 답할 수 있는 물음 2~3문장으로 쓰세요.
   - 독자가 채워야 하는 빈칸이나 대괄호를 넣지 마세요. 재료는 AI가 아는 독자의 이야기에서 찾습니다.
   - 답하는 방법에 대한 지시는 쓰지 마세요. 공통 틀이 자동으로 붙습니다.
   - 좋은 예: "나는 어떤 사람을 유독 견디지 못하는가? 그 모습이 내 안에도 있다면 어디에 숨어 있는가?"
6. followUps는 AI의 대답을 읽은 독자가 그 AI에게 이어서 던지는 꼬리 질문 2개(문자열 배열)입니다. 이것도 '나'를 주어로 하고 AI가 답할 수 있게 쓰세요.
7. socialDrafts에는 오늘 에디션을 알릴 스레드 3타래 요약(threads)과 링크드인 B2B 사고 리더십 포스트 초안(linkedin)을 함께 담아 주세요.

반드시 아래 JSON 스키마만 출력하세요:
{{
  "category": "psychology | philosophy | socratic | narrative",
  "title": "짧고 흡입력 있는 한국어 제목",
  "thinker": "인물 한국어 이름 (영문 이름)",
  "book": "『실제 저서명』",
  "year": "출간 연도 또는 시대",
  "question": "'나'를 주어로 한 한국어 물음(2~3문장)",
  "storyHeadline": "비하인드 스토리 한국어 소제목",
  "storyQuote": "핵심 통찰을 담은 짧은 인용/요약 한 문장",
  "storyParagraphs": ["문단 1", "문단 2", "문단 3"],
  "whyItWorks": "이 프롬프트가 왜 잘 먹히는지 하양이의 사유 포인트 1~2문장",
  "followUps": ["꼬리 질문 1", "꼬리 질문 2"],
  "en": {{
    "title": "Compelling, idiomatic English editorial title",
    "thinker": "Thinker Name in English",
    "book": "Original or Standard English Book Title",
    "year": "Year or Era (e.g., 1901 / 1904)",
    "question": "The same question in natural English, first person I/my, no you/your (2-3 sentences)",
    "storyHeadline": "Engaging English subheadline for the backstory",
    "storyQuote": "One crisp insight or quote in natural English",
    "storyParagraphs": ["Paragraph 1", "Paragraph 2", "Paragraph 3"],
    "whyItWorks": "1-2 natural English sentences explaining why this prompt unlocks deeper insight",
    "followUps": ["Follow-up question 1", "Follow-up question 2"]
  }},
  "socialDrafts": {{
    "threads": "스레드 3타래 초안 (줄바꿈으로 구분)",
    "linkedin": "링크드인용 B2B 인사이트 초안 (본문만, 링크는 첫 댓글 안내 포함)"
  }}
}}
"""
    return system_prompt, user_prompt


def call_groq(existing_prompts: list, today_str: str) -> dict:
    """Groq 무료 API를 호출해 중복 없는 한·영 새 에디션을 생성합니다. 실패 시 폴백 모델을 순차 시도합니다."""
    if not API_KEY:
        raise RuntimeError("GROQ_API_KEY 환경 변수가 설정되지 않았습니다.")

    system_prompt, user_prompt = build_prompts(existing_prompts, today_str)
    models = get_candidate_models()
    errors = []

    for model_name in models:
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.65,
            "max_completion_tokens": 8192,
            "response_format": {"type": "json_object"},
        }

        for attempt in range(1, MAX_RETRIES_PER_MODEL + 1):
            req = urllib.request.Request(
                GROQ_ENDPOINT,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {API_KEY}",
                    # Cloudflare 기본 차단(HTTP 403)을 피하기 위해 명시적 User-Agent를 지정합니다.
                    "User-Agent": "hayang-daily-prompt/1.0",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    body = json.loads(resp.read().decode("utf-8"))

                choices = body.get("choices") or []
                if not choices:
                    raise ValueError(f"Groq 응답에 choices가 비어 있습니다 ({model_name}).")

                content = choices[0].get("message", {}).get("content")
                if not isinstance(content, str) or not content.strip():
                    raise ValueError(f"Groq 응답에 content 텍스트가 없습니다 ({model_name}).")

                raw_text = strip_json_fence(content)
                entry = json.loads(raw_text)
                validated = validate_entry(entry)
                print(f"[OK] Groq 생성 성공 (모델: {model_name})")
                return validated

            except urllib.error.HTTPError as e:
                # 인증/권한 오류는 키 문제이므로 다른 모델로 넘어가지 않고 즉시 중단합니다.
                if e.code in (401, 403):
                    raise RuntimeError(
                        f"Groq API 인증 실패 (HTTP {e.code}). GROQ_API_KEY 시크릿을 확인해 주세요."
                    ) from e

                err_msg = f"{model_name} HTTP {e.code}"
                errors.append(err_msg)
                # 모델 미지원/파라미터 오류(400, 404)는 즉시 다음 폴백 모델로 전환합니다.
                if e.code in (400, 404):
                    print(f"[FALLBACK] {err_msg} — 다음 모델로 전환합니다.")
                    break

                if attempt < MAX_RETRIES_PER_MODEL:
                    wait_sec = 2 ** attempt
                    print(f"[RETRY {attempt}/{MAX_RETRIES_PER_MODEL}] {err_msg} — {wait_sec}초 후 재시도")
                    time.sleep(wait_sec)
                else:
                    print(f"[FALLBACK] {err_msg} — 다음 모델로 전환합니다.")

            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as e:
                err_msg = f"{model_name} 오류: {e}"
                errors.append(err_msg)
                if attempt < MAX_RETRIES_PER_MODEL:
                    wait_sec = 2 ** attempt
                    print(f"[RETRY {attempt}/{MAX_RETRIES_PER_MODEL}] {err_msg} — {wait_sec}초 후 재시도")
                    time.sleep(wait_sec)
                else:
                    print(f"[FALLBACK] {err_msg} — 다음 모델로 전환합니다.")

    raise RuntimeError(f"모든 Groq 모델 호출 실패: {' | '.join(errors)}")


def save_social_draft(edition: dict, social_drafts: dict, today_str: str) -> None:
    """선택 필드인 SNS 배포 초안이 존재할 경우 마크다운 파일로 저장합니다."""
    if not isinstance(social_drafts, dict):
        return
    threads_text = str(social_drafts.get("threads", "")).strip()
    linkedin_text = str(social_drafts.get("linkedin", "")).strip()
    if not threads_text and not linkedin_text:
        return

    os.makedirs(SOCIAL_DIR, exist_ok=True)
    file_date = today_str.replace(".", "-")
    draft_path = os.path.join(SOCIAL_DIR, f"{file_date}.md")
    edition_url = f"https://prompt.storyandrecord.com/?id={edition['id']}"

    lines = [
        f"# {today_str} SNS 배포 초안 — {edition['title']}",
        "",
        f"- 사상가/저서: {edition['thinker']} / {edition['book']}",
        f"- 에디션 링크: {edition_url}",
        "",
    ]
    if threads_text:
        lines.extend([
            "## 스레드 (Threads)",
            "",
            threads_text,
            "",
            f"👉 오늘의 프롬프트 복사하기: {edition_url}?utm_source=threads",
            "",
        ])
    if linkedin_text:
        lines.extend([
            "## 링크드인 (LinkedIn)",
            "",
            linkedin_text,
            "",
            f"[첫 댓글용 링크] {edition_url}?utm_source=linkedin",
            "",
        ])

    with open(draft_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[OK] SNS 배포 초안 저장 완료: {draft_path}")


def main():
    """메인 실행 함수: 오늘 한·영 에디션 생성 및 prompts.json 맨 앞 누적."""
    today_str = get_kst_today()
    prompts = load_prompts()

    if not FORCE_GENERATE and any(p.get("date") == today_str for p in prompts):
        print(f"[SKIP] {today_str} 에디션이 이미 존재합니다.")
        return

    new_item = call_groq(prompts, today_str)

    # 기존 '오늘의 에디션' 라벨을 한국어·영문 모두 '아카이브 / Archive'로 전환합니다.
    for p in prompts:
        if p.get("editionLabel") == "오늘의 에디션":
            p["editionLabel"] = "아카이브"
        if isinstance(p.get("en"), dict) and p["en"].get("editionLabel") == "Today's Edition":
            p["en"]["editionLabel"] = "Archive"

    slug_num = len(prompts) + 1
    en_data = new_item["en"]
    full_entry = {
        "id": f"edition-{slug_num}-{today_str.replace('.', '')}",
        "date": today_str,
        "editionLabel": "오늘의 에디션",
        "category": new_item["category"],
        "title": new_item["title"],
        "thinker": new_item["thinker"],
        "book": new_item["book"],
        "year": str(new_item["year"]),
        "prompt": compose_prompt(new_item["question"], new_item["thinker"], new_item["book"], "ko"),
        "storyHeadline": new_item["storyHeadline"],
        "storyQuote": new_item["storyQuote"],
        "storyParagraphs": new_item["storyParagraphs"],
        "whyItWorks": new_item["whyItWorks"],
        "followUps": new_item["followUps"],
        "en": {
            "editionLabel": "Today's Edition",
            "title": en_data["title"],
            "thinker": en_data["thinker"],
            "book": en_data["book"],
            "year": str(en_data["year"]),
            "prompt": compose_prompt(en_data["question"], en_data["thinker"], en_data["book"], "en"),
            "storyHeadline": en_data["storyHeadline"],
            "storyQuote": en_data["storyQuote"],
            "storyParagraphs": en_data["storyParagraphs"],
            "whyItWorks": en_data["whyItWorks"],
            "followUps": en_data["followUps"],
        },
    }

    prompts.insert(0, full_entry)
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(prompts, f, ensure_ascii=False, indent=2)

    save_social_draft(full_entry, new_item.get("socialDrafts"), today_str)
    print(f"[OK] 새 한·영 에디션 추가 완료 ({today_str}): {full_entry['title']} / {full_entry['en']['title']}")


if __name__ == "__main__":
    main()
