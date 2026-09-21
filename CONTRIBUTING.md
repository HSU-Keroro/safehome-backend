# 개발 참여 방법

## 작업 시작

```bash
git switch develop
git pull origin develop
git switch -c feat/작업이름
```

초기 설정이나 문서 작업은 각각 `chore/작업이름`, `docs/작업이름`을 사용합니다.

## 작업 완료

1. 실행 또는 관련 검사를 통과했는지 확인합니다.
2. 변경 목적이 드러나는 커밋 메시지를 작성합니다.
3. 작업 브랜치를 원격 저장소에 올립니다.
4. GitHub에서 `작업 브랜치 → develop` Pull Request를 만듭니다.
5. 한 명 이상이 변경 내용을 확인한 뒤 병합합니다.

한 Pull Request에는 한 가지 목적의 변경만 담습니다. 모델 파일, 체크포인트, 녹음 파일, 데이터베이스와 비밀값은 커밋하지 않습니다.

## 커밋 메시지 예시

```text
feat: 기기 상태 조회 API 추가
fix: MQTT 재연결 오류 수정
docs: 의도 JSON 규약 문서화
chore: FastAPI 초기 구조 설정
```

