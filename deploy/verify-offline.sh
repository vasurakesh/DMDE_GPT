#!/usr/bin/env bash
# Show that no part of DMDEGPT can open a connection to the outside.
. "$(dirname "$0")/lib.sh"
problems=0
check() {
  if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1"; problems=$((problems + 1)); fi
}

for network in app data ai engine; do
  check "network $network is internal" \
    "$(docker network inspect "dmdegpt_$network" --format '{{.Internal}}')" true
done

# Every running container tries to reach public addresses, by number and by name.
probe='for target in 1.1.1.1:443 8.8.8.8:53 pypi.org:443; do
  host=${target%:*} port=${target#*:}
  if command -v nc >/dev/null; then nc -z -w 3 "$host" "$port" 2>/dev/null && echo open
  elif command -v python >/dev/null; then
    python -c "import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 3)" \
      "$host" "$port" 2>/dev/null && echo open
  else timeout 3 bash -c "exec 3<>/dev/tcp/$host/$port" 2>/dev/null && echo open
  fi
done; echo done'
for service in $(compose ps --services --status running); do
  if [ "$service" = remote-ollama ]; then
    echo "note  remote-ollama passes connections to $(get_env REMOTE_OLLAMA) only. Block the rest in your firewall."
    continue
  fi
  if [ "$service" = remote-sandbox ]; then
    echo "note  remote-sandbox passes connections to $(get_env REMOTE_SANDBOX) only. Block the rest in your firewall."
    continue
  fi
  check "$service cannot reach the internet" "$(compose exec -T "$service" sh -c "$probe")" "done"
done

published=$(compose ps --format '{{.Service}} {{.Ports}}' | grep -E '(0\.0\.0\.0|\[::\]):' | cut -d' ' -f1 | sort -u)
check "only nginx is open to the network" "$published" nginx

[ "$problems" = 0 ] || fail "$problems checks failed."
echo "All checks passed."
