#!/usr/bin/env python3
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

"""Test the packaged server and plugin, including broken installations, without starting Nacos."""
import argparse
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile


AUTH_SPI = "META-INF/services/com.alibaba.nacos.plugin.auth.spi.server.AuthPluginService"
SDK_SPI = "META-INF/services/com.alibaba.nacos.core.remote.grpc.interceptor.NacosGrpcServerInterceptor"
AUTO_CONFIG = "META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports"
NATIVE = "com.alibaba.nacos.plugin.auth.impl.NacosAuthPluginService"
LDAP = "com.alibaba.nacos.plugin.auth.impl.LdapAuthPluginService"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def java8_classes(archive):
    for entry in archive.namelist():
        if not entry.endswith(".class") or entry.startswith("META-INF/versions/"):
            continue
        data = archive.read(entry)
        require(int.from_bytes(data[6:8], "big") <= 52, f"Java 8 cannot load {entry}")
        # A class with major version 52 can still reference the Java 9+ covariant flip() signature.
        if b"flip" in data and (b"java/nio/ByteBuffer" in data or b"java/nio/CharBuffer" in data):
            with tempfile.TemporaryDirectory() as work:
                path = Path(work) / "BufferCheck.class"
                path.write_bytes(data)
                code = subprocess.check_output(["javap", "-c", "-p", str(path)], text=True, timeout=30)
                for buffer in ("ByteBuffer", "CharBuffer"):
                    require(f"java/nio/{buffer}.flip:()Ljava/nio/{buffer};" not in code,
                            f"Java 9+ Buffer.flip() signature in {entry}")


def check_server(server, plain):
    with zipfile.ZipFile(server) as jar:
        manifest = jar.read("META-INF/MANIFEST.MF").decode().splitlines()
        entry = "Nacos" if plain else "AkskNacos"
        require("Main-Class: org.springframework.boot.loader.PropertiesLauncher" in manifest,
                "Expected Spring Boot PropertiesLauncher")
        require("Start-Class: com.alibaba.nacos." + entry in manifest, "Wrong server profile")
        require("BOOT-INF/classes/com/alibaba/nacos/" + entry + ".class" in jar.namelist(),
                "Missing server entry point")
        with zipfile.ZipFile(io.BytesIO(jar.read("BOOT-INF/lib/default-auth-plugin-2.4.3.jar"))) as auth:
            names = [s.split("#")[0].strip() for s in auth.read(AUTH_SPI).decode().splitlines()]
            require(sorted(filter(None, names)) == sorted([NATIVE, LDAP] if plain else [LDAP]),
                    "Wrong native auth provider registration")
            require(NATIVE.replace(".", "/") + ".class" in auth.namelist(), "Native auth class is missing")
        if not plain:
            java8_classes(jar)
            for name in jar.namelist():
                if name.startswith("BOOT-INF/lib/nacos-") and name.endswith(".jar"):
                    with zipfile.ZipFile(io.BytesIO(jar.read(name))) as module:
                        java8_classes(module)


def launch(server, plugins, failure=None):
    command = ["java", "-Xmx128m", "-Dloader.path=" + str(plugins), "-jar", str(server), "--check-aksk-plugin"]
    run = subprocess.run(command, cwd=plugins.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         timeout=30, text=True)
    if failure:
        require(run.returncode != 0 and failure in run.stdout, f"Expected rejection: {failure}\n{run.stdout}")
    else:
        require(run.returncode == 0 and "AK/SK plugin registration verified" in run.stdout, run.stdout)


def check_plugin(server, plugin):
    with zipfile.ZipFile(plugin) as jar:
        require(not any(s.startswith(("BOOT-INF/", "com/alibaba/nacos/", "io/grpc/", "org/springframework/"))
                        for s in jar.namelist()), "Expected a thin plugin JAR")
        java8_classes(jar)
        with tempfile.TemporaryDirectory() as work:
            plugins = Path(work) / "plugins"
            plugins.mkdir()
            launch(server, plugins, "NacosAuthWithAkskPlugin, found 0")
            target = plugins / "plugin.jar"
            shutil.copyfile(plugin, target)
            launch(server, plugins)
            extra = plugins / "second.jar"
            shutil.copyfile(plugin, extra)
            launch(server, plugins, "NacosAuthWithAkskPlugin, found 2")
            with zipfile.ZipFile(extra, "w") as duplicate:
                duplicate.writestr(AUTH_SPI, NATIVE + "\n")
            launch(server, plugins, "Expected one AK/SK provider")
            extra.unlink()
            for missing, error in [(AUTH_SPI, "Expected one AK/SK provider"),
                                   (SDK_SPI, "Missing AK/SK SDK interceptor"),
                                   (AUTO_CONFIG, "Expected one AK/SK auto-configuration")]:
                with zipfile.ZipFile(target, "w") as broken:
                    for name in jar.namelist():
                        if name != missing:
                            broken.writestr(name, jar.read(name))
                launch(server, plugins, error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", type=Path)
    parser.add_argument("plugin", nargs="?", type=Path)
    parser.add_argument("--plain", action="store_true", help="Verify the unchanged default release instead")
    args = parser.parse_args()
    if args.plain == bool(args.plugin):
        parser.error("Specify either --plain or PLUGIN.jar")
    check_server(args.server, args.plain)
    if not args.plain:
        check_plugin(args.server.resolve(), args.plugin)
    print("Packaged server verification passed")


if __name__ == "__main__":
    main()
