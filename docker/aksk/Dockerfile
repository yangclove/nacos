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

ARG NACOS_BASE_IMAGE=nacos/nacos-server:v2.4.3
FROM ${NACOS_BASE_IMAGE}

# Nacos 2.4.3 maps this variable to nacos.core.auth.caching.enabled.
ENV NACOS_AUTH_CACHE_ENABLE=false

COPY --chmod=0644 nacos-server.jar /home/nacos/target/nacos-server.jar
COPY --chmod=0644 nacos-aksk-auth-plugin.jar /home/nacos/plugins/nacos-aksk-auth-plugin.jar

# Keep the base image's docker-startup.sh and its loader.path for normal startup.
RUN grep -q -- '-Dloader.path=.*plugins' /home/nacos/bin/docker-startup.sh \
    && java -Xmx128m -Dloader.path=/home/nacos/plugins \
       -jar /home/nacos/target/nacos-server.jar --check-aksk-plugin
