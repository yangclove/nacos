#!/usr/bin/env bash
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Generate a Docker build context without using Docker or contacting a registry.
set -euo pipefail

if [[ $# -lt 1 || ! -f "$1" ]]; then
    echo 'Usage: docker/aksk/build-server.sh PLUGIN.jar [Maven options]' >&2
    exit 2
fi
plugin="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
shift
cd "$(dirname "$0")/../.."

# Clean the reactor so that switching profiles cannot reuse the other SPI descriptor.
mvn -B -ntp -pl console -am -Prelease-nacos,aksk -Dmaven.test.skip=true "$@" clean package
server=console/target/nacos-server.jar
python3 docker/aksk/verify.py "$server" "$plugin"
context=console/target/aksk-image
mkdir "$context"
cp docker/aksk/Dockerfile "$server" "$context/"
cp "$plugin" "$context/nacos-aksk-auth-plugin.jar"
(cd "$context" && sha256sum Dockerfile *.jar > SHA256SUMS)
echo "Verified Docker context: $context"
