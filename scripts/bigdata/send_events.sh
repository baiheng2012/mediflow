#!/usr/bin/env bash
# Send test events to fhir.updated: patient 9001 x4 (should trigger an alert), 9002 x1, 9003 x2.
set -euo pipefail
send() {
  printf '{"patientId":%s,"recordId":%s,"observationCodes":["4548-4","1558-6"],"resourceCount":5}\n' "$1" "$2" \
    | docker exec -i mf-kafka /opt/kafka/bin/kafka-console-producer.sh \
        --bootstrap-server localhost:9092 --topic fhir.updated >/dev/null
  echo "sent patient=$1 record=$2"
}
send 9001 1; send 9002 2; send 9001 3; send 9003 4; send 9001 5; send 9003 6; send 9001 7
