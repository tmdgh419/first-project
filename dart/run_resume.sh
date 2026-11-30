#!/bin/bash
# 중단 시 자동 재실행. 종료코드 0=완료, 2=한도 초과/인증키 오류(재시도 무의미)
cd "$(dirname "$0")"
for i in $(seq 1 30); do
  echo "=== 실행 $i회차 $(date '+%H:%M:%S') ==="
  python3 -u dart_collect.py "$1"
  rc=$?
  [ $rc -eq 0 ] && { echo "=== 정상 종료 ==="; exit 0; }
  [ $rc -eq 2 ] && { echo "=== 한도/인증 오류로 중단 ==="; exit 2; }
  echo "=== 비정상 종료(rc=$rc), 10초 후 재실행 ==="; sleep 10
done
