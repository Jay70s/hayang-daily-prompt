# 사유하는 하양이 (`prompt.storyandrecord.com`)

매일 한국시간(KST) 오전 6시에 GitHub Actions가 새로운 철학·심리 AI 자기 성찰 프롬프트와 원전 비하인드 스토리를 자동 생성해 `data/prompts.json`에 누적하는 정적 웹 매거진입니다.  
By **Story&Record**

## 저장소 구조

```text
hayang-daily-prompt/
├── index.html                           # 메인 웹 사이트 (./data/prompts.json 자동 로드, 모바일 최적화)
├── CNAME                                # prompt.storyandrecord.com
├── README.md
├── data/
│   ├── prompts.json                     # 초기 10편 포함, 매일 새 에디션이 맨 앞에 자동 누적
│   ├── promos.json                      # 코드 수정 없이 교체 가능한 브랜드·광고 안내 문구 설정
│   └── social_drafts/                   # 매일 함께 생성되는 SNS(스레드·링크드인) 배포 초안
├── scripts/
│   └── generate_daily_prompt.py         # Gemini API(gemini-2.5-flash)로 중복 없는 새 에디션 생성
├── .github/
│   └── workflows/
│       └── daily-prompt.yml             # 매일 06:00 KST(UTC 21:00) 자동 실행 + 수동 실행
└── images/
    ├── hayang-hero.jpg                  # 16:9 서재에서 사유하는 하양이 히어로
    ├── hayang-avatar.jpg                # 1:1 하양이 아바타
    ├── og-image.jpg                     # 1200x630 SNS 공유 미리보기
    └── favicon.png                      # 64x64 파비콘
```

## 브랜드 입구(`data/promos.json`) 문구 교체 방법

웹사이트 코드를 수정하지 않고 `data/promos.json` 파일만 수정·커밋하면 아래 3군데 안내 문구와 연결 링크를 바로 바꿀 수 있습니다.

1. `post_copy`: 사용자가 프롬프트 **복사하기** 버튼을 누른 직후 뜨는 안내 카드
2. `edition_colophon`: 원전 비하인드 스토리 아래에 뜨는 Story&Record 네이티브 안내 카드 (에디션 카테고리별 맞춤 문구 지원)
3. `footer_hub`: 화면 맨 아래 `By Story&Record` 브랜드 링크 목록

## 배포 및 자동화 체크리스트

1. GitHub 저장소 생성 후 푸시 (`Jay70s/hayang-daily-prompt`)
2. GitHub Repository **Settings → Secrets and variables → Actions**에 `GEMINI_API_KEY` 등록
3. **Actions** 탭에서 `Daily Prompt Generator (사유하는 하양이)` 수동 실행(`workflow_dispatch`) 테스트
4. **Settings → Pages**에서 `main` 브랜치(root) 배포 및 커스텀 도메인 `prompt.storyandrecord.com` 확인 (`Enforce HTTPS` 활성화)
5. `storyandrecord.com` 도메인 DNS에 CNAME 레코드(`prompt` → `jay70s.github.io`) 추가
