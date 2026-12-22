#!/usr/bin/env bash
# Make a certificate for this server, signed by an authority that exists only here.
# To use a certificate from your own authority, put it in certs/server.crt and server.key instead.
. "$(dirname "$0")/lib.sh"
name=${1:?Usage: ./make-certificate.sh HOSTNAME}

mkdir -p certs secrets
if [ ! -f certs/ca.crt ]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
    -subj "/CN=DMDEGPT local authority" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout secrets/ca.key -out certs/ca.crt 2>/dev/null
fi
case $name in
  *[!0-9.]*) alt="DNS:$name" ;;
  *) alt="IP:$name" ;;
esac
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$name" \
  -keyout certs/server.key -out certs/server.csr 2>/dev/null
openssl x509 -req -in certs/server.csr -CA certs/ca.crt -CAkey secrets/ca.key -days 825 \
  -extfile <(printf 'subjectAltName=%s,DNS:localhost\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE' "$alt") \
  -out certs/server.crt 2>/dev/null
rm certs/server.csr
chmod 444 certs/*.crt
# Only nginx, which runs as user 101 in its container, may read the private key.
chmod 400 certs/server.key
chown 101 certs/server.key 2>/dev/null || chmod 444 certs/server.key
echo "Made a certificate for $name. Install certs/ca.crt as a trusted authority on people's computers."
