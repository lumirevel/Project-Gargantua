const rules = [
  [/^== Pipeline ==$/, '== 렌더 파이프라인 =='],
  [/^== Build ==$/, '== 빌드 =='],
  [/^== Stage (\d+\/\d+) - Swift ==$/, '== 단계 $1 · Swift/Metal 렌더링 =='],
  [/^== Stage (\d+\/\d+) - Python ==$/, '== 단계 $1 · Python 합성 =='],
  [/^== Outputs ==$/, '== 결과 출력 =='],
  [/^status\s+skipped \(--no-build\)$/, '빌드를 건너뛰고 기존 실행 파일을 사용했습니다 (--no-build).'],
  [/^metal library policy=/, 'Metal 라이브러리 로딩 정책='],
  [/^\[swift\] mri-eddy field math:/, '[Swift] MRI 소용돌이 계산 모드:'],
  [/^render config /, '렌더 설정 · '],
  [/^trace path=collision64 tile trace \+ collision file$/, '광선 추적 방식: Collision64 타일 렌더링 + 충돌 데이터 파일'],
  [/^trace path=/, '광선 추적 방식: '],
  [/^memory plan=/, '메모리 할당 계획: '],
  [/^tile rendering enabled: (\d+)x(\d+)$/, '타일 렌더링 사용: $1 × $2 픽셀'],
  [/^trace in-flight=(\d+), slotBytes=(\d+), tiles=(\d+)$/, '광선 추적: 동시 처리 $1개, 슬롯당 $2바이트, 전체 $3타일'],
  [/^compose cloud normalization /, '합성용 구름 밝기 정규화 · '],
  [/^compose path=gpu-tiled-compose$/, '합성 방식: GPU 타일 합성'],
  [/^compose path=/, '합성 방식: '],
  [/^exposure=/, '노출값: '],
  [/^lum\(hist\) /, '휘도 히스토그램 · '],
  [/^Saved image at: /, '결과 이미지 저장: '],
  [/^Saved exposure debug at: /, '노출 진단 저장: '],
  [/^Saved meta at: /, '메타데이터 저장: '],
  [/^Saved collisions\.bin \((\d+) bytes, hits=(\d+)\)$/, '충돌 데이터 저장 (collisions.bin, $1바이트, 적중 $2건)'],
  [/^Saved at: /, '파일 저장: '],
  [/^\[eta\] command failed, recent output:$/, '[ETA] 명령 실행 실패. 최근 출력:'],
  [/^One or more required output files did not pass verification\.$/, '필수 결과 파일 중 확인에 실패한 항목이 있습니다.'],
  [/^Command ended with a nonzero exit status or by signal\.$/, '명령이 0이 아닌 종료 코드 또는 종료 신호와 함께 끝났습니다.'],
  [/^error: /, '오류: '],
  [/^warn: /, '경고: '],
  [/^info: /, '정보: '],
];

export function formatLogLine({ stream, text }, mode) {
  if (mode === 'ko') {
    const rule = rules.find(([pattern]) => pattern.test(text));
    if (rule) text = text.replace(...rule);
  }
  return `[${stream}] ${text}`;
}
