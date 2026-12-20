# 사유하는 하양이 / Thinking Hayang (`prompt.storyandrecord.com`)

매일 한국시간(KST) 오전 6시에 GitHub Actions가 새로운 철학·심리 AI 자기 성찰 프롬프트와 원전 비하인드 스토리를 **한·영(KO/EN) 동시 생성**해 `data/prompts.json`에 누적하는 정적 웹 매거진입니다.  
By **Story&Record**

## 저장소 구조

```text
hayang-daily-prompt/
├── index.html                           # 메인 웹 사이트 (KO/EN 전환, 35mm 필름 저널 디자인, 모바일 최적화)
├── CNAME                                # prompt.storyandrecord.com
├── README.md
├── data/
│   ├── prompts.json                     # 한·영 에디션 아카이브 (매일 새 에디션이 맨 앞에 자동 누적)
│   ├── promos.json                      # 코드 수정 없이 교체 가능한 Story&Record 브랜드 안내·링크 설정
│   └── social_drafts/                   # 매일 함께 생성되는 SNS(스레드·링크드인) 배포 초안
├── scripts/
│   └── generate_daily_prompt.py         # Groq 무료 AI API로 중복 없는 한·영 새 에디션 생성 (모델 자동 폴백 포함)
├── .github/
│   └── workflows/
│       ├── daily-prompt.yml             # 매일 06:00 KST(UTC 21:00) 자동 실행 + 수동 실행
│       └── deploy-pages.yml             # 공개 자산 자동 GitHub Pages 배포
└── images/
    ├── hayang-hero.mp4                  # 해변 하양이 무음 배경 영상
    ├── hayang-hero-poster.jpg           # 영상 로딩 포스터
    ├── hayang-bgm.mp3                   # 전용 배경음 ("Sitting on the beach" by storyandrecord)
    ├── hayang-avatar.jpg                # 1:1 하양이 아바타
    ├── og-image.jpg                     # 1200x630 SNS 공유 미리보기
    └── favicon.png                      # 64x64 파비콘
```

## 브랜드 입구(`data/promos.json`) 문구 교체 방법

웹사이트 코드를 수정하지 않고 `data/promos.json` 파일만 수정·커밋하면 아래 3군데 안내 문구와 연결 링크(한·영 모두)를 바로 바꿀 수 있습니다.

1. `post_copy`: 사용자가 프롬프트 **복사하기** 버튼을 누른 직후 뜨는 안내 카드
2. `edition_colophon`: 원전 비하인드 스토리 아래에 뜨는 Story&Record 네이티브 안내 카드 (에디션 카테고리별 맞춤 문구 지원)
3. `footer_hub`: 화면 맨 아래 `By Story&Record` 브랜드 링크 목록

## Groq 무료 API 전환 및 자동화 체크리스트

1. [Groq Console](https://console.groq.com/keys)에서 무료 계정 로그인 후 **API Key** 발급 (신용카드 등록 불필요)
2. GitHub 저장소 **Settings → Secrets and variables → Actions** 이동
   - **New repository secret**으로 `GROQ_API_KEY` 등록
   - 기존 Google API 시크릿은 더 이상 쓰지 않으므로 삭제 권장
3. **Actions** 탭에서 `Daily Prompt Generator (사유하는 하양이)` 선택 → **Run workflow** 수동 실행 테스트
4. 생성 성공 시 `Publish Hayang to GitHub Pages`가 자동 실행되어 `https://prompt.storyandrecord.com/`에 즉시 반영됩니다.
