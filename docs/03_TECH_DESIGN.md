# 기술 설계 및 기존 도구 참고 계획

## 구조
Python Windows 데스크톱 앱. 기존 SubtitleTool·FileTransfer와 별도 저장소/배포본으로 유지하고 n8n은 쓰지 않는다. UI는 **tkinter + ttk `clam`** (두 기존 도구와 동일, 새 UI 의존성 없음). 화면 톤은 두 도구의 승인 시안(어두운 남색 바탕, 각진 카드·버튼)을 따르며 세부는 06_UI_SPEC에서 시안 승인 후 확정한다.

입력 검증 → 컷 인덱싱/음성 전사/시나리오 파싱 → 시나리오-영상 정렬 → 어셋 후보 추출 → (비전 교차 검증, PoC 통과 시) → 검수 → XLSX → 선택적 Sheets 이전.

## 기존 코드 활용 원칙
- 같은 상위 폴더의 로컬 소스(`../SubtitleTool`, `../FileTransfer`)를 읽어 확인했다(2026-12-15). 원본은 수정하지 않는다.
- **공유 패키지나 서브모듈로 묶지 않는다.** 공통화 비용이 이득보다 크면 참고만 하고 이 프로젝트에 맞게 다시 쓴다. 코드를 가져올 때는 필요한 부분만 이식하고 파일 머리에 출처와 가져온 날짜를 적는다.
- 복사 전 실제 API·의존성·테스트를 확인한다. 외부 의존성(PyAV와 휠 내장 FFmpeg, faster-whisper, winrt, python-docx, openpyxl) 라이선스 고지를 유지한다. 두 저장소에는 별도 라이선스 파일이 없다. 이 코드의 권리 귀속(개인·업무상저작물 여부)은 **확인되지 않았으며** 사용자 소유로 단정하지 않는다. 권리·공개 승인은 내부 검토 사항이다.

## 기존 코드 대조 결과
| 기존 파일 | 확인된 실제 구현 | 판단 |
|---|---|---|
| `draft/speech.py` | faster-whisper small, CPU int8, 오프라인 강제, 단어 타임스탬프, 환각 문구 필터, VAD로 미전사 소리 검출 | **이식**. `model_folder()`가 `parents[2]` 기준이라 패키지 구조에 맞게 수정. 무음 영상은 중단하지 않고 컷 분석 계속 |
| `tools/fetch_model.py` | Systran/faster-whisper-small 고정 리비전 + MIT 고지 생성 | **이식**. 사용자가 명시 실행하는 사전 설치 도구 |
| `draft/cuts.py` `Reader` | Windows OCR(winrt). ROI는 샘플 영상 기준 비율, 정규식 `\d{4}` + 영문 접미사 2~5자 | **참고 후 재작성**. ROI와 접미사 처리는 새 영상으로 재검증 |
| `draft/cuts.py` `Frames.at` | 초 단위 seek, 프레임 정확도 없음 | **사용 금지**. 프레임 인덱스·PTS 기반 디코더 신규 |
| `draft/cuts.py` `cut_runs`, `choose` | 이미 지나간 번호가 다시 읽히면 오류로 버림 / 불일치 시 파일명 우선 | **사용 금지**. 번호 반복 허용, 좌상단 우선 정책 |
| `draft/scenario.py` | 대사 추출기. 씬은 `S#N …` 문자열 하나, 지문은 `<(이름) 대사>`만 남김 | 대사 부분만 **참고**. 씬 제목/장소/시간대/지문/행동 파서는 **신규**(R04 주요 개발 항목) |
| `draft/align.py`, `pipeline.assemble` | 대사 정렬, 검수 사유 | 개념 **참고**. 대사 없는 컷, 씬/지문 정렬 추가 |
| `media.py` | ffprobe, `avg_frame_rate` 소수 3자리 반올림, FFmpeg 탐색 | **참고 후 확장**: `r_frame_rate`, `nb_frames`, VFR 판별 |
| `core/timecode.py` | 타임코드 문자열 변환 | 샷리스트는 프레임 정수 중심이라 대부분 불필요 |
| `draft/document.py` | `openpyxl.Workbook()`으로 새 파일 생성 | 템플릿 로드·서식 유지 방식과 다르므로 **신규 exporter** |
| `ui/theme.py` (두 도구) | 색 토큰·DPI·다크 타이틀바가 거의 동일 | 토큰과 설치 코드를 **이식**하고 샷리스트용 토큰만 추가 |
| `ui/analysis.py` | spawn 프로세스 + 큐 + 진행률 + 취소 시 프로세스 종료 | 구조 **참고/이식**(취소·실패 경로 요구와 일치) |
| FileTransfer `single_instance.py` | 뮤텍스 중복 실행 방지 | 필요 시 이식(뮤텍스 이름 변경) |
| `tools/build_windows.py`, `fetch_ffmpeg.py`, `app_entry.py` | PyInstaller onedir, Tcl/Tk 3.14 우회, `--check`, ZIP, 모델·FFmpeg 동봉 | **이식 후 이름·경로 변경**. 비전 런타임 추가 시 재검증 |

미확인: SubtitleTool `ui/workspace.py`, `ui/editor.py`, FileTransfer `ui/popup.py`, `notices.py`, `keyboard.py`는 아직 읽지 않았다. 사용 전 검토한다. 기존 HTML 썸네일 이전 툴은 소스 미확보이며 확보 전 재사용을 확정하지 않는다.

기존 도구(SubtitleTool) README 기준 배포는 별도 FFmpeg 동봉, Whisper 모델 약 470MB, Python 없이 EXE 실행이다. 이 프로젝트의 배포본은 별도 ffmpeg 실행 파일을 동봉하지 않고 PyAV 휠 내장 FFmpeg를 쓴다. 의존성은 faster-whisper 1.2.1, `av>=16,<17`, openpyxl 3.1.5, python-docx 1.2.0, winrt OCR 패키지다. 비전 런타임(후보: llama.cpp 계열, ONNX Runtime, PyTorch 등)은 PoC에서 의존성 충돌, 설치 크기, PyInstaller 호환을 확인한다.

## 컷 인덱싱
**프로토타입 구현(`shotlist_generator/`, 2026-12-15)**: PyAV로 전체 프레임을 한 번 순차 디코딩하고, 좌상단 ROI에서 표기 글자색(단색) 픽셀 마스크가 바뀐 프레임에서만 Windows OCR을 호출한다. OCR 입력은 배경을 지운 흑백 마스크이며 여백·크기를 바꿔 재시도한다(Windows OCR이 여백과 크기에 민감함을 확인). 검은 선 등 배경은 색 거리로 제외(허용 오차 22; 45는 오검출). 글자색은 프로젝트마다 다를 수 있어 설정값이다(자동 검출은 미구현). OCR 엔진은 `ocr.py`의 `Reader` 인터페이스 뒤에 두어 교체 가능하게 한다. 현재는 Windows 내장 OCR(별도 라이선스 부담 없음, 언어 팩 필요). 후보 대안은 모두 Apache-2.0 계열이며 채택 전 라이선스 전문과 모델 가중치 라이선스를 확인한다: Tesseract(+kor 학습 데이터), RapidOCR/PaddleOCR(ONNX), EasyOCR. 대안은 PoC에서 같은 샘플로 비교한 뒤 정한다. 글자색 문제는 OCR 엔진이 아니라 변화 감지 마스크의 문제다. 알려진 한계: 페이드 중 글자가 어두워지거나 가려지면 오독·미인식, 글자색이 다르면 동작하지 않음.
- 좌상단 ROI OCR 결과를 문자열로 보존(선행 0, 접미사 포함 원문). 접미사를 B열·G열에 어떻게 반영할지는 02에 가정으로 기록.
- 전체 프레임을 **프레임 인덱스 기준**으로 순차 디코딩하고 ROI 변화/주기 샘플링으로 OCR 호출을 줄이는 방식 검토. 변경 후보 주변은 프레임 단위 정밀 확인. 샘플링만으로 모든 짧은 컷을 보장할 수 없으므로 정확도 검증 전 최적화 확정 금지.
- 컷 경계는 번호가 바뀐 **첫 프레임**. 상단 파일명은 보조 검증만.
- 번호를 읽지 못한 구간은 이전 컷에 병합하지 않고 "번호 미인식" 구간으로 유지(02 참조). 같은 번호가 떨어져서 다시 나오면 별도 구간으로 두고 검수 표시.
- 시작/끝 프레임 인덱스와 PTS 기록, 썸네일은 정확한 시작 프레임에서 추출.
- Windows OCR 언어 팩이 없으면 분석 시작 전에 안내하고 중단한다(빈 번호로 조용히 진행하지 않음).

## 시나리오 및 모델
1. DOCX 구조 기반 파싱으로 씬 제목/지문/대사/원문 위치 확보. 장소·시간대는 씬 제목 명시값 우선. 씬 제목 서식 샘플 확인 전에는 분리 규칙을 확정하지 않는다.
2. Whisper 발화 시간과 대사 유사도, 씬 순서로 컷과 시나리오 정렬. 무언 구간은 인접 근거로 후보 추정, 불확실 표시.
3. 지문에서 행동·변신·접촉·UI 및 등장 후보 추출. 규칙 기반 baseline과 로컬 텍스트/비전 모델 비교.
4. 컷 시작·중간·끝 및 필요 시 추가 프레임을 비전 모델에 전달. 썸네일과 분석 프레임은 별개. 후보 확인과 추가 어셋 탐색을 구분. 레퍼런스 이미지는 선택 입력 후보이며 DB 구축은 제외.
5. Qwen3-VL 2B/4B 양자화는 PoC 후보일 뿐 확정 아님(04 모델 PoC 절차). 비전 모델이 없거나 실패하면 시나리오 후보를 유지하고 영상 확인 상태를 `unverified`로 표시(01 교차 검증 정책).

## XLSX exporter
`openpyxl`로 템플릿을 열어 데이터·이미지를 지우고 새 결과를 넣는다. 확인할 위험: 기존 이미지 제거, 병합·행 높이·열 너비 유지, 외부 탭 수식/`externalLinks`/definedNames 잔존, 다른 탭 삭제 시 참조 깨짐, 이미지 해상도와 파일 크기. 임시 파일로 저장 후 검증하고 성공 시 확정.

## 내부 데이터 계약(제안)
`Shot`: id, cut_number(원문 문자열), cut_suffix, start_index, end_index_exclusive, fps, frame_count, thumbnail_path, scene_refs, time, bg, chr[], prp_ui[], dialogue[], review_flags[], evidence[].
`AssetCandidate`: category, korean_name, canonical_name(optional), scenario_ref, frame_refs[], status(confirmed/candidate/conflict/unverified).
사용자 수정은 분석 결과와 분리 보존. 일괄 대치는 분류+정확한 토큰 기준, 미리보기 및 되돌리기 지원. 재분석 시 수정 덮어쓰기 금지.

## 보안·운영
분석 중 네트워크 차단 원칙. 모델은 사용자가 명시적으로 실행하는 사전 설치 도구로만 내려받고(자동 다운로드 금지) 고정 버전·해시·라이선스를 기록한다. 외부 AI는 MVP 미구현. 임시 이미지/음성은 로컬 작업 폴더에 보관하고 정리 정책 제공. 로그에 원문 대사·영상 경로 상세·API 키 기본 미기록. 취소/오류 시 원본 보호, 임시 파일 정리. Google 인증 정보를 저장한다면 FileTransfer의 DPAPI 방식을 참고하되 P5에서 별도 검토. 사내 샘플은 gitignore 대상 로컬 폴더(`data/`)에만 두고 문서에도 작품명·실제 컷 내용을 넣지 않는다.

## 분석 파이프라인(구현됨: `shotlist_generator/pipeline.py`)
- `Options` → `analyze()`(분석만, `Analysis` 반환) / `run()`(분석 + 썸네일 + XLSX, `Result` 반환). UI는 두 함수와 `progress(stage, fraction)`·`should_cancel()`만 쓴다. 단계 키: setup, video, speech, thumbs, export.
- 영상은 한 번만 디코딩한다(`scan.decode_pass`). `LabelScanner`(컷 번호)와 `SubtitleScanner`(자막)가 같은 프레임을 받고, 음성 인식은 별도 스레드에서 동시에 돈다.
- 실패 정책: 영상/시나리오/폴더/fps/OCR 불가/컷 0개는 `AnalysisError`(한국어 메시지, 중단). 음성 모델 없음·음성 오류·자막 박스 없음은 경고를 남기고 계속한다(경고에 대사·시나리오 원문 없음). 취소는 `Cancelled`(공용)로 모든 단계에서 동일하며, 이번 실행이 만든 에피소드 폴더만 삭제한다(기존 폴더는 시작 전에 거절하므로 지우지 않는다).
- 테스트 가능성: OCR 리더와 음성 전사 함수를 주입한다(합성 영상 + 가짜 OCR로 통합 시험).


## 배포 빌드(2026-12-16)
- `python tools/build_windows.py`: PyInstaller onedir·windowed, 아이콘(`shotlist_generator/assets/app.ico`), Whisper small 모델·`THIRD_PARTY_NOTICES.txt`·`설치안내.txt` 동봉, 빌드 끝에 `--check`(라이브러리·OCR·모델·아이콘·Tk·분석용 spawn 프로세스) 실행 후 ZIP. 결과 약 760MB(폴더)/550MB(ZIP). 별도 ffmpeg 실행 파일은 동봉하지 않는다(PyAV 휠에 내장).
- 검증 상태: 배포본 EXE에서 샘플 1편의 분석→저장은 확인했다(2026-12-16, 로컬 PC 1대, 범위와 한계는 `04_VALIDATION.md`). 다른 PC(한국어 OCR 팩 없음, 백신 환경)·다른 영상·EXE 안의 검수 편집·취소/오류 경로는 **아직 확인하지 않았다**.

## 라이선스
사용하는 외부 라이브러리와 모델에는 각 구성 요소의 라이선스가 적용된다.
