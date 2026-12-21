#!/bin/sh
# Runs inside a busybox pod in kind: resolve and reach the compose services by name.
# busybox nslookup fails on search-domain expansion, so resolve the FQDN (trailing dot).
for h in kafka-1 kafka-2 kafka-3 schema-registry db-source db-sink; do
  ip=$(nslookup "$h." 2>/dev/null | awk '/^Name/ {f=1} f && /^Address/ {print $2}' | head -1)
  echo "dns $h -> ${ip:-UNRESOLVED}"
done
for hp in kafka-1:9092 kafka-2:9092 kafka-3:9092 schema-registry:8081 db-source:5432 db-sink:5432; do
  if nc -z -w 3 "${hp%:*}" "${hp#*:}"; then echo "tcp $hp OK"; else echo "tcp $hp FAIL"; fi
done
