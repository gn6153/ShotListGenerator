# ShotList Generator

애니메이션 시나리오(DOCX)와 편집 릴 영상(MP4, 왼쪽 위에 컷 번호가 입혀진 영상)에서 **샷리스트 XLSX 초안**(썸네일 포함, 샷리스트 탭 하나)을 만들고, 사람이 검수·수정해 저장하는 Windows 데스크톱 도구입니다. 컷 번호·프레임·썸네일은 결정적 코드로 계산하고, 불확실한 값은 숨기지 않고 "검수 필요"로 표시합니다.

## 공개 및 사용 범위

본 저장소는 프로젝트의 기획, 설계 및 개발 과정을 소개하기 위한 포트폴리오 목적으로 공개되었습니다.

프로그램은 사내 업무 지원을 목적으로 개발되었으며, 실행 파일 및 사내용 배포 패키지는 외부에 제공하지 않습니다.

## 라이선스

본 프로젝트의 외부 라이브러리 및 모델에는 각 구성 요소의 라이선스가 적용됩니다. 관련 정보는 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)를 참고해 주세요.

자체 소스코드에 대한 별도의 오픈소스 라이선스는 지정하지 않았습니다.

## 동작 원리와 원칙
- 로컬 우선: 분석 중 외부 AI·클라우드 업로드·자동 모델 다운로드·텔레메트리를 쓰지 않습니다.
- 기존 사용자 수정은 분석 결과와 따로 보존하고, 같은 이름의 기존 결과는 덮어쓰지 않습니다.
- 자세한 요구사항·산출물 계약·기술 설계·검증은 [docs/](docs/)를 참고하세요(`00_PLAN`부터 `06_UI_SPEC`까지).

## 개발
```
python -m pytest                  # 테스트
python -m shotlist_generator      # 실행
python tools/build_windows.py     # 배포 폴더·ZIP 빌드(모델은 models/small에 별도 준비)
ShotListGenerator.exe --check     # 배포본 자체 점검
```
Python 3.14, Windows. 의존성은 [requirements.txt](requirements.txt). Whisper 모델·샘플 데이터는 저장소에 없으며 `models/`, `data/`(gitignore)에 따로 둡니다.

## 공개 전 점검
커밋·푸시 전에 `tools/check_public_files.py`가 내부 식별 문자열, 주소·경로, 비밀번호·토큰, 미검토 바이너리를 점검합니다(`.githooks`, 활성화: `git config core.hooksPath .githooks`). 자세한 내용은 [docs/03_TECH_DESIGN.md](docs/03_TECH_DESIGN.md).
